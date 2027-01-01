"""What the person tells the studio without having been asked: a wish, an idea for a new game, how it was to play.

Controls: C19 (human gates: these are the person's own words), C16 (event log: wish.made, wish.taken).
Principles: P6 (the person decides), P5 (everything leaves evidence).

  python tools/wish.py list [--all]
  python tools/wish.py show <W-id>
  python tools/wish.py take <W-id> --answer "<one or two sentences for the person: what becomes of it>"
  python tools/wish.py say  [--project-dir <game>] [--kind new-game --title ' <title>' | --kind played --about T-0007] ' <their exact words>'

The box "Tell the studio" on the dashboard writes one. The studio takes it up as soon as it comes to it, and says with `take` what
becomes of it: a request to say yes to, a question back, a new game, a ticket for a bug, or simply an answer. Until then it waits.
What becomes of it goes on: `take` once more gives a newer answer, such as that it is in the game now. The page shows the newest.
`say` is for what the person has said in a conversation and wants to be done later; nobody else writes in their name.

A wish lives in the event log and nowhere else. Its kind:
  wish       anything they want, notice or ask. `about` is a request such as R-0001 when they said it with their no to it (tools/request.py)
  new-game   an idea for a new game; `title` is its name when they gave one. `about` is the style that they liked among the studio's examples, "style pixel"
             (tools/styles.py), or "". It is a wish and no choice: they choose when they see their own idea in several
  played     how it was to play. `about` says what was played: "", a ticket such as T-0007, or a version such as E-0001/a
  story      what shall go otherwise in the story of their game. `about` is the moment: "story he-takes-off-his-cap" (tools/story.py), or "" for all of it
  model      what shall look or sound otherwise. `about` is the model, and the version they looked at: "model hanne" or "model hanne/2a" (tools/models.py)
  picture    what they have pointed at on a picture of their game. `about` is the picture: "picture now", "picture T-0003" (of the album), "picture draft" (the one that
             they chose) or "picture story/<moment>". `show` says what is to be seen on it, and where it lies with their numbers on it

Every refusal is a line on stderr and exit 1, and writes nothing. Python stdlib only.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
from question import HALF, NotThePerson, Refused, _project, _turn, _written, is_whole, new_id, short, text_of  # noqa: E402

WISH_ID = re.compile(r"W-[0-9a-f]{6}")
KINDS = ("wish", "new-game", "played", "story", "model", "picture")
ABOUT = re.compile(r"T-[0-9]{4,}|E-[0-9]{4}/[a-z]|R-[0-9]{4}|(?:story|model|style) [a-z0-9][a-z0-9-]{0,59}(?:/[0-9]{1,3}[a-z])?|picture (?:now|before|draft|T-[0-9]{4,}|story/[a-z0-9][a-z0-9-]{0,59})")
POINTED = ".studio/pointed"  # where the pictures of a game lie with the numbers on them
WAITS, TAKEN = "waits", "taken"
MOST_TEXT, MOST_TITLE, MOST_ANSWER = 5000, 80, 1000


def is_wish_id(value):
    return isinstance(value, str) and WISH_ID.fullmatch(value) is not None


def problems_of(text, kind="wish", title="", about=""):
    """What is wrong with what the person sends, in sentences; [] when it can be written down."""
    out = []
    if kind not in KINDS:
        out.append("the kind must be one of: %s" % ", ".join(KINDS))
    if not isinstance(text, str) or not text.strip() or len(text) > MOST_TEXT:
        out.append("write something, and at most %d characters" % MOST_TEXT)
    if not isinstance(title, str) or len(title) > MOST_TITLE or len(title.splitlines()) > 1:
        out.append("the name of a game is one line of at most %d characters" % MOST_TITLE)
    if not isinstance(about, str) or about and not ABOUT.fullmatch(about):
        out.append("what was played is a ticket or a version of an experiment, what was said no to is a request, and a moment, a model or a picture has its name")
    if not is_whole(str(text) + str(title)):
        out.append(HALF)
    return out


def read(events):
    """{id: wish} out of the events of the log, the oldest first.

    A wish: id, project ("studio" when it is about no game), kind, text, title, about, shows (what is to be seen on the picture that they pointed at), state, made (its time), answer (the newest), its time
    answered, and taken, the time of the first ("" while it waits). before: the older answers and their times, the newest first. When a game is made again under a name that was in use, what was said about the old one does not count.
    """
    found = {}
    for e in events:
        if e.get("type") == "project.created":
            found = {wid: w for wid, w in found.items() if w["project"] == "studio" or w["project"] != e.get("project")}
        if e.get("type") not in ("wish.made", "wish.taken"):
            continue
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        wid = data.get("wish")
        if not is_wish_id(wid):
            continue
        if e["type"] == "wish.made":
            said = [data.get("text"), data.get("kind", "wish"), data.get("title", ""), data.get("about", "")]
            if wid not in found and e.get("actor") == "human" and not problems_of(*said):
                found[wid] = {"id": wid, "project": text_of(e.get("project")) or "studio", "kind": said[1], "text": said[0], "title": said[2], "about": said[3], "shows": text_of(data.get("shows")),
                              "state": WAITS, "made": text_of(e.get("ts")), "answer": "", "answered": "", "taken": "", "before": []}
        elif wid in found:
            one, ts = found[wid], text_of(e.get("ts"))
            if one["state"] == TAKEN:
                one["before"].insert(0, {"answer": one["answer"], "ts": one["answered"]})
            one.update(state=TAKEN, answer=text_of(data.get("answer")), answered=ts, taken=one["taken"] or ts)
    return found


REAL = "style real"  # what the button on the page of a flat game says: they want to see it as real as it gets


def for_real(slug, events=None):
    """The newest wish to see a game that is there as real as it gets, {} when there is none."""
    return next((w for w in reversed((everything() if events is None else read(events)).values()) if w["project"] == slug and w["about"] == REAL and w["kind"] != "new-game"), {})


def still_for_real(slug, events, questions, took=""):
    """The same while the scene is still to be built for them, {} when that is over: one was shown to them since (docs/drafts/scene.cs), or they have taken a look after the
    studio had taken the wish up. took: when they have taken a look the last time."""
    its = for_real(slug, events)
    shown = its and any(q["project"] == slug and q["asked"] > its["made"] and "docs/drafts/scene.cs" in q["texts"] for q in questions)
    return {} if shown or its and its["taken"] and took > its["taken"] else its


def seen_by_them(game, one):
    """The picture with their numbers on it that came with a wish about this game, or None."""
    mid = one["about"].partition(" ")[2].partition("/")[0] if one["kind"] == "model" else ""
    folder = Path(game) / (".studio/models/%s/notes" % mid if mid else POINTED)
    return next(iter(sorted(folder.glob(one["id"] + ".*"))), None) if one["kind"] in ("model", "picture") else None


def pointed_lines(game, texts, events):
    """For a ticket: what the person saw when they pointed at something, of each wish of this game that these texts name. Whoever builds and whoever checks it
    looks at the same spot. Each line of theirs is a quotation, so none can be a heading."""
    slug, ids, lines = fc.game_slug(game), dict.fromkeys(re.findall(r"\bW-[0-9a-f]{6}\b", "\n".join(texts))), []
    for one in (w for w in read(events).values() if w["id"] in ids and w["project"] == slug):
        seen = seen_by_them(game, one)
        if seen:
            lines += ["", "What the person pointed at, with their numbers on it: `%s`%s. Each number stands beside the spot that its words mean. Builder and QA open it, and look at the same "
                      "moment of the game as it is with this ticket:" % (fc.typed(seen, fc.studio_root()), " (%s)" % one["shows"] if one["shows"] else "")]
            lines += ["  > " + line for line in one["text"].splitlines()]
    return lines


def everything():
    return read(fc.read_log(tool_calls=False, quietly=True)[0])


def _known():
    """The same for who is about to write: raises OSError when the log cannot be read, and does not take it for an empty one."""
    return read(fc.read_log(tool_calls=False)[0])


def make(project, text, kind="wish", title="", about="", shows=""):
    """Write down what the person says. Returns the wish's id. Raises Refused."""
    refused = fc.not_the_person("A wish")
    if refused:
        fc.emit("control.blocked", "C19 human gates (P6): " + refused, project=project, actor=fc.current_role(), control="C19", status="blocked")
        raise NotThePerson(refused)
    wrong = problems_of(text, kind, title, about)
    if wrong:
        raise Refused("; ".join(wrong))
    with _turn("wishes"):
        known, wid = _known(), new_id("W", project, text)
        while wid in known:
            wid = new_id("W", project, text)
        _written(fc.emit("wish.made", short(text), project=project, actor="human", control="C19", status="waiting",
                         data={"wish": wid, "kind": kind, "text": text, "title": title.strip(), "about": about, **({"shows": shows} if shows else {})}))
        return wid


def take(wid, answer):
    """Say what becomes of a wish, or what has become of it since. Returns the event. Raises Refused."""
    if not isinstance(answer, str) or not answer.strip() or len(answer) > MOST_ANSWER or not is_whole(answer):
        raise Refused("--answer must tell the person in a sentence or two what becomes of it")
    role = fc.current_role()
    if role != "human":
        raise Refused("only the conversation takes up what the person has said, and here the role %r asks" % role)
    with _turn("wishes"):
        wish = _known().get(wid)
        if wish is None:
            raise Refused("there is no wish %s" % wid)
        if wish["answer"].strip() == answer.strip():
            raise Refused("%s has this answer already" % wid)
        return _written(fc.emit("wish.taken", answer, project=wish["project"], actor="system", control="C19",
                                data={"wish": wid, "answer": answer}))


def tell(wish):
    """A wish as the conversation reads it."""
    lines = ["%s  %s  (%s, %s)" % (wish["id"], {"wish": "a wish", "new-game": "a new game", "played": "after playing", "story": "another way for the story", "model": "new versions of a model", "picture": "they pointed at something"}[wish["kind"]], wish["project"], wish["state"])]
    lines += ["name of the game: " + wish["title"]] if wish["title"] else []
    lines += ["said with their no to %s, which is closed for good. If it says what they want instead, that is a new draft for the same part of the map. "
              "If it only says why, or not now, your answer is enough" % wish["about"] if wish["about"].startswith("R-")
              else "they liked this style among the studio's own examples: %s. That is a wish, and they choose when they see their own idea" % wish["about"].partition(" ")[2]
              if wish["about"].startswith("style ") and wish["kind"] == "new-game" else "they want to see their game in this style: %s" % wish["about"].partition(" ")[2] if wish["about"].startswith("style ")
              else ("about the %s %s" % tuple(wish["about"].split(" "))) if " " in wish["about"] else "played: " + wish["about"]] if wish["about"] else []
    lines += ["| " + line for line in wish["text"].splitlines()]
    lines += _pointed(wish) if wish["kind"] == "picture" else _another_look(wish) if wish["kind"] in ("wish", "played") else []
    return "\n".join(lines + (["What became of it: " + wish["answer"]] if wish["answer"] else []))


def _another_look(wish):
    """Whoever reads "I want my game as pixel art" would write a request for it, and nothing said that the studio has that already, for a click of theirs."""
    import studio_view  # here: it needs this file
    game = studio_view.game_dir(wish["project"])
    if not game or wish["about"].startswith("R-"):
        return []
    where = fc.typed(game, fc.studio_root())
    if wish["about"] == REAL:
        return ["They clicked that on the page of their game, which is drawn flat. python tools/whats_next.py has the scene that is built for them, and then how they are asked about it. "
                "Your answer to this is a sentence: that one scene of their game is being built, and that they choose when they see it"]
    return ["When they want another look for the whole game, such as pixel art or as real as it gets, that is a click of theirs and no request: python tools/styles.py way %s says how they "
            "get there" % where]


def _pointed(wish):
    """Where the picture lies on which they have set their pins, and what one does with it."""
    import studio_view  # here: it needs this file
    game = studio_view.game_dir(wish["project"])
    seen = seen_by_them(game, wish) if game else None
    models = [m["id"] for m in studio_view.models_of(game)["models"]] if game else []
    where = fc.typed(game, fc.studio_root()) if game else ""
    return (["On the picture: " + wish["shows"]] if wish["shows"] else []) + (
        ["The picture, with their numbers on it: %s. Look at it first. Name %s in the request, or in the title or the lines of the ticket: then the "
         "ticket shows it to whoever builds and to QA" % (fc.typed(seen, fc.studio_root()), wish["id"])]
        if seen else ["There is no picture with their numbers, so go by their words"]) + (
        ["When all of it is about how one of these looks, it becomes new versions of that one, and no request: python tools/models.py begin %s <one of %s> --wish %s"
         % (where, ", ".join(models), wish["id"])] if models else [])


def main(argv=None):
    ap = argparse.ArgumentParser(description="What the person tells the studio (C19)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").add_argument("--all", action="store_true", help="also those that were taken up")
    sub.add_parser("show").add_argument("wish")
    t = sub.add_parser("take")
    t.add_argument("wish")
    t.add_argument("--answer", required=True)
    s = sub.add_parser("say")
    s.add_argument("--project-dir")
    s.add_argument("--kind", choices=KINDS, default="wish")
    s.add_argument("--title", default="")
    s.add_argument("--about", default="")
    s.add_argument("text")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "say":
            if args.about.startswith("R-"):
                raise Refused("what they say with their no to a request goes with it: python tools/request.py reject --reason")
            wid = make(_project(args.project_dir) if args.project_dir else "studio", args.text.strip(), args.kind, args.title.strip(), args.about)
            print(tell(everything()[wid]))
        elif args.cmd == "take":
            take(args.wish, args.answer)
            print("%s: %s" % (args.wish, "a newer answer" if everything()[args.wish]["before"] else "taken up"))
        elif args.cmd == "show":
            wish = everything().get(args.wish)
            if wish is None:
                raise Refused("there is no wish %s" % args.wish)
            print(tell(wish))
        else:
            some = [w for w in everything().values() if args.all or w["state"] == WAITS]
            print("\n\n".join(map(tell, some)) or "No wish waits.")
    except (Refused, OSError) as e:
        print("%s %s" % ("BLOCKED [C19]" if isinstance(e, NotThePerson) else "STOP", e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
