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
  Reached: stage = 3             when one is there, in names of the state, as a walk says it (SimTests/Walk.cs). Once it is built
  Piece: T-0003                  the ticket that builds it
  Picture: place-2               the drawing in docs/drafts that shows it

`read(text)` gives the story as plain values, laid out: `x` is the column of a moment and `y` its row, 0 for the line itself, less above it and more
below. Python stdlib only.
"""
import argparse
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it takes the `--as <role>` that a hook puts into an agent's command)
import reached  # noqa: E402
import records  # noqa: E402

FILE, TALK, DRAFTS = "docs/story.txt", "Assets/Talk.txt", "docs/drafts"
DRAFT = re.compile(r"story-[1-9][0-9]?[a-z]")  # the number of the round, and a letter
FEELS = ("quiet", "glad", "funny", "tender", "curious", "tense", "sad", "angry", "afraid", "solemn")
ONE, ALL, BESIDE, NEXT, JUMP = "one", "all", "beside", "next", "jump"
SIGNS = {">": ONE, "+": ALL, "?": BESIDE}
KEYS = ("who", "feels", "asks", "answers", "talk", "then", "reached", "piece", "picture")
GREAT, END = "the great moment", "the end"
MOST_BYTES, MOST_MOMENTS = 100 * 1024, 200
MOST_NOTICED, LONG_WAIT, LONG_STILL = 7, 3, 4  # sentences; minutes; steps of the story
NUMBERS = {3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}
_KEY = re.compile(r"(%s):\s*(.*)" % "|".join(KEYS), re.I)
_SPOKEN = re.compile(r"([^:(]{1,40}?)\s*(?:\(([^)]*)\))?:\s*(.+)")


def id_of(name):
    """The name of a moment as it stands in an address: "He takes off his cap" -> "he-takes-off-his-cap". A name in other letters than ours gets a number."""
    plain = unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode("ascii")
    short = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].strip("-")
    return short or ("moment-" + hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:8] if re.search(r"\w", name) else "")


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


def _named(one):
    return "\"%s\"" % one["name"]


def _in_a_row(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def notices(story):
    """What is worth a look in a story as read() or seen() gives it: [{"says": one sentence, "about": [the moments]}], the weightiest first. A good story is silent."""
    ones, out, leads, comes = {one["id"]: one for one in story["moments"]}, [], {}, {}
    if not ones:
        return out
    for one in story["lines"]:
        leads.setdefault(one["from"], []).append(one)
        comes.setdefault(one["to"], []).append(one)

    def say(what, *about):
        out.append({"says": what, "about": list(dict.fromkeys(about))})

    def after(begin):
        """All that can come after a moment."""
        there, todo = set(), [begin]
        while todo:
            new = {one["to"] for one in leads.get(todo.pop(), [])} - there
            there |= new
            todo += new
        return there

    def missed(begin, them, way=()):
        """Can one play from here to the end and come by none of them?"""
        if begin in them or begin in way:  # round in a circle is no end
            return False
        goes = [one for one in leads.get(begin, []) if one["kind"] != BESIDE]
        ends = [missed(one["to"], them, (*way, begin)) for one in goes]
        return not ends or (all(ends) if goes[0]["kind"] == ALL else any(ends))

    first = story["moments"][0]["id"]
    there = after(first) | {first}
    for one in ones.values():  # the first one that nobody comes to. What lies behind it is the same fault
        if one["id"] not in there and not any(line["from"] not in there for line in comes.get(one["id"], [])):
            say("One cannot get to %s." % _named(one), one["id"])
    asked = {}
    for one in ones.values():
        for what in one["asks"]:
            asked.setdefault(what, []).append(one["id"])
    told = {what: [one["id"] for one in ones.values() if what in one["answers"]] for what in asked}
    for what, where in asked.items():
        if not told[what]:
            say("This question is never answered: %s" % what, *where)
    for one in ones.values():
        for what in one["answers"]:
            if what not in asked:
                say("%s answers a question that nobody has asked before: %s" % (_named(one), what), one["id"])
    for one in ones.values():
        ways = [line for line in leads.get(one["id"], []) if line["kind"] == ONE]
        if len(ways) > 1 and len({line["to"] for line in ways}) == 1:
            say("Whatever one does at %s, it goes on the same way." % _named(one), one["id"])
    great = next((one for one in ones.values() if one["great"]), None)
    if great and great["strong"]:
        above = [one for one in ones.values() if one["strong"] >= great["strong"] and one is not great and great["id"] in after(one["id"])]
        if above:
            say("The great moment, %s, is no stronger than what comes before it: %s." % (_named(great), _named(above[-1])), above[-1]["id"], great["id"])
    for what, where in asked.items():
        their = told[what]
        if not their:
            continue
        for at in where:
            known = after(at) | {at}
            if not known & set(their):
                before = [one for one in their if at in after(one)]
                if before:
                    say("The answer comes before the question, in %s: %s" % (_named(ones[before[0]]), what), before[0], at)
                elif missed(first, their):
                    say("Who comes by %s never hears the answer to this: %s" % (_named(ones[at]), what), at, *their)
            elif missed(at, their):
                say("One can play to the end without hearing the answer to this: %s" % what, at, *their)
    empty = [one for one in ones.values() if not one["text"]]
    if empty:
        say("Nothing says yet what happens in %s." % _in_a_row([_named(one) for one in empty[:3]] + (["others"] if len(empty) > 3 else [])), *(one["id"] for one in empty))
    _long_waits(story, ones, say)
    main = [one for one in ones.values() if one["id"] in there and not _hangs(one["id"], comes)]
    _stands_still(main, great, say)
    if not great and len(main) >= 5:
        say("No moment is the great one yet, the one that all the others lead to.")
    _seen_once(ones, main, say)
    return out[:MOST_NOTICED]


def _hangs(one, comes):
    """Does a moment lie beside the way, or behind one that does?"""
    seen_ = set()
    while one not in seen_ and len(comes.get(one, [])) == 1:
        seen_.add(one)
        if comes[one][0]["kind"] == BESIDE:
            return True
        one = comes[one][0]["from"]
    return False


def _long_waits(story, ones, say):
    for line in story["lines"]:
        one, other = ones[line["from"]], ones[line["to"]]
        waits = (other.get("minute") or 0) - (one.get("minute") or 0) if one.get("minute") is not None else 0
        if waits >= LONG_WAIT and line["kind"] != BESIDE:
            say("%s minutes pass between %s and %s, and nothing new happens." % (NUMBERS.get(round(waits), str(round(waits))), _named(one), _named(other)), one["id"], other["id"])


def _stands_still(main, great, say):
    """The longest stretch before the great moment in which nothing feels stronger than what came before it."""
    steps = {}
    for one in main:
        if not great or one["x"] < great["x"]:
            steps.setdefault(one["x"], []).append(one)
    best, run = [], []
    for x in sorted(steps):
        strong = [one["strong"] for one in steps[x]]
        if not all(strong):
            run = []
            continue
        run = run + [x] if run and max(strong) <= max(one["strong"] for one in steps[run[-1]]) else [x]
        best = run if len(run) > len(best) else best
    if len(best) >= LONG_STILL:
        one, other = steps[best[0]][0], steps[best[-1]][-1]
        say("From %s to %s nothing gets stronger." % (_named(one), _named(other)), *(it["id"] for x in best for it in steps[x]))


def _seen_once(ones, main, say):
    """Who has one moment on the way, and early enough that one waits for them to come again."""
    far = max([one["x"] for one in main], default=0)
    once = {}
    for one in ones.values():
        for who in one["who"]:
            once.setdefault(who, []).append(one)
    lost = [(who, where[0]) for who, where in once.items() if len(where) == 1 and where[0] in main and where[0]["y"] == 0 and 3 * where[0]["x"] < 2 * far]
    if lost and len(once) > len(lost):  # where nobody ever comes again, that is how this story goes
        names = [("the " if at else "The ") + who[4:] if who.lower().startswith("the ") else who for at, (who, _) in enumerate(lost)]
        say("%s %s seen once and never again." % (_in_a_row(names), "is" if len(lost) == 1 else "are"), *(one["id"] for _, one in lost))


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


def differs(old, new):
    """{moment: "new" | "changed" | "moved" | "gone"} between two stories as read() gives them. One that only got another name is changed."""
    return _compared(old, new)[0]


def _compared(old, new):
    """(what differs() gives, {the moment in the new story: the one that it was})."""
    was, now = ({one["id"]: one for one in story["moments"]} for story in (old, new))
    same = {one: one for one in now if one in was}
    lost = {one["text"]: one["id"] for one in was.values() if one["id"] not in now and one["text"]}
    same.update({one["id"]: lost.pop(one["text"]) for one in now.values() if one["id"] not in was and one["text"] in lost})
    out = {one: "new" for one in now if one not in same}
    before, after = (_about(story) for story in (old, new))
    back = {it: one for one, it in same.items()}
    at = {one: n for n, one in enumerate(was)}
    stays = _longest([at[same[one]] for one in now if one in same])
    for one, it in same.items():
        if before[it][0] != after[one][0]:
            out[one] = "changed"
        elif at[it] not in stays or before[it][1] != after[one][1]:
            out[one] = "moved"
    out.update({it: "gone" for it in was if it not in back})
    return out, same


def _about(story):
    """{moment: (what the person reads of it, does it lie beside the way)}."""
    ways, beside = {}, set()
    for line in story["lines"]:
        if line["kind"] in SIGNS.values():
            ways.setdefault(line["from"], []).append((line["kind"], line["says"]))
        if line["kind"] == BESIDE:
            beside.add(line["to"])
    return {one["id"]: ([one[key] for key in ("name", "text", "who", "feels", "strong", "asks", "answers", "great", "end")] + [id_of(one["then"]), sorted(ways.get(one["id"], []))],
                        one["id"] in beside) for one in story["moments"]}


def _longest(row):
    """The longest stretch of numbers that only grow, as a set: what stands outside of it has changed its place."""
    best = []  # the best one that ends at each number
    for at, one in enumerate(row):
        best.append(max((so_far for so_far in best[:at] if so_far[-1] < one), key=len, default=[]) + [one])
    return set(max(best, key=len, default=[]))


def _marked(new, old):
    """A draft with the `mark` of each moment, and with what is gone: near the place where it was, on a row that is free."""
    marks, same = _compared(old, new)
    for one in new["moments"]:
        one["mark"] = marks.get(one["id"], "")
    now = {it: next(one for one in new["moments"] if one["id"] == at) for at, it in same.items()}
    shift = 0
    for one in old["moments"]:
        if one["id"] in now:
            shift = now[one["id"]]["x"] - one["x"]
            continue
        x, taken = max(0, one["x"] + shift), [other["y"] for other in new["moments"] if other["x"] == max(0, one["x"] + shift)]
        y = one["y"] if all(abs(one["y"] - other) >= 1 for other in taken) else max(taken) + 1
        new["moments"].append(dict(one, x=x, y=y, mark="gone", state="planned", said=[], minute=None, shot=""))
    for one in new["moments"]:
        one["place"] = min(one["place"], max(0, len(new["places"]) - 1))
        new["size"] = {"across": max(new["size"]["across"], one["x"] + 1), "up": max(new["size"]["up"], -one["y"]), "down": max(new["size"]["down"], one["y"])}
    return new


def _text(file):
    """What stands in the file of a story, None when there is none that can be read. Every sign of it: a \\r too."""
    try:
        with open(file, "rb") as f:
            raw = f.read(MOST_BYTES + 1)
        return raw.decode("utf-8") if len(raw) <= MOST_BYTES else None
    except (OSError, ValueError):
        return None


def sign_of(text):
    """The fingerprint of a story: the page sends it with each change, so that a change counts for what the person has seen."""
    return records.fingerprint(text)


def draft_of(game_dir, name):
    """The file of a way the story could go ("story-1a"), or None: only one that lies in the game's own folder for them."""
    if not isinstance(name, str) or not DRAFT.fullmatch(name):
        return None
    try:
        home, file = Path(game_dir).resolve() / DRAFTS, (Path(game_dir) / DRAFTS / (name + ".txt")).resolve()
        return file if file.is_file() and file == home / (name + ".txt") else None  # not one that leads elsewhere
    except (OSError, ValueError, RuntimeError):
        return None


def of(game_dir, draft=""):
    """The story of a game out of its file, or None while it has none. draft: one of the ways it could go."""
    file = draft_of(game_dir, draft) if draft else Path(game_dir) / FILE
    text = _text(file) if file else None
    return None if text is None else dict(read(text), sign=sign_of(text))


def seen(game_dir, tickets=(), draft=""):
    """The story as the page shows it: what of() gives with `notices`, and of each moment `state` ("planned", "building" or "there", by its ticket), what is `said` in it, the
    `minute` in which somebody who played came to it, None when nobody has, and `shot`: when its picture was taken, "" without one.
    A draft has the `mark` of each moment beside the story as it is (differs), and what is gone stands there too."""
    found = of(game_dir, draft)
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
        one["minute"] = None if ticks.get(one["id"]) is None else round(ticks[one["id"]] / reached.MINUTE, 1)  # a draft has those of the moments that it keeps
        one["shot"] = reached.shot(game_dir, one["id"])
    missed = None if draft else reached.notice(found["moments"], ticks)
    found["notices"] = (([missed] if missed else []) + notices(found))[:7]
    return _marked(found, of(game_dir) or read("")) if draft else found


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
