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

  python tools/story.py show <game> [story-1a]         the story in words, with what is worth a look in it. Of a draft also what is new, changed, moved and gone
  python tools/story.py check <game> [story-1a]        every line that is wrong, and how it has to be (exit 1)
  python tools/story.py add <game> "<moment>" [--piece T-0003] [--reached "stage = 3"] [--talk "<a heading>"] [--picture place-2]
  python tools/story.py change <game> <file.json> [--answer Q-...]
  python tools/story.py take <game> story-1a [--answer Q-...]
  python tools/story.py play <game>                    when one comes to each moment, and its picture (tools/reached.py)

What happens in the story is the person's. `change` makes one change (see changed()), and `take` lays one of the ways in docs/drafts/story-1a.txt in its place: both
are the person's own word, from their click on the page or in the conversation, and are refused to every agent. `add` fills in what the studio knows of a moment,
and nothing of what happens in it. By hand the file is written by the `tech-lead` alone, and only until the person has said yes to the plan or has changed
something in it themselves (may_write; hooks/protect_tests.py holds to it).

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
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import drafts  # noqa: E402
import reached  # noqa: E402
import records  # noqa: E402

FILE, TALK, DRAFTS = "docs/story.txt", "Assets/Talk.txt", "docs/drafts"
DRAFT = re.compile(r"story-[1-9][0-9]{0,2}[a-z]")  # the number of the round, and a letter. Keep in step with tools/question.py WAY
FEELS = ("quiet", "glad", "funny", "tender", "curious", "tense", "sad", "angry", "afraid", "solemn")
ONE, ALL, BESIDE, NEXT, JUMP = "one", "all", "beside", "next", "jump"
SIGNS = {">": ONE, "+": ALL, "?": BESIDE}
KEYS = ("who", "feels", "asks", "answers", "talk", "then", "reached", "piece", "picture")
GREAT, END = "the great moment", "the end"
MOST_BYTES, MOST_MOMENTS = 100 * 1024, 200
MOST_NOTICED, LONG_WAIT, LONG_STILL = 7, 3, 4  # sentences; minutes; steps of the story
NUMBERS = {3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}
GO_ON = "Simply go on"  # how the other way is called where the line has parted only now
MOST_NAME, MOST_TEXT = 80, 2000  # signs
_KEY = re.compile(r"(%s)\s*:\s*(.*)" % "|".join(KEYS), re.I)
_HEAD, _SIGN = re.compile(r"(#+)(?!#)\s*(.*)"), re.compile(r"(>+|\++|\?+)\s*(.*)")
# What somebody writes who has not read the head of this file, and what they mean
MEANT = {"feel": "feels", "feeling": "feels", "mood": "feels", "emotion": "feels", "characters": "who", "character": "who", "people": "who", "persons": "who", "with": "who",
         "ask": "asks", "question": "asks", "questions": "asks", "wonder": "asks", "answer": "answers", "next": "then", "goto": "then", "leads": "then", "says": "talk", "said": "talk",
         "talks": "talk", "dialogue": "talk", "ticket": "piece", "pieces": "piece", "image": "picture", "pictures": "picture", "reach": "reached", "when": "reached"}
_MEANT = re.compile(r"(%s)\s*:.*" % "|".join(MEANT), re.I)
_NEARLY = re.compile(r"\W*(?:this is |that is )?(?:the |a )?(great(?:est)? moment|(?<=the )end|end(?=\W*$))\W*", re.I)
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
    if not value:
        say("there is nothing behind `%s:`" % key.capitalize())
    elif key == "who":
        if ";" in value:
            return say("between two names stands a comma, such as `Who: Anton, Hanne`")
        moment["who"] += [one.strip() for one in value.split(",") if one.strip()]
    elif key == "feels":
        word, _, strong = (part.strip().lower() for part in value.partition(","))
        if word not in FEELS or strong not in ("", *"12345"):
            return say("how it feels is one of %s, then a comma, and how strong from 1 to 5, such as `Feels: tense, 3`" % ", ".join(FEELS))
        if moment["feels"]:
            return say("`Feels:` stands here twice")
        moment["feels"], moment["strong"] = word, int(strong or 2)
    elif key in ("asks", "answers"):
        moment[key].append(value)
    elif key == "talk":
        moment["talk"] += [one.strip() for one in value.split(";") if one.strip()]
    elif moment[key]:
        say("`%s:` stands here twice" % key.capitalize())
    elif key == "piece" and not records.is_ticket_id(value):
        say("`Piece:` names one ticket, such as `Piece: T-0003`")
    elif key == "picture" and not (drafts.NAME.fullmatch(value) or drafts.PLACE.fullmatch(value)):
        say("`Picture:` names a drawing in docs/drafts, without its folder and its ending, such as `Picture: place-2`")
    else:
        moment[key] = value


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
        head, sign = _HEAD.fullmatch(its), _SIGN.fullmatch(its)
        if not title and not head and not places and not line:
            title = its
        elif head and not head[2]:
            say("a name is missing behind %s" % head[1])
        elif head and len(head[1]) == 1:
            places.append({"name": head[2].strip(), "row": row})
            open_ = []
        elif head:
            level, name = len(head[1]), head[2].strip()
            one = _moment(name, row, level, max(0, len(places) - 1))
            above = [other for other in open_ if other["level"] < level]
            open_ = above + [one]
            if not one["id"]:  # what stands below it is its own all the same, and not that of the moment before
                say("a moment needs a name with letters in it")
            elif one["id"] in seen:
                say("two moments are called \"%s\" (the other one in line %d). Each has a name of its own" % (name, seen[one["id"]]))
            elif level == 2:
                line.append(one)
            elif not above or above[-1]["level"] != level - 1 or not above[-1]["ways"]:
                say("\"%s\" has %d signs #, so a way has to stand above it: a line that begins with >, + or ?, under the moment where the line parts" % (name, level))
            else:
                above[-1]["ways"][-1]["line"].append(one)
            seen.setdefault(one["id"], row)
        elif sign:
            open_ = [one for one in open_ if one["level"] <= len(sign[1]) + 1]
            if not open_ or open_[-1]["level"] != len(sign[1]) + 1:
                say("a way with %s begins under a moment with %s" % (sign[1], "#" * (len(sign[1]) + 1)))
                continue
            open_[-1]["ways"].append({"kind": SIGNS[sign[1][0]], "says": sign[2].strip(), "row": row, "line": []})
            if not sign[2].strip():
                say("say behind %s what leads there" % sign[1])
        elif its.startswith(("<!--", "- ", "* ")):
            say("a line that begins with %s has no meaning here. What happens stands in plain sentences, and a way begins with >, + or ?" % its.split()[0][:4])
        elif not open_:
            (about.append(its) if not line and not places and not _KEY.fullmatch(its) else say("it stands under no moment: a moment begins with ##"))
        else:
            one, key, meant, nearly = open_[-1], _KEY.fullmatch(its), _MEANT.fullmatch(its), _NEARLY.fullmatch(its)
            if meant:
                say("there is no line `%s:`. It is `%s:` that you mean" % (meant[1], MEANT[meant[1].lower()].capitalize()))
            elif key and one["ways"]:
                say("`%s:` stands above the ways of its moment" % key[1].capitalize())
            elif key:
                _take(one, key[1].lower(), key[2].strip(), say)
            elif its.rstrip(".!").lower() in (GREAT, END):
                one["great" if its.rstrip(".!").lower() == GREAT else "end"] = True
            elif nearly:
                say("write it so: `The %s.`" % ("end" if nearly[1].lower() == "end" else "great moment"))
            elif one["ways"]:
                say("what happens stands above the ways, and here a moment (%s) or another way is next" % ("#" * (one["level"] + 1)))
            else:
                one["text"] = (one["text"] + " " + its).strip()
    if not title:
        wrong.append((1, "the first line is the name of the story, without a #"))
    if not line:
        wrong.append((1, "there is no moment in it. A moment begins with ##, such as `## The last ride`"))
    return {"title": title, "about": " ".join(about), "places": places, "line": line}, wrong


def every(line):
    """All moments of a line, with those of its ways, in the order of the file."""
    for one in line:
        yield one
        for way in one["ways"]:
            yield from every(way["line"])


def _wide(line):
    """How many columns a line takes, without what lies beside it."""
    return sum(1 + max((_wide(way["line"]) for way in one["ways"] if way["kind"] != BESIDE), default=0) for one in line)


def _lay(line, x):
    """Give each moment of a line its column and its row, seen from the line's own row. Returns (how many columns, how far up, how far down)."""
    begun, up, down, aside, place = x, 0.5, 0.5, 0, 0
    for one in line:
        if one["level"] == 2 and one["place"] != place:  # what one can miss in a place lies in it, and not in the next one
            x, place = max(x, aside), one["place"]
        one["x"], one["y"], x = x, 0.0, x + 1
        ways = [way for way in one["ways"] if way["kind"] != BESIDE]
        boxes = [_lay(way["line"], x) for way in ways]
        high, top = sum(box[1] + box[2] for box in boxes), 0.0
        for way, box in zip(ways, boxes):
            _down(way["line"], top + box[1] - high / 2)
            top += box[1] + box[2]
        x += max((box[0] for box in boxes), default=0)
        up, down = max(up, high / 2), max(down, high / 2)
        aside = max([aside] + [it["x"] + 1 + _wide(way["line"]) for it in every([one]) for way in it["ways"] if way["kind"] == BESIDE and "x" in it])
    return x - begun, up, down


def _down(line, by):
    for one in every(line):
        if "y" in one:  # what lies beside the way is laid last, below all the others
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


def _two_spellings(all_):
    """[(line, sentence)] where somebody is written in two ways, or two stand there as one: they would be two people in the picture."""
    names, out = {}, []
    for one in all_:
        for who in one["who"]:
            first = names.setdefault(who.lower(), who)
            if first != who:
                out.append((one["row"], "\"%s\" is written \"%s\" elsewhere, and it has to be the same everywhere" % (who, first)))
    for one in all_:
        for who in one["who"]:
            if " and " in who and any(part.strip().lower() in names for part in who.split(" and ")):
                out.append((one["row"], "between two names stands a comma, such as `Who: %s`" % who.replace(" and ", ", ")))
    return out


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
    great = [one for one in all_ if one["great"]]
    wrong += [(one["row"], "a story has one great moment, and \"%s\" is one already" % great[0]["name"]) for one in great[1:]]
    wrong += [(one["row"], "\"%s\" cannot both end the story and lead on with `Then:`" % one["name"]) for one in all_ if one["then"] and one["end"]]
    wrong += _two_spellings(all_)
    if len(all_) > MOST_MOMENTS:
        wrong.append((1, "there is room for %d moments" % MOST_MOMENTS))
    lines = _joined(line, None, [], known)
    top, foot = min((one["y"] for one in all_), default=0), max((one["y"] for one in all_), default=0)
    asks = {id_of(asked): asked for one in reversed(all_) for asked in one["asks"]}
    for one in all_:  # a question is the same one without its mark, or with a small letter
        one["answers"] = [asks.get(id_of(asked), asked) for asked in one["answers"]]
        one["asks"] = [asks[id_of(asked)] for asked in one["asks"]]
    threads = [{"asks": asked, "from": one["id"], "to": next((other["id"] for other in all_ if asked in other["answers"]), "")} for one in all_ for asked in one["asks"]]
    full = sorted({one["place"] for one in all_}) if story["places"] else []  # a place in which nothing happens any more has no stretch of the line
    story["places"] = [story["places"][at] for at in full]
    for one in all_:
        one["place"] = full.index(one["place"]) if full else 0
    places = [{"name": place["name"], "from": min((one["x"] for one in all_ if one["place"] == at), default=0),
               "to": max((one["x"] for one in all_ if one["place"] == at), default=0)} for at, place in enumerate(story["places"])]
    its_way = {way["line"][0]["id"]: "%s/%d" % (one["id"], n) for one in all_ for n, way in enumerate(one["ways"]) if way["line"]}
    for one in all_:
        for way in one["ways"]:
            its_way.update({it["id"]: its_way[way["line"][0]["id"]] for it in way["line"]})
    moments = [dict({key: value for key, value in one.items() if key not in ("level", "row")}, deep=one["level"] - 2, way=its_way.get(one["id"], ""),
                    ways=[{"says": way["says"], "to": way["line"][0]["id"] if way["line"] else ""} for way in one["ways"]]) for one in all_]
    return {"title": story["title"], "about": story["about"], "places": places, "moments": moments, "lines": lines, "threads": threads,
            "size": {"across": wide and max(one["x"] for one in all_) + 1, "up": -top, "down": foot}, "wrong": sorted(wrong),
            "rows": [(one["row"], one["name"]) for one in sorted(all_, key=lambda one: one["row"])]}


class Refused(Exception):
    """A story was not changed; str() says why, in a sentence for the person."""


class NotThePerson(Refused):
    """The same, because nobody can say that it is the person who asks (C3, C19)."""


NO_MOMENT = "This moment is not in the story any more. Look at the story again, and then change it."


class _Lines:
    """The file of a story while one thing in it changes. `rows` are its lines without their ends, and every one that is not meant keeps every sign."""

    def __init__(self, text):
        whole = text.splitlines(keepends=True)
        self.rows = [line.splitlines()[0] for line in whole]
        self.ends = [line[len(row):] for line, row in zip(whole, self.rows)]
        self.new, self.last = "\r\n" if "\r\n" in text else "\n", self.ends[-1] if self.ends else ""

    def put(self, at, *rows):
        self.rows[at:at], self.ends[at:at] = rows, [self.new] * len(rows)

    def take(self, begin, end):
        gone = self.rows[begin:end]
        del self.rows[begin:end], self.ends[begin:end]
        return gone

    def text(self):
        return "".join(row + (end or self.new) for row, end in zip(self.rows[:-1], self.ends)) + (self.rows[-1] + self.last if self.rows else "")

    def end(self, one):
        """Where all that belongs to a moment ends, its ways too, without the empty lines behind it."""
        at = one["row"]
        while at < len(self.rows):
            head, sign = _HEAD.fullmatch(self.rows[at].strip()), _SIGN.fullmatch(self.rows[at].strip())
            if head and len(head[1]) <= one["level"] or sign and len(sign[1]) + 1 < one["level"]:
                break
            at += 1
        return self._without_empty(at)

    def _without_empty(self, at):
        while at and not self.rows[at - 1].strip():
            at -= 1
        return at

    def own(self, one):
        """The places of the lines that say something about the moment itself: below its name, and above its ways."""
        at = one["row"]
        while at < len(self.rows) and not _HEAD.fullmatch(self.rows[at].strip()) and not _SIGN.fullmatch(self.rows[at].strip()):
            at += 1
        return range(one["row"], max(one["row"], self._without_empty(at)))

    def find(self, one, key):
        """Where its line `Key:` stands, or "The end." for END; None without one."""
        for at in self.own(one):
            found = _KEY.fullmatch(self.rows[at].strip())
            if found and found[1].lower() == key or self.rows[at].strip().rstrip(".!").lower() == key:
                return at
        return None

    def say(self, one, key, value):
        """Write its line `Key: value`, or take it away without a value."""
        at = self.find(one, key)
        if at is not None:
            self.take(at, at + 1)
        if value:
            self.put(self.own(one).stop if at is None else at, "%s: %s" % (key.capitalize(), value))


def _siblings(line, moment):
    """(the line on which a moment lies, its place there), None when there is no such moment."""
    for at, one in enumerate(line):
        found = (line, at) if one["id"] == moment else next(filter(None, (_siblings(way["line"], moment) for way in one["ways"])), None)
        if found:
            return found
    return None


def _goes_on(line, moment, after=None):
    """(the name of the moment that comes after this one and all its ways,), (None,) where the story is over. None: there is no such moment."""
    for at, one in enumerate(line):
        goes = None if one["end"] else one["then"] or (line[at + 1]["name"] if at + 1 < len(line) else after)
        found = (goes,) if one["id"] == moment else next(filter(None, (_goes_on(way["line"], moment, None if way["kind"] == BESIDE else goes) for way in one["ways"])), None)
        if found:
            return found
    return None


def _given(what, key, most, empty=False):
    """The words of a change as one line. Raises Refused."""
    value = what.get(key, "")
    try:
        sound = isinstance(value, str) and "\0" not in value and value.encode("utf-8") is not None
    except UnicodeEncodeError:
        sound = False
    words = records.one_line(value) if sound else ""
    if not sound or not words and not empty:
        raise Refused({"name": "A moment needs a name.", "says": "Say what one does to go this way."}.get(key, "These words cannot be written down."))
    if len(words) > most:
        raise Refused("This is %d signs long, and there is room for %d. Make it shorter." % (len(words), most))
    return words


def _sentences(what):
    """What happens in a moment: it must not be read as another kind of line."""
    words = _given(what, "text", MOST_TEXT, empty=True)
    if words and (any(kind.fullmatch(words) for kind in (_HEAD, _SIGN, _KEY, _MEANT, _NEARLY)) or words.startswith(("<!--", "- ", "* "))):
        raise Refused("Begin what happens with a word of its own: \"%s\" at the beginning means something else in the story." % words.split()[0][:20])
    return words


def _new_name(what, known, old=""):
    name = _given(what, "name", MOST_NAME)
    if not id_of(name):
        raise Refused("A moment needs a name with letters in it.")
    if id_of(name) != old and id_of(name) in known:
        raise Refused("There is already a moment called \"%s\". Give this one another name." % known[id_of(name)]["name"])
    return name


def changed(text, what):
    """The file of a story with one change of the person's, and every other line sign by sign as it was. Raises Refused, with a sentence for them.

    what["do"] is `say` (name, text, who, feels, strong, says: what leads to it, ways: what leads to each way from here. Those that are given), `after` (name, text: a new
    moment behind this one and its ways), `way` (says, name, text: a way of its own from here. Where the line did not part before, `other` says what one does to go on as it
    was), `out` (with its ways), `earlier` or `later`, or `put` (before or behind: another moment of the same way. in: a place in which nothing happens now, when it goes there).
    what["moment"] is the moment, by its id."""
    story, wrong = parsed(text)
    if wrong or read(text)["wrong"]:
        raise Refused("Something in the story is written so that the studio cannot read it, and that has to be mended first.")
    known = {one["id"]: one for one in every(story["line"])}
    one = known.get(what.get("moment")) if isinstance(what.get("moment"), str) else None
    if one is None:
        raise Refused(NO_MOMENT)
    do, file = what.get("do"), _Lines(text)
    if do not in _DO:
        raise Refused("The studio does not know this change.")
    _DO[do](file, what, one, known, story["line"])
    out = file.text()
    if read(out)["wrong"] or len(out.encode("utf-8")) > MOST_BYTES:
        raise Refused("The story could not be read any more with this change, so it stays as it was.")
    return out


def _people(what, known):
    """Who is in a moment, out of the words of the person: each as the story writes them elsewhere."""
    words, as_it_is = _given(what, "who", MOST_TEXT, empty=True), {who.lower(): who for one in known.values() for who in one["who"]}
    parts = [part.strip(" .") for part in words.replace(";", ",").split(",")]
    parts = [it.strip() for part in parts for it in (part.split(" and ") if any(half.strip().lower() in as_it_is for half in part.split(" and ")) else [part])]
    return list(dict.fromkeys(as_it_is.get(part.lower(), part) for part in parts if part))


def _way_to(known, one):
    """The way whose first moment this is, None for a moment that no words lead to."""
    return next((way for other in known.values() for way in other["ways"] if way["line"] and way["line"][0] is one), None)


def _say(file, what, one, known, line):
    # from the last line to the first, so that what stands above keeps its place
    its_ways = what.get("ways", [])
    if not isinstance(its_ways, list) or its_ways and len(its_ways) != len(one["ways"]):
        raise Refused("The ways from here are not those that you saw. Look at the story again, and then change them.")
    for way, says in zip(one["ways"], its_ways):
        if _given({"says": says}, "says", MOST_TEXT) != way["says"]:
            file.rows[way["row"] - 1] = "%s %s" % (file.rows[way["row"] - 1].split()[0][:one["level"] - 1], _given({"says": says}, "says", MOST_TEXT))
    if "feels" in what or "strong" in what:
        feels, strong = what.get("feels", one["feels"]), what.get("strong", one["strong"] or 2)
        if feels not in ("", *FEELS) or str(strong) not in ("1", "2", "3", "4", "5"):
            raise Refused("How it feels is one of %s, and how strong from 1 to 5." % ", ".join(FEELS))
        if (feels, str(strong)) != (one["feels"], str(one["strong"])):
            file.say(one, "feels", feels and "%s, %s" % (feels, strong))
    if "who" in what and _people(what, known) != one["who"]:
        file.say(one, "who", ", ".join(_people(what, known)))
    if "text" in what:
        words = _sentences(what)
        if words != one["text"]:
            its = [at for at in file.own(one) if file.rows[at].strip() and not _KEY.fullmatch(file.rows[at].strip()) and file.rows[at].strip().rstrip(".!").lower() not in (GREAT, END)]
            for at in reversed(its):
                file.take(at, at + 1)
            above = [at + 1 for at in (file.find(one, GREAT), file.find(one, END)) if at is not None]
            if words:
                file.put(its[0] if its else max([one["row"], *above]), words)
    if "name" in what:
        name = _new_name(what, known, one["id"])
        for at, row in enumerate(file.rows):
            leads = _KEY.fullmatch(row.strip())
            if leads and leads[1].lower() == "then" and id_of(leads[2]) == one["id"] and name != one["name"]:
                file.rows[at] = "Then: %s" % name
        if name != one["name"]:
            file.rows[one["row"] - 1] = "%s %s" % ("#" * one["level"], name)
    if "says" in what:
        way = _way_to(known, one)
        if way is None:
            raise Refused("No way begins with this moment, so nothing is said that leads there.")
        if _given(what, "says", MOST_TEXT) != way["says"]:
            file.rows[way["row"] - 1] = "%s %s" % (file.rows[way["row"] - 1].split()[0][:one["level"] - 2], _given(what, "says", MOST_TEXT))


def _after(file, what, one, known, line):
    name, words = _new_name(what, known), _sentences(what)
    hands_on = [file.take(at, at + 1)[0] for at in (file.find(one, END), file.find(one, "then")) if at is not None]  # at most one of them
    at = file.end(one)
    ends = [row for row in hands_on if not _KEY.fullmatch(row.strip())]
    rows = ["%s %s" % ("#" * one["level"], name), *ends, *([words] if words else []), *(row for row in hands_on if row not in ends)]
    file.put(at, *([""] if one["level"] == 2 else []), *rows)


def _way(file, what, one, known, line):
    says, words = _given(what, "says", MOST_TEXT), _sentences(what)
    name = _new_name(what, known) if what.get("name") or words else ""
    if one["end"]:
        raise Refused("The story ends there, so no way leads on from it. Put a new moment after it first.")
    ways = [way for way in one["ways"] if way["kind"] != BESIDE]
    sign = {kind: sign for sign, kind in SIGNS.items()}[ways[0]["kind"] if ways else ONE] * (one["level"] - 1)
    at = file.own(one).stop
    if ways:
        behind = [way["row"] - 1 for way in one["ways"] if way["row"] > ways[-1]["row"]]
        at = file._without_empty(min(behind + [file.end(one)]))
    else:
        file.put(at, "%s %s" % (sign, _given(dict(what, says=what.get("other") or GO_ON), "says", MOST_TEXT)))
        at += 1
    file.put(at, "%s %s" % (sign, says), *(["%s %s" % ("#" * (one["level"] + 1), name)] if name else []), *([words] if words else []))


def _out(file, what, one, known, line):
    if len(list(every([one]))) == len(known):
        raise Refused("Nothing would be left of the story. Change this moment, or put a new one after it first.")
    (its, at), end = _siblings(line, one["id"]), file.end(one)
    gone, goes = {it["id"] for it in every([one])}, _goes_on(line, one["id"])[0]
    drop = set(range(file._without_empty(one["row"] - 1), end))
    for where, row in enumerate(file.rows):
        leads = _KEY.fullmatch(row.strip())
        if leads and leads[1].lower() == "then" and id_of(leads[2]) in gone and where not in drop:
            file.rows[where] = "Then: %s" % goes if goes and id_of(goes) not in gone else "The end."
    ends = [(key, file.rows[where]) for key in (END, "then") for where in [file.find(one, key)] if where is not None]
    for other in every(line) if len(its) == 1 else ():
        for way in other["ways"]:
            if way["line"] and way["line"][0] is one:  # its way goes straight on now. Beside the way, or where no way has a moment any more, there is none
                alike = [it for it in other["ways"] if it["kind"] == way["kind"]]
                drop |= {way["row"] - 1} if way["kind"] == BESIDE else {it["row"] - 1 for it in alike} if all(it is way or not it["line"] for it in alike) else set()
    for where in sorted(drop, reverse=True):
        file.take(where, where + 1)
    for key, row in ends if at else ():  # the story ends, or leads elsewhere, behind the one before as it did behind this one
        file.put(its[at - 1]["row"] if key == END else file.own(its[at - 1]).stop, row)


def _step(file, what, one, known, line):
    its, at = _siblings(line, one["id"])
    there = at + (1 if what["do"] == "later" else -1)
    if not 0 <= there < len(its):
        raise Refused("No moment comes %s this one on its way." % ("after" if what["do"] == "later" else "before"))
    two = (its[max(at, there)], its[min(at, there)])
    ends = [[(key, file.take(where, where + 1)[0]) for key in (END, "then") for where in [file.find(it, key)] if where is not None] for it in two[:1]]
    blocks = [(it["row"] - 1, file.end(it)) for it in two]
    second, first = (file.rows[begin:end] for begin, end in blocks)
    for (begin, end), rows in zip(blocks, (first, second)):  # the lower one first, so that the upper one keeps its place
        file.take(begin, end)
        file.put(begin, *rows)
    for key, row in ends[0]:  # where the story ends stays where it is
        begin = blocks[0][0] + len(second) - len(first)
        it = dict(two[1], row=begin + 1)
        file.put(begin + 1 if key == END else file.own(it).stop, row)


def _put(file, what, one, known, line):
    """Every other moment keeps its place. So this one may leave one place of the game and come into another."""
    its, at = _siblings(line, one["id"])
    side = "before" if "before" in what else "behind"
    other = next((n for n, it in enumerate(its) if it["id"] == what.get(side) and it is not one), None)
    heads = [(n, _HEAD.fullmatch(row.strip())) for n, row in enumerate(file.rows)]
    empty = next((n for n, head in heads if head and head[1] == "#" and head[2].strip() == what.get("in") and one["level"] == 2
                  and not any(it["row"] - 1 > n and not any(head and head[1] == "#" and n < k < it["row"] - 1 for k, head in heads) for it in its)), None)
    if other is None and empty is None:
        raise Refused("A moment changes its place only on its own way. To have it on another one, take it out here and put it in there.")
    if empty is None and other == at + (1 if side == "before" else -1) and its[other]["place"] == one["place"]:
        return

    def now(name):
        return next(it for it in every(parsed(file.text())[0]["line"]) if it["id"] == name)
    airy = one["level"] == 2 or not file.rows[its[1]["row"] - 2].strip()  # whether an empty line stands between two moments of this way
    gap, last = [""] if airy else [], now(its[-1]["id"])
    ends = [(key, file.take(where, where + 1)[0]) for key in (END, "then") for where in [file.find(last, key)] if where is not None]
    if empty is not None:  # its heading gets a mark, by which it is found again when the moment is taken out
        file.rows[empty] += "\0"
    begin = now(one["id"])["row"] - 1
    block = file.take(begin, file.end(now(one["id"])))
    if one["level"] > 2 and at == len(its) - 1:  # what follows belongs to the next way, and keeps the empty line before it
        file.take(file._without_empty(begin), begin)
        begin = file._without_empty(begin)
    until = begin if one["level"] > 2 and at == len(its) - 1 else next((n for n in range(begin, len(file.rows)) if file.rows[n].strip()), None)
    file.take(*((file._without_empty(begin), len(file.rows)) if until is None else (begin, until)))
    if empty is not None:
        where = next(n for n, row in enumerate(file.rows) if row.endswith("\0"))
        file.rows[where] = file.rows[where][:-1]
        file.put(where + 1, *gap, *block)
    elif side == "before":
        file.put(now(what[side])["row"] - 1, *block, *gap)
    else:
        file.put(file.end(now(what[side])), *gap, *block)
    last = now(_siblings(parsed(file.text())[0]["line"], one["id"])[0][-1]["id"])
    for key, row in ends:  # where the story ends stays where it is
        file.put(last["row"] if key == END else file.own(last).stop, row)


_DO = {"say": _say, "after": _after, "way": _way, "out": _out, "earlier": _step, "later": _step, "put": _put}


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

    def missed(begin, them):
        """Can one play from here to the end and come by none of them?"""
        known = dict.fromkeys(them, False)

        def can(one):
            if one not in known:  # each moment is looked at once: with twenty choices in a row there are a million ways
                known[one] = False  # round in a circle is no end
                goes = [line for line in leads.get(one, []) if line["kind"] != BESIDE]
                ends = [can(line["to"]) for line in goes]
                known[one] = not ends or (all(ends) if goes[0]["kind"] == ALL else any(ends))
            return known[one]
        return can(begin)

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


def seen(game_dir, tickets=(), draft="", events=()):
    """The story as the page shows it: what of() gives with `notices`, and of each moment `state` ("planned", "building" or "there", by its ticket), what is `said` in it, the
    `minute` in which somebody who played came to it, None when nobody has, and `shot`: when its picture was taken, "" without one.
    `last` is the moment that the person has changed last, and `amiss` says what is wrong in the file by the names of the moments.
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
        come = ticks.get(one["id"]) is not None and not one["piece"]  # no ticket is named, and yet somebody who played came to it: so it is in the game
        one["state"] = "there" if stage == "done" or come else "building" if stage in ("building", "review", "qa") else "planned"
        one["said"] = [{"name": name, "lines": said.get(name, [])} for name in one["talk"]]
        one["minute"] = None if ticks.get(one["id"]) is None else round(ticks[one["id"]] / reached.MINUTE, 1)  # a draft has those of the moments that it keeps
        one["shot"] = reached.shot(game_dir, one["id"])
    rows = found.pop("rows")
    found["amiss"] = [{"in": next((name for begin, name in reversed(rows) if begin <= row), ""), "says": said.replace("`", "")} for row, said in found["wrong"]]
    missed = None if draft else reached.notice(found["moments"], ticks)
    found["last"] = last_of(game_dir, events)
    found["notices"] = (([missed] if missed else []) + notices(found))[:MOST_NOTICED]
    return _marked(found, of(game_dir) or read("")) if draft else found


# ---------------------------------------------------------------- writing

FILLED = ("talk", "reached", "piece", "picture")  # what the studio adds, and nobody is asked about
WRITTEN = {"say": "%s is told in another way", "after": "a new moment after %s", "way": "a new way from %s", "out": "%s is taken out", "earlier": "%s comes earlier", "later": "%s comes later",
           "put": "%s comes at another place"}


def slug_of(game_dir):
    return fc.game_slug(game_dir) or "studio"


def _the_persons(game_dir, what, answer, about, way=None):
    """Raise NotThePerson when this cannot be written down as the person's own word (C3, C19)."""
    slug = slug_of(game_dir)
    why = fc.not_the_person(what, answer, slug, about)
    if why is None and answer is not None and way is not None:
        import question
        said = question.everything()[answer]
        if ("take-story", way) not in question._clicked(said):
            why = "%s is for the person alone, and in %s they did not click on it" % (what, answer)
    if why:
        fc.emit("control.blocked", "C3 spec change control (P6): " + why, project=slug, actor=fc.current_role(), control="C3", status="blocked", data={"story": about})
        raise NotThePerson(why)


def _there(game_dir):
    """The story as it stands in the game's file. Raises Refused."""
    text = _text(Path(game_dir) / FILE)
    if text is None:
        raise Refused("This game has no story that can be read yet.")
    return text


def _lay_in(game_dir, old, new, event, summary, data, actor="human"):
    """Write the story and its event: both, or none of them."""
    file = Path(game_dir) / FILE
    records.write_atomic(file, new.encode("utf-8"))
    why = fc.not_written(fc.emit(event, summary[:300], project=slug_of(game_dir), actor=actor, control="C3", data=data))
    if why:
        records.write_atomic(file, old.encode("utf-8"))
        raise Refused("Nothing was changed, because it could not be written down that it was you: %s." % why)


def _told(one, known=None, what=()):
    """A moment as somebody reads it in the log, None when it is not there. Who is in it and the words on the ways stand there when the change is about them."""
    if one is None:
        return None
    way, more = _way_to(known, one) if "says" in what else None, []
    more += ["Who is in it: %s." % (", ".join(one["who"]) or "nobody")] if "who" in what else []
    more += ["One goes there so: %s." % way["says"]] if way else []
    more += ["The ways from here: %s." % "; ".join(it["says"] for it in one["ways"])] if "ways" in what else []
    return " ".join(part for part in ("%s." % one["name"], one["text"], "(%s, %d)" % (one["feels"], one["strong"]) if one["feels"] else "", *more) if part)


def last_of(game_dir, events):
    """The moment that the person has changed last in the story of this game, by its id, "" when there is none."""
    slug = slug_of(game_dir)
    for e in reversed(events):
        if e.get("project") == slug and e.get("type") in ("story.changed", "story.taken") and e.get("actor") == "human":
            what = (e.get("data") or {}).get("what") if isinstance(e.get("data"), dict) else None
            if e["type"] == "story.taken" or not isinstance(what, dict) or what.get("do") == "out":
                return ""
            return id_of(str(what.get("name") or "")) or str(what.get("moment") or "")
    return ""


def _place_of(line, one):
    its, at = _siblings(line, one["id"])
    return "after \"%s\"" % its[at - 1]["name"] if at else "the first on its way"


def change(game_dir, what, sign=None, answer=None):
    """One change of the person's (changed()), written down as theirs. sign: the fingerprint of the story that they saw. Raises Refused.
    Returns the event's data, None when the story says that already."""
    _the_persons(game_dir, "A change of the story", answer, "story")
    what = {key: what[key] for key in ("do", "moment", "name", "text", "who", "feels", "strong", "says", "ways", "other", "before", "behind", "in") if key in what}
    with records.locked(Path(game_dir) / FILE):
        old = _there(game_dir)
        if sign and sign != sign_of(old):
            raise Refused("The story has changed since you saw it. Look at it again, and then change it.")
        new = changed(old, what)
        if new == old:
            return None
        before, after = (parsed(text)[0]["line"] for text in (old, new))
        was, now = ({one["id"]: one for one in every(line)} for line in (before, after))
        one, do = was[what["moment"]], what["do"]
        fresh = next((it for it in now if it not in was), one["id"])  # the new moment, or the new name of this one
        about = what if do == "say" else ()
        said = (_place_of(before, one), _place_of(after, one)) if do in ("earlier", "later", "put") else (_told(one), None) if do == "out" else (
            _told(one, was, about) if do == "say" else None, _told(now[fresh], now, about) if do == "say" or fresh != one["id"] else what["says"])
        data = {"what": what, "moment": one["name"], "before": said[0] or "", "after": said[1] or ""}
        _lay_in(game_dir, old, new, "story.changed", "In the story %s" % WRITTEN[do] % _named(one), data)
        if do == "say" and fresh != one["id"]:
            reached.renamed(game_dir, {one["id"]: fresh})
        return data


def take(game_dir, draft, answer=None):
    """Lay one of the ways the story could go in its place, by the person's click. What the studio has filled in since it was drawn stays. Raises Refused.
    Returns the event's data, None when the story goes that way already."""
    _the_persons(game_dir, "The choice of a way for the story", answer, draft, draft)
    if answer is not None:
        import question
        why = question.not_as_seen(question.everything()[answer], game_dir, draft)
        if why:
            raise Refused(why + ".")
    file = draft_of(game_dir, draft)
    way = _text(file) if file else None
    if way is None or read(way)["wrong"]:
        raise Refused("This way for the story is not there, or cannot be read. Nothing was changed.")
    with records.locked(Path(game_dir) / FILE):
        old = _there(game_dir)
        marks, same = _compared(read(old), read(way))
        was = {one["id"]: one for one in every(parsed(old)[0]["line"])}
        for moment, it in same.items():
            for key in FILLED:
                one, lines = next(one for one in every(parsed(way)[0]["line"]) if one["id"] == moment), _Lines(way)
                if was[it][key] and not one[key]:
                    lines.say(one, key, "; ".join(was[it][key]) if key == "talk" else was[it][key])
                    way = lines.text()
        if way == old:
            return None
        data = {"draft": draft, "differs": marks}
        _lay_in(game_dir, old, way, "story.taken", "The story goes another way. " + _in_short(marks, read(old), read(way)), data)
        reached.renamed(game_dir, {it: moment for moment, it in same.items() if it != moment})
        return data


def _in_short(marks, old, new):
    """What differs, in the names of the moments: "New: The chair. Gone: The snow"."""
    names = dict([(one["id"], one["name"]) for one in old["moments"]], **{one["id"]: one["name"] for one in new["moments"]})
    return ". ".join("%s: %s" % (mark.capitalize(), ", ".join(names[one] for one, its in marks.items() if its == mark)) for mark in ("new", "changed", "moved", "gone") if mark in marks.values())


def add(game_dir, moment, **what):
    """Fill in what the studio knows of a moment: talk (one heading more), reached, piece, picture. In a ticket's copy it goes into the game's own
    file, where the next piece finds it. Raises Refused."""
    home = fc.own_game(game_dir) or Path(game_dir)
    what = {key: records.one_line(value) for key, value in what.items() if key in FILLED and value}
    if not what:
        raise Refused("Say what is to be filled in: --piece, --reached, --talk or --picture.")
    if "talk" in what:
        try:
            headings = spoken(records.read_text(Path(game_dir) / TALK))
        except OSError:
            headings = {}
        if what["talk"] not in headings:
            raise Refused("%s has no heading \"%s\".%s" % (TALK, what["talk"], " It has: %s." % "; ".join(headings) if headings else ""))
    if "piece" in what and not (records.is_ticket_id(what["piece"]) and (home / "tickets" / (what["piece"] + ".md")).is_file()):
        raise Refused("There is no ticket %s in this game." % what["piece"])
    if "picture" in what and drafts.file_of(home, what["picture"]) is None:
        raise Refused("There is no drawing %s in %s." % (what["picture"], drafts.FOLDER))
    with records.locked(home / FILE):
        old = new = _there(home)
        for key, value in what.items():
            one = next((one for one in every(parsed(new)[0]["line"]) if id_of(moment) == one["id"]), None)
            if one is None:
                raise Refused("There is no moment \"%s\" in the story. It has: %s." % (moment, "; ".join(one["name"] for one in every(parsed(new)[0]["line"]))))
            lines = _Lines(new)
            lines.say(one, key, "; ".join(dict.fromkeys(one["talk"] + [value])) if key == "talk" else value)
            new = lines.text()
        if read(new)["wrong"] and not read(old)["wrong"]:
            raise Refused("With this the story could not be read any more: %s." % read(new)["wrong"][0][1])
        if new != old:
            role = fc.current_role()
            _lay_in(home, old, new, "story.drawn", "The studio fills in the story: %s" % one["name"], {"moment": one["name"], "added": what}, "system" if role == "human" else role)


def may_write(game_dir):
    """None while the `tech-lead` may write the file by hand, else why not. It is the studio's until the person has said yes to the plan that it stands on, or has
    changed something in it. A game that began before there was such a file gets its first one at any time, and what cannot be read is mended by hand."""
    text = _text(Path(game_dir) / FILE)
    if text is None or read(text)["wrong"]:
        return None
    import question
    import whats_next
    slug, events = slug_of(game_dir), fc.read_log(tool_calls=False, quietly=True)[0]
    if any(e.get("type") in ("story.changed", "story.taken") and e.get("project") == slug and e.get("actor") == "human" for e in events):
        return "the person has changed something in it"
    yes = whats_next.has_yes(list(question.read(events).values()), slug, [(one.get("kind"), one["stage"]) for one in tickets_of(game_dir)])
    return "the person has said yes to the plan that stands on it" if yes else None


def faults(game_dir, draft=""):
    """Every line that is wrong in a story, in sentences; [] when it is sound, and when the game has none."""
    file = draft_of(game_dir, draft) if draft else Path(game_dir) / FILE
    if file is None or not file.is_file():
        return ["there is no draft %s in %s" % (draft, DRAFTS)] if draft else []
    text = _text(file)
    if text is None:
        return ["it is not saved as UTF-8, or it is larger than %d KB" % (MOST_BYTES // 1024)]
    return ["line %d: %s" % one for one in read(text)["wrong"]]


def in_words(found):
    """A story as the conversation and the agents read it: the line from above to below, each way further in."""
    lines, tree = ["%s. %s" % (found["title"], found["about"])], parsed(found["text"])[0]
    known, marks = {one["id"]: one for one in found["moments"]}, {"new": "NEW ", "changed": "CHANGED ", "moved": "MOVED "}

    def tell(line, deep):
        for one in line:
            its = known[one["id"]]
            if not deep and (one is line[0] or its["place"] != known[line[line.index(one) - 1]["id"]]["place"]) and found["places"]:
                lines.extend(["", found["places"][its["place"]]["name"]])
            more = [", ".join(one["who"]), "%s, %d" % (one["feels"], one["strong"]) if one["feels"] else "", "the great moment" if one["great"] else "", "the end" if one["end"] else "",
                    "goes on with \"%s\"" % one["then"] if one["then"] else "", one["piece"] and "%s, %s" % (one["piece"], its["state"])]
            lines.append("%s- %s%s (%s)" % ("    " * deep, marks.get(its.get("mark"), ""), one["name"], "; ".join(part for part in more if part)))
            lines.extend("%s  %s" % ("    " * deep, text) for text in [one["text"], *("asks: " + asked for asked in one["asks"]), *("answers: " + told for told in one["answers"])] if text)
            for way in one["ways"]:
                lines.append("%s  %s %s" % ("    " * deep, {kind: sign for sign, kind in SIGNS.items()}[way["kind"]], way["says"]))
                tell(way["line"], deep + 1)
    tell(tree["line"], 0)
    gone = [one["name"] for one in found["moments"] if one.get("mark") == "gone"]
    lines += ["", "Gone: " + "; ".join(gone)] if gone else []
    lines += ["", "Worth a look:", *("- " + one["says"] for one in found["notices"])] if found["notices"] else ["", "Nothing in it is worth a second look."]
    return "\n".join(lines)


def _play(game):
    import godot_run
    try:
        wrong = reached.play(game)
    except (godot_run.Problem, OSError) as e:
        wrong = [str(e)]
    for one in wrong:
        print("PROBLEM: %s" % one, file=sys.stderr)
    return 1 if wrong else 0


def _not_its_folder(game_dir):
    import ticket  # here, and not above: only what is changed for good asks it
    return ticket.folder_problem(game_dir)


def tickets_of(game_dir):
    """The tickets of a game, as seen() wants them."""
    import map_schema
    return [one for one in (records.split_front_matter(text)[0] for text in map_schema.read_work(game_dir)[1].values() if not isinstance(text, OSError)) if one.get("id") and one.get("stage")]


def main(argv=None):
    ap = argparse.ArgumentParser(description="The story of a game as a line with branches (C3)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("show", "check"):
        one = sub.add_parser(name)
        one.add_argument("game")
        one.add_argument("draft", nargs="?", default="")
    one = sub.add_parser("add")
    one.add_argument("game")
    one.add_argument("moment")
    for key in FILLED:
        one.add_argument("--" + key, default="")
    one = sub.add_parser("change")
    one.add_argument("game")
    one.add_argument("file", help="a JSON file with one change, such as {\"do\": \"say\", \"moment\": \"the-last-ride\", \"text\": \"...\"}")
    one.add_argument("--answer")
    one = sub.add_parser("take")
    one.add_argument("game")
    one.add_argument("draft")
    one.add_argument("--answer")
    sub.add_parser("play", help="let the studio play the game, and see when one comes to each moment and what it looks like there").add_argument("game")
    args = ap.parse_args(argv)
    if args.cmd == "play":
        return _play(args.game)
    game = Path(args.game)
    if not (game / "game.json").is_file():
        sys.stderr.write("STOP %s is not the folder of a game (no game.json)\n" % args.game)
        return 1
    try:
        if args.cmd in ("show", "check"):
            wrong = faults(game, args.draft)
            file = draft_of(game, args.draft) if args.draft else game / FILE
            text = _text(file) if file else None
            if text is None and not wrong:
                raise Refused("This game has no %s. The head of tools/story.py says how one is written." % FILE)
            for one in wrong:
                print("%s %s" % (args.draft or FILE, one))
            if args.cmd == "show" and text is not None:
                print(in_words(dict(seen(game, tickets_of(game), args.draft), text=text)))
            elif not wrong:
                found = of(game, args.draft)
                print("It can be read: %d moments in %d places." % (len(found["moments"]), len(found["places"])))
                print("\n".join("Worth a look: " + one["says"] for one in notices(found)))
            return 1 if wrong else 0
        if args.cmd == "add":
            add(game, args.moment, **{key: getattr(args, key) for key in FILLED})
            print("It stands in the story now." + (" What comes of it in the game: python tools/story.py play %s" % fc.typed(args.game) if args.reached else ""))
            return 0
        wrong = _not_its_folder(game)
        if wrong:
            raise Refused(wrong)
        if args.cmd == "take":
            said = take(game, args.draft, args.answer)
        else:
            what, _, error = records.read_json(Path(args.file))
            if error is not None or not isinstance(what, dict):
                raise Refused("%s holds no change that can be read." % args.file)
            said = change(game, what, answer=args.answer)
        print("The story stood like this already." if said is None else "The story is changed. `python tools/whats_next.py` names what follows from it.")
        return 0
    except NotThePerson as e:
        sys.stderr.write("BLOCKED [C3] %s\n" % e)
    except (Refused, records.Busy, OSError) as e:
        sys.stderr.write("STOP %s\n" % e)
    return 1


if __name__ == "__main__":
    import goes_on
    sys.exit(goes_on.run(main, "story.py", lambda: goes_on.files(*goes_on.named(), fc.TOOLS_DIR)) if "play" in sys.argv[1:2] else main())
