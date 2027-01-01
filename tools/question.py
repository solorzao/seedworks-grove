"""What the studio asks the person on the dashboard: ask, show, answer and close a question.

Controls: C19 (human gates: only the person answers), C16 (event log: question.asked, question.answered, question.left_out,
question.closed, and gate.decided for the first stage), C3 (the person's own pages hold their words and nobody else's).
Principles: P6 (the person decides), P5 (everything leaves evidence), P3 (enforce, don't ask).

  python tools/question.py ask    [--project-dir <game>] <file.json>          (without a game: about the studio itself)
  python tools/question.py list   [--project-dir <game>] [--all]
  python tools/question.py show   <Q-id>
  python tools/question.py answer <Q-id> <file.json>       (only what the person has said themselves)
  python tools/question.py write  <Q-id> [--leave-out <field>]   (puts the answers of fields with `into` on the person's pages)
  python tools/question.py close  <Q-id> --outcome "<one sentence for the person: what became of their answer>"
  python tools/question.py close  <Q-id> --take-back --outcome "<why it needs no answer any more>"
  python tools/question.py close  <Q-id> --not-done --outcome "<why what their click was to do can never be done>"

`ask` refuses a question about the studio itself: its programs, limits, hooks, settings and files. No click opens any of them, so the piece that
cannot go on is put aside (`python tools/studio_events.py fault`). It refuses a choice whose click would not go through at that moment, and a
question about a ticket, a request or an experiment when their last answer about it came to nothing and nothing has changed since.

A studio that works by itself has nobody beside it whom it could ask. So it asks on the dashboard, goes on with what does not
hang on the answer, and comes back when the answer is there. A question is a small form: a title, a text in plain words, and one
to three fields. `ask` refuses more than that, and more words than somebody reads in two minutes (MOST_QUESTIONS, MOST_ABOVE, MOST_IN_THEM). The places of a game
with their pictures, a story and the person's own words count for nothing there: these are looked at and not answered. A field has choices to click, or room for the person's own words, or both.

A question lives in the event log and nowhere else, so nobody can change it, or an answer, afterwards. It is
  open       asked, and the person has not answered yet
  answered   the person has answered, and the studio has not acted on it yet
  closed     the studio has acted on it, or does not need the answer any more; `outcome` says what became of it
Whoever closes a question says which of the two it is: `--take-back` closes only one without an answer, and else only an answered
one is closed. So an answer that comes at the last moment is read before anything else happens.

The conversation that acts on an answer may know nothing of the one that asked. So a question says in `then` what has to be done
with the answer, and in `about` what waits for it: the game and an id of tools/whats_next.py, such as "frog plan" or "frog T-0004".
What a question is about does not count as something that the studio could go on with, as long as the question is open. Only with the
plan of a game it begins meanwhile, when the person has decided that (tools/running.py, `plans`).

The file for `ask` (it is taken away once the question is asked; drafts/ in the studio's folder is the place for it):
  {"title": "Shall it be built like this?",
   "text": "What it is about, in plain words. Lines that begin with ## are headings, and with - a list.",
   "fields": [{"id": "plan", "label": "The plan", "help": "", "must": true, "suggest": "yes",
               "choices": [{"id": "yes", "label": "Yes, build it", "means": "The studio begins at once"},
                           {"id": "change", "label": "Change something first", "means": "Say below what"}],
               "words": "may"}],
   "show": ["docs/spec.md", "tickets/T-0001.md"],     texts of the game that belong to it
   "play": "",                                        "game", "sketch", or "E-0001/a": a button that opens it stands at the top of the card, with the picture of the game.
                                                      Then only the first paragraph of `text` stands above the fields, and the rest below them (but for a plan)
   "about": ["frog plan"], "then": "On yes: commit the plan, then build. On change: ..."}
`words` of a field is "no", "may" or "must": whether there is room for their own words, and whether some are needed.
An answer counts for the texts in `show` as they were when it was asked. When one has changed, no answer counts any more: `list` and
`show` say so, and the question has to be taken back and asked anew.

What the person says about their game belongs on their own pages, sign by sign: docs/concept.md, design.md, direction.md and
kill-criteria.md. A field for such words has "into": "docs/concept.md#Core loop", a page and a heading that is there. `ask` puts
into `now` what stands under it, "" while that is only the template's comment, so the person changes their words and does not
write them again. `write` puts the answer there: the chosen label and the words. An empty answer changes nothing. An answer that is
not on its page yet cannot be closed. Words that answer nothing, such as "I don't know, what do you think?", are no rule of theirs:
`--leave-out` keeps the words of this field off the page, for good. It takes no field in which they chose something, and `close` tells
the person which words were left out.

A label is short. When a choice stands for a longer text that the person has told the studio already, it names their wish:
{"id": "yours", "label": "Your own words, as you sent them", "wish": "W-1a2b3c"}. `ask` puts the words of the wish into `text`, sign
by sign, the page shows them below the label, and `write` puts them on the page in place of the label.

A choice may be a picture of how the game may look: {"id": "b", "label": "Night river", "means": "...", "picture": "docs/drafts/b.svg"},
one of the game's own in docs/drafts/ in which tools/drafts.py finds nothing wrong. Then every choice of the field has one, but for the
last ones that stand beside them, and the field has "into": "docs/direction.md#Look". These are {"id": "none", "label": "None of these"}, and before it
{"id": "real", "label": "As real as it gets"}: a drawing cannot become that, so `ask` puts this choice in by itself, with the studio's words, and it is only suggested
to somebody who has said that they like it. Like `none` it is no look and takes nothing: the designer builds one scene, and they are asked about that. An
answer counts for the pictures as they were, as it does for the texts in `show`. `write` puts the label, the words, and in a line of
its own "The picture: docs/drafts/b.svg" there, in place of what an earlier click has put there. Without a picture chosen only the
words stand there then. That line is the studio's: `now` leaves it out, and an answer to another question about "Look" keeps it.
Two questions never ask for the same heading at once, but for this one: the first form and the pictures may, when nothing stood there for the
form, and both answers stay.

Such a picture is shown in several styles: "styles": ["water", "pixel", "book"], names of catalog/styles.json, the suggested one first. `ask` wants all three views
of each to be there (python tools/styles.py show). In three dimensions the picture is "docs/drafts/scene.cs", which is only there in styles, and "real" is one
of them each time. Then the answer
says both, {"look": {"choice": "b", "style": "water", "words": ""}}, and the click does both by itself: what `write` does, and tools/styles.py `take`. An answer
counts for these pictures as they were. Words alone take nothing. The line "The style: Watercolour" above that of the picture is the studio's too.

A choice may be a way the story of the game could go: in a field with "into": "docs/design.md#Story" a choice may have a `text`, such as
{"id": "a", "label": "The light that was lent", "means": "Quiet, and a little sad", "text": "Four or five short sentences."}. The page shows it
below the label, and `write` puts the label and the text there. A page that has no such heading yet, in an older game, gets it with the answer.

A choice may be another way for the story that stands in docs/story.txt: {"id": "a", "label": "The lamp goes out", "means": "The storm is hers now. The quiet
walk before it is lost", "story": "docs/drafts/story-1a.txt", "decides": ["take-story story-1a"]}. The draft is a whole story in the form of tools/story.py,
it is sound, and no other than the story that is there. All such choices stand in one field, which goes to no page, and the last choice is
{"id": "none", "label": "Leave it as it is"}. The page draws the line of each. The click lays the draft in (tools/story.py take), words alone do not. An answer counts
for the drafts as they were, and for the story as it was: what the person has changed in it since then is not lost to a draft that knows nothing of it.

The further places of a game with several are shown before they are built, in one row: a field for each, {"id": "forest", "picture":
"docs/drafts/place-2.svg"}, which takes its name and its sentences out of the picture (tools/drafts.py), so that the page of the person says what the
card said. The first place is {"id": "village", "label": "The village", "help": "...", "picture": "game"}: the game as it looks now. Each has room for
what should be different there, and needs no answer. Below them stands one field with "into": "docs/design.md#Places", whose choice "yes" is the yes to
all of them. `write` puts each place there, its sentences and its picture, but for those to which they wrote something: these are drawn again.

The first form about a game carries the decision about its first stage itself, in one field:
{"id": "begin", "label": "Shall the studio begin with this game?", "gate": "concept", "choices": [{"id": "yes", "label": "Yes, begin",
"decides": "approve"}, {"id": "no", "label": "Not yet"}]}. Exactly one of its choices decides, no two of them read the same, the field has to be answered, and it goes to no page. Its `help` is always
written here, so that the person reads which choice is their yes, whatever the label says. `answer` writes `gate.decided` and then `question.answered`; every
other choice decides nothing, and neither do words alone. `ask` refuses such a field when the stage waits for its decision on a card or has one,
and when neither the person's page nor a field of the question says what the game is. The other three stages have no such field: there
is something to play before them, and a brief.

A choice may say itself what the click does, so that no agent writes down for the person what they have decided:
{"id": "yes", "label": "Good enough", "decides": ["done T-0013", "done first-minute"], "outcome": "It is done, and the studio goes on."}
  done, needed, not-needed, later, reopen   and a part of this game's map, as tools/game_map.py does it
  done                                      and a ticket of the kind `playtest`, as tools/ticket.py does it
  give-up                                   and a ticket, the draft of a request, or an experiment that is not in the game
  approve                                   and the draft of a request whose `ask` stands in the label: the click is the yes to it, and nobody is asked once more
                                            (tools/request.py begin). The draft need not be written out before they are asked
  more-steps                                and a ticket that somebody builds: as many tool calls again for it (C14), and no limit of the studio changes
  take-story                                and a draft, story-1a, which the same choice names in `story`
  take-model                                and a version of a model, such as hanne/1a: it is laid into the copy of its ticket, which goes on to review
                                            (tools/versions.py). Words beside it want something else still, so then nothing is taken
That is all there is, and only for the game that is asked about. `ask` puts the things into `about`, and a sentence below the field about what is hard to
take back (HARD), unless every choice calls the same part done: then that is no judgment, only an answer. It says nothing of what is only tidied up
(_is_said), and of the draft of a request that the yes to a plan gives up (the choice "yes" of the field "plan") that it is in the plan now: so write that only when
the plan has taken it in. For the rest the page says once, beside Send, that it goes onto the map. What stands in several fields, such as a ticket with a field for each of its criteria, happens when it was chosen in all
of them.
`answer` writes the answer down and then does it, in the person's name and with the tools' own checks. Words alone do nothing. The reason of a
"not-needed" and of an experiment is what they write, or else the label. What they say about a ticket to play goes into its Evidence. What cannot be
done at that moment, or was cut off, leaves the answer standing: `show` names it, and `close` does it first, or says what is in the way.
No choice offers something "without asking": each yes that is the person's is asked for all the same, and `ask` says so.
`outcome` of a choice is for one after which nobody has anything left to do: when everything was done, each chosen choice has one, and there are
neither words nor a page to write, the question closes itself with it.

The file for `answer`: {"<field id>": {"choice": "<choice id>", "words": "<their words, unedited>"}}, and "style" beside a picture that is shown in several

Every refusal is a line on stderr and exit 1, and writes nothing. Python stdlib only.
"""
import argparse
import contextlib
import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drafts  # noqa: E402
import factory_common as fc  # noqa: E402
import game_schema  # noqa: E402
import records  # noqa: E402
import studio_events  # noqa: E402
import styles  # noqa: E402

MEASURED = re.compile(r"\bfps\b|\bframe ?(?:rate|time)\b|\b(?:frames|pictures|images) (?:a|an|per|each|every|in a) second\b|\bmilliseconds?\b", re.I)
UNASKED = re.compile(r"""\bwithout\ (?:(?:being\ asked|having\ to\ ask|asking|checking\ (?:back\ )?with|waiting\ for)\b
    |(?:my|your|an?|any|another|the)\ (?:\w+\ ){0,2}(?:yes|ok|okay|approval|permission|consent|agreement|go-ahead)\b)
    |\b(?:do\ not|don['\u2019]t|never|no\ longer|need\ not|needn['\u2019]t|will\ not|won['\u2019]t|not)\ (?:have\ to\ |need\ to\ )?(?:ask|be\ asked|asked)
        (?:\ (?:me|you|us|again|first|before|in\ between)\b|(?:\ \w+){1,4}\ again\b|[ ]*(?:[.,;:!?)]|$))
    |\bno\ (?:more\ )?need\ to\ ask\b|\bno\ (?:more|further)\ questions\b|\bno\ questions\ asked\b|\bno\ confirmation\b""", re.I | re.X | re.M)
PLAY_BELOW = re.compile(r"\bplay(?:ed)? (?:it |them |(?:the|its|your) (?:(?!(?:and|or|then|but)\b)\w+ ){1,5})?(?:here )?below\b", re.I)
# What the studio is made of, tried on every question that it asked in its test games (tests/test_rr_quiet.py has those of the night it was made for)
INNARDS = re.compile(r"""[\w./\\-]*\w\.(?:jsonl?|py|cs|gd|csproj|tscn|ttf)\b | \b(?:CLAUDE|SKILL|CONTROLS)\.md\b | (?<![\w/])\.(?:claude|studio)/[\w./-]*
    | \bwindow\ of\ Claude\ Code\b | \bClaude\ Code(?:['\u2019]s\b|\ refuse) | ["\u201c]Bring\ it\ in["\u201d]
    | \bstudio['\u2019]s\ (?:own\ )?(?:tools?|programs?|guards?|hooks?|settings|files?)\b
    | \b(?:tools?|programs?|guards?|hooks?|settings|files?)\ of\ the\ studio\b""", re.I | re.X)
LIMITS = re.compile(r"\bstudio['\u2019]s\ (?:own\ )?limits?\b | \blimits?\ of\ the\ studio\b | \bthe\ studio\ has\ (?:a|its)\ limits?\b", re.I | re.X)
TO_TYPE = re.compile(r"\bpython3?\ tools[\\/]\w+\.py\b", re.X)  # installing a program and making the finished game are theirs, and take a line to type
# The limit of C14, in one sentence: so many steps, a limit, and a piece. "Each piece may take up to three steps" is a game
STEPS = re.compile(r"\b(?:tool calls|steps of work|[1-9][0-9]{2,} (?:\w+ )?steps)\b", re.I)
A_LIMIT, OF_WORK = re.compile(r"\b(?:limit|used up|fit within|at most|may take|raise[sd]?|up to)\b", re.I), \
    re.compile(r"\b(?:studio|builder|piece of work|(?:each|every|later|this) piece|pieces)\b", re.I)
QUESTION_ID = re.compile(r"Q-[0-9a-f]{6}")
OWN_SHOWN = 160  # characters of a wish that a choice stands for, where an answer is told in one line
FIELD_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
A_STYLE = re.compile(r"(?:[a-z]{1,2}|scene)/[a-z][a-z0-9]{0,19}")  # a picture, and the style in which it was chosen
A_MODEL = re.compile(r"[a-z0-9][a-z0-9-]{0,59}/[0-9]{1,3}[a-z]")  # a version of a model (tools/versions.py)
KINDS = ("question.asked", "question.answered", "question.left_out", "question.closed")
EMPTY = records.fingerprint("")
OPEN, ANSWERED, CLOSED = "open", "answered", "closed"
WORDS = ("no", "may", "must")
FIELD = ("id", "label", "help", "must", "suggest", "choices", "words", "into", "now", "gate", "picture")
TAKE_BACK = 'python tools/question.py close %s --take-back --outcome "<why it needs no answer any more>"'
NOT_OURS = "what was sent does not fit this question. Load the page again, then answer once more"
HALF = "a character in it is broken, often a cut-off emoji. Take it out, then send it again"
WHICH = "take one of the pictures too, or \"%s\". Your words alone do not say which one you mean"
MOST = {"title": 200, "text": 8000, "then": 4000, "label": 300, "help": 2000, "means": 300, "words": 5000, "outcome": 1000}
MOST_FIELDS, MOST_CHOICES, MOST_SHOWN, MOST_ABOUT = 12, 6, 40, 40  # the plan of a stage shows its tickets, and is about all of them
# What one reads and answers in two minutes. This is a choice and no law: of 44 answers in three test games 8 of 10 had words of the person's own where at most 150
# words stood above the questions, 20 of 27 with up to 300, and 2 of 7 with more. Five of six cards with more than three questions got theirs as well, with 350 to
# 1540 words in them
MOST_QUESTIONS, MOST_ABOVE, MOST_IN_THEM = 3, 150, 250
SHOWN = (".md", ".txt")  # what `show` may name: texts
INTO = re.compile(r"(docs/(?:concept|design|direction|kill-criteria)\.md)#(\S.*)")
STORY = "docs/design.md#Story"  # where the story of the game goes: its choices may have a text of the studio's own
PLACES, GAME = "docs/design.md#Places", "game"  # where the places go that they said yes to, and the picture of the one that is there already
WORLD = "With \"%s\" each place is built like its picture, when you have played the first one and said yes to it. What stands below the pictures comes " \
    "onto the page of your game. Where you have written something, that place alone is drawn again first, and you see it here."
SCENE = drafts.FOLDER + "/scene.cs"  # the picture of a game in three dimensions: built, and not drawn
LOOK, NONE, REAL = "docs/direction.md#Look", "none", "real"  # where the choice between pictures goes, and the two choices that have none
AS_REAL = {"id": REAL, "label": "As real as it gets", "means": "Not drawn, but built in three dimensions: true stone, water and light. The studio builds one scene of your game that way and "
           "shows it to you first"}
LINE, WAY = "docs/story.txt", re.compile(r"docs/drafts/(story-[1-9][0-9]{0,2}[a-z])\.txt")  # the story as a line of moments, and another way for it (tools/story.py)
ADDED = re.compile(r"\s*(?:talk|reached|piece|picture)\s*:", re.I)  # lines of it that the studio fills in: with another one nothing else happens in the story
FIRST, YES = "concept", "approve"  # the only stage that a form decides about, and the only decision
IN_PLAN = "%s is in the plan now"  # a draft that goes away with the yes to a plan: nothing of theirs is lost
DECIDES = 'This is the first of your four decisions about a game. With "%s" the studio begins with it, and you see the plan before the real game is built.'

# What a choice can do: the verb, what it is about, and how the person reads it. In this order it is done: a part is done when its work is over
DEEDS = (("take-story", "S", "your story goes %s"), ("give-up", "TR", "this does not come into your game, and you can wish for it again: %s"),
         ("give-up", "E", "this is not tried out: %s"), ("approve", "R", "the studio builds %s"), ("more-steps", "T", "the studio goes on with %s, for as long again as a piece may take"),
         ("done", "T", "this is done: %s"), ("reopen", "P", "this is not done any more: %s"),
         ("needed", "P", "your game needs %s"), ("not-needed", "P", "your game does not need %s"), ("later", "P", "you decide later about %s"),
         ("done", "P", "this is good enough for now: %s"), ("take-model", "V", "%s comes into your game"), ("take-style", "L", "your game is drawn like this: %s"),
         ("runs-on", "C", "your game is made to run well on %s"))
HARD = ("give-up", "approve", "more-steps", "not-needed", "done")
KNOWN = ", ".join(dict.fromkeys(verb for verb, kinds, _ in DEEDS if kinds != "L"))  # a style is taken by the click on its picture, and no `decides` says it


class Refused(Exception):
    """The question was not asked, answered or closed; str() says why, in a sentence."""


class NotThePerson(Refused):
    """The same, because nobody can say that it is the person who asks (C19)."""


def is_question_id(value):
    return isinstance(value, str) and QUESTION_ID.fullmatch(value) is not None


def new_id(letter, *said):
    """An id that no other computer gives to something else: the letter, and a few signs out of what is said and when."""
    return "%s-%s" % (letter, hashlib.sha256("\0".join((fc._now(), *map(str, said))).encode("utf-8", "replace")).hexdigest()[:6])


# ---------------------------------------------------------------- what a question may be

def is_whole(text):
    """False for a text with half a character in it: no file can hold it, and no page can be sent with it."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def text_of(value):
    """What a line of the log says, "" when it is no text that can be shown."""
    return value if isinstance(value, str) and is_whole(value) else ""


def innards(text):
    """The words of a text for the person that speak of what the studio is made of, "" when there are none."""
    found = INNARDS.search(TO_TYPE.sub(" ", text))
    return '"%s"' % found.group().strip() if found else ""


def about_the_studio(spec):
    """The words with which a question is about the studio's own programs, limits, hooks, settings or files, "" when it is about the game. Words that are
    the person's own, or a story for their page, do not count. More steps for a piece are theirs where the click itself gives them."""
    fields = spec["fields"]
    choices = [c for f in fields for c in f.get("choices", [])]
    said = [spec["title"], spec.get("text", ""), *(f.get(k, "") for f in fields for k in ("label", "help")), *(c.get(k, "") for c in choices for k in ("label", "means"))]
    found = next(filter(None, map(innards, said)), "")
    if found or any(verb == "more-steps" for c in choices for verb, _ in filter(None, _deeds_of(c))):
        return found
    sentences = (one for text in said for one in re.split(r"(?<=[.!?:])\s|\n", text))
    return next(('"%s"' % _brief(one) for one in sentences if LIMITS.search(one) or STEPS.search(one) and A_LIMIT.search(one) and OF_WORK.search(one)), "")


def _misleads(spec):
    """What the words of a question promise and the studio or the page does not keep."""
    fields = [f for f in spec["fields"] if isinstance(f, dict)]
    ours = [f for f in fields if not f.get("into")]  # what goes onto their page is about the game: there a dog may follow "without being asked"
    choices = [c for f in ours if isinstance(f.get("choices", []), list) for c in f.get("choices", []) if isinstance(c, dict)]
    out = ["the choice %r offers something \"without asking\", and every yes that is theirs is asked for all the same. Say what it does to the game, and what "
           "they still decide then" % c.get("id") for c in choices if UNASKED.search("%s\n%s" % (c.get("label"), c.get("means")))]
    if spec.get("play") and any(PLAY_BELOW.search(str(one)) for one in (spec.get("text"), *(f.get(k) for f in fields for k in ("label", "help")))):
        out.append("the button that opens the game stands above the text, and the words say \"below\"")
    return out


def _too_much(spec):
    """Why this is too long for a card, or cannot be answered from playing, in sentences. Only `ask` goes by it: a question that was asked before stays one."""
    def words(*texts):
        return sum(len(str(text or "").split()) for text in texts)
    fields = [dict(f, choices=[c for c in f.get("choices", []) if c != AS_REAL]) for f in spec["fields"] if not f.get("picture")]  # its words nobody can shorten
    above, within = words(spec.get("text")), sum(words(f["label"], f.get("help"), *(c.get(k) for c in f.get("choices", []) for k in ("label", "means"))) for f in fields)
    out = ["it asks %d questions, and a card has room for %d. Keep those without which nothing goes on, decide what is not theirs, and ask the "
           "rest when this is answered" % (len(fields), MOST_QUESTIONS)] if len(fields) > MOST_QUESTIONS else []
    for what, n, most in (("the text above the questions", above, MOST_ABOVE), ("the questions with their choices", within, MOST_IN_THEM)):
        out += ["%s: %d words, and there is room for %d. Say what hangs on the answer, and leave the rest out" % (what, n, most)] if n > most else []
    for f in fields:
        found = MEASURED.search("\n".join(str(t or "") for t in (f["label"], f.get("help"), *(c.get(k) for c in f.get("choices", []) for k in ("label", "means")))))
        out += ['field %r asks for "%s", and nobody knows that from playing. Measure it, or ask what one notices, and let it stay empty: '
                '{"label": "Did it stutter anywhere?", "must": false, "words": "may"}' % (f["id"], found[0])] if found else []
    return out


def _is_text(value, most, empty=False):
    return isinstance(value, str) and len(value) <= most and (empty or bool(value.strip())) and is_whole(value)


def problems_of(spec, game_dir=None):
    """What is wrong with what `ask` was given, in sentences; [] when it can be asked."""
    if not isinstance(spec, dict):
        return ["the question must be a JSON object"]
    out = ["unknown key %r" % key for key in sorted(spec, key=str) if key not in ("title", "text", "fields", "show", "play", "about", "then")]
    if not _is_text(spec.get("title"), MOST["title"]) or len(str(spec.get("title")).splitlines()) != 1:
        out.append("'title' must be one line of at most %d characters" % MOST["title"])
    for name in ("text", "then"):
        if not _is_text(spec.get(name, ""), MOST[name], empty=name == "text"):
            out.append("'%s' must be text of at most %d characters" % (name, MOST[name]))
    if spec.get("play", "") not in ("", "game", "sketch") and not re.fullmatch(r"E-[0-9]{4}/[a-z]", str(spec.get("play"))):
        out.append("'play' must be \"\", \"game\", \"sketch\", or a version of an experiment, such as \"E-0001/a\"")
    about = spec.get("about", [])
    if not isinstance(about, list) or len(about) > MOST_ABOUT or not all(_is_text(a, 200) for a in about):
        out.append("'about' must be a list such as [\"frog T-0004\"]: the game and what waits for the answer")
    show = spec.get("show", [])
    if not isinstance(show, list) or len(show) > MOST_SHOWN or not all(_is_text(s, 300) for s in show):
        out.append("'show' must be a list of at most %d texts in the game's folder" % MOST_SHOWN)
    elif game_dir is not None:
        out += ["'show' names %s, which is no text (%s) in the game's folder" % (s, ", ".join(SHOWN)) for s in show if shown_file(game_dir, s) is None]
    fields = spec.get("fields")
    if not isinstance(fields, list) or not 1 <= len(fields) <= MOST_FIELDS:
        return out + ["'fields' must be a list of 1 to %d fields" % MOST_FIELDS]
    out += _misleads(spec)
    ids = []
    for i, field in enumerate(fields):
        if not isinstance(field, dict):
            out.append("field %d must be an object" % (i + 1))
            continue
        name = "field %r" % field.get("id")
        out += ["%s: unknown key %r" % (name, key) for key in sorted(field, key=str) if key not in FIELD]
        if not isinstance(field.get("id"), str) or not FIELD_ID.fullmatch(field["id"]):
            out.append("%s: 'id' must be a short name of small letters, digits and hyphens" % name)
        ids.append(field.get("id"))
        if not _is_text(field.get("label"), MOST["label"]):
            out.append("%s: 'label' must be text of at most %d characters" % (name, MOST["label"]))
        if not _is_text(field.get("help", ""), MOST["help"], empty=True):
            out.append("%s: 'help' must be text of at most %d characters" % (name, MOST["help"]))
        if not isinstance(field.get("must", True), bool):
            out.append("%s: 'must' must be true or false" % name)
        if field.get("into", "") != "" and not (isinstance(field["into"], str) and INTO.fullmatch(field["into"]) and is_whole(field["into"])):
            out.append("%s: 'into' must name one of the person's own pages and a heading in it, such as \"docs/concept.md#Core loop\"" % name)
        if not _is_text(field.get("now", ""), MOST["words"], empty=True):
            out.append("%s: what stands under that heading now is longer than the %d characters that an answer may have. Ask for something "
                       "to add, without 'into'" % (name, MOST["words"]))
        choices, words = field.get("choices", []), field.get("words", "no" if field.get("choices") else "must")
        if words not in WORDS:
            out.append("%s: 'words' must be one of: %s" % (name, ", ".join(WORDS)))
        if not isinstance(choices, list) or len(choices) == 1 or len(choices) > MOST_CHOICES:
            out.append("%s: 'choices' must be a list of 2 to %d choices, or empty" % (name, MOST_CHOICES))
            continue
        known = []
        for c in choices:
            if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not FIELD_ID.fullmatch(c["id"]) \
                    or not _is_text(c.get("label"), sys.maxsize) or not _is_text(c.get("means", ""), MOST["means"], empty=True):
                out.append("%s: each choice is {\"id\", \"label\", \"means\"}, the id a short name of small letters, `means` at most %d characters"
                           % (name, MOST["means"]))
                continue
            known.append(c["id"])
            if len(c["label"]) > MOST["label"]:
                out.append("%s: the label of the choice %r is %d characters long, and there is room for %d. When it is a text of the person's own, "
                           "give the choice a short label and name their wish, which holds the whole text: \"wish\": \"W-...\""
                           % (name, c["id"], len(c["label"]), MOST["label"]))
            if c.get("wish", "") != "" and not (isinstance(c["wish"], str) and re.fullmatch(r"W-[0-9a-f]{6}", c["wish"])):
                out.append("%s: 'wish' of the choice %r must be the id of a wish, such as \"W-1a2b3c\"" % (name, c["id"]))
            if c.get("decides", "") != "" and not (_begins if field.get("gate") else _are_deeds)(c["decides"]):
                out.append("%s: 'decides' of the choice %r can only be %r, in a field with 'gate', also as the first of a list with what the first version needs. In another one it is a list "
                            "such as [\"done first-minute\"]: one of "
                            "%s, and a part of the map or an id, each of them once" % (name, c["id"], YES, KNOWN))
            takes = any(one and one[0] == "take-model" for one in _deeds_of(c))  # and nobody takes what they do not see
            if (takes or c.get("model", "") != "") and not (isinstance(c.get("model"), str) and A_MODEL.fullmatch(c["model"]) and c.get("decides") == ["take-model " + c["model"]]):
                out.append("%s: 'model' of the choice %r is a version such as \"hanne/1a\", and the same choice has \"decides\": [\"take-model hanne/1a\"]" % (name, c["id"]))
            if c.get("styles") and not c.get("picture"):
                out.append("%s: 'styles' of the choice %r belong to a picture" % (name, c["id"]))
            if not _is_text(c.get("outcome", ""), MOST["outcome"], empty=True):
                out.append("%s: 'outcome' of the choice %r must be a sentence for the person" % (name, c["id"]))
            if not _is_text(c.get("text", ""), MOST["words"], empty=True) or c.get("text") and not c.get("wish") and field.get("into") != STORY:
                out.append("%s: 'text' of the choice %r is only ever taken from the wish that it names, or is a story in a field with \"into\": \"%s\""
                           % (name, c["id"], STORY))
        out += ["%s: %s" % (name, said) for said in _wrong_pictures(field, choices, game_dir) + _wrong_place(field, game_dir) + _wrong_ways(field, choices, game_dir)]
        if len(set(known)) != len(known):
            out.append("%s: two of its choices have the same id" % name)
        if field.get("suggest", "") not in ("", *known):
            out.append("%s: 'suggest' names no choice of it" % name)
        if field.get("gate", "") not in ("", FIRST):
            out.append("%s: 'gate' can only be %r. The other stages are decided on their own card, with a brief" % (name, FIRST))
        elif field.get("gate") and (field.get("must", True) is not True or sum(_begins(c.get("decides")) for c in choices if isinstance(c, dict)) != 1):
            out.append("%s: a field with 'gate' has to be answered, and exactly one of its choices has \"decides\": %r" % (name, YES))
        elif field.get("gate") and field.get("into"):  # "Yes, begin" would stand on their page as what the game is
            out.append("%s: a field with 'gate' is a decision and goes to no page. Leave 'into' out" % name)
        elif any(isinstance(c, dict) and c.get("decides") for c in choices) and len(
                {" ".join(c["label"].split()).casefold() for c in choices if isinstance(c, dict) and isinstance(c.get("label"), str)}) != len(choices):
            out.append("%s: two of its choices read the same, so nobody could tell which one is the yes" % name)
        if not choices and words == "no":
            out.append("%s: it has neither choices nor room for words, so nobody can answer it" % name)
    if len({str(i) for i in ids}) != len(ids):
        out.append("two fields have the same id")
    if sum(isinstance(f, dict) and bool(f.get("gate")) for f in fields) > 1:
        out.append("only one field can have 'gate'")
    if sum(isinstance(f, dict) and any(isinstance(c, dict) and c.get("story") for c in f.get("choices") or [] if isinstance(f.get("choices"), list)) for f in fields) > 1:
        out.append("a game has one story, so only one field can have ways for it")
    some, yes = [f["picture"] for f in fields if isinstance(f, dict) and f.get("picture")], [f for f in fields if isinstance(f, dict) and f.get("into") == PLACES]
    if bool(some) != bool(yes) or len(yes) > 1 or len(set(map(str, some))) != len(some) or some == [GAME]:
        out.append("the pictures of the places, each another one, and one field with \"into\": \"%s\" for the yes to them belong together" % PLACES)
    if not out:
        said = {}
        for f in fields:
            for (what, thing), verbs in _by_thing(f).items():
                if said.setdefault((what, thing), verbs) != verbs:
                    out.append("two fields decide about %s, and not the same: one field for each thing, or the same in both" % thing)
    return out


def _kind(thing):
    """"T", "R", "E" for an id, "S" for another way for the story, "V" for a version of a model,
    "L" for a picture in a style, "C" for a kind of computer, "P" for a part of the map."""
    if WAY.fullmatch("%s/%s.txt" % (drafts.FOLDER, thing)):
        return "S"
    if A_STYLE.fullmatch(thing):
        return "L"
    return "C" if thing in game_schema.COMPUTERS else "V" if A_MODEL.fullmatch(thing) else thing[0] if records.is_ticket_id(thing) or records.is_request_id(thing) or records.is_experiment_id(thing) else "P"


def _deed(text):
    """(verb, thing) of a line in `decides`, None when it is none."""
    verb, _, thing = text.partition(" ") if isinstance(text, str) else ("", "", "")
    fits = any(verb == v and _kind(thing) in kinds and kinds != "L" for v, kinds, _ in DEEDS)
    return (verb, thing) if fits and (_kind(thing) != "P" or FIELD_ID.fullmatch(thing)) else None


def _topic(verb, thing):
    """Of what goes by the same name here only one can be true: a part is needed or not, and done or not."""
    return "mark" if verb in ("needed", "not-needed", "later") else {"more-steps": "steps", "take-model": "take"}.get(verb, "done"), "it" if verb == "runs-on" else thing


def _begins(value):
    """Is this the `decides` of the yes to the first stage? Behind it may stand which parts the first version needs: ["approve", "needed controls"]."""
    return value == YES or isinstance(value, list) and value[:1] == [YES] and _are_deeds(value[1:])


def _are_deeds(value):
    deeds = [_deed(one) for one in value] if isinstance(value, list) else []
    return bool(deeds) and None not in deeds and len({_topic(*one) for one in deeds}) == len(deeds)


def _deeds_of(choice):
    return [_deed(one) for one in choice["decides"] if one != YES] if isinstance(choice.get("decides"), list) else []


def _by_thing(field):
    """{what is decided: the verbs that the choices of this field have for it}."""
    out = {}
    for verb, thing in (one for c in field.get("choices", []) for one in _deeds_of(c)):
        out.setdefault(_topic(verb, thing), set()).add(verb)
    return out


def _wrong_place(field, game_dir):
    """What is wrong with the field of one place, or with the one for the yes to all of them, in sentences."""
    if field.get("into") == PLACES:
        whole = field.get("words", "no") == "no" and "yes" in [c.get("id") for c in field.get("choices", []) if isinstance(c, dict)]
        return [] if whole else ["it needs a choice with the id 'yes' and has no room for words: each place has some of its own"]
    name = field.get("picture", "")
    if name == "":
        return []
    of = re.fullmatch(drafts.FOLDER + r"/(%s)\.svg" % drafts.PLACE.pattern, name) if isinstance(name, str) else None
    if of is None and name != GAME:
        return ["'picture' of a field is a place of the game: \"%s/place-2.svg\", or \"%s\" for the one that is there" % (drafts.FOLDER, GAME)]
    if field.get("choices") or field.get("words", "may") != "may" or field.get("must", False) or field.get("into"):
        return ["a place has no choices, is never in the way (\"must\": false) and has room for words (\"words\": \"may\")"]
    if of is None or game_dir is None:
        return []
    file = drafts.file_of(game_dir, of[1])
    data, wrong = drafts.sound(file) if file else (b"", ["it is not there"])
    return ["%s: %s" % (name, said) for said in wrong or drafts.unsaid(data)]


def _with_places(spec, game_dir):
    """The spec with what each place says of itself: its name and its sentences stand in its picture, and nobody writes them once more."""
    if not isinstance(spec, dict) or not isinstance(spec.get("fields"), list):
        return spec
    fields = []
    for field in spec["fields"]:
        if isinstance(field, dict) and field.get("picture"):
            field = dict({"must": False, "words": "may"}, **field)
            file = drafts.file_of(game_dir, Path(str(field["picture"])).stem) if game_dir else None
            data, wrong = drafts.sound(file) if file else (b"", True)
            if not wrong and not drafts.unsaid(data):
                field["label"], field["help"] = drafts.said_in(data)
        fields.append(field)
    return dict(spec, fields=fields)


def _with_real(spec, game_dir):
    """The spec with the choice `real` beside pictures that are drawn: no agent has to remember it, and none leaves it out. A game that was begun before there
    were scenes gets none, for nobody could show it to them."""
    if not isinstance(spec, dict) or not isinstance(spec.get("fields"), list) or game_dir is None or not styles._leaves_it_out(Path(game_dir)):
        return spec

    def more(field):
        choices = field.get("choices") if isinstance(field, dict) else None
        if not isinstance(choices, list) or not all(isinstance(c, dict) for c in choices) or field.get("into") != LOOK:
            return field
        named = [c["picture"] for c in choices if c.get("picture", "") != ""]
        if not named or SCENE in named:
            return field
        if any(c.get("id") == REAL for c in choices):
            return dict(field, choices=[dict(AS_REAL, **c) if c.get("id") == REAL else c for c in choices])
        last = len(choices) - (choices[-1].get("id") == NONE)
        return dict(field, choices=[*choices[:last], dict(AS_REAL), *choices[last:]])
    return dict(spec, fields=[more(field) for field in spec["fields"]])


def wants_real(told):
    """Did they click `real` beside the drawings that they were shown last? That is no look yet: a scene is built, and they are asked about that one."""
    return [(one.get("choice"), _chosen(f, one, "picture")) for q in told for f in q["fields"] if _has_pictures(f) for one in [q["answers"].get(f["id"], {})]][-1:] == [(REAL, "")]


def _wrong_pictures(field, choices, game_dir):
    """What is wrong with the pictures of a field, in sentences."""
    choices, out = [c for c in choices if isinstance(c, dict)], []
    named = [c["picture"] for c in choices if c.get("picture", "") != ""]
    if not named:
        return []
    bare = [c for c in choices if c.get("picture", "") == ""]
    if bare != choices[len(choices) - len(bare):] or [c.get("id") for c in bare] not in ([], [NONE], [REAL], [REAL, NONE]):
        out.append("every choice has a picture, or none has. Only the last ones may stand beside them without one: one with the id %r, and after it one with the id %r" % (REAL, NONE))
    if SCENE in named and any(c.get("id") == REAL for c in bare):
        out.append("%s is shown in the style %r itself, so there is no choice of that name beside it" % (SCENE, REAL))
    if field.get("into") != LOOK:
        out.append("the choice between pictures goes onto the person's page: \"into\": \"%s\"" % LOOK)
    for name in named:
        about = re.fullmatch(drafts.FOLDER + r"/([a-z]{1,2})\.svg", name) if isinstance(name, str) else None
        if name == SCENE and named.count(name) == 1:
            if game_dir is not None and not _print_of(game_dir, name):
                out.append("%s: it is not there" % name)
        elif about is None:
            out.append("'picture' must name one of the game's own in %s/, such as \"%s/a.svg\"" % (drafts.FOLDER, drafts.FOLDER))
        elif named.count(name) > 1:
            out.append("two of its choices have the same picture")
        elif game_dir is not None:
            file = drafts.file_of(game_dir, about[1])
            out += ["%s: %s" % (name, said) for said in (["it is not there"] if file is None else drafts.problems(file))]
    return list(dict.fromkeys(out + _wrong_styles(choices, game_dir)))


def _wrong_styles(choices, game_dir):
    """What is wrong with the styles in which the pictures of a field are shown, in sentences."""
    shown, out = [c for c in choices if c.get("picture", "") != ""], []
    some = [c for c in shown if c.get("styles")]
    if not some:
        return ["%s is only there in styles: \"styles\": [\"toy\", \"real\"]" % SCENE] if any(c["picture"] == SCENE for c in shown) else []
    if len(some) != len(shown):
        out.append("either every picture is shown in styles, or none is")
    for c in some:
        names = c["styles"]
        if not isinstance(names, list) or len({str(one) for one in names}) != len(names) or not all(isinstance(one, str) and A_STYLE.fullmatch("a/" + one) for one in names):
            out.append("'styles' of the choice %r must be a list such as [\"water\", \"pixel\"], the suggested one first and each once" % c.get("id"))
        elif game_dir is not None:
            out += ["there is no style %r. There are: %s" % (one, ", ".join(styles.styles())) for one in names if one not in styles.styles()]
            out += _not_drawn(str(c["picture"]), names, game_dir)
            if c["picture"] == SCENE and REAL not in names:  # only when it is asked: one that stands on the page already stays there
                out.append("%s is shown in %r each time, so that nobody has to ask for it: python tools/styles.py show <game> %s --in %s, and then \"styles\": %s" % (
                    SCENE, REAL, Path(SCENE).stem, REAL, json.dumps([*names, REAL])))
    return out


def _not_drawn(picture, names, game_dir):
    """What is in the way of asking in which of these styles a picture is to be, in sentences. They see it whole in the first one, in another, and a scene in
    `real`. The rest is being drawn right now and comes onto the card, or cannot be drawn on this computer, and then the card says so."""
    stem = Path(picture).stem
    waits = {one: styles.waits_for(game_dir, [Path(file).name for file in _seen_in(picture, one)]) for one in names}
    lacks, first = [one for one in names if styles.NOBODY in waits[one].values()], waits[names[0]].get(Path(_seen_in(picture, names[0])[0]).name)
    draws = "python tools/styles.py show <game> %s --in %s"
    if lacks:
        return ["%s is not drawn in: %s. First: %s" % (picture, ", ".join(lacks), draws % (stem, ",".join(lacks)))]
    if first:
        return ["%s cannot be drawn in %s on this computer, so another one is suggested and stands first" % (picture, names[0])]
    return [] if styles.enough(game_dir, [(stem, one) for one in names]) else [
        "too little of %s is drawn yet. They see it whole in two styles at least, the first one among them%s. This says when that is there: %s" % (
            picture, ", and in %s" % REAL if picture == SCENE else "", draws % (stem, ",".join(names)))]


def _too_much_here(spec, game_dir, project, known, events):
    """Why another style has to stand first, in sentences: the one that does is too much for this very computer, and they are shown one that is not
    (tools/speed.py). They may take it all the same, and the card says how it runs. One that they have asked for themselves stays where it is, and so does every
    one in a game that is to be for a better computer."""
    import sketch  # these need this file themselves
    import speed
    import weight
    import wish
    told = sorted((q for q in known.values() if q["project"] == project and q["answered"]), key=lambda q: q["answered"])
    theirs, out = {sketch.liked(known.values(), project), REAL if wants_real(told) or wish.for_real(project, wish.read(events).values(), ()) else ""}, []
    for c in [c for f in spec["fields"] for c in f["choices"] if c.get("styles")] if weight.kind_of(game_dir) != weight.KINDS[-1] else []:
        stem, names = Path(c["picture"]).stem, c["styles"]
        runs = {style: one for (_, style), one in speed.looks(game_dir, [(stem, one) for one in names]).items()}
        here = sorted((one for one in names if runs.get(one, {}).get("tone") in ("good", "fair")), key=lambda one: runs[one]["tone"] != "good")
        if runs.get(names[0], {}).get("tone") == "poor" and here and names[0] not in theirs:
            out.append("%s would stand first in %s, and that is too much for this computer: about %d pictures a second. Let one stand first that runs here: %s. They can take "
                       "the other one all the same, and the card says how it runs" % (c["picture"], names[0], max(1, round(runs[names[0]]["fps"])), ", ".join(here)))
    return out


def _seen_in(picture, style):
    """The names of the files that show a picture in a style, one for each view."""
    return ["%s/%s-%s-%s.webp" % (styles.MADE, Path(str(picture)).stem, style, view) for view in styles.VIEWS]


def _theirs(text):
    """What of a story is the person's: all but the lines that the studio fills in, and how it is spaced."""
    return "\n".join(" ".join(line.split()) for line in text.lstrip("\ufeff").splitlines() if line.strip() and not ADDED.match(line))


def wrong_way(game_dir, name):
    """What is wrong with a draft of the story, in sentences: nobody is asked about one that cannot be read, or that changes nothing."""
    import story
    file, there = shown_file(game_dir, name), shown_file(game_dir, LINE)
    if file is None or there is None:
        return ["%s is not there" % (LINE if there is None else name)]
    text = records.read_text(file)
    found = story.read(text) if len(text.encode("utf-8", "replace")) <= story.MOST_BYTES else {"moments": [], "wrong": [(1, "it is too long")]}
    wrong = ["line %d: %s" % (line, said) for line, said in found["wrong"][:5]] or ([] if found["moments"] else ["there is no moment in it"])
    return wrong or (["it is the story that is there already"] if _theirs(text) == _theirs(records.read_text(there)) else [])


def _wrong_ways(field, choices, game_dir):
    """What is wrong with the ways for the story that a field offers, in sentences."""
    choices = [c for c in choices if isinstance(c, dict)]
    ways = [c for c in choices if c.get("story", "") != ""]
    takes = [one for c in choices for one in _deeds_of(c) if one and one[0] == "take-story"]
    if not ways:
        return ["'take-story' needs the draft in the same choice: \"story\": \"%s/%s.txt\"" % (drafts.FOLDER, takes[0][1])] if takes else []
    out, names = [], [c["story"] if isinstance(c["story"], str) else "" for c in ways]
    for c, name in zip(ways, names):
        of = WAY.fullmatch(name)
        if of is None:
            out.append("'story' must name a draft such as \"%s/story-1a.txt\"" % drafts.FOLDER)
        elif c.get("decides") != ["take-story " + of[1]]:
            out.append("the choice %r shows %s, so its click takes that and nothing else: \"decides\": [\"take-story %s\"]" % (c.get("id"), name, of[1]))
        elif game_dir is not None:
            out += ["%s: %s" % (name, said) for said in wrong_way(game_dir, name)]
    if [c for c in choices if c not in ways] != choices[-1:] or choices[-1].get("id") != NONE:
        out.append("the last choice, and no other, leaves the story as it is: {\"id\": \"%s\", \"label\": \"Leave it as it is\"}" % NONE)
    if len(takes) != len(ways) or len(set(names)) != len(names):
        out.append("each way is another draft, and only a choice with a draft takes one")
    if field.get("into"):
        out.append("a way for the story goes to no page. Leave 'into' out")
    if not out and game_dir is not None and len({_theirs(records.read_text(shown_file(game_dir, name))) for name in names}) != len(names):
        out.append("two of the ways are the same story")
    return list(dict.fromkeys(out))


def _has_pictures(field):
    return any(c["picture"] for c in field["choices"])


def pictures(question):
    """The names of the pictures that a question shows, in their order."""
    return [one["picture"] for f in question["fields"] for one in (f, *f["choices"]) if one["picture"] not in ("", GAME)]


def _in_styles(question):
    """The names of all pictures that show these in styles."""
    return [name for f in question["fields"] for c in f["choices"] for one in c["styles"] for name in _seen_in(c["picture"], one)]


def ways(question):
    """The drafts of the story that a question offers."""
    return [c["story"] for f in question["fields"] for c in f["choices"] if c["story"]]


def _whole(spec):
    """A spec that has no problems, with everything that was left out put in, so that nobody who reads it has to ask what is missing."""
    fields = []
    for f in spec["fields"]:
        choices = [dict({k: c.get(k, "") for k in ("means", "wish", "text", "picture", "story", "model", "decides", "outcome")}, id=c["id"], label=c["label"], styles=list(c.get("styles") or []))
                   for c in f.get("choices", [])]
        yes = next((c["label"] for c in choices if _begins(c["decides"]) or f.get("into") == PLACES and c["id"] == "yes"), "")
        fields.append({"id": f["id"], "label": f["label"], "help": (WORLD if f.get("into") == PLACES else DECIDES) % yes if yes else f.get("help", ""), "must": f.get("must", True), "suggest": f.get("suggest", ""),
                       "choices": choices, "words": f.get("words", "no" if choices else "must"), "into": f.get("into", ""), "now": f.get("now", ""),
                       "gate": f.get("gate", ""), "picture": f.get("picture", "")})
    return {"title": spec["title"].strip(), "text": spec.get("text", ""), "fields": fields, "show": list(spec.get("show", [])),
            "play": spec.get("play", ""), "about": list(spec.get("about", [])), "then": spec["then"]}


def shown_file(game_dir, name):
    """The file of a game that a question shows, or None: only a text, and only one that lies in the game's own folder."""
    try:
        home, file = Path(game_dir).resolve(), (Path(game_dir) / name).resolve()
        return file if file.suffix.lower() in SHOWN and file.is_file() and file.relative_to(home) else None
    except (OSError, ValueError, RuntimeError):
        return None


def _print_of(game_dir, name):
    """The fingerprint of a text as the page shows it, or of a picture, "" when it is not there. What stands in front of a ticket is
    for the tools."""
    if name.startswith(drafts.FOLDER) and name.endswith(".svg"):
        file = drafts.file_of(game_dir, Path(name).stem)
        return hashlib.sha256(file.read_bytes()).hexdigest() if file else ""
    if name == SCENE or name.startswith(styles.MADE + "/"):
        try:
            home, file = Path(game_dir).resolve(), (Path(game_dir) / name).resolve()
            return hashlib.sha256(file.read_bytes()).hexdigest() if file == home / name else ""  # not one that leads elsewhere
        except (OSError, ValueError, RuntimeError):
            return ""
    file = shown_file(game_dir, name)
    if file is None:
        return ""
    text = records.read_text(file)
    if name == LINE or WAY.fullmatch(name):  # which ticket builds a moment is filled in while the question is open
        return records.fingerprint(_theirs(text))
    return records.fingerprint(records.split_front_matter(text)[1].strip() if records.is_ticket_id(file.stem) else text)


def _by_themselves(question):
    """Have they changed their story themselves since this was asked? Then the story beside a plan is theirs all the more, and the plan follows."""
    return any(e.get("type") in ("story.changed", "story.taken") and (e.get("project"), e.get("actor")) == (question["project"], "human")
               and (e.get("ts") or "") > question["asked"] for e in fc.read_log(tool_calls=False, quietly=True)[0])


def _drawn_from(question):
    """The ways for the story that a question offers, and the story that they were drawn from."""
    return [*ways(question), LINE] if ways(question) else []


def draw_on():
    """What the open cards still lack is drawn on when nobody is at it any more: the computer was switched off meanwhile, and the card would say that it cannot be drawn."""
    for q in everything().values():
        home = _home(q["project"]) if q["state"] == OPEN and _in_styles(q) else None
        if home and styles.NOBODY in styles.waits_for(home, [Path(name).name for name in _in_styles(q)]).values():
            styles.begin(home, [])


def other(home, names, texts):
    """Those of these texts and pictures that are not what they were when they were shown. A picture that was still being drawn then is no other one when it is there."""
    def same(name):
        was, now = texts.get(name), _print_of(home, name)
        return was == now or was == "" and name.startswith(styles.MADE + "/")
    return [name for name in names if not same(name)]


def changed(question):
    """The names of the texts and pictures of a question that are not what they were when it was asked."""
    import running  # here: a program that only asks needs none of it
    shown = question["show"] + pictures(question) + _in_styles(question) + _drawn_from(question)
    if "%s plan" % question["project"] in map(records.one_line, question["about"]) and running.plans_at_once() is not None:
        shown = [name for name in shown if not records.is_ticket_id(Path(name).stem)]  # a ticket changes while it is built, before their yes
    try:
        home = _home(question["project"]) if shown else None
        lost = other(home, shown, question["texts"])
        return lost if LINE not in lost or ways(question) or not _by_themselves(question) else [name for name in lost if name != LINE]
    except (Refused, OSError):  # nobody can read them now
        return shown


# ---------------------------------------------------------------- the person's own pages

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_BELOW = re.compile(r"(?:\s*<!--(?:(?!-->).)*-->)+\s*\Z", re.S)  # comments of the page below the words
_HEADING = re.compile(r"(?:^|(?<=\r))\ufeff? {0,3}(#{1,6})(?:[ \t]+([^\r\n]*?))?[ \t]*(?=[\r\n]|\Z)", re.M)
_FRAME = r"(?=#|(?:-+|=+)\s*\Z)"  # how a line begins that makes a heading, of itself or of the line above it


def _without_comments(text):
    """The text with blanks in the place of its comments, so that everything else stays where it is."""
    return _COMMENT.sub(lambda c: re.sub(r"[^\r\n]", " ", c.group()), text)


def _headings(text):
    """[(its words, where the line begins, where it ends, its level)] of a page."""
    return [((m[2] or "").strip(), m.start(), m.end(), len(m[1])) for m in _HEADING.finditer(_without_comments(text))]


def _under(text, heading):
    """(from, to) of what stands under a heading, up to the next one of the same or a higher level. Raises Refused."""
    found = _headings(text)
    here = [i for i, h in enumerate(found) if h[0] == heading and h[3] > 1]  # under the title stands the whole page
    if len(here) != 1:
        raise Refused("the heading %r is there %d times. There are: %s" % (heading, len(here), ", ".join(h[0] for h in found if h[3] > 1) or "none"))
    _, _, begins, level = found[here[0]]
    return begins, next((h[1] for h in found[here[0] + 1:] if h[3] <= level), len(text))


def _stands(part):
    """What the person has written under a heading, "" while there is only what the template says about it. No comment above or below it is theirs."""
    return _BELOW.sub("", re.sub(r"\A(?:<!--.*?-->\s*)+", "", re.sub(r"\r\n?", "\n", part).strip(), flags=re.S))


def _as_said(stands):
    """What _as_written made of the person's words, turned back into them."""
    lines = [re.sub(r"\A(\ufeff?[ \t]*)\\" + _FRAME, r"\1", line) for line in stands.splitlines(keepends=True)]
    return "".join(lines).replace("<\\!--", "<!--")


def _as_written(words, stood):
    """The person's words as they may stand on a page: a sign before what would begin a heading or a comment, and nobody who
    reads the page sees it. What stood under the heading already stays as it was."""
    there = {line.strip() for line in _without_comments(stood).splitlines()}
    words = re.sub(r"<!--(?:.*?-->)?", lambda c: c.group() if c.group() != "<!--" and c.group() in stood else c.group().replace("<!--", "<\\!--"),
                   re.sub(r"\r\n?", "\n", words).strip(), flags=re.S)
    return "".join(line if line.strip() in there else re.sub(r"\A(\ufeff?[ \t]*)" + _FRAME, r"\1\\", line) for line in words.splitlines(keepends=True))


def _on_page(choice):
    """What a choice puts onto the person's page: its label, the words of their wish, or a story with its name."""
    return "\n\n".join(t for t in ("" if choice["wish"] and choice["text"] else choice["label"], choice["text"]) if t)


def _with_story(text, into):
    """The page with the heading Story, or Places, when an answer goes there: not every game has one."""
    name = into.partition("#")[2]
    if into not in (STORY, PLACES) or any(h[0] == name for h in _headings(text)):
        return text
    end = "\r\n" if "\r\n" in text else "\n"
    return text.rstrip() + end * 2 + "## " + name + end


def _places_on(stands, question):
    """What stands under Places with each place that their yes is for. A place begins behind the picture of the one before it, and ends with its own."""
    found, own = {}, []
    for line in stands.splitlines():
        own.append(line)
        picture = drafts.PLACED.fullmatch(line.strip())
        if picture:
            found[int(picture[3])], own = "\n".join(own).strip(), []
    for f in question["fields"]:
        if f["picture"] not in ("", GAME) and not question["answers"].get(f["id"], {}).get("words", "").strip():
            line = "The picture: " + f["picture"]
            found[int(drafts.PLACED.fullmatch(line)[3])] = "\n\n".join((f["label"], f["help"], line))
    return "\n\n".join([found[n] for n in sorted(found)] + [one for one in ["\n".join(own).strip()] if one])


def _look_of(text):
    """All that stands under "Look" on this page, the line about the picture too."""
    begins, ends = _under(text, LOOK.partition("#")[2])
    return _as_said(_stands(text[begins:ends]))


def _put(text, heading, words):
    """The page with the words under the heading, and every other sign as it was."""
    begins, ends = _under(text, heading)
    part, eol = text[begins:ends], "\r\n" if "\r\n" in text else "\n"
    new = _as_written(words, part).replace("\n", eol)
    old = (not _BELOW.search(new) and _BELOW.sub("", part).strip()) or part.strip()  # a comment below their words stays there
    if old:
        at = part.index(old)
        part = part[:at] + new + part[at + len(old):]
    else:
        part = eol + new + eol + (eol if ends < len(text) else "")
    return text[:begins] + part + text[ends:]


def _page(game_dir, name):
    """(the file, its text) of one of the person's own pages, its line ends as they are. Raises Refused."""
    file = shown_file(game_dir, name)
    if file is None:
        raise Refused("%s is not there" % name)
    try:
        return file, file.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise Refused("%s is not saved as UTF-8, so nothing can be put into it without harm" % name) from None


def _apart(stands):
    """(what the person has said about the look, the lines that name the style and the picture they chose, "" while there are none)."""
    lines, known = stands.splitlines(keepends=True), {"The style: " + one["name"] for one in styles.styles().values()}
    named = [line.strip() for line in lines if drafts.LINE.fullmatch(line.strip())]
    style = [line.strip() for line in lines if line.strip() in known]
    return ("".join(line for line in lines if line.strip() not in named + style).strip(), "\n".join(style[-1:] + named[-1:])) if named or style else (stands, "")


def _without_old_choice(stands, project, known):
    """Their words about the look without the name of the picture that they chose the last time: a new choice takes its place."""
    said, line = _apart(stands)
    for q in reversed(list(known.values())):
        for f in q["fields"] if line and q["project"] == project else ():
            one = q["answers"].get(f["id"], {})
            if _chosen(f, one, "picture") and line.endswith(" " + _chosen(f, one, "picture")):
                label = _lines(_chosen(f, one))
                return said[len(label):].strip() if (said + "\n").startswith(label + "\n") else said
    return said


def _with_now(spec, game_dir, project, known):
    """The whole spec with what stands under the heading of each field that has one. Raises Refused."""
    taken = []
    for f in spec["fields"]:
        f["now"] = ""
        if not f["into"]:
            continue
        name, heading = INTO.fullmatch(f["into"]).groups()
        if game_dir is None:
            raise Refused("field %r: 'into' needs the game whose page it is (--project-dir)" % f["id"])
        try:
            text = _with_story(_page(game_dir, name)[1], f["into"])
            begins, ends = _under(text, heading)
        except Refused as e:
            raise Refused("field %r: 'into' names %s, and %s" % (f["id"], f["into"], e)) from None
        if any(name == other and begins <= to and since <= ends for other, since, to in taken):
            raise Refused("field %r: another field goes to the same place in %s" % (f["id"], name))
        taken.append((name, begins, ends))
        f["now"] = _as_said(_stands(text[begins:ends])) if f["into"] != PLACES else ""  # what stands there stays, and the new ones come to it
        if f["into"] == LOOK:
            f["now"] = _without_old_choice(f["now"], project, known) if _has_pictures(f) else _apart(f["now"])[0]
        if f["now"] and f["words"] == "no":
            raise Refused("field %r: the choice would take the place of what the person has written under %s, and they would not see it. "
                          "Give them room for words: \"words\": \"may\"" % (f["id"], f["into"]))
    return spec


def _with_wishes(spec, project):
    """The whole spec with the person's own text in each choice that names a wish of theirs. Raises Refused."""
    import wish  # it needs this file itself
    named = [(f, c) for f in spec["fields"] for c in f["choices"] if c["wish"]]
    wishes = wish._known() if named else {}
    for f, c in named:
        one = wishes.get(c["wish"])
        if one is None or one["project"] not in (project, "studio"):  # an idea for a new game was told to the studio
            raise Refused("field %r: %s" % (f["id"], "there is no wish %s" % c["wish"] if one is None else
                                            "the wish %s is about another game, %s" % (c["wish"], one["project"])))
        c["text"] = one["text"]
    return spec


# ---------------------------------------------------------------- the decision about the first stage

def _stage(project):
    """How the first stage of a game stands: "none", "waiting", "approved", "rejected" or "killed"."""
    mine = [e for e in fc.read_log(tool_calls=False)[0] if e.get("project") == project and e.get("type") in ("project.created", "gate.requested", "gate.decided")
            and isinstance(studio_events._data(e).get("decision", ""), str)]
    return studio_events.state(mine)["projects"].get(project, {}).get("gates", {}).get(FIRST, "none")


def _may_decide(spec, game_dir, project):
    """Raises Refused when there is nothing that a field with `gate` could decide about."""
    import sketch  # it needs this file itself
    stands, into = _stage(project), [f["into"] for f in spec["fields"]]
    if stands != "none":
        raise Refused("the first stage of %s %s. Take the field with 'gate' out" % (
            project, "waits for its decision on a card of its own" if stands == "waiting" else "has its decision already: %s" % stands))
    page, text = "docs/concept.md", _page(game_dir, "docs/concept.md")[1]
    for heading in sketch.WHAT:
        if "%s#%s" % (page, heading) not in into:
            begins, ends = _under(text, heading)
            if not _stands(text[begins:ends]):
                raise Refused("nobody can say yes to a game that is not described: nothing stands under %r in %s, and no field has \"into\": \"%s#%s\""
                              % (heading, page, page, heading))


def _decision(question, answers):
    """The words beside their yes when this answer approves the first stage, None when it decides nothing. Raises Refused when the stage
    was decided otherwise meanwhile."""
    field = next((f for f in question["fields"] if f["gate"]), None)
    if field is None:
        return None
    one, stands = answers.get(field["id"], {}), _stage(question["project"])
    yes = _begins(_chosen(field, one, "decides"))
    if yes and stands == "killed":
        raise Refused("you have stopped this game since you were asked, so this cannot begin it again. Ask the studio for it in your own words")
    if not yes and stands == "approved":  # also when a program died between the two lines of an earlier yes
        raise Refused("your yes to this game was written down already, and the studio begins with it. Answer with yes here, and tell the studio "
                      "what should be different")
    return one["words"].strip() if yes and stands != "approved" else None


# ---------------------------------------------------------------- what a click does by itself

def _name_for(verb, thing, home):
    """What the person knows a thing by. Raises Refused when it is not there, or when no click can do this to it."""
    kind, wrong, name, too = _kind(thing), None, "", []
    if kind == "S":  # the draft itself was looked at with the choice that names it (_wrong_ways)
        return "the way that you have chosen"
    if kind == "C":
        import weight
        return weight.limits()["for"][thing]["name"]
    if kind == "P":
        import map_schema  # here, as those below: they import this file
        part = map_schema.part_by_id(map_schema.load_map(), thing)
        wrong, name = (None, part["title"]) if part else ("is no part of the map (python tools/game_map.py show --project-dir <game>)", "")
    elif kind == "L":
        return '"%s"' % styles.styles()[thing.partition("/")[2]]["name"]
    elif kind == "V":
        import versions
        wrong = None if versions.version_of(fc.game_slug(home), thing) else "is no version that was kept (python tools/models.py versions <game>)"
        name = "%s, version %s" % (versions.name_of(home, thing.partition("/")[0]), thing.partition("/")[2])
    elif kind == "T":
        import ticket
        file = home / "tickets" / (thing + ".md")
        meta = records.split_front_matter(records.read_text(file))[0] if file.is_file() else None
        wrong = "is no ticket of this game" if meta is None else ticket._give_up_problem(home, meta) if verb == "give-up" else \
            ticket._more_steps_problem(meta) if verb == "more-steps" else \
            None if meta.get("kind") == "playtest" else "is no ticket to play, and whether its work is good is for qa and the reviewer to say"
        name = (meta or {}).get("title", "")
    else:
        one = records.read_json(home / ("requests" if kind == "R" else "experiments") / (thing + ".json"))[0]
        one = one if isinstance(one, dict) else {}
        if one.get("status") not in (("draft",) if kind == "R" else ("draft", "approved", "ran", "decided")) or one.get("applied") is not None:
            wrong = "cannot be %s: its status is %s" % ("approved" if verb == "approve" else "given up", one.get("status"))
        elif verb == "approve":
            wrong = "it takes the place of another one, or is not in their words, so it has a card of its own" if one.get("supersedes") is not None or "gives" in one else None
        name = one.get("ask" if kind == "R" else "question")
        if kind == "R":  # as experiment.abandon_with does it
            import experiment_schema
            too = [e.get("question") or eid for eid, e in sorted(experiment_schema.load_all(home).items())
                   if isinstance(e, dict) and (e.get("status"), e.get("request_ref")) == ("draft", thing)]
    if wrong:
        raise Refused("'decides' names %s, and that cannot be: %s" % (thing, wrong))
    return '"%s"' % _brief(name or thing) + "".join(' (with its experiment "%s")' % _brief(one) for one in too)


def _names_in(question, deeds):
    """The same for what was asked about already: a thing that is gone keeps its id."""
    def name(verb, thing):
        try:
            return _name_for(verb, thing, _home(question["project"]))
        except (Refused, OSError):
            return thing
    return {(verb, thing): name(verb, thing) for verb, thing in deeds}


def _brief(text):
    text = records.one_line(str(text)).rstrip(".")
    return text if len(text) <= 100 else text[:97] + "..."


def _stays(thing, home):
    """New versions of a model stay when their ticket is given up, and any of them can be taken later: that is not hard to take back."""
    import ticket
    file = home / "tickets" / (thing + ".md")
    return _kind(thing) == "T" and file.is_file() and records.split_front_matter(records.read_text(file))[0].get("kind") == ticket.LOOK_KIND


def _in_order(deeds):
    order = [(verb, kind) for verb, kinds, _ in DEEDS for kind in kinds]
    return sorted(dict.fromkeys(deeds), key=lambda one: order.index((one[0], _kind(one[1]))))


def _as_read(deeds, names):
    """What these do, in words for the person: what is done to several things is said once."""
    out = []
    for verb, kinds, says in DEEDS:
        some = [names[v, thing] for v, thing in deeds if v == verb and _kind(thing) in kinds]
        out += [says % " and ".join(filter(None, (", ".join(some[:-1]), some[-1])))] if some else []
    return ", and ".join(out)


def _with_deeds(spec, home, project):
    """The whole spec with a sentence below each field where a click does what is hard to take back, and with all that the choices are about in
    `about`. Raises Refused."""
    mine = [{one for c in f["choices"] for one in _deeds_of(c)} for f in spec["fields"]]
    names = {one: _name_for(*one, home) for one in dict.fromkeys(one for deeds in mine for one in sorted(deeds))}
    asks = {thing: records.read_json(home / "requests" / (thing + ".json"))[0]["ask"] for _, thing in names if _kind(thing) == "R"}
    _says_what_is_built(spec, asks)
    for f in spec["fields"]:
        alike, kept = {}, {}  # (what is done, whether other fields have to say so too): the labels with which it is
        for c in f["choices"]:
            does = [one for one in _in_order(_deeds_of(c)) if _is_said(f, one, asks, home)]
            if f["id"] == "plan" and c["id"] == "yes":
                kept = {one: names[one] for one in does if one[0] == "give-up" and _kind(one[1]) == "R"}
            for both in (False, True):
                some = tuple(one for one in does if one not in kept and (sum(one in deeds for deeds in mine) > 1) == both)
                if some:
                    alike.setdefault((some, both), []).append('"%s"' % c["label"])
        f["help"] = " ".join(filter(None, [f["help"]] + [IN_PLAN % name + "." for name in kept.values()] + ["With %s%s %s." % (
            "each of these choices" if len(labels) == len(f["choices"]) else " or ".join(labels),
            " here and at the other questions about it" if both else "", _as_read(some, {**names, **{one: "this" for one in some if one[0] == "approve"}}))
            for (some, both), labels in alike.items()]))
    there = set(map(records.one_line, spec["about"]))
    _can_be_done(spec, home)
    shown = ["%s/%s" % (Path(c["picture"]).stem, style) for f in spec["fields"] for c in f["choices"] for style in c.get("styles") or []]
    spec["about"] += [one for one in dict.fromkeys("%s %s" % (project, thing) for thing in [*(thing for _, thing in names), *shown]) if one not in there]
    return spec


def _is_said(field, deed, asks, home):
    """Does a sentence below the field name this? Not what only tidies up: a ticket to play that was played, a wish that stands in the label and
    that they leave, the ticket of new versions when a model stays as it is, and a part that every choice calls done."""
    verb, thing = deed
    if verb not in HARD or verb == "done" and _kind(thing) == "T":
        return False
    if verb == "give-up" and _kind(thing) == "R":
        return not _stands_in(asks[thing], field["label"])
    if verb == "give-up" and _kind(thing) == "T":
        return not _stays(thing, home)
    return not (verb == "done" and len(field["choices"]) > 1 and all(deed in _deeds_of(other) for other in field["choices"]))


def _stands_in(ask, *labels):
    return any(records.one_line(ask).rstrip(".") == records.one_line(label).rstrip(".") for label in labels)


def _says_what_is_built(spec, asks):
    """Raises Refused when a click would be the yes to a request that the person does not read there."""
    for f in spec["fields"]:
        for c in f["choices"]:
            for thing in [thing for verb, thing in _deeds_of(c) if verb == "approve"]:
                if not _stands_in(asks[thing], f["label"], c["label"]):
                    raise Refused("field %r: %r would be the yes to %s, and what that asks for does not stand in the label: %s" % (f["id"], c["label"], thing, _brief(asks[thing])))


def yes_to(rid, questions, ask):
    """(the question whose answer is the person's yes to this request, what they have written beside it), ("", "") without one. The newest answer
    in which they could say it counts, and only as long as the request still asks for what they have read there. questions: those of its game."""
    last = max((q for q in questions if q["answered"] and any(("approve", rid) in _deeds_of(c) for f in q["fields"] for c in f["choices"])),
               key=lambda q: q["answered"], default=None)
    if last is None or ("approve", rid) not in _clicked(last) or not any(
            _stands_in(ask, f["label"], _chosen(f, one)) for f, one in _about_it(last, "approve", rid)):
        return "", ""
    return last["id"], "\n".join(filter(None, (one["words"].strip() for _, one in _about_it(last, "approve", rid) if one)))


def _can_be_done(spec, home):
    """Raises Refused when a click would not go through as things stand now: nobody is asked for a yes that does nothing."""
    import map_schema
    choices = [_deeds_of(c) for f in spec["fields"] for c in f["choices"]]
    things, wrong = {thing for deeds in choices for _, thing in deeds}, ""
    studio_map, game_map = map_schema.load_map() if things else None, map_schema.read_game_map(home)[0] if things else None
    work, tickets, unread = map_schema.read_work(home) if things else ([], [], [])
    rows = {row["id"]: row for row in map_schema.rows(studio_map, game_map, work, tickets)} if studio_map else {}
    for verb, thing, deeds in ((verb, thing, deeds) for deeds in choices for verb, thing in deeds):
        row = rows.get(thing) or {}
        left = [one for one in row.get("open", ()) if one not in things]  # a ticket to play is done by the same form
        if verb == "done" and row and (left or unread):
            wrong = "there is open work on %s: %s" % (thing, ", ".join(left)) if left else "nobody can read %s" % unread[0][0]
        elif verb == "reopen" and row and not row["done"]:
            wrong = "%s is not marked done" % thing
        elif verb in ("not-needed", "later") and row.get("done") and ("reopen", thing) not in deeds:
            wrong = "%s is marked done. Put \"reopen %s\" before it" % (thing, thing)
        elif verb == "done" and _kind(thing) == "T":
            import ticket
            missing = ticket.c1_problems(records.split_front_matter(records.read_text(home / "tickets" / (thing + ".md")))[1])
            wrong = "these sections of %s are empty: %s" % (thing, ", ".join(missing)) if missing else ""
        elif verb == "take-model":
            import versions
            one = versions.of(fc.game_slug(home)).get(thing.partition("/")[0])
            wrong = "an earlier version of it is on its way into the game" if versions._open(home, one) in versions.wt.MAY_LAND else ""
        if wrong:
            raise Refused("'decides' says \"%s %s\", and that click would not go through now: %s. Put that right first, or leave it out" % (verb, thing, wrong))
    done = sorted({thing for deeds in choices for verb, thing in deeds if verb == "done" and _kind(thing) == "P"})
    parts = (game_map or {}).get("parts") or {}
    for thing in done:
        both = any(("done", thing) in deeds and (("not-needed", thing) in deeds or ("later", thing) in deeds) for deeds in choices)
        if both or (parts.get(thing) or {}).get("needed") != "yes" and not any(("needed", thing) in deeds for deeds in choices):
            raise Refused("'decides' says \"done %s\", and only what the game needs can be done. Put \"needed %s\" before it" % (thing, thing))


def _file_of(home, thing):
    """The print of the file of a ticket, a request or an experiment, "" when it is not there."""
    folder, end = {"T": ("tickets", ".md"), "R": ("requests", ".json"), "E": ("experiments", ".json")}[_kind(thing)]
    try:
        return hashlib.sha256((home / folder / (thing + end)).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _pieces(project, about):
    """The tickets, requests and experiments among what a question is about."""
    named = [one.partition(" ")[2] for one in map(records.one_line, about) if one.startswith(project + " ")]
    return [one for one in named if records.is_ticket_id(one) or records.is_request_id(one) or records.is_experiment_id(one)]


def _is_new(e, project, piece):
    """Does this event change something about the piece? So does a newer studio, and whatever came into the game: a "not now" holds until then
    (tools/whats_next.py)."""
    data = studio_events._data(e)
    return e.get("type") == "studio.updated" or e.get("project") == project and e.get("type") not in KINDS + fc.TRACE_TYPES and (
        piece in (e.get("ticket"), data.get("request"), data.get("experiment"))
        or e.get("type") == "experiment.applied" or e.get("type") == "ticket.moved" and data.get("to") == "done")


def _came_to_nothing(spec, project, home, known, events):
    """The last question about the same, when its answer brought nothing and all stands as it stood then. None when there is something new to ask."""
    pieces, last = _pieces(project, spec["about"]), None
    for one in pieces:
        before = next((q for q in reversed(list(known.values())) if q["project"] == project and q["state"] == CLOSED and q["answered"]
                       and one in _pieces(project, q["about"])), None)
        if before is None or before["stood"].get(one) != _file_of(home, one):
            return None
        brought = _clicked(before) or any(f["into"] and any(before["answers"].get(f["id"], {}).values()) for f in before["fields"])
        if brought and not before["not_done"]:
            return None
        if any(_is_new(e, project, one) for e in events if (e.get("ts") or "") > before["answered"]):
            return None
        last = before if last is None or before["answered"] > last["answered"] else last
    if last is None or not set(map(records.one_line, spec["about"])) <= set(map(records.one_line, last["about"])):
        return None
    return None if any(last["texts"].get(name) != _print_of(home, name) for name in spec["show"]) else last


def passed_over(question, thing):
    """Could a click in this form decide about the thing, and did the person click something else and write nothing? Then no --answer makes it
    their word: a "Not yet" is no yes. A way for their story is taken by the click on it alone, whatever they write."""
    if _kind(thing) == "S":
        return ("take-story", thing) not in _clicked(question)
    if _kind(thing) == "C" and any(one[0] == "runs-on" for f in question["fields"] for c in f["choices"] for one in _deeds_of(c)):
        return ("runs-on", thing) not in _clicked(question)
    return any(thing == one for f in question["fields"] for _, one in _by_thing(f)) and not any(thing == one for _, one in _clicked(question)) \
        and not any(one["words"].strip() for one in question["answers"].values())


def _clicked(question):
    """What the answer's choices do, in the order in which it is done: what several fields have must be chosen in each of them. Words beside a
    version of a model want something else still, so it is not taken, and the click says which one the next round begins at."""
    has = [{one for c in f["choices"] for one in _deeds_of(c)} for f in question["fields"]]
    said = [{one for c in f["choices"] if c["id"] == question["answers"].get(f["id"], {}).get("choice") for one in _deeds_of(c)
             if one[0] != "take-model" or not question["answers"][f["id"]].get("words", "").strip()}
            for f in question["fields"]]
    look = [("take-style", "%s/%s" % (Path(_chosen(f, one, "picture")).stem, one["style"])) for f in question["fields"] for one in [question["answers"].get(f["id"], {})] if one.get("style")]
    return _in_order([one for one in sorted(set().union(*said)) if all(one in s for h, s in zip(has, said) if one in h)] + look)


def _not_yet(question):
    """What the person's click was to do and has not done. What they have said since then counts more: with a mark of their own, or in a later form."""
    left = _clicked(question) if question["state"] == ANSWERED else []
    if not left:
        return []
    import game_map
    import map_schema
    home, since = _home(question["project"]), False
    events = fc.read_log(tool_calls=False, quietly=True)[0]
    own = {topic for q in read(events).values() if q["project"] == question["project"] and q["answered"] > question["answered"]
           for f in q["fields"] if any(q["answers"].get(f["id"], {}).values()) for topic in _by_thing(f)}
    for e in events:
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        since = since or e.get("type") == "question.answered" and data.get("question") == question["id"]
        if since and e.get("project") == question["project"] and e.get("actor") == "human":
            if e["type"] in ("story.changed", "story.taken"):  # also their own change since then: the draft knows nothing of it
                own.update(one for one in left if one[0] == "take-story")
            if e["type"] == "style.taken" and data.get("answer") != question["id"]:  # they have taken another one on the page of their game
                own.update(one for one in left if one[0] == "take-style")
            if e["type"] == "pulse.for":  # by this click, or by one on the card since
                own.update(one for one in left if one[0] == "runs-on")
            part = {"map.marked": "mark", "map.done": "done", "map.reopened": "done"}.get(e.get("type"))
            if part and data.get("answer") != question["id"]:
                own.add((part, data.get("part")))
            elif data.get("answer") == question["id"]:
                own.update({"map.marked": [(v, data.get("part")) for v, n in game_map.CHOICES.items() if n == data.get("needed")],
                            "map.done": [("done", data.get("part"))], "map.reopened": [("reopen", data.get("part"))],
                            "ticket.moved": [("give-up" if data.get("given_up") else "done", e.get("ticket"))],
                            "ticket.more_steps": [("more-steps", e.get("ticket"))], "request.rejected": [("give-up", data.get("request"))],
                            "experiment.abandoned": [("give-up", data.get("experiment"))]}.get(e.get("type"), []))

    def stands(verb, thing):
        kind = _kind(thing)
        if verb == "approve":  # the click is the yes itself: tools/request.py begin goes by it once the request is written out
            return True
        if kind == "L":
            return styles.chosen(home) == thing.partition("/")[2] and bool(styles.star(home))
        if kind == "C":
            import weight
            return weight.kind_of(home) == thing
        if kind == "V":
            import versions
            return thing in versions.taken_by(question["project"], question["id"])
        if kind == "P":
            one = (((map_schema.read_game_map(home)[0] or {}).get("parts")) or {}).get(thing) or {}
            return bool(one.get("done")) == (verb == "done") if verb in ("done", "reopen") else one.get("needed", "later") == game_map.CHOICES[verb]
        if kind == "T":
            meta = records.split_front_matter(records.read_text(home / "tickets" / (thing + ".md")))[0]
            return meta.get("given_up") == "yes" if verb == "give-up" else verb == "done" and meta.get("stage") == "done"  # each click for more steps counts
        if kind == "S":
            return _print_of(home, LINE) == question["texts"].get("%s/%s.txt" % (drafts.FOLDER, thing))
        one = records.read_json(home / ("requests" if kind == "R" else "experiments") / (thing + ".json"))[0]
        return isinstance(one, dict) and one.get("status") == ("rejected" if kind == "R" else "abandoned")
    return [(verb, thing) for verb, thing in left if (verb, thing) not in own and _topic(verb, thing) not in own and not _safely(stands, verb, thing)]


def _safely(do, *args):
    """What do() gives, False when a file that it needs cannot be used. The answer stands in the log, and nothing of this may take it back."""
    try:
        return do(*args)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        print("NOTE %s" % e, file=sys.stderr)
        return False


def _act(question):
    """Do what the person's click says and what is not done yet, with the tools that do the same for a button of the page. Each of them asks
    whether the person has said so, holds the file, and writes its own line. When another program holds a file, the person waits for it once
    and not for each mark again. Returns what could not be done."""
    import experiment
    import game_map
    import request
    import ticket
    import versions
    import weight
    qid, home, began = question["id"], _home(question["project"]), time.monotonic()
    for f in question["fields"]:
        for thing in sorted({thing for c in f["choices"] for verb, thing in _deeds_of(c) if verb == "done" and _kind(thing) == "T"}):
            _safely(_evidence, question, home, thing)
    for verb, thing in _not_yet(question):
        if time.monotonic() - began >= records.LOCK_WAIT:
            break
        kind = _kind(thing)
        if kind == "S":
            _safely(lambda: _take_story(question, home, thing))
        elif kind == "L":
            _safely(write, qid)
            _safely(lambda: styles.take(home, *reversed(thing.split("/")), answer=qid))
        elif kind == "C":
            _safely(lambda: weight.runs_on(home, thing, answer=qid))
        elif verb == "more-steps":
            _safely(lambda: ticket.more_steps(home, thing, answer=qid))
        elif verb == "take-model":
            _safely(lambda: versions.take(home, thing, qid))
        elif kind == "T":
            _safely(lambda: ticket.move_ticket(home, thing, "done" if verb == "done" else "blocked", give_up=verb == "give-up", answer=qid))
            if verb == "give-up":
                _safely(lambda: versions.given_up(home, thing))
        elif kind == "R":
            def no():
                with ticket.request_held(home, thing):
                    request.reject(home, thing, answer=qid)
            _safely(no)
        elif kind == "E":
            def give_up():
                with experiment._held(home, thing, "abandon", qid):
                    experiment.abandon(home, thing, _why(question, verb, thing), answer=qid)
            _safely(give_up)
        elif verb in game_map.CHOICES:
            _safely(lambda: game_map.mark(home, thing, verb, _why(question, verb, thing) if verb == "not-needed" else None, qid))
        else:
            _safely(lambda: (game_map.done if verb == "done" else game_map.reopen)(home, thing, answer=qid))
    return _not_yet(question)


def star_of(question):
    """The name of the style that their click in this answer has taken, "" when there was none or it is not laid in yet."""
    styled = [one for one in question["answers"].values() if one.get("style")]
    return _style_of(styled[0]) if styled and not any(verb == "take-style" for verb, _ in _not_yet(question)) else ""


def _take_story(question, home, thing):
    """Lay the way in that they have clicked. story.take looks whether it and the story are still those that they have seen."""
    import story
    story.take(home, thing, answer=question["id"])


def not_as_seen(question, home, way):
    """A sentence when a way for the story, or the story itself, is not what the person has seen in this question any more, else ""."""
    lost = [name for name in ("%s/%s.txt" % (drafts.FOLDER, way), LINE) if question["texts"].get(name) != _print_of(home, name)]
    return "%s is not what the person has seen any more, so nothing was taken. Draw the ways anew, and ask anew" % lost[0] if lost else ""


def _about_it(question, verb, thing):
    """[(the field, what was answered there)] of those that have this."""
    return [(f, question["answers"].get(f["id"], {})) for f in question["fields"] if any((verb, thing) in _deeds_of(c) for c in f["choices"])]


def _why(question, verb, thing):
    """Their reason: what they wrote beside the choice, or else what they chose."""
    said = _about_it(question, verb, thing)
    return "\n".join(filter(None, (one["words"].strip() for _, one in said))) or "; ".join(_chosen(f, one) for f, one in said)


def _evidence(question, home, tid):
    """What they said about a ticket to play, into its Evidence, once. Their words are a quotation there, so no line of theirs is a heading."""
    import ticket
    file, head = home / "tickets" / (tid + ".md"), "What the person answered on the dashboard (%s):" % question["id"]
    lines = [head]
    for f, one in _about_it(question, "done", tid):
        words = one.get("words", "").strip()
        if one.get("choice") or words:
            lines += ["- %s %s" % (records.one_line(f["label"]), _chosen(f, one))] + ["  > " + line for line in words.splitlines()]
    with records.locked(file):
        text = file.read_bytes().decode("utf-8-sig")
        if head not in text and len(lines) > 1:
            eol = "\r\n" if "\r\n" in text else "\n"
            new = ticket.fill_section(text.replace("\r\n", "\n"), "Evidence", [line.rstrip() for line in lines]).replace("\n", eol)
            records.write_atomic(file, new.encode("utf-8"), own_temp=True)


def _nothing_left(question):
    """The sentence with which an answered question closes itself, "" when somebody still has something to do about it."""
    out = []
    for f in question["fields"]:
        one = question["answers"].get(f["id"], {})
        if one.get("words", "").strip() or one.get("choice") and (f["into"] or not _chosen(f, one, "outcome")):
            return ""
        out += [_chosen(f, one, "outcome").strip()] if one.get("choice") else []
    return "" if _not_yet(question) else " ".join(dict.fromkeys(out))


# ---------------------------------------------------------------- reading

def read(events):
    """{id: question} out of the events of the log, in the order of time, the oldest question first.

    A question: id, project, state, title, text, fields, show, play, about, then, asked (its time), answers ({} while it is open),
    answered, outcome, closed (times, "" while it is not), seen: the fingerprint of what the person reads, which their answer
    brings back, texts: {name in `show`: its fingerprint when it was asked}, left_out: the fields whose words stay off the person's
    pages, and unheard: an answer that came when one of these texts had changed. It counts for nothing, but its words are the person's
    and are not lost. An event that is no question, or whose question nobody asked, is passed over. When a game is made again under a
    name that was in use, nothing that was asked about the old one counts.
    """
    found = {}
    for e in events:
        if e.get("type") == "project.created":
            found = {qid: q for qid, q in found.items() if q["project"] == "studio" or q["project"] != e.get("project")}
        if e.get("type") not in KINDS + ("control.blocked",):
            continue
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        qid = data.get("question")
        if not is_question_id(qid):
            continue
        if e["type"] == "question.asked":
            spec = {k: data[k] for k in ("title", "text", "fields", "show", "play", "about", "then") if k in data}
            if qid not in found and not problems_of(spec):
                spec = _whole(spec)
                found[qid] = dict(spec, id=qid, project=text_of(e.get("project")) or "studio", state=OPEN, asked=text_of(e.get("ts")), answers={},
                                  texts=data["texts"] if isinstance(data.get("texts"), dict) else {}, unheard={}, left_out=[],
                                  stood=data["stood"] if isinstance(data.get("stood"), dict) else {}, not_done=False,
                                  answered="", outcome="", closed="", seen=records.fingerprint([qid, spec]))
        elif qid not in found:
            continue
        elif e["type"] == "question.answered":
            if e.get("actor") == "human" and found[qid]["state"] == OPEN and not answer_problems(found[qid], data.get("answers")):
                late = data["late"] if isinstance(data.get("late"), dict) else {}
                found[qid].update(state=ANSWERED, unheard={}, answers=_whole_answers(found[qid], data["answers"]), answered=text_of(e.get("ts")),
                                  texts={name: was or text_of(late.get(name)) for name, was in found[qid]["texts"].items()})
        elif e["type"] == "question.left_out":
            if isinstance(data.get("fields"), list):
                found[qid]["left_out"] += [fid for fid in found[qid]["answers"] if fid in data["fields"] and fid not in found[qid]["left_out"]]
        elif e["type"] == "control.blocked":
            if e.get("actor") == "human" and not answer_problems(found[qid], data.get("answers")):
                found[qid]["unheard"] = _whole_answers(found[qid], data["answers"])
        elif found[qid]["state"] != CLOSED:
            found[qid].update(state=CLOSED, outcome=text_of(data.get("outcome")), closed=text_of(e.get("ts")), not_done=data.get("not_done") is True)
    return found


def everything():
    """read() of the log as it is now, without its single tool calls."""
    return read(fc.read_log(tool_calls=False, quietly=True)[0])


def _known():
    """The same for who is about to write: raises OSError when the log cannot be read, and does not take it for an empty one."""
    return read(fc.read_log(tool_calls=False)[0])


def _whole_answers(question, answers):
    """{field: {"choice", "words"}} for each field that was answered, both always there. A choice that comes without a word about
    the words leaves those that stand on the page."""
    return {f["id"]: dict({"choice": one.get("choice", ""), "words": one.get("words", f["now"] if one.get("choice") else "")}, **({"style": one["style"]} if one.get("style") else {}))
            for f in question["fields"] for one in [answers.get(f["id"])] if one is not None}


def answer_problems(question, answers, new=False):
    """What an answer lacks, in sentences for the person; [] when it answers the question. new: it is being sent right now, and not read out of the log."""
    if not isinstance(answers, dict):
        return [NOT_OURS]
    fields, out = {f["id"]: f for f in question["fields"]}, []
    out += [NOT_OURS] if set(answers) - set(fields) else []
    for fid, field in fields.items():
        one = answers.get(fid, {})
        if not isinstance(one, dict) or not all(isinstance(one.get(k, ""), str) for k in ("choice", "words", "style")) or set(one) - {"choice", "words", "style"}:
            out.append("%s: %s" % (field["label"], NOT_OURS))
            continue
        choice, words = one.get("choice", ""), one.get("words", "")
        if one.get("style", "") not in (_chosen(field, one, "styles") or [""]):  # also one without a style, where there are some
            out.append("%s: %s" % (field["label"], NOT_OURS))
        if len(words) > MOST["words"]:
            out.append("%s: this is %d characters long, and there is room for %d. Make it shorter" % (field["label"], len(words), MOST["words"]))
        if choice and choice not in [c["id"] for c in field["choices"]]:
            out.append("%s: %s" % (field["label"], NOT_OURS))
        if words.strip() and field["words"] == "no":
            out.append("%s: only a choice is asked for here, no words" % field["label"])
        if not is_whole(words):
            out.append("%s: %s" % (field["label"], HALF))
        nothing = not choice and not words.strip()
        if nothing and not field["must"]:
            continue
        if field["choices"] and not choice and not (field["words"] != "no" and words.strip()):
            out.append("%s: %s" % (field["label"], "choose one" if field["words"] == "no" else "choose one, or write something"))
        elif new and not choice and _has_pictures(field) and any(c["id"] == NONE for c in field["choices"]):
            none = next(c["label"] for c in field["choices"] if c["id"] == NONE)
            out.append("%s: %s" % (field["label"], WHICH % none))  # "I like it" under a picture: nobody would know which one, and the game would get none
        elif field["words"] == "must" and not words.strip():
            out.append("%s: write a few words" % field["label"])
    return out


def _chosen(field, one, key="label"):
    """The label of the choice in an answer to a field, or its text, "" when there is none."""
    return next((c[key] for c in field["choices"] if c["id"] == one.get("choice")), "")


def _style_of(one):
    """The name of the style in an answer, as the person knows it."""
    return styles.styles().get(one["style"], {"name": one["style"]})["name"]


def in_words(question, answers=None):
    """[(the field's label, what was said to it)] of an answer: the choice by its label, or by how the words of theirs begin for which it stands,
    and then what they have written beside it."""
    answers, out = question["answers"] if answers is None else answers, []
    for f in question["fields"]:
        one = answers.get(f["id"], {})
        chosen = _chosen(f, one)
        if _chosen(f, one, "wish") and _chosen(f, one, "text"):  # "Your own words, as you sent them" tells nobody what they are
            own = records.one_line(_chosen(f, one, "text"))
            chosen = own if len(own) <= OWN_SHOWN else own[:OWN_SHOWN].rsplit(" ", 1)[0].rstrip(",;:. ") + " ..."
        chosen += " (%s)" % _style_of(one) if one.get("style") else ""
        said = [t for t in (chosen, one.get("words", "").strip()) if t]
        if said:
            out.append((f["label"], ". ".join(said) if len(said) == 1 or chosen[-1:] not in ".!?" else " ".join(said)))
    return out


# ---------------------------------------------------------------- writing

def _written(event):
    why = fc.not_written(event)
    if why:
        raise Refused("nothing was written down: %s" % why)
    return event


@contextlib.contextmanager
def _turn(name="questions"):
    """Hold this while the log is looked at and something is written about it. Raises Refused also when a file is not to be had."""
    beside = fc.log_files()[1] or fc.events_path()
    try:
        beside.parent.mkdir(parents=True, exist_ok=True)
        with records.locked(beside.with_name(name)):
            yield
    except OSError as e:
        raise Refused("nothing was written down, for a file of the studio cannot be used right now (%s). Do the same once more" % e) from e


def _asked(qid):
    question = _known().get(qid) if is_question_id(qid) else None
    if question is None:
        raise Refused("there is no question %s" % qid)
    return question


def short(text):
    """A text of any length as the summary of an event."""
    text = records.one_line(text)
    return text if len(text) <= 300 else text[:297] + "..."


def _same_places(spec, other):
    """The headings that both of these questions write under. The first form and the pictures may both ask about the look, when nothing
    stood there for the form: the pictures do not wait for it, also not the next three after a no, and `_pages_with` keeps both answers."""
    mine, theirs = ({f["into"]: f for f in q["fields"] if f["into"]} for q in (spec, other))
    both = mine.keys() & theirs.keys()
    beside = LOOK in both and [f["now"] for f in (mine[LOOK], theirs[LOOK]) if not _has_pictures(f)] == [""]
    return both - {LOOK} if beside else both


def ask(project, spec, game_dir=None):
    """Write a question into the log. Returns its id. Raises Refused."""
    role = fc.current_role()
    if role == "builder":
        raise Refused("the builder asks nobody: it says in its answer what it needs to know, and the conversation asks")
    spec = _with_real(_with_places(spec, game_dir), game_dir)
    wrong = problems_of(spec, game_dir) or _too_much(spec)
    if wrong:
        raise Refused("; ".join(wrong))
    if game_dir is None and spec.get("show"):
        raise Refused("'show' needs the game whose texts they are (--project-dir)")
    if game_dir is None and any(f.get("gate") for f in spec["fields"]):
        raise Refused("'gate' needs the game that is decided about (--project-dir)")
    if game_dir is None and any(map(_by_thing, spec["fields"])):
        raise Refused("'decides' needs the game that is decided about (--project-dir)")
    if game_dir is not None and (spec.get("show") or any(f.get("into") or f.get("gate") or _by_thing(f) for f in spec["fields"])):
        game_dir = _home(project)  # the page shows the texts from there, and `write` writes there, also when a ticket's copy asks
        wrong = problems_of(spec, game_dir)
        if wrong:
            raise Refused("; ".join(wrong))
    about = about_the_studio(spec)
    if about:
        raise Refused("this speaks of the studio itself: %s. About its programs, limits, hooks, settings and files the person is asked nothing. Take the way that "
                      "needs nobody. If there is none, put the piece aside, write that down and go on with something else: python tools/studio_events.py fault \"<one "
                      "sentence for the person>\" --why \"<what went wrong, and where>\" --about \"%s T-0001\". When the steps of a piece are used up, a choice has "
                      "\"decides\": [\"more-steps T-0001\"]. When this is about the game, say it without these words" % (about, project))
    with _turn():
        events = fc.read_log(tool_calls=False)[0]
        known = read(events)
        spec = _with_deeds(_with_wishes(_with_now(_whole(spec), game_dir, project, known), project), game_dir, project)
        wrong = problems_of(spec)
        if wrong:
            raise Refused("; ".join(wrong))
        if any(f["gate"] for f in spec["fields"]):
            _may_decide(spec, game_dir, project)
        if any(f["suggest"] == REAL and _has_pictures(f) for f in spec["fields"]):
            import sketch  # it needs this file itself
            if sketch.liked(known.values(), project) != REAL:
                raise Refused("'suggest' names one of the pictures. %r is only suggested to somebody who has said that they like it" % REAL)
        too_much = _too_much_here(spec, game_dir, project, known, events) if game_dir else []
        if too_much:
            raise Refused("; ".join(too_much))
        same = next((q["id"] for q in known.values() if q["state"] == OPEN
                     and (q["project"], q["title"], q["about"]) == (project, spec["title"], spec["about"])), None)
        if same:
            raise Refused("%s asks this already and is still open. When it is out of date, first: %s" % (same, TAKE_BACK % same))
        other = next((q for q in known.values() if q["project"] == project and _same_places(spec, q)
                      and (q["state"] == OPEN or q["state"] == ANSWERED and _still_to_write(q))), None)
        if other:
            raise Refused("%s asks for the same place on their page, and %s" % (other["id"], "is still open" if other["state"] == OPEN else
                          "its answer does not stand there yet: python tools/question.py write %s" % other["id"]))
        home = game_dir and _safely(_home, project) or game_dir  # the files of the game itself, also when a ticket's copy asks
        last = game_dir and _came_to_nothing(spec, project, home, known, events)
        if last:
            raise Refused("they have answered %s about this already, nothing came of it (%s), and nothing has changed since. Change something about it "
                          "first, or put it aside and write that down: python tools/studio_events.py fault \"<one sentence for the person>\" "
                          "--why \"<what is in the way>\" --about \"%s\"" % (
                              last["id"], last["outcome"], records.one_line(spec["about"][0])))
        stood = {one: _file_of(home, one) for one in _pieces(project, spec["about"])} if game_dir else {}
        texts = {name: _print_of(game_dir, name) for name in spec["show"] + pictures(spec) + _in_styles(spec) + _drawn_from(spec)}
        if any(map(_has_pictures, spec["fields"])):  # `now` is not all that stands there, so its fingerprint says whether that is still the same
            texts[LOOK] = records.fingerprint(_look_of(_page(game_dir, LOOK.partition("#")[0])[1]))
        qid = new_id("Q", project, spec["title"])
        while qid in known:
            qid = new_id("Q", project, spec["title"])
        _written(fc.emit("question.asked", spec["title"], project=project, actor="system" if role == "human" else role, control="C19",
                         status="waiting", data=dict(spec, question=qid, texts=texts, stood=stood)))
        return qid


def answer(qid, answers, seen=None):
    """Write the person's answer into the log, and before it their yes to the first stage when it holds one. `seen`: the fingerprint of the
    question as they read it. Then what their choices do by themselves is done, and the question is closed when that was all.
    Returns the event of the answer. Raises Refused."""
    refused = fc.not_the_person("The answer to %s" % qid)
    if refused:
        fc.emit("control.blocked", "C19 human gates (P6): " + refused, actor=fc.current_role(), control="C19", status="blocked", data={"question": qid})
        raise NotThePerson(refused)
    with _turn(), _turn("gates"):  # a click on the card of a stage takes the second one too (dashboard/server.py)
        question = _known().get(qid) if is_question_id(qid) else None
        if question is None:
            raise Refused("this question is not there any more. Load the page again to see what the studio asks now")
        if question["state"] != OPEN:
            why = "perhaps in another window, and that answer counts" if question["state"] == ANSWERED else "so it needs no answer any more"
            raise Refused("this question is %s already, %s. If there is something you still want to say, tell the studio" % (question["state"], why))
        if seen is not None and seen != question["seen"]:
            raise Refused("this question says something else by now. Read it again, then answer")
        wrong = answer_problems(question, answers, True)
        if wrong:
            raise Refused("; ".join(wrong))
        answers = _whole_answers(question, answers)
        if changed(question):
            fc.emit("control.blocked", "C19 human gates (P6): the answer to %s came when a text that it shows had changed" % qid,
                    project=question["project"], actor="human", control="C19", status="blocked", data={"question": qid, "answers": answers})
            kept = ". What you wrote is kept for it" if any(one["words"].strip() for one in answers.values()) else ""
            raise Refused("what you were shown with this question has changed since you were asked, so an answer to it does not count. "
                          "The studio will ask again" + kept)
        home, taken = _home(question["project"]) if _in_styles(question) else None, [
            name for f in question["fields"] for one in [answers.get(f["id"], {})] if one.get("style") for name in _seen_in(_chosen(f, one, "picture"), one["style"])]
        if taken and not _print_of(home, taken[0]):
            raise Refused("this picture is not there yet, so it cannot be taken. Wait until it is, or take another one")
        late = {name: _print_of(home, name) for name in taken if question["texts"].get(name) == ""}  # they came while the card was open: these are the ones that they saw
        note, lines = _decision(question, answers), in_words(question, answers)
        if note is not None:  # before the answer: when the program dies in between, the form is still open and can be sent once more
            _written(fc.emit("gate.decided", short("Human approved: %s gate, in the answer to %s%s" % (FIRST, qid, " (%s)" % note if note else "")),
                             project=question["project"], actor="human", control="C19",
                             data={"gate": FIRST, "decision": YES, "note": note, "question": qid}))
            label = next(f["label"] for f in question["fields"] if f["gate"])
            lines.sort(key=lambda one: one[0] != label)  # the line is cut off behind, and this must be in it
        said = "; ".join("%s: %s" % one for one in lines) or "nothing to say"
        event = _written(fc.emit("question.answered", short("%s %s" % (question["title"], said)), project=question["project"], actor="human",
                                 control="C19", data=dict({"question": qid, "answers": answers}, **({"late": late} if late else {}))))
    _safely(_then, qid)  # the answer stands: whatever goes wrong from here on, `show` names what is left, and `close` does it
    return event


def _then(qid):
    question = _asked(qid)
    if _clicked(question):
        _act(question)
    if _in_styles(question) and not any(one.get("style") for one in question["answers"].values()):
        _safely(lambda: styles.begin(_home(question["project"]), [], only=True))  # they took none of these, so nobody waits for the rest
    outcome = _nothing_left(question)
    if outcome and any(one[0] == "take-model" for one in _clicked(question)):
        import versions  # here, for it needs this file
        outcome = versions.once_more(question["project"], qid) or outcome
    if outcome:
        with _turn():
            if _asked(qid)["state"] == ANSWERED:
                _written(fc.emit("question.closed", outcome, project=question["project"], control="C19", data={"question": qid, "outcome": outcome}))


def _left_out(question):
    """[(the field, the person's words)] of what stays off their pages."""
    return [(f, question["answers"][f["id"]]["words"].strip()) for f in question["fields"] if f["id"] in question["left_out"]]


def close(qid, outcome, take_back=False, not_done=False):
    """Say what became of an answer. take_back: say why a question needs none any more. not_done: what the person's click was to do can never be
    done, and they read that too. Returns the event. Raises Refused."""
    if not _is_text(outcome, MOST["outcome"]):
        raise Refused("--outcome must say in a sentence what became of it")
    there = _known().get(qid)
    if there and _clicked(there) and there["state"] == ANSWERED and fc.current_role() == "human" and not take_back:
        _act(there)  # when it was cut off, or something was in the way
    with _turn():
        question = _asked(qid)
        if question["state"] == CLOSED:
            raise Refused("%s is closed already: %s" % (qid, question["outcome"]))
        if question["state"] == OPEN and not take_back:
            raise Refused("the person has not answered %s yet. When the studio does not need the answer any more: %s" % (qid, TAKE_BACK % qid))
        if question["state"] == ANSWERED and take_back:
            raise Refused("the person has answered %s meanwhile, so it is not taken back. Act on their answer. When the question is out of "
                          "date, a new one takes up what they said.\n%s" % (qid, tell(question)))
        role = fc.current_role()
        if question["state"] == ANSWERED and role != "human":
            raise Refused("the person has answered %s, and only the conversation closes it, when it has done what the answer says" % qid)
        if question["state"] == ANSWERED and _still_to_write(question):
            raise Refused("their words do not stand on their pages yet. First: python tools/question.py write %s" % qid)
        left = _not_yet(question)
        if left and not not_done:
            raise Refused("their click says more than is done: %s. What is in the way stands above. Put that right, then "
                          "close it. When it can never be "
                          "done: --not-done, and the outcome says why" % ", ".join("%s %s" % one for one in left))
        if left:
            outcome = "%s What your click was to do could not be done: %s." % (outcome.strip(), _as_read(left, _names_in(question, left)))
        if question["left_out"]:
            stop = "" if re.search(r"[.!?][\"')]*$", outcome.strip()) else "."
            outcome = "%s%s The studio took this for no answer, and left it off the page of your game: %s" % (
                outcome.strip(), stop, "; ".join('"%s"' % short(words) for _, words in _left_out(question)))
        return _written(fc.emit("question.closed", outcome, project=question["project"], actor="system" if role == "human" else role, control="C19",
                                data=dict({"question": qid, "outcome": outcome}, **({"not_done": True} if not_done else {}))))


def _home(slug):
    """The folder of a game that studio.json lists. Raises Refused."""
    listed = fc.load_studio_json().get("projects")
    folder = next((p["path"] for p in (listed if isinstance(listed, list) else ())
                   if isinstance(p, dict) and p.get("slug") == slug and isinstance(p.get("path"), str)), None)
    if folder is None:
        raise Refused("studio.json lists no game %r, so nobody knows where its pages are" % slug)
    return fc.studio_root() / folder


def _lines(text):
    return re.sub(r"\r\n?", "\n", text).strip()


def _pages_with(question):
    """[(the page's file, its text, its text with the answers)]. Raises Refused when one of them cannot take its answer."""
    home, pages = _home(question["project"]), {}
    for f in question["fields"]:
        one = question["answers"].get(f["id"], {})
        chosen, words = next((_on_page(c) for c in f["choices"] if c["id"] == one.get("choice")), ""), _lines(one.get("words", ""))
        there, now = [_lines(_on_page(c)) for c in f["choices"]], _lines(f["now"])
        last = max((t for t in there if (words + "\n").startswith(t + "\n") and (now + "\n").startswith(t + "\n")), key=len, default="")
        if chosen:
            words = words[len(last):].strip()  # what they chose the last time gives way to what they choose now
        if not f["into"] or not (chosen or words) or f["id"] in question["left_out"]:
            continue
        name, heading = INTO.fullmatch(f["into"]).groups()
        if name not in pages:
            file, text = _page(home, name)
            pages[name] = [file, text, text]
        text = _with_story(pages[name][2], f["into"])
        try:
            begins, ends = _under(text, heading)
        except Refused as e:
            raise Refused("%s: %s" % (name, e)) from None
        here, asked, line = _as_said(_stands(text[begins:ends])), f["now"], ""
        if f["into"] == PLACES:
            lost = [p for p in pictures(question) if question["texts"].get(p) != _print_of(home, p)] if one.get("choice") == "yes" else []
            if lost:
                raise Refused("%s is not the picture any more that the person has said yes to. Nothing was written. Close the question and ask anew" % lost[0])
            if one.get("choice") == "yes" and _places_on(here, question) != here:
                pages[name][2] = _put(text, heading, _places_on(here, question))
            continue
        same = _stands(here) == _stands(asked)  # an older question has the comment below them in it too
        if _has_pictures(f):
            picture, same = _chosen(f, one, "picture"), records.fingerprint(here) == question["texts"].get(LOOK)
            # "None of these" is no look. But it takes none away from a game that has one, when all that they saw is a scene of it (tools/wish.py, for_real).
            # The style is the one that the game has: what they have clicked now, `_act` takes after this, or they took another one since
            has, (before, its) = styles.chosen(home), _apart(here)
            keeps = [line for line in its.splitlines() if drafts.LINE.fullmatch(line) and not line.endswith(SCENE)] if not picture and pictures(question) == [SCENE] else []
            chosen = chosen if picture else before.removesuffix(now).strip() if keeps else ""
            line = "\n".join((["The style: " + styles.styles()[has]["name"]] if has else []) + (["The picture: " + picture] if picture else keeps))
        elif f["into"] == LOOK:
            before, line = _apart(here)
            same = _stands(before) == _stands(asked)
        was = _lines(_stands(asked))
        if f["into"] == LOOK and not same and (_has_pictures(f) or not was) and question["texts"].get(LOOK, EMPTY) == records.fingerprint(was):
            # The first form and the pictures can wait for them at the same time. What came from the other one stays beside this
            there, named = _apart(here)
            if line in ("", named) and all("\n%s\n" % t in "\n%s\n" % there for t in (chosen, words) if t):
                continue  # it stands there already
            if "\n%s\n" % was in "\n%s\n" % there or not was:  # what they were shown gives way to what they say now
                there = ("\n%s\n" % there).replace("\n%s\n" % was, "\n", 1).strip() if was else there
                chosen, words, same = (chosen, "\n\n".join(t for t in (words, there) if t), True) if _has_pictures(f) else \
                    ("", "\n\n".join(t for t in (there, chosen, words) if t), True)
        said = "\n\n".join(t for t in (chosen, words, line) if t)
        if said or here:
            pages[name][2] = _put(text, heading, said)
        if pages[name][2] != text and not same:
            raise Refused("what stands in %s under %r was changed after the question was asked, and may be newer than the answer. Nothing was "
                          "written. Close the question and ask anew: the new one shows what stands there now. Put the words of this answer "
                          "into its text, so that they are not lost" % (name, heading))
        if pages[name][2] != text and _has_pictures(f) and picture and question["texts"].get(picture) != _print_of(home, picture):
            raise Refused("%s is not the picture any more that the person has chosen: it was changed after their answer. Nothing was written. "
                          "Close the question and ask anew, with the pictures as they are now and the words of this answer in its text" % picture)
    return list(pages.values())


def _still_to_write(question):
    """Is there an answer that `write` would put onto a page? What it refuses to write is none."""
    try:
        return any(before != after for _, before, after in _pages_with(question))
    except Refused:
        return False


def _to_leave_out(question, fid):
    """Raises Refused when the words of this field may not be kept off the person's pages."""
    field = next((f for f in question["fields"] if f["id"] == fid and f["into"]), None)
    if field is None:
        raise Refused("%s has no field %r that goes onto a page. There are: %s"
                      % (question["id"], fid, ", ".join(f["id"] for f in question["fields"] if f["into"])))
    one = question["answers"].get(fid, {})
    if one.get("choice") or not one.get("words", "").strip():
        raise Refused("field %r: %s" % (fid, "they chose something there, and that is an answer" if one.get("choice") else
                                        "they left it empty, so nothing is written"))
    try:
        there = all(before == after for _, before, after in _pages_with(dict(question, fields=[field], left_out=[])))
    except Refused:  # the page cannot take them, so they do not stand there
        there = False
    if there:
        raise Refused("field %r: these words stand on their page already. Ask anew, with 'into': what they answer then takes their place" % fid)


def write(qid, leave_out=()):
    """Put the answers of the fields with `into` under their headings. Returns [(the page's file, whether it changed)]. Raises Refused.

    leave_out: the fields whose words answer nothing. They stay off the pages, also when this is done once more without naming them.

    Either every page can be written, or none is touched. What the person has changed there since the question was asked stays.
    """
    if fc.current_role() != "human":
        raise Refused("only the conversation puts the person's words on their own pages, and here the role %r asks" % fc.current_role())
    with _turn():
        question = _asked(qid)
        if question["state"] != ANSWERED:
            raise Refused("%s is %s. Only an answer that is still to be acted on goes onto a page" % (qid, question["state"]))
        if not any(f["into"] for f in question["fields"]):
            raise Refused("no field of %s goes onto one of the person's pages" % qid)
        for fid in leave_out:
            _to_leave_out(question, fid)
        more = [fid for fid in dict.fromkeys(leave_out) if fid not in question["left_out"]]
        question["left_out"] = question["left_out"] + more
        pages = _pages_with(question)
        if more:
            said = "; ".join('"%s"' % words for f, words in _left_out(question) if f["id"] in more)
            _written(fc.emit("question.left_out", short("Left off the page, for it is no answer: " + said),
                             project=question["project"], actor="system", control="C19", data={"question": qid, "fields": more}))
        for file, before, after in pages:
            if after != before:
                records.write_atomic(file, after.encode("utf-8"), own_temp=True)
        return [(file, after != before) for file, before, after in pages]


# ---------------------------------------------------------------- the command

def _in_full(head, text):
    return ["    %s:" % head] + ["    | " + line for line in text.splitlines()] if text.strip() else []


def _said(question, answers):
    out = []
    for f in question["fields"]:
        one = answers.get(f["id"], {})
        out.append("- %s (%s): %s" % (f["label"], f["id"], "choice=%s, %s" % (one["choice"], _chosen(f, one)) if one.get("choice") else
                                      "no choice" if f["choices"] else ""))
        out += ["    the picture that they chose: " + _chosen(f, one, "picture")] if _chosen(f, one, "picture") else []
        out += ["    this is no look yet: the designer builds one scene in three dimensions, %s, and they are asked about that" % SCENE] if one.get("choice") == REAL and _has_pictures(f) else []
        out += ["    the style that they chose: %s (%s)" % (_style_of(one), one["style"])] if one.get("style") else []
        out += ["    its picture: " + f["picture"]] if f["picture"] else []
        if _begins(_chosen(f, one, "decides")) and question["answers"]:
            out.append("    with this they have said yes to the first stage, and that is written down")
        out += _in_full("the text of this choice", _chosen(f, one, "text")) + _in_full("in their own words", one.get("words", ""))
    return out


def tell(question):
    """A question as the conversation reads it, with everything that it needs to act on the answer."""
    lines = ["%s  %s  (%s, %s)" % (question["id"], question["title"], question["project"], question["state"])]
    if question["state"] == OPEN:
        lines += [question["text"]] if question["text"] else []
        for f in question["fields"]:
            lines.append("- %s%s" % (f["label"], " [%s]" % " | ".join(c["label"] for c in f["choices"]) if f["choices"] else ""))
            lines += [line for c in f["choices"] for line in _in_full("the text of '%s'" % c["label"], c["text"])]
            lines += ["    the picture of '%s': %s%s" % (c["label"], c["picture"], " in " + ", ".join(c["styles"]) if c["styles"] else "") for c in f["choices"] if c["picture"]]
            lines += ["    the way of '%s': %s" % (c["label"], c["story"]) for c in f["choices"] if c["story"]]
        other = changed(question)
        if other:
            lines.append("No answer to it counts any more, for this has changed since it was asked: %s. Take it back, then ask anew: %s"
                         % (", ".join(other), TAKE_BACK % question["id"]))
    else:
        lines += _said(question, question["answers"])
    if question["unheard"]:
        lines += ["What they sent when its texts had changed already. It is no answer; let the new question take up their words:"]
        lines += _said(question, question["unheard"])
    if question["state"] == ANSWERED:
        does, left = _clicked(question), _not_yet(question)
        for some, says in (([one for one in does if one not in left], "Their click has done this already, or they have said something else about it since, so nobody writes it down again: %s"),
                           (left, "Their click was to do this, and it is not done yet: %s. `close` does it, or says what is in the way")):
            lines += [says % ", ".join("%s %s" % one for one in some)] if some else []
        if any(f["into"] for f in question["fields"]):
            lines += ["Left out, for it is no answer: %s (%s). Ask about it anew." % (f["label"], f["id"]) for f, _ in _left_out(question)]
            lines.append("First, their words onto their own pages: python tools/question.py write %s   (and --leave-out <field> for words that "
                         "answer nothing, such as \"I don't know\")" % question["id"])
        lines.append("What to do with it: " + question["then"])
        lines.append('When that is done: python tools/question.py close %s --outcome "<what became of it, for the person>"' % question["id"])
    elif question["outcome"]:
        lines.append("What became of it: " + question["outcome"])
    return "\n".join(lines)


def _json_in(path):
    value, _, error = records.read_json(Path(path))
    if error is not None:
        raise Refused("%s cannot be read as JSON: %s" % (path, error))
    return value


def _take_away(path):
    """The file has done its work. When it cannot be deleted now, what was written down stands all the same."""
    with contextlib.suppress(OSError):
        Path(path).unlink()


def _project(game_dir):
    slug = fc.game_slug(game_dir)
    if not slug:
        raise Refused("%s is not the folder of a game" % game_dir)
    return slug


def main(argv=None):
    ap = argparse.ArgumentParser(description="What the studio asks the person on the dashboard (C19)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("--project-dir", help="the game it is about; left out, it is about the studio")
    a.add_argument("file", help="the question as a JSON file; it is taken away once the question is asked")
    ls = sub.add_parser("list")
    ls.add_argument("--project-dir")
    ls.add_argument("--all", action="store_true", help="also those that are closed")
    sub.add_parser("show").add_argument("question")
    an = sub.add_parser("answer")
    an.add_argument("question")
    an.add_argument("file", help="what the person said, as a JSON file; it is taken away once it is written down")
    w = sub.add_parser("write")
    w.add_argument("question")
    w.add_argument("--leave-out", action="append", default=[], metavar="FIELD", help="a field whose words answer nothing, such as \"I don't know\"")
    c = sub.add_parser("close")
    c.add_argument("question")
    c.add_argument("--take-back", action="store_true", help="it has no answer, and needs none any more")
    c.add_argument("--not-done", action="store_true", help="what their click was to do can never be done; the outcome says why")
    c.add_argument("--outcome", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "ask":
            qid = ask(_project(args.project_dir) if args.project_dir else "studio", _json_in(args.file), args.project_dir)
            _take_away(args.file)
            print("%s: asked. It stands on the dashboard now." % qid)
        elif args.cmd == "answer":
            answer(args.question, _json_in(args.file))
            _take_away(args.file)
            print(tell(everything()[args.question]))
        elif args.cmd == "write":
            lines = ["%s: %s" % (fc.typed(file, fc.studio_root()), "written" if new else "holds it already")
                     for file, new in write(args.question, args.leave_out)]
            lines += ['left out, for it is no answer: %s (%s): "%s". Ask about it anew.' % (f["label"], f["id"], short(words))
                      for f, words in _left_out(_asked(args.question))]
            print("\n".join(lines) or "The person left all of these fields empty, so nothing was written.")
        elif args.cmd == "close":
            close(args.question, args.outcome, args.take_back, args.not_done)
            done = everything()[args.question]
            said = short("; ".join("%s: %s" % one for one in in_words(done, done["unheard"] or done["answers"])))
            why = ". The person had answered it. If that is new to you, it is still to be done: " if done["answered"] else \
                ". What they had sent when its texts had changed already goes into the new question: "
            print("%s: closed%s" % (args.question, why + said if said else ""))  # whoever did not know of it hears it here
        elif args.cmd == "show":
            print(tell(_asked(args.question)))
        else:
            only = _project(args.project_dir) if args.project_dir else None
            some = [q for q in everything().values() if (args.all or q["state"] != CLOSED) and only in (None, q["project"])]
            old = "  (what it shows has changed: take it back, then ask anew)"
            print("\n".join("%s  %-8s  %s  %s%s" % (q["id"], q["state"], q["project"], q["title"], old if q["state"] == OPEN and changed(q) else "")
                            for q in some) or "No question is open.")
    except (Refused, OSError) as e:
        print("%s %s" % ("BLOCKED [C19]" if isinstance(e, NotThePerson) else "STOP", e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
