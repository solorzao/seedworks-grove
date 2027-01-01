#!/usr/bin/env python3
"""The story of a game as a line of moments with branches: how it is written down, what is wrong in it, and where each moment lies in the picture.

Controls: C3 (what happens in the story is the person's to decide), C7 (an agent's file is looked at before anybody opens it).
Principles: P6 (the person decides), P5 (everything leaves evidence).

It stands in docs/story.txt of the game, and somebody who has never programmed can read it and write in it:

  The Wrong Note

  The last ride of an old engine driver, with a band that has quarrelled for thirty years.

  # The vineyards

  ## The last ride
  Anton gives the lad the brake, for the first time and the last. He says that nobody will notice.
  Who: Anton
  Feels: quiet, 1
  Asks: Why does he want nobody to notice?
  Talk: The last day

  ## The quarrel breaks out
  Two of them have jumped up, and each wants to get off first.
  > Stop at the halt
  ### The forester heard it too
  She says that she heard the note even out here.
  > Whistle, and drive on
  ? Look behind the shed
  ### The old poster

  ## He takes off his cap
  The great moment.
  Answers: Why does he want nobody to notice?

The first line is the name of the story, and what stands before the first heading says what it is about. `#` is a place of the game, `##` a moment, in
the order in which one comes to it. Under it stand one to four sentences: what happens, and what one does. Then lines that begin with one of KEYS, and
"The great moment." or "The end." in a line of its own. Where the line parts, the ways stand under the moment, each with a line of its own:

  > what one does or chooses      one goes one of these ways (two or more)
  + what it is about              one goes all of them, in any order (two or more)
  ? how one finds it              beside the way: one can miss it

and below it the moments of that way, with one # more than the moment at which it begins. Where such a way parts once more, under a ###, the sign is doubled:
`>>`. A way with no moment goes straight on. Behind its last moment the story goes on with the next moment of the line that it came from.
`Then: <the name of a moment>` leads somewhere else, and "The end." ends it there.

  Who: Anton, Hanne              who is in it
  Feels: angry, 4                one of FEELS, and how strong: 1 is a breath, 5 the strongest of all
  Asks: / Answers:               a question that begins here in the one who plays, and where it is answered, in the same words. One in a line
  Talk: The last day; Hanne gets on     what is said then: headings in Assets/Talk.txt
  Reached: stage = 3             when one is there, in names of the state, as a walk says it (SimTests/Walk.cs)
  Piece: T-0003                  the ticket that builds it
  Picture: place-2               the drawing in docs/drafts that shows it

`read(text)` gives the story as plain values, laid out: `x` is the column of a moment and `y` its row, 0 for the line itself, less above it and more
below. Python stdlib only.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it takes the `--as <role>` that a hook puts into an agent's command)
import reached  # noqa: E402
import records  # noqa: E402

FILE, TALK = "docs/story.txt", "Assets/Talk.txt"
FEELS = ("quiet", "glad", "funny", "tender", "curious", "tense", "sad", "angry", "afraid", "solemn")
ONE, ALL, BESIDE, NEXT, JUMP = "one", "all", "beside", "next", "jump"
SIGNS = {">": ONE, "+": ALL, "?": BESIDE}
KEYS = ("who", "feels", "asks", "answers", "talk", "then", "reached", "piece", "picture")
GREAT, END = "the great moment", "the end"
MOST_BYTES, MOST_MOMENTS = 100 * 1024, 200
_KEY = re.compile(r"(%s):\s*(.*)" % "|".join(KEYS), re.I)
_SPOKEN = re.compile(r"([^:(]{1,40}?)\s*(?:\(([^)]*)\))?:\s*(.+)")


def id_of(name):
    """The name of a moment as it stands in an address: "He takes off his cap" -> "he-takes-off-his-cap"."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


def _moment(name, row, level, place):
    return {"id": id_of(name), "name": name, "row": row, "level": level, "place": place, "text": "", "who": [], "feels": "", "strong": 0, "asks": [],
            "answers": [], "talk": [], "then": "", "reached": "", "piece": "", "picture": "", "great": False, "end": False, "ways": []}


def _take(moment, key, value, say):
    """One line `Key: value` of a moment."""
    if key == "who":
        moment["who"] += [one.strip() for one in value.split(",") if one.strip()]
    elif key == "feels":
        word, _, strong = (part.strip().lower() for part in value.partition(","))
        if word not in FEELS or strong not in ("", *"12345"):
            return say("how it feels is one of %s, and how strong from 1 to 5, such as `Feels: tense, 3`" % ", ".join(FEELS))
        moment["feels"], moment["strong"] = word, int(strong or 2)
    elif key in ("asks", "answers"):
        moment[key].append(value)
    elif key == "talk":
        moment["talk"] += [one.strip() for one in value.split(";") if one.strip()]
    elif moment[key]:
        say("`%s:` stands here twice" % key.capitalize())
    else:
        moment[key] = value
    if not value:
        say("there is nothing behind `%s:`" % key.capitalize())


def parsed(text):
    """(the story as a tree, what is wrong in it as [(line, sentence)]). A line that nobody understands is named, and the rest is there all the same."""
    wrong, title, about, places, line = [], "", [], [], []
    open_, seen = [], {}  # open_: the moments that the next line can stand under, the last one of each level
    for row, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        its = raw.strip()

        def say(what, row=row):
            wrong.append((row, what))
        if not its:
            continue
        head, sign = re.fullmatch(r"(#+)\s*(.+)", its), re.fullmatch(r"(>+|\++|\?+)\s*(.*)", its)
        if not title and not head:
            title = its
        elif head and len(head[1]) == 1:
            places.append({"name": head[2].strip(), "row": row})
            open_ = []
        elif head:
            level, name = len(head[1]), head[2].strip()
            one = _moment(name, row, level, max(0, len(places) - 1))
            if not one["id"]:
                say("a moment needs a name with letters in it")
                continue
            if one["id"] in seen:
                say("two moments are called \"%s\" (the other one in line %d). Each has a name of its own" % (name, seen[one["id"]]))
                continue
            seen[one["id"]] = row
            open_ = [other for other in open_ if other["level"] < level]
            if level == 2:
                line.append(one)
            elif not open_ or open_[-1]["level"] != level - 1 or not open_[-1]["ways"]:
                say("\"%s\" has %d signs #, so a way has to stand above it: a line that begins with >, + or ?, under the moment where the line parts" % (name, level))
                continue
            else:
                open_[-1]["ways"][-1]["line"].append(one)
            open_.append(one)
        elif sign:
            open_ = [one for one in open_ if one["level"] <= len(sign[1]) + 1]
            if not open_ or open_[-1]["level"] != len(sign[1]) + 1:
                say("a way with %s begins under a moment with %s" % (sign[1], "#" * (len(sign[1]) + 1)))
                continue
            open_[-1]["ways"].append({"kind": SIGNS[sign[1][0]], "says": sign[2].strip(), "row": row, "line": []})
            if not sign[2].strip():
                say("say behind %s what leads there" % sign[1])
        elif not open_:
            (about.append(its) if not line and not places else say("it stands under no moment: a moment begins with ##"))
        else:
            one, key = open_[-1], _KEY.fullmatch(its)
            if key:
                _take(one, key[1].lower(), key[2].strip(), say)
            elif its.rstrip(".!").lower() in (GREAT, END):
                one["great" if its.rstrip(".!").lower() == GREAT else "end"] = True
            elif one["ways"]:
                say("what happens stands above the ways, and here a moment (%s) or another way is next" % ("#" * (one["level"] + 1)))
            else:
                one["text"] = (one["text"] + " " + its).strip()
    return {"title": title, "about": " ".join(about), "places": places, "line": line}, wrong


def every(line):
    """All moments of a line, with those of its ways, in the order of the file."""
    for one in line:
        yield one
        for way in one["ways"]:
            yield from every(way["line"])


def _lay(line, x):
    """Give each moment of a line its column and its row, seen from the line's own row. Returns (how many columns, how far up, how far down)."""
    begun, up, down = x, 0.5, 0.5
    for one in line:
        one["x"], one["y"], x = x, 0.0, x + 1
        ways = [way for way in one["ways"] if way["kind"] != BESIDE]
        boxes = [_lay(way["line"], x) for way in ways]
        high, top = sum(box[1] + box[2] for box in boxes), 0.0
        for way, box in zip(ways, boxes):
            _down(way["line"], top + box[1] - high / 2)
            top += box[1] + box[2]
        x += max((box[0] for box in boxes), default=0)
        up, down = max(up, high / 2), max(down, high / 2)
    return x - begun, up, down


def _down(line, by):
    for one in every(line):
        one["y"] += by


def _beside(line):
    """What lies beside the way, below all that stands in the same columns."""
    all_ = list(every(line))
    for one in all_:
        for way in one["ways"]:
            if way["kind"] == BESIDE and way["line"]:
                there = [(other["x"], other["y"] + 0.5) for other in all_ if "y" in other]
                wide, up, _ = _lay(way["line"], one["x"] + 1)
                _down(way["line"], max([one["y"] + 0.5] + [low for x, low in there if one["x"] < x <= one["x"] + wide]) + up)


def _joined(line, after, lines, known):
    """The lines between the moments. after: where the story goes on behind this one, None when it is over."""
    for at, one in enumerate(line):
        goes = line[at + 1]["id"] if at + 1 < len(line) else after
        if one["then"]:
            goes = known.get(id_of(one["then"]))
        if one["end"]:
            goes = None
        kind = JUMP if one["then"] else NEXT
        ways = [way for way in one["ways"] if way["kind"] != BESIDE]
        if goes and not ways:
            lines.append({"from": one["id"], "to": goes, "kind": kind, "says": ""})
        for way in one["ways"]:
            to = way["line"][0]["id"] if way["line"] else None if way["kind"] == BESIDE else goes
            if to:
                lines.append({"from": one["id"], "to": to, "kind": way["kind"], "says": way["says"]})
            _joined(way["line"], None if way["kind"] == BESIDE else goes, lines, known)
    return lines


def read(text):
    """The story as the page draws it (docs/plans/2027-01-01-a-story-line-and-a-room-for-models.md, 1.4), without what only the game knows. Under `wrong` stands what is
    wrong in the file, as [(line, sentence)]."""
    story, wrong = parsed(text)
    line = story["line"]
    wide = _lay(line, 0)[0]
    _beside(line)
    all_ = list(every(line))
    known = {one["id"]: one["id"] for one in all_}
    wrong += [(one["row"], "`Then:` leads to \"%s\", and no moment is called so" % one["then"]) for one in all_ if one["then"] and id_of(one["then"]) not in known]
    for one in all_:
        kinds = [way["kind"] for way in one["ways"] if way["kind"] != BESIDE]
        if len(set(kinds)) > 1:
            wrong.append((one["row"], "under \"%s\" the line parts in two manners: either one goes one of these ways (>), or all of them (+)" % one["name"]))
        elif len(kinds) == 1:
            wrong.append((one["row"], "under \"%s\" there is only one way, and a line parts into two or more" % one["name"]))
    if len([one for one in all_ if one["great"]]) > 1:
        wrong.append((1, "a story has one great moment, and here there are more"))
    if len(all_) > MOST_MOMENTS:
        wrong.append((1, "there is room for %d moments" % MOST_MOMENTS))
    lines = _joined(line, None, [], known)
    top, foot = min((one["y"] for one in all_), default=0), max((one["y"] for one in all_), default=0)
    threads = [{"asks": asked, "from": one["id"], "to": next((other["id"] for other in all_ if asked in other["answers"]), "")} for one in all_ for asked in one["asks"]]
    places = [{"name": place["name"], "from": min((one["x"] for one in all_ if one["place"] == at), default=0),
               "to": max((one["x"] for one in all_ if one["place"] == at), default=0)} for at, place in enumerate(story["places"])]
    moments = [{key: value for key, value in one.items() if key not in ("ways", "level", "row")} for one in all_]
    return {"title": story["title"], "about": story["about"], "places": places, "moments": moments, "lines": lines, "threads": threads,
            "size": {"across": wide and max(one["x"] for one in all_) + 1, "up": -top, "down": foot}, "wrong": sorted(wrong)}


def spoken(text):
    """What is said in a game (Assets/Talk.txt): {heading: [{"who", "how", "says"}]}."""
    out, now = {}, None
    for raw in text.splitlines():
        if raw.startswith("## "):
            now = out.setdefault(raw[3:].strip(), [])
        elif now is not None and raw.strip():
            said = _SPOKEN.fullmatch(raw.strip().lstrip("> "))
            if said:
                now.append({"who": said[1].strip(), "how": said[2] or "", "says": said[3].strip()})
    return out


def of(game_dir):
    """The story of a game out of its file, or None while it has none."""
    file = Path(game_dir) / FILE
    try:
        if not file.is_file() or file.stat().st_size > MOST_BYTES:
            return None
        return read(records.read_text(file))
    except (OSError, ValueError):
        return None


def seen(game_dir, tickets=()):
    """The story as the page shows it: what of() gives, and of each moment `state` ("planned", "building" or "there", by its ticket), what is `said` in it, the
    `minute` in which somebody who played came to it, None when nobody has, and `shot`: when its picture was taken, "" without one."""
    found = of(game_dir)
    if found is None:
        return None
    stages = {t["id"]: t["stage"] for t in tickets}
    try:
        said = spoken(records.read_text(Path(game_dir) / TALK))
    except (OSError, ValueError):
        said = {}
    ticks = reached.played(game_dir)
    for one in found["moments"]:
        stage = stages.get(one["piece"], "")
        one["state"] = "there" if stage == "done" else "building" if stage in ("building", "review", "qa") else "planned"
        one["said"] = [{"name": name, "lines": said.get(name, [])} for name in one["talk"]]
        one["minute"], one["shot"] = None if ticks.get(one["id"]) is None else round(ticks[one["id"]] / reached.MINUTE, 1), reached.shot(game_dir, one["id"])
    missed = reached.notice(found["moments"], ticks)
    found["notices"] = ([missed] if missed else []) + found.get("notices", [])
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description="The story of a game as a line of moments with branches.")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("play", help="let the studio play the game, and see when one comes to each moment and what it looks like there").add_argument("game")
    args = ap.parse_args(argv)
    import godot_run
    try:
        wrong = reached.play(args.game)
    except (godot_run.Problem, OSError) as e:
        wrong = [str(e)]
    for one in wrong:
        print("PROBLEM: %s" % one, file=sys.stderr)
    return 1 if wrong else 0


if __name__ == "__main__":
    import goes_on
    sys.exit(goes_on.run(main, "story.py", lambda: goes_on.files(*goes_on.named(), factory_common.TOOLS_DIR)) if "play" in sys.argv[1:2] else main())
