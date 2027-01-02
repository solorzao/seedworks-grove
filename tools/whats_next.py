"""What the studio can go on with now, and what waits for the person: the list that a studio works off by itself, and its bell.

Controls: C16 (event log, read side), and the read side of C19, C25, C27 and C28. Principles: P6 (it decides nothing), P5.

  python tools/whats_next.py [--json]
  python tools/whats_next.py --bell [--minutes 110]      (without it 720, and 110 in the cloud)

    items(view) -> {"now": [item], "waits": [item]}      view: what tools/studio_view.build() gives

An item: {"key", "kind", "project", "title", "ids", "text", "how"}
  key      names it: the kind, the game, and what it is about, such as "build frog T-0003" ("save" alone has no game)
  text     one plain sentence for the person: 'Build the ticket "Jump"'
  how      what the conversation does about it, for the reader of this tool's output
  later    true, and only there then: the run knew of it when it rested last and left it for later, and an agent is still at work

What a question on the dashboard is about (tools/question.py, `about`) is not named until that question is closed. A part whose
work is finished, a ticket to be played and a blocked one are not named again after the person's answer until something new is in the
game (a blocked one also when it is blocked anew), and the parts that nobody has decided about only once in a stage: else the same
question would come back the moment it is answered. So it is with a draft of a request or an experiment, when the choice "later" was taken.
The yes to the plan of a game is the choice "yes" of the field "plan" in the last answer about "<game> plan", and nothing else.
When the person has decided that the studio does not wait for it (running.py, `plans`), a run begins as soon as the plan stands on the page
(may_begin), and begins nothing new after an answer that is no yes, until the changed plan stands there. Then the gate of the second stage
does not wait for what they say after playing either, nor for what is missing in the first: both stand on the page beside it.
While a question about "<game> story" is open no plan is written, for it is built on that. All else goes on. Only when the studio does not wait
for the yes to a plan, and nobody has chosen a story for five minutes, does the plan go by the one that the studio suggests, and says so.
The first form carries the decision about the first stage itself (tools/question.py, `gate`). After that yes `plan` comes as soon as the person's
pages say what the game is. What else is missing in the first stage is one small question, `concept`, asked once, and the plan does not wait for it.
When nobody has answered the first form about a new game for five minutes, the pictures and the sketch are named all the same, from the idea
alone (sketch.waits): the bell works the list out anew every minute, so it wakes the studio then.
In a game with several places (drafts.places) the designer draws the further ones while the first is being built, and the person sees them in a row:
the question about "<game> places". Nothing waits for it. What they said yes to is cut into tickets once the second gate has its yes.
When the person chooses another story or another look afterwards, those that no ticket names yet are drawn and shown anew, and none is cut before that.
A ticket to which somebody has said no goes back to a builder at once, also while another one still looks at it (`carry-on`).
One in ready that has grown too large for one piece goes to the tech lead (`sort`), for the move to building would refuse it.
A test that a builder thinks is wrong is looked at while that builder goes on with the rest in the same copy (`wrong-test`, tools/worktree.py
`said_wrong`): once for each save that says so, until qa has saved what it says of it, and not while a qa agent is at that ticket. Of one that
stands in blocked for that nobody is asked before.
The sketch (tools/sketch.py) is one item from its ticket to its last look. The plan is written as soon as the rules of the sketch stand, while it
is still being drawn, and the person is asked about it when they can play the sketch. It does not wait for what they say of it. As soon as the tech lead has moved
its first ticket to ready and the sketch can be played, the tests of it are written in its copy, when the game grows out of the sketch (tools/grow.py), also
before the question about the plan stands on the page: the ticket stays in ready, and nothing is built.
When the first round of a game is in it, when one of its further places is whole, and when everything that is planned for a stage is built, somebody
looks at the game who sees it for the first time (`look`), and the person is asked what of it they want: once for each of these. The question about
"<game> suggestions" says that there was a look, unless it was taken back, or a note in the log when nothing was found. No building and no question
waits for it, only the card of a big decision, until its points are there: they stand on that card.
While such a card waits, the `parts` of the stage behind it are asked about beside it, so that one visit is enough.
What the person wishes in their own words goes into work without a second yes, once they have decided that (running.py, `wishes`): `request` names
`request.py begin` then, and the page shows no card for it. What they said before the first builder began goes into the plan, and needs none either.
A click on what the studio suggests is the yes to a draft (`decides`, `approve`): `request` writes it out and begins it, with that switch or without.
A game that tells a story has it as a line of moments too, docs/story.txt (tools/story.py). One that was planned before there was such a line gets it once
(`story`), and what cannot be read in that line is mended, for until then the person can change nothing in it.
A wish of the kind `story` becomes two or three drafts of the designer's and then a question with them as choices, the oldest wish first. What the
person has changed or taken in the story is one item for the tech lead, however much it was, a minute after the last of it: they may be in the middle of it.
Until a note in the log says that it was followed up (FOLLOWED), no ticket begins that builds one of these moments, and no card of a big decision is made.
A game of which nothing is named, nothing waits and nobody is at work gets the item `next`, so that no game is forgotten: once after
each answer or decision of the person's about it, and after each thing that is new in it.

The bell is a program in the background of the conversation that runs the studio (tools/running.py). It ends when that conversation
rests and there is something to go on with, or something is worth a call to the person (tools/calls.py, once for each call), and
Claude Code wakes a conversation when such a program ends. For the same
things it rings later each time (LATER), and after running.MOST_RINGS times not again until they change. A conversation whose turn
ended with an error is woken by hooks/keep_going.py. The bell ends by itself when Claude Code is gone. Where nobody sits at
the computer, Claude Code ends a program in the background after two hours, and wakes the conversation then as well. It reads whatever
the list is made of, and writes only its sign and what it rang for down, with what is known about the run (tools/running.py).

Python stdlib only.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_schema  # noqa: E402
import drafts  # noqa: E402
import factory_common as fc  # noqa: E402
import map_schema  # noqa: E402
import older  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import sketch  # noqa: E402
import speed  # noqa: E402
import story  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402
import styles  # noqa: E402
import ticket as ticket_tool  # noqa: E402
import versions  # noqa: E402
import weight  # noqa: E402
import wish  # noqa: E402
import worktree  # noqa: E402

KINDS = ("newer", "save", "wrong-test", "answered", "wish", "story", "bug", "drafts", "sketch", "carry-on", "versions", "pick", "try", "build", "heavy", "sort", "blocked", "request", "experiment",
         "concept", "plan", "sent-back", "parts", "start", "finished", "play", "look", "gate", "next")  # in this order they are done
BEGUN = ("building", "review", "qa")
OFFER = "what-new-games-have"  # tools/older.py
SKETCH = "sketch"  # the kind of a ticket that is thrown away: it counts nowhere as work on the game
MODEL = "look"  # the kind of a ticket that makes new versions of a model (tools/versions.py). It has items of its own, and nothing waits for it
NO_WORK = ("tuning", "playtest", SKETCH, MODEL)  # tickets that build nothing of the plan
UNSETTLED = (map_schema.NOT_STARTED, map_schema.IN_PROGRESS, map_schema.WORK_FINISHED)
STRAY = "file name must look like"  # such a file is no record, so nothing hangs on it

DECIDED = dict(zip(map_schema.STAGES, ("the idea of your game", "the first short piece of your game, which you can play from start to finish",
                                       "your whole game while it is still rough", "your finished game before other people get it")))

# What their words have answered is no question any more: one field reads it back, and is right as it stands for whoever only wants to go on. The rest is one
# more, for a card has no room for eight of them
AS_SAID = 'The first field is "These belong to your game, as you have said", for those that their pages and their words name: its help gives each by its title ' \
    'with what they said of it, "Yes, as I have said" is suggested and has "needed <part>" for all of them, and "Not quite" is the other choice. ' \
    'A second one, "These the studio would add", does the same for those that you suggest, with what the game gets by each. All the others stay undecided without a field, and the ' \
    'text names them in one sentence. A field for which there is nothing is left out'
LOOK, SIGN, AGAIN = 2, 10, 60    # seconds: between two looks at the files, two signs of the bell, two lists when no file changed
BEGINS = 120                    # seconds within which an agent that was started has named its ticket
LOOKED_AT = 600                 # seconds that a sketch stands in review before it is handed over as it is: the person could be playing it
LATER = (0, 60, 300, 1800)       # seconds since it rang for the same things, the first time, the second, ...
FROM_IDEA = ", from your idea alone"  # what the person reads of a picture or a sketch that does not wait for their answers
IDEAS = "suggestions"  # what a question is about that says what would do a game good: "<game> suggestions". "look" are the three pictures
STORY = (". When the idea tells of somebody who finds out, looks for or brings back something, and no stories were told yet: once more the designer agent, "
         "beside it, for its task \"Three ways the story could go\". What it gives becomes a question of its own at once: %s, a field with "
         "\"into\": \"docs/design.md#Story\" and its stories as choices, each with its `text`. Nothing but the plan waits for the answer. Its `then`: write it "
         "onto their page, and when a plan stands already, the tech-lead agent changes by it what is not begun")
WAYS = "ways"  # what the question is about that shows other ways for the story. "story" is the one before there is a plan
PLACES = "places"  # what the question is about that shows the further places of a game before they are built
OF_PLACES = "more-to-play"  # the part of the map that they belong to
AT_ONCE = question.MOST_FIELDS - 2  # so many of them are drawn and shown together: beside them stand the first place and the yes
LOOKED = "looked at the game"  # so begins the note of a look that found nothing to ask about
STILL = 60  # seconds without another change of theirs in the story, before somebody looks at what it means
FOLLOWED = "followed the story"  # so begins the note that says up to which change that was done
NO_LINE = "no story to be told"  # so begins the one of a game that has words under Story and nothing that happens
LATER_ID = "later"  # the choice in a question about a draft that leaves it as it is for now
BELL = "python tools/whats_next.py --bell"
SET_IT = "%s   (in the background: run_in_background, timeout 7200000)" % BELL


def _item(kind, project, title, ids, text, how):
    return {"key": " ".join([kind, project, *ids]).strip() if project else kind, "kind": kind, "project": project, "title": title, "ids": list(ids),
            "text": text, "how": "%s\nThe rest: run-studio, %s" % (how, kind)}


BY_BUILDER = (" writes the ticket, makes the copy and answers them. Then the builder agent in the background, with <game>, <copy>, the ticket and \"New versions of a model\" in its "
              "page. Only how something looks changes, so no tests come first, and everything else goes on beside it")


def _short(text, most=80):
    text = records.one_line(text or "")
    return text if len(text) <= most else text[:most - 3].rsplit(" ", 1)[0].rstrip() + "..."  # not in the middle of a word


def _in_hand(view):
    """What a question is about, as "<game> <id>", as long as the person has the question, or the studio their answer (`answered` names it), and what waits
    for a newer studio (tools/studio_events.py `fault`).
    Once the studio need not wait for the yes to a plan, the question about one holds no ticket: may_begin says whether one may begin, and what is begun goes on."""
    free = _switch() is not None
    return {records.one_line(a) for q in view.get("questions", []) if q["state"] != question.CLOSED for a in q["about"]
            if not (free and _of_plan(q, q["project"]) and records.is_ticket_id(records.one_line(a).split(" ")[-1]))} \
        | {a for one in view.get("faults", []) for a in one["about"]}


def _of_plan(q, slug):
    return "%s plan" % slug in map(records.one_line, q["about"])


def _switch():
    return running.plans_at_once(studio_view.sound_events())


def _at_once(view):
    """Is a run on that does not wait for the yes to a plan?"""
    return (view.get("run") or running.status())["state"] in (running.WORKING, running.RESTING, running.ASKING, running.FAILED, "silent") and bool(_switch())


def _asked(view):
    """Every question, the oldest first, also those that were closed long ago: the view leaves them out after a week, and a yes holds longer."""
    events = studio_view.sound_events()
    made = {e.get("project"): e.get("ts") or "" for e in events if e.get("type") == "project.created"}  # an older game can have had this name
    old = {i: q for i, q in question.read(events).items() if q["asked"] >= made.get(q["project"], "")}
    return list({**old, **{q["id"]: dict(old.get(q["id"], {}), **q) for q in view.get("questions", [])}}.values())


def _listed(names):
    return names[0] if len(names) == 1 else "%s and %s" % (", ".join(names[:-1]), names[-1])


_NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


_GOES_ON = re.compile(r", (?:and|but|or|so|with|without|in|on|at|by|for|from|to|as|if|until|after|before|because|while|when|where|which|who|that)\s")


def _first_part(name):
    """A name as far as it says something whole: up to a colon, or to a comma behind which the sentence goes on. A comma in a list ends nothing ("W, A, S and D hop"),
    one word alone is no name ("First: the whole game"), and quotation marks stay together. As `underPicture` in dashboard/static/index.html does it."""
    flat = re.sub(r'"[^"]*"', lambda said: "x" * len(said[0]), name)
    comma, colon = re.search(r",\s", flat), re.search(r":\s", flat)
    ends = [at.start() for at in (comma if comma and _GOES_ON.match(flat, comma.start()) else None, colon) if at and " " in flat[:at.start()]]
    return name[:min(ends, default=None)]


def _named(tickets):
    """The first one by its name, and how many come after it: 'the piece "The old mill"', '"The old mill" and five more'. Its name is short (_first_part), and the
    "(2 of 2)" behind it stays: it may be all that tells two pieces apart."""
    title = re.sub(r"^Fix \d{8}T\d{6}Z", "Fix", re.sub(r"^Playtest: ", "", records.one_line(tickets[0]["title"])))
    name, half = re.fullmatch(r"(.*?)[ .]*(\(\d+ of \d+\))?", title).groups()
    more, name = len(tickets) - 1, '"%s%s"' % (_short(_first_part(name.strip(" .")), 60), " " + half if half else "") if name.strip(" .") else "one without a name"
    return "%s and %s more" % (name, _NUMBERS[more] if more < len(_NUMBERS) else more) if more else "the piece " + name


def _steps(slug, tid):
    """Why a ticket in blocked stands there, as far as the limit of steps (C14) says it: "used up", "given again" by the person since, or ""."""
    now = ""
    for e in studio_view.sound_events():
        if (e.get("project"), e.get("ticket")) == (slug, tid):
            data = e["data"] if isinstance(e.get("data"), dict) else {}
            if e.get("type") == "control.blocked" and e.get("control") == "C14" and "used" in data:
                now = "used up"
            elif e.get("type") == "ticket.more_steps":
                now = "given again"
            elif e.get("type") == "ticket.moved" and data.get("to") != "blocked":
                now = ""
    return now


def _mended(slug):
    """The tickets that waited for a newer studio (tools/studio_events.py `fault`), which has come, and that nobody has taken up since."""
    events, out = studio_view.sound_events(), {}
    for one in studio_events.faults(events)[1]:
        out.update((about.partition(" ")[2], one["ts"]) for about in one["about"] if about.startswith(slug + " "))
    for e in events:
        data = e["data"] if isinstance(e.get("data"), dict) else {}
        if e.get("project") == slug and e.get("type") == "ticket.moved" and data.get("to") != "blocked" and (e.get("ts") or "") > out.get(e.get("ticket"), "~"):
            del out[e["ticket"]]
    return set(out)


def _ask(slug, ids):
    return 'python tools/question.py ask, with "about": %s' % json.dumps(["%s %s" % (slug, i) for i in ids])


# ---------------------------------------------------------------- the list

def items(view):
    """{"now": what can go on without the person, in the order to do it in, "waits": what the person has to say something to}."""
    titles = {g["slug"]: g["title"] for g in view.get("games", [])}
    studio, now = view.get("studio", {}), []
    dirs = {g["slug"]: g["dir"] for g in _guarded(lambda: studio_view.list_games(fc.load_studio_json())[0])}
    if (studio.get("unsaved") or 0) - _in_the_middle() > (studio.get("taken_out") or 0):  # what the log itself lacks, no commit can hold
        now.append(_item("save", "", "", [], "Save what you have decided",
                         "git status --short, then commit log/events.jsonl and what the decision has changed" + "".join(_guarded(lambda: _outlived(view, dirs)) + _guarded(lambda: _stopped(view)))))
    if not (view.get("run") or running.status()).get("paused"):
        if running.read().get("newer"):  # until the run has been told (_shown)
            now.append(_item("newer", "", "", [], "Read the rules of the newer studio",
                             "Read .claude/skills/run-studio/SKILL.md again, whole, and go by what it says now"))
        for build in (_answered, _wishes):
            now += _guarded(lambda: build(view, titles, dirs))
        asked = _guarded(lambda: _asked(view)) or view.get("questions", [])
        for slug, state in view.get("game", {}).items():
            if not state.get("stopped"):
                now += _guarded(lambda: _of_game(view, asked, slug, titles.get(slug, slug), state, dirs.get(slug)))
                if not any(i["project"] == slug for i in now):
                    now += _guarded(lambda: _next(view, asked, slug, titles.get(slug, slug), state, dirs.get(slug)))
        now.sort(key=lambda i: KINDS.index(i["kind"]))
        _guarded(lambda: _put_off(view, now))
    return {"now": now, "waits": [dict(_item(w["kind"], w["game"], w["title"], [w["id"]], w["text"], ""), how="") for w in view.get("waiting", [])]}


def _left(run):
    """The keys that wait for an agent of the run: the bell does not ring for them, and the page says that they come later."""
    return (run.get("left") or []) if run.get("helpers") and 0 <= running.age(run.get("at")) < running.HANGS else []


def _put_off(view, now):
    """Mark what the run has left lying on purpose, so that the page does not say that it is about to begin."""
    run, stands = running.read(), view.get("run") or running.status()
    goes_on = stands["state"] in (running.WORKING, running.RESTING) or stands["state"] == running.ASKING and stands["until"]  # that question answers itself soon
    if goes_on and any(not a["quiet"] for a in view.get("working", [])):
        new = [i["key"] for i in new_among(now, _left(run))]
        for i in now:
            if i["key"] not in new:
                i["later"] = True


def _guarded(build):
    try:
        return build()
    except Exception:  # noqa: BLE001  (one broken game must not take the others with it)
        return []


def _answered(view, titles, dirs):
    """The questions that the person has answered, and the open ones that take no answer any more, for a text that they show has changed."""
    whole, begun = question.read(studio_view.sound_events()), \
        ". It was begun without their yes, so leave out what `then` says about `ready` and beginning: this list names what is next. After a change begin nothing of it " \
        "until the changed plan is asked about. The tech-lead agent changes the spec and the tickets that are not begun, and makes new ones for what is built and has to change"
    return [_item("answered", q["project"], titles.get(q["project"], ""), [q["id"]],
                  ('Go on with your answer to "%s"' if q["state"] == question.ANSWERED else 'Ask you again: "%s"') % _short(q["title"]),
                  "python tools/question.py show %s" % q["id"] + (_ways_anew(view, q) if q["state"] == question.OPEN and question.ways(whole[q["id"]]) else begun if q["state"] == question.ANSWERED and _of_plan(q, q["project"]) and _at_once(view) else ""))
            for q in view.get("questions", []) if q["state"] == question.ANSWERED
            or q["state"] == question.OPEN and q["id"] in whole and question.changed(whole[q["id"]])
            and not (question.ways(whole[q["id"]]) and (_draws(view, q["project"]) or not _still(q["project"])))]


def _wishes(view, titles, dirs):
    in_hand = _in_hand(view)
    said = {"new-game": lambda w: "Begin your new game%s" % (" " + _short(w["title"]) if w["title"] else ': "%s"' % _short(w["text"])),
            "played": lambda w: 'Take up what you said after playing: "%s"' % _short(w["text"]),
            "model": lambda w: 'Make new versions of what you wrote about: "%s"' % _short(w["text"]),
            "picture": lambda w: 'Look at what you pointed at: "%s"' % _short(w["text"])}
    asked = _guarded(lambda: _asked(view))
    lines = {g["slug"] for g in _guarded(lambda: studio_view.list_games(fc.load_studio_json())[0]) if g["dir"] and story.of(g["dir"])}  # _story names these

    def of_plan(w):
        """Words that came before the yes to the plan, or before the first builder began: nothing is built yet, so they change that very plan."""
        last = max((q for q in asked if q["answered"] and _shows_plan(q, w["project"])), key=lambda q: q["answered"], default=None)
        tickets = view.get("game", {}).get(w["project"], {}).get("tickets", {}).get("list", [])
        began = first_begun(w["project"], tickets)
        return bool(last) and is_yes(last, w["project"]) and (not began or w["made"] < max(last["answered"], began)) and w["kind"] != "new-game" \
            and not any(t["stage"] == "done" and t["kind"] not in NO_WORK for t in tickets)

    def of_model(w):
        """(the command that begins a round for these words, whether it has to wait): one round of a model at a time."""
        home, model = dirs.get(w["project"]), w["about"].partition(" ")[2].partition("/")[0]
        if w["kind"] != "model" or not home or not model:
            return "", False
        one = versions.of(w["project"], studio_view.sound_events()).get(model)
        busy = versions._open(home, one) in ("review", "qa") or any(a["ticket"] == (one or {}).get("ticket") and not a["quiet"] for a in view.get("working", []) if a["project"] == w["project"])
        return "python tools/models.py begin %s %s --wish %s" % (fc.typed(home, fc.TOOLS_DIR.parent), model, w["id"]), busy
    return [_item("wish", w["project"], titles.get(w["project"], ""), [w["id"]],
                  said.get(w["kind"], lambda w: 'Take up what you said: "%s"' % _short(w["text"]))(w), of_model(w)[0] + BY_BUILDER if of_model(w)[0] else "python tools/wish.py show %s" % w["id"] + (
                      ". They said it before anything of the plan was begun, so it belongs into the plan, and their yes holds for it: no request and no question. Before anything more of "
                      "it is begun the tech-lead agent puts it into docs/spec.md and into the tickets that are not begun, and you commit. Only what a ticket in work would "
                      "have to do differently becomes a draft" if of_plan(w) else ""))
            for w in sorted(view.get("wishes", []), key=lambda w: w["made"])
            if w["state"] == wish.WAITS and "%s %s" % (w["project"], w["id"]) not in in_hand and not (w["kind"] == "story" and w["project"] in lines)
            and not of_model(w)[1]]


def has_yes(asked, slug, tickets):
    """Has the person said yes to the plan of a game? asked: the questions, tickets: (kind, stage) of each. A game that is older than these questions has its yes when work was begun. A pick that was put into the
    game, a round that was played or a sketch is no such work: all of them can be done before there is a plan."""
    plans = [q for q in asked if _of_plan(q, slug)]
    told = [q for q in plans if q["answered"]]
    if not told:  # what was begun while they had the question is no yes to it
        return not (plans and _switch() is not None) and any(stage in (*BEGUN, "done") for kind, stage in tickets if kind not in NO_WORK)
    return is_yes(max(told, key=lambda q: q["answered"]), slug)


def is_yes(q, slug):
    """Is this answered question the yes to the plan of the game?"""
    return _of_plan(q, slug) and q["answers"].get("plan", {}).get("choice") == "yes"


def first_begun(slug, tickets):
    """When somebody began to build the plan of this game, "" while nobody has. Tests are no beginning."""
    its = {t["id"] for t in tickets if t["kind"] not in NO_WORK}
    return min((e.get("ts") or "" for e in studio_view.sound_events() if e.get("project") == slug and e.get("type") == "ticket.moved" and e.get("ticket") in its
                and (e.get("data") or {}).get("to") in (*BEGUN, "done")), default="")


def unheard(asked, wishes, slug):
    """What the person has said about a plan of which nothing is built yet and nobody has taken up: the ids of their words. tools/ticket.py asks, for
    the plan is changed by them first. Words about which they were asked back have been read."""
    back = {records.one_line(a) for q in asked if q["state"] == question.OPEN for a in q["about"]}
    return [q["id"] for q in asked if q["state"] == question.ANSWERED and _shows_plan(q, slug) and any(one["words"].strip() for one in q["answers"].values())] + \
        [w["id"] for w in wishes if (w["project"], w["state"]) == (slug, wish.WAITS) and w["kind"] in ("wish", "played") and "%s %s" % (slug, w["id"]) not in back]


def may_begin(asked, slug, tickets):
    """May a studio that works by itself begin a ticket of this game? tools/ticket.py asks too. When the person has decided that it need not wait
    for their yes, it is enough that they can read the plan on the page and say there what they want to be different. Not while it is another
    one by now, and not the very plan that they said no to."""
    last = max((q for q in asked if _shows_plan(q, slug) and (q["answered"] or q["state"] == question.OPEN)), key=lambda q: q["answered"] or q["asked"], default=None)
    if not last or last["answered"] or not _switch():
        return has_yes(asked, slug, tickets)
    told = max((q for q in asked if _shows_plan(q, slug) and q["answered"]), key=lambda q: q["answered"], default=None)
    if told and not is_yes(told, slug) and _plan_in(told) == _plan_in(last):
        return False
    return "docs/spec.md" in last["show"] and not question.changed(last)


def _shows_plan(q, slug):
    """Can the person say yes to the plan in it? One that only asks about something in the plan holds nothing."""
    return _of_plan(q, slug) and any(f["id"] == "plan" and "yes" in [c["id"] for c in f["choices"]] for f in q["fields"])


def _plan_in(q):
    """What tells one plan from another in the questions about them: the rules, and which tickets there are."""
    return q["texts"].get("docs/spec.md"), set(map(records.one_line, q["about"]))


def plans(view):
    """For the page: whether the person lets the studio begin with a plan before their yes, whether it builds their own wishes without a second
    one, and the open questions about a plan that it does not wait for."""
    return {"at_once": bool(_switch()), "wishes": bool(running.wishes_at_once(studio_view.sound_events())), "begun": _guarded(lambda: [q["id"] for q in _asked(view) if q["state"] == question.OPEN and _shows_plan(q, q["project"])
                                                                   and may_begin(_asked(view), q["project"], [])] if _at_once(view) else [])}


def _of_game(view, asked, slug, title, state, folder):
    """The items of one game. What the page suggests is worked out in the same way (dashboard/static/index.html, nextStep and moves)."""
    out, place = [], fc.typed(folder, fc.TOOLS_DIR.parent) if folder else slug
    in_hand = _in_hand(view)
    here = [a for a in view.get("working", []) if a["project"] == slug and not a["quiet"]]
    roles, held = {a["role"] for a in here}, {a["ticket"] for a in here}
    tickets, requests, experiments = state["tickets"], state["requests"], state["experiments"]
    sketches, tickets = _apart(tickets["list"], tickets)
    at_once, switched = _at_once(view), _switch() is not None  # then an answer to the plan can come after its tickets were begun, and says nothing about one

    def add(kind, ids, text, how):
        out.append(_item(kind, slug, title, ids, text, how))

    def free(*ids):
        return [i for i in ids if "%s %s" % (slug, i) not in in_hand]

    def answers_about(i):
        about = "%s %s" % (slug, i)
        return sorted((q for q in asked if q["answered"] and about in map(records.one_line, q["about"])
                       and not (switched and records.is_ticket_id(i) and _of_plan(q, slug))), key=lambda q: q["answered"])

    def last(i):
        """The question about this that the person answered last, {} when they never did."""
        return (answers_about(i) or [{}])[-1]

    def said(i):
        return last(i).get("answered", "")

    def newest(*kinds, of=""):
        return max((n["ts"] for n in view.get("news", []) if n["project"] == slug and n["kind"] in kinds and of in ("", n["id"])), default="")

    played = {t["id"] for t in [*sketches, *tickets["list"]] if t["kind"] in ("playtest", SKETCH)}  # to have played is nothing new to play
    fresh = max(newest("experiment.applied"), max((n["ts"] for n in view.get("news", []) if n["project"] == slug and n["kind"] == "ticket." + "done"
                                                   and n["id"] not in played), default=""))

    def left(i, since=""):
        """Did they answer about this draft that it shall stay as it is for now, and is nothing new in the game since?
        In a form about more than this one its own field says so, or each choice in it: a "later" about something else leaves nothing lying."""
        answers = last(i).get("answers", {})
        chosen = [one["choice"] for one in ([answers[i.lower()]] if i.lower() in answers else answers.values()) if one.get("choice")]
        return said(i) > max(fresh, since) and set(chosen) == {LATER_ID}

    for name in free(*_bundles(folder, slug)):
        add("bug", [name], "Look into the fault that you reported while playing", "The skill bug with %s/bugs/%s" % (place, name))
    for copy in filter(None, (folder and sketch.copy_of(folder, t["id"]) for t in sketches)):
        for name in free(*_bundles(copy, slug)):
            add("bug", [name], "Look at what you marked while you played the sketch of your game", (
                "%s/bugs/%s: the note in meta.json, and screenshot.png. That is a word of theirs about the sketch, and no fault of the game, so no skill bug and no ticket "
                "that mends it. Do with it what the item wish says about the sketch. Then  python tools/studio_events.py emit --type note --actor human --project %s "
                "--summary '%s: <their note>' --set bundle=%s" % (fc.typed(copy, fc.TOOLS_DIR.parent), name, slug, name, name)))

    # Neither pictures nor a sketch decide anything. So both begin from the idea alone when nobody has answered what the game is to be
    form = None if _says_what(folder) else sketch.waits(asked, slug)
    nobody = bool(form) and sketch.alone(asked, slug, fc._now())  # else they have answered a part of it
    by = ("Nobody has answered the first form yet, so %s from the idea alone: " if nobody else
          "The person has not answered all of the first questions yet, so %s from the answers that are there, ") + "the person's exact words, and what the form suggests"
    idea = (" (python tools/sketch.py idea --project-dir %s prints them: run it, and hand over what it says). Nothing of that goes onto the person's pages, no field of "
            "the form counts as answered, and the form stays open") % place
    news_of_it = _story_news(slug)
    for one in _story(view, asked, slug, place, folder, roles, tickets["list"], news_of_it):
        add("story", *one)
    follows = _moments_of(folder, news_of_it)

    events = studio_view.sound_events()
    of_look, (took, in_which) = answers_about("look"), studio_view.look_taken(events, slug)
    newer = took if took and not (of_look and (in_which == of_look[-1]["id"] or took <= of_look[-1]["answered"])) else ""  # a click on the page of their game since they were asked
    wishes = wish.read(events).values()
    wished = wish.for_real(slug, wishes, asked, took)
    had = not wished and bool(of_look) and question.SCENE in of_look[-1]["texts"] and bool(
        wish.for_real(slug, [w for w in wishes if w["made"] < of_look[-1]["asked"]], ()))  # the last that they have said about the look was to the scene that they had wished for
    like, real = "" if wished else sketch.liked(asked, slug), not newer and question.wants_real(of_look)
    look = _drafts(folder, place, of_look, tickets["list"], form, nobody, like, newer, wished, had) if free("look") and "designer" not in roles else None
    if look:
        first = "The plan was written before there were pictures, and no ticket asks for a look. So first take back a question about the plan that is open, and the " \
            "tech-lead agent gives the spec its section \"The look\", for whichever they choose, and the look to the tickets that draw something and are not begun. " \
            "Commit that, before you ask about the plan. " if "tech-lead" not in roles and _no_look_planned(folder) else ""
        late = ". The game is there in part. So `then` says too: when they have chosen, the tech-lead agent writes a ticket that gives what is there this look" if any(
            t["stage"] == "done" and t["kind"] not in NO_WORK for t in tickets["list"]) else ""  # they wanted none of those that were there before it
        if real and any(t["stage"] in (*BEGUN, "done") and (t["kind"] == SKETCH or t["kind"] not in NO_WORK) for t in [*sketches, *tickets["list"]]) \
                or late and drafts.scene_of(folder) and not styles.is_deep(folder):
            late = ". What there is of the game is flat. So its text says what that means: \"The rules of your game stay, and all that you see is built anew.\" And `then` says too: after " \
                "their yes to the scene the tech-lead agent writes the ticket that gives the game its view in three dimensions. The rules stay as they are"
        story = "" if wished or any("%s story" % slug in map(records.one_line, q["about"]) for q in asked) else STORY % _ask(slug, ["story"])
        add("drafts", ["look"], look[0], look[1] + (". " + sketch.liked_in_words(like) if like else "") + (". " + by % "they are drawn" + idea if form else "") + story if look[1] else
            "%s%s%sThen %s%s" % (_in_styles(folder, place, real or bool(wished) or like == question.REAL, bool(wished)), ("%s. " % sketch.liked_in_words(like)) if like else "", first, _ask(slug, ["look"]), late) + (
                '. They were drawn before the first form had its answers, so its text says: "%s" And in one sentence what the designer has assumed' % sketch.ALONE
                if sketch.alone(asked, slug, _drawn(folder)) else "") + story)  # the conversation that had them drawn may have ended before the stories were told

    old = _outdated(asked, slug)
    shown_old = [q["id"] for q in asked if q["state"] == question.OPEN and old.intersection(_pictures_of(q))]
    chosen = len(free("story", "look")) == 2  # else they are just choosing what the places are drawn by
    world = _places(folder, slug, place, asked, tickets["list"], old, shown_old) if chosen and (shown_old or free(PLACES)) and "designer" not in roles else None
    if world:
        add("drafts", [PLACES], *world)

    # ---- the sketch, and whether the plan has its yes
    told, stages = last("plan"), [(t["kind"], t["stage"]) for t in tickets["list"]]
    planned = told.get("state") != question.ANSWERED and may_begin(asked, slug, stages) if at_once else bool(free("plan")) and has_yes(asked, slug, stages)
    written = any(not t["request_ref"] and not t["experiment_ref"] for t in tickets["list"]) and _spec_begun(folder)  # what came of a wish or an experiment is no plan
    begun = any(t["stage"] in (*BEGUN, "done") for t in tickets["list"])
    drawn = max(sketches, key=lambda t: t["id"], default=None)
    by_idea = bool(drawn and folder) and sketch.made_alone(asked, folder, drawn["id"])
    differs = ". The sketch was made before they had answered what the game is to be. Where their pages say something else, the pages hold: that is one more thing that " \
        "is to be different, like their words about the sketch, and no second sketch is made for it" if by_idea else ""
    first = folder and drawn and drawn["stage"] == "blocked" and not drawn["given_up"] and sketch.of(folder)
    unmade = _second(slug, drawn["id"], first) if first else ""
    if begun or not free(SKETCH) or drawn and drawn["stage"] != "blocked" and not free(drawn["id"]):
        making = False  # the plan does not wait for the answer to a question about it either
    elif drawn is None:
        making = not planned and not written and not said(SKETCH) and "tech-lead" not in roles and bool(form or _says_what(folder))  # said: it failed before it had a ticket
        if making:
            add(SKETCH, [SKETCH], "Make a quick sketch of your game that you can play" + (FROM_IDEA if nobody else ""), (
                "python tools/sketch.py new --project-dir %(place)s writes its ticket, such as T-0001. Commit that with log/events.jsonl. Then python tools/worktree.py "
                "create --project-dir %(place)s T-0001, and the builder agent in the background, with the ticket, its copy and .claude/skills/build/sketch.md. "
                "Go on with the next item meanwhile") % {"place": place} + (". " + by % "it is made" + idea if form else ""))
    else:
        making = drawn["stage"] in ("backlog", "ready", *BEGUN)
        hands = drawn["id"] in held or any(a["role"] == "builder" and not a["ticket"] and 0 <= running.age(a["since"]) < BEGINS for a in here)
        if making and not hands:
            text, how = _sketch(slug, place, drawn, folder and sketch.copy_of(folder, drawn["id"]))
            add(SKETCH, [SKETCH], text, how + (". It was begun from the idea alone, so the builder gets what python tools/sketch.py idea --project-dir %s says too" % place
                                               if by_idea and drawn["stage"] != "review" else ""))
        elif drawn["stage"] == "blocked" and not drawn["given_up"] and free(drawn["id"]) and said(drawn["id"]) <= newest("ticket." + "blocked", of=drawn["id"]):
            add("blocked", [drawn["id"]], "See what stands in the way of the %ssketch of your game" % ("second " if unmade else "") + unmade, (
                "The plan does not wait for it. %sAsk whether you leave it out: %s") % (
                    "" if len(_came_into(slug, drawn["id"], "blocked")) > 1 else
                    "When a fresh builder agent can get past what is in the way, it goes on (/build, \"A sketch\"), once. Else: ", _ask(slug, [drawn["id"]])))

    tried = _tried(slug, drawn["id"]) if drawn else ""

    # ---- tickets
    torn = {p.split(":")[0].split("/")[-1].split(".")[0] for p in tickets["problems"] + requests["problems"]}  # nobody knows where such a one stands
    over = studio_view.over(state)

    def aside(t):
        return t["stage"] == "blocked" and bool(t["given_up"] or {t["request_ref"], t["experiment_ref"]} & over)

    def unread(ref, among):
        return bool(ref) and bool(among["problems"]) and all(x["id"] != ref for x in among["list"])

    sound = [t for t in tickets["list"] if t["id"] not in torn]
    can = [t for t in sound if t["id"] not in held and free(t["id"])]
    # An agent names its ticket with its first calls. Until then the ticket that it was started for looks left alone
    begins = any(not a["ticket"] and 0 <= running.age(a["since"]) < BEGINS for a in here)
    work = [t for t in can if t["kind"] not in NO_WORK and not (begins and t["stage"] in BEGUN)]  # a pick has a kind of its own, and to play is the person's

    def add_tickets(kind, some, text, how):
        if some:
            ids = [t["id"] for t in some]
            add(kind, ids, text % _named(some), how % {"place": place, "ids": " ".join(ids)})

    stands = {t["id"] for t in sound if t["stage"] == "building" or t["stage"] == "blocked" and not aside(t) and _steps(slug, t["id"]) != "used up"}
    wrong = {tid: event for tid, event in worktree.said_wrong(_events_of(slug)).items() if tid in stands}
    looks = {a["ticket"] for a in here if a["role"] == "qa" and (a["ticket"] or 0 <= running.age(a["since"]) < BEGINS)}  # "": one that has named none yet
    for t in sound:
        if t["id"] in wrong and free(t["id"]) and not looks & {t["id"], ""}:
            copy = folder and sketch.copy_of(folder, t["id"])
            add("wrong-test", [t["id"], str(worktree.data_of(wrong[t["id"]]).get("commit"))[:7]], "Look at a test of %s that seems to ask for the wrong thing" % _named([t]), (
                "The qa agent, in the background, with %s, %s, %s and \"When a builder says that a test is wrong\" in its page: which test and why stands in the Evidence of "
                "the ticket in that copy. %s. Its save is the answer, also when the test is right") % (place, fc.typed(copy, fc.TOOLS_DIR.parent) if copy else "its copy", t["id"],
                "The builder goes on there meanwhile, so send it nothing" if t["stage"] == "building" else "Then /build, \"At a no\""))
    # After a no the builder begins at once, also while somebody still looks at the rest
    hands, unmended = {a["ticket"] for a in here if a["role"] == "builder" and (a["ticket"] or 0 <= running.age(a["since"]) < BEGINS)}, _unmended(slug)
    back = [t for t in sound if t["id"] in unmended and t["stage"] in BEGUN and t["kind"] not in NO_WORK and free(t["id"]) and not hands & {t["id"], ""}]
    for t in back:
        add("carry-on", [t["id"]], "Mend %s, for a look at it has found something" % _named([t]), (
            "The skill build with %s %s, \"At a no\": a fresh builder agent now, in the background, with what python tools/worktree.py points --project-dir %s %s prints%s") % (
                place, t["id"], place, t["id"], ". Whoever still looks at the ticket goes on beside it" if t["id"] in held else ""))
    before, tested, green = _line(slug, tickets["list"])
    add_tickets("carry-on", [t for t in work if t["stage"] in BEGUN and t not in back and not _waits(t, before, tested, green)], "Go on with %s",
                "The skill build with %(place)s %(ids)s" + _after(work, before, tested, green))
    models = versions.of(slug, studio_view.sound_events())
    for t in can:
        model, one = next(((name, one) for name, one in models.items() if one["ticket"] == t["id"]), ("", None))
        if t["kind"] != MODEL or not one or t["stage"] not in BEGUN or begins:
            continue
        name, page = versions.name_of(folder, model), "the builder agent in the background, with %s, its copy, %s and \"New versions of a model\" in its page" % (place, t["id"])
        if t["stage"] != "building":
            add("carry-on", [t["id"]], "Look whether %s can go into your game as you took it" % name, "The skill build with %s %s, from its step 5: the reviewer and the qa agent" % (place, t["id"]))
        elif one["taken"]:
            add("carry-on", [t["id"]], "Make the %s that you took once more, for your game has changed since" % name, (
                "%s/%s did not fit onto the game as it is now. First %s: git show %s has what it was, and .studio/models/%s/%s of the game's folder how it looked. It saves it as "
                "every ticket, and moves it to review") % (model, one["taken"], page, versions.version_of(slug, "%s/%s" % (model, one["taken"]))["commit"][:12], model, one["taken"]))
        elif versions.newest(one):
            add("versions", [t["id"]], "Show you the new versions of %s" % name, "python tools/models.py ask %s %s" % (place, model))
        else:
            add("carry-on", [t["id"]], "Make new versions of %s" % name, page[:1].upper() + page[1:])
    # What the tech lead has moved is not saved yet, and it goes on to the next: each one would wake the conversation for nothing
    leads = min((a["since"] for a in here if a["role"] == "tech-lead"), default="")
    moved = {e.get("ticket") for e in studio_view.sound_events() if leads and e.get("project") == slug and e.get("type") == "ticket.moved" and (e.get("ts") or "") >= leads}
    if planned:
        ready = [t for t in work if t["stage"] == "ready" and t["id"] not in moved and t["id"] not in follows]  # which of them waits for which, only their own words say
        grown = [t for t in ready if folder and _guarded(lambda: ticket_tool.too_large(folder, t["id"]))]  # the move to building would refuse it, after its copy and its tests were made
        ready = [t for t in ready if t not in grown]
        unsaid = _not_chosen(folder, view, slug, tickets["list"], of_look) if not newer and not had else ""
        # What every new game has goes into all of a game at once, so it is built alone. Behind a large ticket it held up eight others
        whole = next((t for t in sound if folder and t["request_ref"] and t["kind"] not in NO_WORK and t["stage"] in ("backlog", "ready", *BEGUN)
                      and free(t["id"]) and older.comes_with(folder, t)), None)
        alone = bool(whole) and whole["stage"] not in BEGUN
        if alone:  # what is begun already ends first, but for what waits itself: that may be for this one
            busy = any(t["stage"] in BEGUN and t["kind"] not in NO_WORK and free(t["id"]) and not _waits(t, before, tested, green) for t in sound)
            ready = [t for t in ready if t is whole and not busy]
        # No more go on at once than `worktree.py create` lets begin, those in a line among them: each has agents and a Godot of its own, on somebody's computer
        at_it = {t["id"] for t in sound if t["kind"] not in NO_WORK and (t["stage"] in BEGUN or t["stage"] == "ready" and (
            t["id"] in tested or folder and sketch.copy_of(folder, t["id"])))}  # also one whose tests are being written
        ready.sort(key=lambda t: (t["id"] not in at_it, not t.get("left_of")))
        room = sum(t["id"] in at_it for t in ready) + max(0, worktree.LINE - len(at_it))
        ready, later = ready[:room], ready[room:]
        for t in [t for t in ready if t.get("left_of")]:  # small things of a piece that they can play already. They come first, and the page says what they are
            ready.remove(t)
            add("build", [t["id"]], "Put right what was left over in %s%s" % (next(('"%s"' % _short(one["title"], 60) for one in tickets["list"] if one["id"] == t["left_of"]), "the last piece"),
                ": " + _short("; ".join(one.rstrip(" .") for one in t["left"]), 300) if t["left"] else ""),
                "The skill build with %s %s, before any that has not begun yet: its points stand in it word for word, and it needs no other yes" % (place, t["id"]))
        add_tickets("build", ready, "Build %s",
                    "The skill build with %(place)s %(ids)s" + "".join(
                        ". The tests of %s are written already: %sthen step 4" % (t["id"], "the plan has changed since, so first python tools/worktree.py update "
                        "--project-dir %s %s, and the qa agent with what is different; " % (place, t["id"]) if _other_by_now(folder, t["id"]) else "to building, and ")
                        for t in ready if folder and t["id"] in tested and not _of_an_older_sketch(folder, t["id"])).replace("%", "%%") + _tests_ahead(sound, before, tested) + (
                        ". %s changes the whole game: until it is in the game nothing else is built, and only tests are written" % whole["id"] if whole else "") + (
                        ". No more than three pieces go on at once. %d more %s ready, and this list names the next one when one has landed" % (
                            len(later), "is" if len(later) == 1 else "are") if later else "") + (
                        unsaid and ". " + unsaid) + (
                        ". The game began before it could draw such pictures: first python tools/new_game.py art %(place)s, and commit what it names"
                        if folder and not (folder / "Assets/Game/Art.cs").is_file() and (drafts.newest(folder)[1] or sketch.of(folder)) else ""))
        if "tech-lead" not in roles:
            add_tickets("sort", grown, "Cut %s into smaller ones", "The tech-lead agent, in the background, for %(ids)s of %(place)s: it has grown since it went to ready, and is too large "
                        "for one piece now. Commit, and this list names the building")
            rest = sorted((t for t in work if t["stage"] == "backlog" and t["id"] not in follows), key=lambda t: not (alone and t is whole))
            first = len(rest) > 1 and not any(t["stage"] in ("ready", *BEGUN) and t["kind"] not in NO_WORK for t in sound)
            add_tickets("sort", rest, "Get %s ready to be built", (
                "First %s alone, for it changes the whole game and is built while nothing else is: commit it, and begin to build it before anything larger begins. "
                "Then this list names the rest. " % whole["id"] if alone and len(rest) > 1 and rest[0] is whole else
                "First one of them alone, the one that the others build on: commit it, and begin to build it. Then this list names the rest. "
                if first else "") + "The tech-lead agent goes through %(ids)s of %(place)s. "
                "None stays in the backlog: ready, or blocked with what is in the way")
    heavy = _guarded(lambda: weight.due(folder)) if folder and planned else []
    if heavy:  # no click is needed for it, as for a red check
        more = all(one["what"] in weight.GROWTH for one in heavy)
        add("heavy", sorted(one["what"] for one in heavy), "Find out why your game needs more and more the longer one plays, and mend it" if more else
            "Find out why your game takes so much of the computer, and make it lighter",
            "python tools/weight.py mend %s writes the ticket, with what was measured, where, and since which piece. Commit it with log/events.jsonl, and `build` names it. "
            "What is being built goes on beside it" % place)
    uncut = _uncut(folder, tickets["list"], old) if planned and state["gates"]["stages"][map_schema.STAGES[1]]["state"] == "approved" and free(PLACES) else {}
    if uncut and "tech-lead" not in roles:
        add("sort", [PLACES], "Cut the work on %s into pieces" % _in_line(uncut), (
            "The tech-lead agent, in the background, for %s: a section of docs/spec.md and a ticket for each of %s, as \"In a game with several places\" in its page says, with "
            "--part %s and its picture: %s. They have said yes to what stands under Places of docs/design.md, and that is the sign-off for it. Two or three of them are built at "
            "once, as it names them. Commit, and this list names the building") % (place, _in_line(uncut), OF_PLACES, ", ".join("%s docs/drafts/%s.svg" % one for one in uncut.items())))
    mended = _mended(slug)
    several = {r["id"] for r in requests["list"] if sum(o["check"] in catalog_schema.TESTS for o in r["done_when"]) > 1}
    for t in can:
        steps = _steps(slug, t["id"]) if t["stage"] == "blocked" and t["id"] not in moved and not aside(t) else ""
        if t["stage"] == "blocked" and t["id"] in wrong:
            continue  # it waits for qa, and not for the person
        if t["stage"] == "blocked" and t["id"] in mended and t["id"] not in moved and not aside(t):
            add("carry-on", [t["id"]], "Go on with %s, which waited for a newer studio" % _named([t]),
                "The studio is newer than the fault that stopped it: the skill build with %s %s, as it says of a ticket in blocked" % (place, t["id"]))
        elif steps == "given again":
            add("carry-on", [t["id"]], "Go on with %s, which has as many steps again" % _named([t]),
                "The skill build with %s %s, as it says of a ticket in blocked" % (place, t["id"]))
        elif t["stage"] == "blocked" and t["id"] not in moved and not aside(t) and not unread(t["request_ref"], requests) and not unread(t["experiment_ref"], experiments) \
                and said(t["id"]) <= max(fresh, newest("ticket." + "blocked", of=t["id"])):  # "not now" holds until something is new
            add("blocked", [t["id"]], "Ask you about %s, which cannot go on" % _named([t]),
                'git log -1 --grep "^%s: %s is blocked" says why. %sThen %s' % (slug, t["id"], (
                    "When it carries more than one outcome of %s and only one is in the way, the tech-lead agent first gives that one a ticket of its own, "
                    "in blocked, and the rest goes on (/build). The question is about the new one then, also in its about. " % t["request_ref"]) if t["request_ref"] in several else "",
                    _ask(slug, [t["id"]])) + ('. Its steps were used up (C14): one choice has "decides": ["more-steps %s"], and is suggested when little is left, such as the review. '
                                              "With another the tech-lead agent cuts what is left into smaller pieces" % t["id"] if steps else "") + "".join(". %s waits with it" % one["id"] for one in tickets["list"] if one["stage"] in BEGUN and t in _line_of(one["id"], before)))
        elif t["kind"] == "playtest" and t["stage"] in ("backlog", "ready", *BEGUN) and not aside(t) and said(t["id"]) <= fresh \
                and _nothing_to_play(t, sound, aside):
            add("blocked", [t["id"]], "Ask you about %s, for what was to be played was given up" % _named([t]),
                "Nothing is left of it to play. Whether this is given up too: %s, and \"decides\": [\"give-up %s\"] for that choice" % (_ask(slug, [t["id"]]), t["id"]))

    # ---- experiments and requests
    by_id, other_values = {t["id"]: t for t in tickets["list"]}, newest("experiment.applied")
    for x in experiments["list"]:
        status, asks, on = x["status"], _short(x["question"]), by_id.get(x["ticket"])
        draft, picked = status == "draft" and x.get("ready") is False, status == "decided" and x["decision"]["choice"] not in ("", "none")
        if not free(x["id"]) or x["problem"] and not draft:
            continue
        no = x.get("refused") or {"why": "", "ts": ""}
        if x["changed"] and not x["applied"]:  # no yes and no pick counts any more, and only the person can give it up
            if (status in ("draft", "approved", "ran") or picked and not (on and aside(on))) and said(x["id"]) <= max(other_values, no["ts"]):
                of = [r["id"] for r in requests["list"] if r["id"] == x["request_ref"] and r["status"] == "draft"]
                add("experiment" if status == "draft" else "pick" if picked else "try", [x["id"]],
                    'Ask you what becomes of the experiment "%s", which does not fit your game any more' % asks,
                    "The game's values have changed since it was opened, so it can go on no more: only a new one can. Say so, and %s. "
                    "The choice to give it up has \"decides\": [\"give-up %s\"]%s"
                    % (_ask(slug, [i for i in (x["id"], x["ticket"], *of) if i]), x["id"],
                       ". The same question says what becomes of %s then, the wish that it was opened for: nobody asks about that once more. "
                       "It does so in the field %s" % (of[0], of[0].lower()) if of else ""))
        elif draft and left(x["id"], no["ts"]):
            continue
        elif draft and no["ts"]:
            add("experiment", [x["id"]], 'Mend the plan of the experiment "%s", which your game did not take' % asks,
                "At their yes: %s. Mend the plan, or what is broken in the game. Then python tools/experiment.py check --project-dir %s %s "
                "asks the game again, and once it says ready the page shows the plan again" % (no["why"].rstrip("."), place, x["id"]))
        elif draft:
            add("experiment", [x["id"]], 'Finish the plan of the experiment "%s"' % asks, "The skill run-experiment with %s %s" % (place, x["id"]))
        elif status == "approved":
            add("try", [x["id"]], 'Try out the versions of the experiment "%s"' % asks,
                "python tools/experiment.py run --project-dir %s %s" % (place, x["id"]))
        elif status == "ran" and not x["shortlist"]:  # cut off in between: the person can neither play nor pick anything
            add("try", [x["id"]], 'Choose which versions of the experiment "%s" are worth playing' % asks,
                "It has run. python tools/experiment.py shortlist --project-dir %s %s <the versions, at most three>" % (place, x["id"]))
        elif picked and x["ticket"] not in held and free(x["ticket"]) and not (
                on and (on["stage"] == "blocked" or on["stage"] == "done" and x["applied"])):  # one that is applied has still to be checked
            add("pick", [x["id"]], "Put the version that you picked into the game",
                "The skill build with %s %s: the qa agent applies %s" % (place, x["ticket"], x["id"]))
    for r in requests["list"]:
        if r["goes"] and not r["waits_for"] and free(r["id"]) and not left(r["id"]):
            add("request", [r["id"]], ('Begin with what you said yes to: "%s"' if r["agreed"] else 'Begin at once with what you asked for: "%s"') % _short(r["ask"]), (
                "python tools/request.py begin --project-dir %s %s, and commit what it names. " + (
                    "Their click was the yes to it" if r["agreed"] else "They want no second question about their own words") + ", and the page says what is "
                "built of them. When its `needs_yes` says \"nothing\" and that is not so, write there what is: then the page asks them") % (place, r["id"]))
        elif r["status"] == "draft" and not r["ready"] and not r["waits_for"] and free(r["id"]) and not left(r["id"]):
            picks = ["%s in %s" % (x["decision"]["choice"], x["id"]) for x in experiments["list"]
                     if x["request_ref"] == r["id"] and x["status"] == "decided" and x["decision"]["choice"]]
            add("request", [r["id"]], ('See what is left of your wish "%s" after what you have picked' if picks else
                                       'Write down how this is built: "%s"' if r["agreed"] else
                                       'Write out your wish "%s", so that you can say yes or no to it') % _short(r["ask"]),
                "The skill refine-request with %s %s" % (place, r["id"]) + (
                    ". They have said yes to it in %s already, so ask nothing of that again. What they wrote beside it goes into `answers`, word by word, its part of the map into "
                    "`part`, and into `needs_yes` only what that card did not say: money, something that is taken away, another game than they have, or \"nothing\"" % r["agreed"]
                    if r["agreed"] else "") + (
                    ". It waited for %s, which was given up or replaced: when it means nothing without that, ask them instead: %s" % (
                        _listed(r["waited_for"]), _ask(slug, [r["id"]])) if r.get("waited_for") else "") + (
                    ". They have picked %s for it: when nothing is left to build then, ask whether it is answered: %s" % (
                        _listed(picks), _ask(slug, [r["id"]])) if picks else ""))
    offers = older.to_offer(folder) if folder and free(OFFER) and any(t["stage"] == "done" and t["kind"] not in NO_WORK for t in tickets["list"]) else []
    if offers:  # a game without a real piece gets it with its first one (tools/worktree.py create)
        add("request", [OFFER], "Ask you whether your game shall get what every new game has: %s" % _listed([offer[2] for offer in offers]),
            "python tools/older.py ask --project-dir %s writes the request, with every word of it. Commit that with log/events.jsonl. The page asks" % place)

    # ---- what the person plays
    def new_since(i):
        """Is there something new in the game since the person has answered about this?"""
        return said(i) <= fresh

    parted = {r["id"]: r["part"] for r in requests["list"]}

    def parts_of(t):
        return set(map_schema.parts_in(t["part"]) or [parted.get(t["request_ref"], "")])

    asked_at = {r["id"]: r["asked"] for r in requests["list"]}
    asked_at.update({e.get("ticket"): e.get("ts") or "" for e in studio_view.sound_events()
                     if e.get("project") == slug and e.get("type") == "ticket.created"})

    def mended(t):
        """What was not good enough at the first playing: is nothing of the same part open any more, so that a second one shows the difference?
        Where no part is named, only what came after their answer can be meant to mend it."""
        def meant(those, i):
            both = those & parts_of(t)
            return both and (any(both) or asked_at.get(i, "") > said(t["id"]))
        return not said(t["id"]) or not any(
            meant(parts_of(o), o["request_ref"] or o["id"]) and o["stage"] != "done" and o["kind"] != "playtest" and not aside(o) for o in tickets["list"]) \
            and not any(r["status"] == "draft" and meant({r["part"]}, r["id"]) and t["id"] not in r["waits_for"] for r in requests["list"])

    to_play = [t for t in can if planned and t["kind"] == "playtest" and t["stage"] in ("backlog", "ready", *BEGUN) and new_since(t["id"])
               and _built(t, tickets["list"], requests["list"], torn, aside) and mended(t)]
    ids = {t["id"] for t in to_play}
    whole = [r["id"] for r in state["map"]["rows"] if r["state"] == map_schema.IN_PROGRESS and r["open"] and ids.issuperset(r["open"]) and free(r["id"])
             and (at_once or state["stage_now"] != map_schema.STAGES[1])  # there the yes at the gate says it, which comes after this form
             and state["stage_now"] in map_schema.STAGES[map_schema.STAGES.index(r["stage"]):]]  # one of a later stage is asked about there
    add_tickets("play", to_play, "Ask you to play %s", _ask(slug, [t["id"] for t in to_play] + whole) + ' and "play": "game"' + (
        ". The same form asks whether these parts are done: %s" % ", ".join(whole) if whole else ""))

    def look(at_rest=True):
        """Somebody sees the game for the first time: beside the building, once when the first round is in the game and once for each place that
        is whole, and at rest, when nothing else is to be done about it but to play it and to decide. Returns whether one is due: the card of a
        big decision waits for that, so that its points stand there, and nothing else does."""
        all_, drafts_ = tickets["list"], [x for x in requests["list"] + experiments["list"] if x["status"] in ("draft", "approved", "ran")]
        landed = {e.get("ticket"): e.get("ts") or "" for e in studio_view.sound_events() if e.get("project") == slug and e.get("type") == "ticket.moved"
                  and (e.get("data") or {}).get("to") == "done"}
        real = [t for t in all_ if t["kind"] not in NO_WORK]
        done = {t["id"]: landed.get(t["id"], "") for t in real if t["stage"] == "done"}
        if not planned or not free(IDEAS) or not done or not (folder and studio_view._picture(folder)):
            return False
        seen = [q for q in asked if "%s %s" % (slug, IDEAS) in map(records.one_line, q["about"])]
        when = max([q["asked"] for q in seen if q["answered"] or q["state"] != question.CLOSED] + [e.get("ts") or "" for e in studio_view.sound_events() if e.get("project") == slug
                                             and e.get("type") == "note" and str(e.get("summary")).startswith(LOOKED)], default="")
        whole = [min(done.values())] + [max(done[i] for i in its) for its in of_places(folder, real).values() if done.keys() >= its]
        nothing_open = at_rest and when <= fresh and not (
            any(i["kind"] not in ("drafts", "finished", "play") for i in out)
            or any(t["stage"] in BEGUN and t["kind"] != "playtest" or t["stage"] in ("backlog", "ready") and t["kind"] not in NO_WORK
                   or t["stage"] == "blocked" and not free(t["id"]) for t in all_)
            or any(not x.get("waits_for") and not x.get("changed") and not left(x["id"]) for x in drafts_ if x["id"][0] == "E" or x["status"] == "draft")
            or any(w["project"] == slug and w["state"] == wish.WAITS for w in view.get("wishes", []))
            or any(q["project"] == slug and q["state"] == question.ANSWERED for q in view.get("questions", [])))
        grows = when < max(whole)
        if not grows and not nothing_open:
            return False
        if "designer" not in roles:
            told = [q["id"] for q in seen if q["answered"]]
            add("look", [IDEAS], "Look at your game with fresh eyes, for what would do it the most good", (
                "The designer agent, in the background, with %s and its task \"A look with fresh eyes\"%s%s. Go on with the next item meanwhile. Its points, at most two, become drafts "
                "(request.py new) and then one question, as in the last example, where the click is the yes to the draft: %s. When it has none, or you see none of them in its pictures: python tools/studio_events.py emit --type note --actor designer --project %s "
                "--summary \"%s: nothing that is worth their time\"") % (
                    place, ", and what they have said to earlier points: %s" % ", ".join("python tools/question.py show " + i for i in told) if told else "",
                    "" if nothing_open else ". The game still grows, and no building waits for this: what docs/spec.md and the open tickets bring anyway is no point",
                    _ask(slug, [IDEAS]), slug, LOOKED))
        return True

    # ---- the stage and its map. Where a ticket, a request or the history cannot be read, a part may be further than it seems
    stage, map_ = state["stage_now"], state["map"]
    if state["problems"] or map_["problems"] or any(STRAY not in p for p in tickets["problems"] + requests["problems"]):
        return out
    if not stage:
        look()
        return out
    gate, mine = state["gates"]["stages"][stage], [r for r in map_["rows"] if r["stage"] == stage]
    before = map_schema.STAGES[:map_schema.STAGES.index(stage)]
    mine += [r for r in map_["rows"] if r["stage"] in before and r["state"] in UNSETTLED]  # one that they want after all, or once more
    show = "python tools/game_map.py show --project-dir %s" % place
    yes = state["gates"]["stages"][before[-1]] if before else {}  # nothing else names a note that came with a yes
    wishes = '. With their yes to the stage before they said: "%s". What nobody has taken up of it belongs into the same form, or into a draft for each thing, with ' \
        "only the words about that one" % _short(yes["note"], 1000) if yes.get("state") == "approved" and yes.get("note") else ""

    def parts(*states):
        return [r for r in mine if r["state"] in states]
    def there(rows):
        """What every new game has: the form says it, and one click takes it where nothing has to be built."""
        whole = [r["id"] for r in rows if r["whole"] and not r["open"]]
        return (". In the game already is a part of %s: say so in the form, as show <part> does, and ask only for what it still asks" % _listed(
            [r["id"] for r in rows if r["has"]]) if any(r["has"] for r in rows) else "") + (
            ". Nothing has to be built for %s: one field with the choice \"What is there is enough\", suggested, with \"decides\": [\"needed <part>\", \"done <part>\"] for each; "
            "\"play\": \"game\" lets them try it" % _listed(whole) if whole else "")

    later_on = map_schema.STAGES[len(before) + 1:len(before) + 2]  # the stage behind this one
    if gate["state"] == "waiting":
        ahead = [r for r in map_["rows"] if r["stage"] in later_on and r["state"] == map_schema.DECIDE_LATER]
        if ahead and planned and before and free(later_on[0]) and not said(later_on[0]):  # both cards at one visit. The yes to this stage needs none of it
            add("parts", list(later_on), "Ask you what else your game shall get", (
                "The decision about %s stands on its card, and this beside it: the text says that it is about what comes after a yes there, and that nothing of it is "
                "built before. %s. Undecided: %s. %s. Then %s") % (DECIDED[stage], show, ", ".join(r["id"] for r in ahead), AS_SAID, _ask(slug, list(later_on))) + there(ahead))
        look()
        return out
    if gate["state"] == "rejected" and (not free(stage) or said(stage) <= gate["ts"] and not _came_of_it(view, asked, slug, stage, gate["ts"])):
        if free(stage):
            add("sent-back", [stage], "Go through what you want to be different",
                "The skill gate, step 8. Their note: %s. Then %s" % (_short(gate["note"], 200) or "none", _ask(slug, [stage])))
        return out
    if stage == map_schema.STAGES[0]:
        if any(r["state"] in map_schema.OPEN_STATES for r in mine):
            if free("concept"):
                add("concept", ["concept"], "Ask you what your game is to be", "%s. Open: %s. Then %s" % (
                    show, ", ".join(r["id"] for r in mine if r["state"] in map_schema.OPEN_STATES), _ask(slug, ["concept"])) + (
                        '. One field of it carries the decision about this stage, "gate": "concept", as in the first example: then no card comes after it'
                        if gate["state"] == "none" else ""))
            return out
    elif not planned:  # it decides what of the map is begun, and how
        by_form = _decided_in(slug)
        silent, lacks = by_form and not _says_what(folder), [r["id"] for r in map_["rows"] if r["stage"] == map_schema.STAGES[0] and r["state"] in map_schema.OPEN_STATES]
        if by_form and free("concept") and (silent or lacks and all(q["id"] == by_form or q["answered"] < yes["ts"] for q in answers_about("concept"))):
            add("concept", ["concept"], "Ask you what is still missing about your game", (
                "%s. They have said yes to the first stage, so this is one small question with only what is missing, and no field with \"gate\". %sOpen: %s. Then %s") % (
                    show, "The plan waits for it: their pages do not say yet what the game is. " if silent else "The plan does not wait for it. ",
                    ", ".join(lacks) or "Hook and Core loop in docs/concept.md", _ask(slug, ["concept", *lacks])))
        theirs = next((q for q in asked if q["state"] == question.OPEN and "%s story" % slug in map(records.one_line, q["about"])), None)
        assumed = at_once and theirs and running.age(theirs["asked"]) >= sketch.WAITED
        if silent or not free("story") and not assumed:  # a plan is built on the story, and they have not said yet which one it is
            return out
        story = ("Which story it is they have not said yet. So the plan goes by the one that %s suggests, and says in its first lines that this is assumed. Nothing of it goes "
                 "onto their page, and the question stays open. " % theirs["id"]) if assumed else ""
        if free("plan") and "tech-lead" not in roles and making and tried and not written:
            add("plan", ["plan"], "Write the plan of your game", story + (
                "The tech-lead agent writes docs/spec.md and the first tickets of %(place)s, in the background%(wishes)s. The sketch is still being drawn, but its rules stand: "
                "the agent goes by them, by Assets/ASSUMED.txt and by Assets/Talk.txt beside them (python tools/sketch.py show --project-dir %(place)s says where they lie), and reads "
                "them once more before it hands over. "
                "Commit what it has written, and ask nothing yet: this list names the plan again when the sketch can be played%(differs)s") % {
                    "place": place, "wishes": wishes, "differs": differs})
        elif free("plan") and "tech-lead" not in roles and not making:
            text, how = ("Show you the plan of your game", "The plan is there: docs/spec.md and the tickets of %s. When git status --short names one "
                         "of them, its writing was cut off: the tech-lead agent finishes it first.") if written else \
                ("Write the plan of your game", "The tech-lead agent writes docs/spec.md and the first tickets of %s.")
            unnamed = [r["id"] for r in parts(map_schema.NOT_STARTED) if r["stage"] == stage]
            how += " No ticket names these parts, which they want: %s. First the tech-lead agent adds each to the `part:` line of the ticket that builds it, " \
                "or says who builds it." % ", ".join(unnamed) if written and unnamed else ""
            how += "%s." % wishes[1:].replace("%", "%%") if wishes else ""
            how += " Its story stands as a line in docs/story.txt: that goes into `show` too, first, and the card draws it." if _line_of_story(folder) else ""
            how += " Their last answer was no yes: python tools/question.py show %s." % told["id"] if told else ""
            shown = sketch.of(folder) if folder else None
            if unmade:
                text += ". The second sketch did not come, so it goes by the first"
                how += (" %s is blocked, the second sketch%s. So what they wanted to be different belongs into the plan, and the question says in "
                        "its text that the second sketch did not come, and what of this is in the plan." % (drawn["id"], unmade)).replace("%", "%%")
            if shown:
                how += (" What they have said about the sketch since then (python tools/wish.py list --all) belongs into it first. The sketch is %s." if written else
                        " It goes by the sketch, %s, and by what they have said about it (python tools/wish.py list --all).") % (
                    fc.typed(shown["copy"], fc.TOOLS_DIR.parent).replace("%", "%%")) + (differs[1:] + "." if differs else "")
                if written and (tried or shown["done"]) > max((asked_at.get(t["id"], "") for t in tickets["list"]), default=""):
                    how += " This sketch is newer than the plan: unless that was done since, the plan is changed by it first."
            add("plan", ["plan"], text, story + "%s %s: %s. The text says which numbers in it they will feel, such as a speed, a gap or "
                "the lives, that the studio chose them, and that they can have others tried out later" % (how % place, (
                    "They have decided that the studio does not wait for their yes: building begins once the question is there, with docs/spec.md in `show`, and the page says so"
                    if at_once else "Nothing is built before the yes"), _ask(slug, ["plan"]) + (' and "play": "sketch"' if shown else "")))
        shows = [q for q in asked if q["state"] == question.OPEN and _shows_plan(q, slug)]
        its = sketch.of(folder) if written and not making else None
        cut = bool(its) and _cut(slug, max(tried or its["done"], told.get("answered", "")))
        if not begins and (shows and "tech-lead" not in roles or cut):
            t = _first_of_plan(folder, tickets["list"], [Path(name).stem for q in shows for name in q["show"]])
            if t and not shows and (t["stage"] != "ready" or "tech-lead" in roles and t["id"] not in moved):
                t = None  # the tech lead has not come to it yet, or is changing it
            anew = bool(t) and _of_an_older_sketch(folder, t["id"])
            old = bool(t) and not anew and t["id"] in tested and _other_by_now(folder, t["id"])
            if t and t["id"] not in held and (anew or old or t["id"] not in tested):
                add("build", [t["id"]], "Write the tests of the first piece %s" % ("while you read the plan" if shows else "beside the plan"), (
                    "%(first)sTests are no game, so they need no yes to the plan, and with one the building begins at once. %(before)sThen the qa agent in the background, step 3 of "
                    "/build%(what)s. %(id)s stays in ready until the yes: no stage building, and no builder") % {"id": t["id"], "first": "" if shows else (
                        "Commit what the tech-lead agent has written until now, and once more when `create` names a file of its that has come since. " if "tech-lead" in roles else
                        "Commit the plan, and first do the item plan: the person waits for that question. "), "before": (
                        "python tools/worktree.py update --project-dir %s %s" % (place, t["id"]) + " brings the plan as it is now into its copy. " if old else
                        ("" if t["stage"] == "ready" else "python tools/ticket.py move --project-dir %s %s ready, and commit that. " % (place, t["id"])) + (
                            "" if sketch.copy_of(folder, t["id"]) and not anew else
                            "python tools/worktree.py create --project-dir %s %s lays the %ssketch into its copy. " % (place, t["id"], "newer " * anew))),
                        "what": ", with what is different in the plan or in the numbers of the sketch since its tests were written" if old else ""})
        return out

    # What they have said while the card of the stage before still waited counts as well
    began = max((state["gates"]["stages"][s]["ts"] for s in before[:-1]), default="")
    undecided = [] if said(stage) > began else parts(map_schema.DECIDE_LATER)
    if undecided and free(stage):
        add("parts", [stage], "Ask you which parts your game needs in this stage",
            "%s. Undecided: %s. %s. Then %s" % (show, ", ".join(r["id"] for r in undecided), AS_SAID, _ask(slug, [stage])) + there(undecided) + wishes)
    start = [r for r in parts(map_schema.NOT_STARTED) if free(r["id"]) and not (uncut and r["id"] == OF_PLACES)]
    noes = {r["id"]: _noes(slug, r["id"], tickets["list"], requests["list"], said(r["id"])) for r in start}
    if start:
        add("start", [r["id"] for r in start], "Begin with: %s" % _listed(['"%s"' % r["title"] for r in start]),
            "%s. When a ticket that is there builds one of them, nobody is asked: the tech-lead agent adds the part to its `part:` line, as in part: controls, "
            "one-round, and you commit that (the ticket of a request keeps its line). For the others the skill walk-the-map, with %s. When the game has one of them already, the same form asks "
            "whether it is done like this" % (show, ", ".join(r["id"] for r in start)) + "".join(
                ". They said no to %s: first ask what they want of %s instead, or whether the game needs it" % (_listed(ids), part)
                for part, ids in noes.items() if ids) + there(start) + (wishes if not undecided else ""))
    # In the first stage nothing is built, so what came of a wish waits for the gate, and the gate not for it
    offered = {thing for q in asked if q["state"] == question.OPEN and q["project"] == slug for f in q["fields"] for c in f["choices"]
               for verb, thing in question._deeds_of(c) if verb == "approve"}  # an idea of the studio's that they have not answered yet holds no card back
    loose = stage != map_schema.STAGES[0] and _loose(tickets["list"], [r for r in requests["list"] if r["id"] not in offered], experiments["list"], aside)
    ready = [r for r in parts(map_schema.WORK_FINISHED) if free(r["id"]) and new_since(r["id"])]
    by_gate = [r["id"] for r in map_schema.carried(ready, stage)]  # their yes at the gate says it of these too: one card, and not two
    settled = all(r["id"] in by_gate for r in parts(*UNSETTLED)) and not any(r["open"] for r in mine)
    if at_once and stage == map_schema.STAGES[1]:  # only what they say after playing is missing, or what the first stage lacks: the gate stands beside it
        played = {t["id"] for t in tickets["list"] if t["kind"] == "playtest" and t["stage"] in ("backlog", "ready", *BEGUN)
                  and _built(t, tickets["list"], requests["list"], torn, aside)}
        built = all(t["stage"] == "done" or t["id"] in played or aside(t) for t in tickets["list"])  # one that names no part counts, too
        settled = built and all(not free(r["id"]) if r["state"] == map_schema.NOT_STARTED else played.issuperset(r["open"]) for r in mine if r["stage"] == stage)
    ends = not undecided and settled and len(parts(map_schema.DECIDE_LATER)) < len(mine) and not loose
    # The parts of the second stage come one after the other within the hour, so they all wait for its gate. Those of the third only when nothing else is left
    done = [r for r in ready if r["id"] not in by_gate or not ends and stage != map_schema.STAGES[1]]
    if done:
        add("finished", [r["id"] for r in done], "Ask you whether this is done: %s" % _listed(['"%s"' % r["title"] for r in done]),
            "%s. Then %s" % (show, _ask(slug, [r["id"] for r in done])))
    first_look = look(not undecided and not parts(map_schema.NOT_STARTED))
    if free(stage) and "producer" not in roles and ends and not news_of_it and not first_look and not _as_it_was(slug, stage, gate, fresh):
        points = [q["id"] for q in asked if q["state"] == question.OPEN and "%s %s" % (slug, IDEAS) in map(records.one_line, q["about"])]
        add("gate", [stage], "Get everything together, so that you can say yes or no to %s" % DECIDED[stage], "The skill gate with %s %s" % (stage, slug) + (
            ". The brief also names the points of the look with fresh eyes, in a sentence each: python tools/question.py show %s" % points[0] if points else "") + (
            wishes + ". Look into that first: after this gate nothing names it any more" if wishes else ""))
    return out


def _line_of_story(folder):
    return story.of(folder) if folder else None


def _story_news(slug):
    """What the person has changed or taken in the story of this game, and nobody has looked yet what it means: the events, the oldest first."""
    mine, until = [], ""
    for e in studio_view.sound_events():
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("type") == "project.created" and e.get("project") == slug:
            mine, until = [], ""
        elif e.get("project") == slug and e.get("type") in ("story.changed", "story.taken") and e.get("actor") == "human":
            mine.append(e)
        elif e.get("project") == slug and e.get("type") == "note" and str(e.get("summary")).startswith(FOLLOWED):
            until = max(until, str(data.get("until") or ""))
    return [e for e in mine if (e.get("ts") or "") > until]


def _still(slug):
    """Have they let their story be for a minute? Else they are in the middle of it."""
    news = _story_news(slug)
    return not news or not 0 <= running.age(news[-1].get("ts")) < STILL


def _in_the_middle():
    """How many changes in a story are younger than a minute: they are saved together."""
    return len(_guarded(lambda: [e for e in studio_view.sound_events() if e.get("type") in ("story.changed", "story.taken") and e.get("actor") == "human"
                                 and 0 <= running.age(e.get("ts")) < STILL]))


def _draws(view, slug):
    return any(a["project"] == slug and a["role"] == "designer" and not a["quiet"] for a in view.get("working", []))


def _moments_of(folder, news):
    """The tickets that build the moments which these changes are about. All that the line names, when one of these moments is not in it any more."""
    found = _line_of_story(folder) if news else None
    if not found:
        return set()
    by_id, about = {one["id"]: one["piece"] for one in found["moments"] if one["piece"]}, set()
    for e in news:
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        about |= set(data["differs"]) if isinstance(data.get("differs"), dict) else {story.id_of(str(data.get("moment") or ""))}
    there = {one["id"] for one in found["moments"]}
    return {by_id[i] for i in about if i in by_id} if about <= there else set(by_id.values())


def _told_of(e):
    """One change of theirs in the story, for who has to follow it up."""
    data = e.get("data") if isinstance(e.get("data"), dict) else {}
    if e["type"] == "story.taken":
        return "they took %s, in which this is different: %s" % (data.get("draft"), ", ".join("%s (%s)" % one for one in data["differs"].items()) if isinstance(data.get("differs"), dict) else "see it")
    return "%s: before \"%s\", now \"%s\"" % (data.get("moment"), _short(str(data.get("before") or ""), 300), _short(str(data.get("after") or ""), 300))


def _round(folder, asked, slug):
    """(the number of the next round of ways, those of it that are drawn and sound). What a question has shown is of an older round."""
    shown = {name for q in asked if q["project"] == slug for name in question.ways(q)}
    there = [m for m in (question.WAY.fullmatch("%s/%s" % (drafts.FOLDER, p.name)) for p in (folder / drafts.FOLDER).glob("story-*.txt")) if m]
    number = max((int(re.sub(r"\D", "", m[1])) for m in there), default=1)
    number += any(m[0] in shown for m in there if int(re.sub(r"\D", "", m[1])) == number)
    return number, sorted(m[1] for m in there if re.fullmatch("story-%d[a-z]" % number, m[1]) and not question.wrong_way(folder, m[0]))


def _ways_anew(view, q):
    """For a question whose ways were drawn from a story that is another one by now."""
    folder = next((g["dir"] for g in studio_view.list_games(fc.load_studio_json())[0] if g["slug"] == q["project"]), None)
    number, there = _round(folder, _asked(view), q["project"]) if folder else (1, [])
    if len(there) > 1:
        return ". The ways in it were drawn from a story that was changed since. New ones are there: %s. Commit them, take the question back, and ask anew with them in " \
            "place of the old ones" % _listed(there)
    return ". The ways in it were drawn from a story that is another one by now. So first the designer agent, in the background, for its task \"Another way for the story\" and the " \
        "same words of theirs: docs/drafts/story-%da.txt and so on, from docs/story.txt as it is now. Take the question back when they are there, and ask anew with them" % number


def _story(view, asked, slug, place, folder, roles, tickets, news):
    """[(ids, text, how)] of what is to be done about the story of one game. A game that tells none has none of this."""
    out, found = [], _line_of_story(folder)
    tells = "python tools/studio_events.py emit --type note --actor tech-lead --project %s --summary " % slug
    if folder and not found and "tech-lead" not in roles and not (folder / story.FILE).is_file() and _spec_begun(folder) \
            and any(t["kind"] not in NO_WORK for t in tickets) and _tells_one(folder) \
            and not any(e.get("project") == slug and e.get("type") == "note" and str(e.get("summary")).startswith(NO_LINE) for e in studio_view.sound_events()):
        out.append((["line"], "Write down your story as a line, so that you can see how it goes on", (
            "The tech-lead agent, in the background, for %s: docs/story.txt, as \"The story as a line\" in its page says, from docs/design.md, docs/spec.md and the words in "
            "Assets/Talk.txt. It changes nothing in them. Then python tools/story.py check %s, and commit it. Nothing waits for it. When nothing happens in this game that "
            "could be told: %s\"%s\"") % (place, place, tells, NO_LINE)))
    wrong = story.faults(folder) if folder and "tech-lead" not in roles else []
    if wrong:  # until then the person can change nothing in it
        out.append((["mend"], "Mend what cannot be read in your story", (
            "The tech-lead agent, in the background, for %s: docs/story.txt, and nothing of what happens in it: %s. Then python tools/story.py check %s, and commit it") % (
                place, "; ".join(wrong[:5]), place)))
    if not found:
        return out
    last = news[-1]["ts"] if news else ""
    if news and "tech-lead" not in roles and _still(slug):
        out.append((["changed"], "See what your change in the story means for your game", (
            "The tech-lead agent, in the background, for %s and its task \"A change in the story\". What the person has changed: %s. All of it: python tools/story.py show %s, and once it is saved "
            "git log -p -3 -- %s/docs/story.txt. "
            "Their click is the sign-off for it. Commit what the agent has written, hand what it says about a ticket in work to whoever builds that, and then, in these words: "
            "%s\"%s\" --set until=%s") % (place, "; ".join(map(_told_of, news[-12:])), place, place, tells, FOLLOWED, last)))
    wishes = sorted((w for w in view.get("wishes", []) if (w["project"], w["kind"], w["state"]) == (slug, "story", wish.WAITS)), key=lambda w: w["made"])
    if not wishes or "designer" in roles or not _still(slug) or "%s %s" % (slug, wishes[0]["id"]) in _in_hand(view):
        return out
    w = wishes[0]
    if any("%s %s" % (slug, w["id"]) in map(records.one_line, q["about"]) for q in asked):  # shown, answered and never taken up
        out.append(([w["id"]], "Tell you what came of your wish for the story", "python tools/wish.py take %s --answer \"<what they chose, or that the story stays>\"" % w["id"]))
        return out
    at = next((one["name"] for one in found["moments"] if w["about"] == "story " + one["id"]), "")
    number, there = _round(folder, asked, slug)
    if len(there) < 2:
        names = ["docs/drafts/story-%d%s.txt" % (number, letter) for letter in "abc"]
        out.append(([w["id"]], "Draw two or three ways in which your story could go%s" % (' at "%s"' % _short(at, 60) if at else ""), (
            "The designer agent, in the background, for %s, with python tools/wish.py show %s and its task \"Another way for the story\": %s, and %s when there is a third that is truly "
            "another one.%s Go on with the next item meanwhile. The wish is taken up when the question stands") % (
                place, w["id"], _listed(names[:2]), names[2], " %s is there and sound already." % _listed(there) if there else "")))
        return out
    choices = [{"id": name[-1], "label": "<the name of %s>" % name, "means": "<what becomes better, and what is lost>", "story": "docs/drafts/%s.txt" % name, "decides": ["take-story " + name],
                "outcome": "Your story goes like this from now on. The studio looks what that changes in your game."} for name in there[:3]]
    out.append(([w["id"]], "Show you %s in which your story could go" % ("two ways" if len(there) == 2 else "three ways"), (
        "They are drawn: %s. Commit them. Then %s, as in the example \"Another way for your story\", with this field: %s. Then python tools/wish.py take %s --answer \"<that the ways "
        "stand on the page>\"") % (", ".join("python tools/story.py show %s %s" % (place, name) for name in there), _ask(slug, [WAYS, w["id"]]), json.dumps(
            {"id": "way", "label": "Which way shall it go?", "words": "may", "suggest": "<a, b or c>", "choices": choices + [
                {"id": question.NONE, "label": "Leave it as it is", "outcome": "Your story stays as it was."}]}, ensure_ascii=False), w["id"])))
    return out


def _tells_one(folder):
    """Does the person's own page tell a story?"""
    try:
        return bool(records.section_text(records.read_text(folder / "docs" / "design.md"), "Story"))
    except (OSError, ValueError):
        return False


def _cut(slug, since):
    """Is the plan newer than `since`, when the rules of the sketch changed last or the person said what is to be different: a ticket of it was made or
    moved after that, or a tech lead has ended its work on it? Of one that has named no game the log says "studio"."""
    return any((e.get("ts") or "") > since and (e.get("project") == slug and e.get("type") in ("ticket.created", "ticket.moved") and e.get("actor") == "tech-lead"
                                                or (e.get("type"), e.get("actor")) == ("agent.stopped", "tech-lead") and e.get("project") in (slug, "studio", "", None)) for e in studio_view.sound_events())


def _first_of_plan(folder, tickets, shown):
    """The ticket of a plan that grows out of the sketch (tools/grow.py), or None. Its tests need not wait for the yes to the plan. shown: what the
    question about it shows. A ticket of these stays as it is, for an answer to another text would not count."""
    import grow  # here: it is asked about a game with an open plan alone
    mine = [t for t in tickets if t["kind"] not in NO_WORK and t["stage"] in ("backlog", "ready") and not t["request_ref"] and not t["experiment_ref"]]
    first = min(mine, key=lambda t: (t["stage"] != "ready", t["id"]), default=None)
    return first if first and folder and (first["stage"] == "ready" or first["id"] not in shown) and grow.comes_from(folder, first) else None


def _of_an_older_sketch(folder, tid):
    """Did the game in the copy of this ticket grow out of a sketch that is not the newest?"""
    import grow  # here, as above
    copy = sketch.copy_of(folder, tid)
    return bool(copy) and bool(grow.from_another(folder, tid, copy))


def _other_by_now(folder, tid):
    """Does the plan say something else about this ticket than what its copy has, where its tests were written, or has the person found other numbers
    in the sketch since?"""
    import grow  # here, as above
    copy = sketch.copy_of(folder, tid)

    def said(game):
        body = records.split_front_matter(records.read_text(game / "tickets" / (tid + ".md")))[1]
        return [records.section_text(body, name) for name in ("Acceptance criteria", "Out of scope")], records.read_text(game / "docs" / "spec.md")
    try:
        return bool(copy) and (said(Path(folder)) != said(copy) or bool(grow.later(folder, tid, copy)[1]))
    except OSError:
        return False


def _events_of(slug):
    """What the log says of this game, and nothing of an older one that had its name."""
    events = [e for e in studio_view.sound_events() if e.get("project") == slug]
    return events[max((at for at, e in enumerate(events) if e.get("type") == "project.created"), default=0):]


def _unmended(slug):
    """The tickets to which somebody has said no since they were handed over, and whose builder has saved nothing since the first of these."""
    events = _events_of(slug)
    saved = {e.get("ticket"): e.get("ts") or "" for e in events if (e.get("type"), e.get("actor")) == ("ticket.saved", "builder")}
    return {tid for tid, nos in worktree.said_no(events).items() if saved.get(tid, "") <= (nos[0].get("ts") or "")}


def _line(slug, tickets):
    """({ticket: (the one that it was begun on, whether that is in the game)}, the tickets for which qa has saved tests, those whose builder is
    still at work and has called its rules green), by the log (`worktree.py create --after`)."""
    events, by_id, tested = _events_of(slug), {t["id"]: t for t in tickets}, set()
    for e in events:
        if e.get("type") in ("ticket.copied", "ticket.landed") and not worktree.data_of(e).get("goes_on"):
            tested.discard(e.get("ticket"))
        elif e.get("type") == "ticket.saved" and e.get("actor") == "qa":
            tested.add(e.get("ticket"))
    return {tid: (by_id[after], landed or by_id[after]["stage"] == "done") for tid, (after, landed) in worktree.begun_after(events).items()
            if after in by_id and tid in by_id}, tested, {tid for tid in worktree.rules_green(events) if by_id.get(tid, {}).get("stage") == "building"}


def _waits(t, before, tested, green):
    """Does a ticket in work wait for the one that it was begun on? Its tests wait for nothing, its code until the rules of that one are green or
    it is handed over, the looking at it only for what is blocked before it, and its yes until that one is in the game: what stands in qa was looked at."""
    line = _line_of(t["id"], before)
    if not line or t["stage"] == "building" and t["id"] not in tested:
        return False
    return t["stage"] == "qa" or any(one["stage"] == "blocked" for one in line) or (
        t["stage"] == "building" and line[0]["stage"] not in worktree.MAY_LAND and line[0]["id"] not in green)


def _line_of(tid, before):
    """The tickets that have to be in the game before this one, the one that it was begun on first. One further on that was given up is the last:
    until what was begun on it has landed without it, nothing can be built on that."""
    found = []
    while True:
        one, landed = before.get(tid, (None, True))
        if landed or one in found or one["given_up"] and not found:
            return found
        found.append(one)
        if one["given_up"]:
            return found
        tid = one["id"]


def _after(work, before, tested, green):
    """What comes first for those that were begun on another one, for a conversation that has nothing but this list."""
    out = ""
    for t in work:
        one, landed = before.get(t["id"], (None, True))
        if one and t["stage"] in BEGUN and not _waits(t, before, tested, green):
            out += ". %s was begun on %s, which " % (t["id"], one["id"]) + (
                "was given up. `worktree.py update` says what becomes of it" if one["given_up"] and not landed else
                "is not in the game yet. Now it gets its tests" if t["id"] not in tested else
                "is not in the game yet: first `worktree.py update`, then its step 5 without `verify`" if t["stage"] == "review" and not landed else
                "is still being built, and its rules are green. When the files of %s are its own: first `worktree.py update`, then its builder. "
                "Else it waits until that one is handed over" % t["id"] if one["id"] in green and not landed else
                "is %s: first `worktree.py update`" % ("in the game" if landed else "handed over") + (", then its builder" if t["stage"] == "building" else ""))
    return out


def _tests_ahead(tickets, before, tested):
    """The command that begins the tests of the next ticket while this one is built, as long as no more than worktree.LINE go on together. The pieces after the first one
    are small and mostly have files of their own: then a second one begins on the same ticket, beside the one that was begun there, and need not wait for it."""
    def first(tid):  # the one that all of them stand on
        return next(iter(_line_of(tid, before)[::-1]), {"id": tid})["id"]
    def goes_on(tid):
        together = sum(t["stage"] in BEGUN and first(t["id"]) == first(tid) for t in tickets)
        return together < worktree.LINE and not any(one["stage"] == "blocked" for one in _line_of(tid, before))
    behind = [one["id"] for one, landed in before.values() if one and not landed]
    begun = [t["id"] for t in tickets if t["kind"] not in NO_WORK and t["stage"] in BEGUN and (t["id"] in tested or t["stage"] != "building") and goes_on(t["id"])]
    last, beside = ([tid for tid in begun if behind.count(tid) == n] for n in (0, 1))
    create = " gets its copy and its tests now: python tools/worktree.py create --project-dir %%(place)s <its id> --after %s"
    return (". One whose `## Files` are its own, beside what was begun on %s already," % beside[0] + create % beside[0] if beside else "") + (
        ". One that has to wait for %s" % " or ".join(last) + create % last[-1] if last else "")


def _next(view, asked, slug, title, state, folder):
    """The item of a game that has none: nothing waits for the person, nobody is at work, and they have not said since how it goes on.
    What waits for a newer studio does not stop the game: they are asked about all the rest, and not about that."""
    if any(one.split(" ")[0] == slug for one in _in_hand(dict(view, faults=[]))) or any(w["game"] == slug for w in view.get("waiting", [])) \
            or any(q["project"] == slug and q["state"] != question.CLOSED for q in view.get("questions", [])) \
            or any(a["project"] == slug and not a["quiet"] for a in view.get("working", [])) or _story_news(slug):
        return []
    told = {q["id"]: q["answered"] for q in asked if q["answered"] and "%s next" % slug in map(records.one_line, q["about"])}
    sketches, tickets = _apart(state["tickets"]["list"])
    thrown = {t["id"] for t in sketches}
    since = [n["ts"] for n in view.get("news", []) if n["project"] == slug and n["kind"] in ("ticket." + "done", "experiment.applied") and n["id"] not in thrown]
    stage, fresh = state["stage_now"], max(since, default="")
    for e in studio_view.sound_events():
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("project") == slug and studio_view._decided(e) and e["type"] != "wish.made" and not data.get("answer") \
                and data.get("question") not in told:  # what was written down out of an answer is as old as that answer
            since.append(e.get("ts") or "")
    if told and max(told.values()) > max(since, default=""):
        return []
    gates = state["gates"]["stages"].values()
    last = max(gates, key=lambda g: g["ts"], default={}) if all(g["state"] == "approved" for g in gates) else {}
    wrong, rows = _wrong(state), [r for r in state["map"]["rows"] if r["stage"] == state["stage_now"]]
    blocked, over = [t for t in tickets if t["stage"] == "blocked"], studio_view.over(state)
    blocked = [t["id"] for t in blocked if not t["given_up"] and not {t["request_ref"], t["experiment_ref"]} & over]
    waits = {r["id"]: r["waits_for"] for r in state["requests"]["list"] if r["waits_for"]}  # nothing on the list brings about what they wait for
    drafts = [x["id"] for x in state["requests"]["list"] + state["experiments"]["list"]
              if x["status"] == "draft" and not x["ready"] and not x.get("waits_for") and not x.get("changed")]
    played = [t["id"] for t in tickets if t["kind"] == "playtest" and t["stage"] not in ("done", "blocked")]
    aside = {a.partition(" ")[2] for one in view.get("faults", []) for a in one["about"] if a.startswith(slug + " ")}
    blocked, drafts, played = ([i for i in ids if i not in aside] for ids in (blocked, drafts, played))
    waits = {i: of for i, of in waits.items() if i not in aside}
    left = blocked + drafts + played + [*waits] + [r["id"] for r in rows if r["state"] in (map_schema.DECIDE_LATER, *UNSETTLED) and r["id"] not in aside]
    lie = ["They have put off %s, which cannot go on: ask about it too." % _listed(blocked)] if blocked else []
    lie += ["They have left %s for now: ask about it too, about each in a field whose id is its own in small letters, such as %s." % (
        _listed(drafts), drafts[0].lower())] if drafts else []
    lie += ["They were not content with %s, and nothing is under way for it: ask whether it is good enough now." % _listed(played)] if played else []
    lie += ["Their wish %s waits for %s and comes no sooner: ask about it too." % (i, _listed(of)) for i, of in waits.items()]
    lie += ["Ask nothing about %s: that waits for a newer studio, and the page says so." % _listed(sorted(aside))] if aside else []
    if stage and _as_it_was(slug, stage, state["gates"]["stages"][stage], fresh):
        note = _short(state["gates"]["stages"][stage]["note"], 1000)
        lie.append("They have sent this stage back%s, and nothing in the game has changed since: ask what is still to be different, or whether it is good as it is." % (
            ' with the words "%s"' % note if note else ""))
    if last.get("note") and last["ts"] > max(told.values(), default=""):  # no stage comes after this one that would name it
        lie.append('With their yes to the last stage they said: "%s". What nobody has taken up of it belongs into the same form.' % _short(last["note"], 1000))
    how = "This holds it back: %s. Mend it. What only the person can say:" % "; ".join(_short(p, 300) for p in wrong[:3]) if wrong else \
        (" ".join(lie) or "Nothing is open in it, and nothing waits.") + " python tools/game_map.py show --project-dir %s says how far it is. Then" % (
            fc.typed(folder, fc.TOOLS_DIR.parent) if folder else slug)
    return [_item("next", slug, title, ["next"], "Find out what holds your game back" if wrong else "Ask you how your game goes on",
                  "%s %s" % (how, _ask(slug, ["next", *left])))]


def _wrong(state):
    """What cannot be read or does not fit in the files of a game, in sentences: it holds a stage back, or a ticket, or an experiment."""
    return [p for part in (state, *(state[k] for k in ("map", "tickets", "requests"))) for p in part["problems"]] + [
        "%s: %s" % (x["id"], x["problem"]) for x in state["experiments"]["list"] if x["problem"] and x["status"] not in ("draft", "abandoned")]


def _apart(tickets, state=None):
    """(the tickets of sketches, the others), or in place of the others this state with only them."""
    others = [t for t in tickets if t["kind"] != SKETCH]
    return [t for t in tickets if t["kind"] == SKETCH], dict(state, list=others) if state else others


def _says_what(folder):
    """Do the person's pages say what the game is? The first form asks for both."""
    try:
        page = records.read_text(folder / "docs" / "concept.md")
    except (TypeError, OSError, ValueError):  # TypeError: nobody knows where the game lies
        return False
    return all(records.section_text(page, heading) for heading in sketch.WHAT)


def _decided_in(slug):
    """The question in whose answer the first stage got its yes, "" when that was said on its card or in the conversation."""
    last = next((e for e in reversed(studio_view.sound_events()) if e.get("project") == slug and e.get("type") == "gate.decided" and e.get("actor") == "human"
                 and (e.get("data") or {}).get("gate") == map_schema.STAGES[0]), {})
    return (last.get("data") or {}).get("question") or ""


def _came_into(slug, tid, stage):
    """When this ticket came into this stage, each time, the last one at the end."""
    return [e.get("ts") or "" for e in studio_view.sound_events() if e.get("project") == slug and e.get("ticket") == tid and e.get("type") == "ticket.moved"
            and (e.get("data") or {}).get("to") == stage]


def _tried(slug, tid):
    """When the stand-ins played the rules of this sketch last, "" when they never did. After a change of the rules they play again."""
    return max((e.get("ts") or "" for e in studio_view.sound_events() if e.get("project") == slug and e.get("ticket") == tid and e.get("type") == "ticket.tried"), default="")


def _second(slug, tid, first):
    """What a sketch was to change that came after the first one, for the end of a sentence: the person's words from between the two."""
    events = studio_view.sound_events()
    made = min((e.get("ts") or "" for e in events
                if e.get("project") == slug and e.get("ticket") == tid and e.get("type") == "ticket.created"), default="~")
    said = [w["text"] for w in wish.read(events).values() if w["project"] == slug and first["done"] < w["made"] <= made]
    return ', which was to change this: "%s"' % _short(" ".join(said), 160) if said else ", which was to be another one than the first"


def _sketch(slug, place, t, copy):
    """(text, how) of a sketch that has its ticket already, and nobody is at work on it."""
    it, agent = {"place": place, "id": t["id"]}, "the builder agent in the background, with the ticket, its copy and .claude/skills/build/sketch.md"
    if t["stage"] == "review":
        came = _came_into(slug, t["id"], "review")
        no = "It was sent back once already, and not a second time: when nobody can play it, it goes to blocked" if len(came) > 1 else \
            "Only when something keeps somebody from playing it to the end or from reading it: once more " + agent + ", and what is in the way"
        late = "Hand it over now, with what you have seen of it: it has stood in review for more than ten minutes, and they could be playing it. " if \
            came and running.age(came[-1]) > LOOKED_AT else ""
        return "Look at the sketch of your game, so that you can play it", late + (
            "python tools/sketch.py show --project-dir %(place)s says where its copy lies. Open .studio/looks.png in there, or look.png: one picture that is there is "
            "enough, also from before its last change, and none is made of a later moment. What one can play to the end and read is theirs at once: python tools/ticket.py move --project-dir %(place)s "
            "%(id)s done, and commit that with the builder's answer and what is not beautiful yet, for the plan is written from it (/build, \"A sketch\"). " % it + no)
    if t["stage"] in ("backlog", "ready"):
        return "Make a quick sketch of your game that you can play", (
            "Its ticket %(id)s is there. When git status --short names it, commit it with log/events.jsonl. When python tools/worktree.py list --project-dir %(place)s "
            "shows no copy of it: python tools/worktree.py create --project-dir %(place)s %(id)s. Then " % it + agent + ". Go on with the next item meanwhile")
    return "Go on with the sketch of your game", (
        ("%(id)s was cut off. " + ("What is in its copy counts (python tools/worktree.py list --project-dir %(place)s). Now " if copy else
                                   "Its copy is not here: python tools/worktree.py create --project-dir %(place)s %(id)s. Then ")) % it + agent +
        ", to finish what is there and not to begin anew. Go on with the next item meanwhile")


def _stopped(view):
    """What to say of the agents that are at work on a ticket that the person has just given up, or whose request they have stopped."""
    return [". They have %s: end the %s agent that is at work on it" % (("given %s up" if t["given_up"] else "stopped what %s is for") % t["id"], a["role"])
            for slug, state in view.get("game", {}).items()
            for t in state["tickets"]["list"] if t["stage"] == "blocked" and (t["given_up"] or {t["request_ref"]} & studio_view.over(state))
            for a in view.get("working", []) if a["project"] == slug and a["ticket"] == t["id"] and not a["quiet"]]


def _outlived(view, dirs):
    """What to do with the sketches of games whose second gate has its yes: the game itself shows more by now."""
    out = []
    for slug, state in view.get("game", {}).items():
        gate = state["gates"]["stages"].get(map_schema.STAGES[1]) or {}
        for t in _apart(state["tickets"]["list"])[0] if gate.get("state") == "approved" and dirs.get(slug) else []:
            if t["stage"] == "done" and sketch.copy_of(dirs[slug], t["id"]):
                out.append(". The sketch of %s has done its work: python tools/worktree.py remove --project-dir %s %s" % (
                    slug, fc.typed(dirs[slug], fc.TOOLS_DIR.parent), t["id"]))
    return out


def _drawn(folder):
    """When the newest pictures of how the game may look were begun, as the log writes a time, "" when nobody can say: an answer that comes
    while the designer is drawing is in none of them."""
    try:
        first = min((studio_view._log_time(datetime.fromtimestamp(drafts.file_of(folder, name).stat().st_mtime, timezone.utc)) for name in drafts.newest(folder)[1]), default="")
        return max((e["ts"] for e in studio_view.sound_events() if (e.get("type"), e.get("actor")) == ("agent.started", "designer") and e["ts"] <= first), default=first)
    except (AttributeError, OSError, ValueError, OverflowError, TypeError):
        return ""


def _in_styles(folder, place, real=False, has_look=False):
    """What is there of the pictures that wait to be shown, in which styles each is seen whole, and in which it is still being drawn. A picture that was changed since has
    to be drawn in them again. real: they have asked for that style. A scene is shown in it each time. has_look: it is one of a game that looks like something already, so
    no drawings take its place."""
    names = [drafts.SCENE] if drafts.scene_of(folder) else drafts.newest(folder)[1]
    there, comes, lacks = {}, {}, []
    for name in names:
        since = (drafts.scene_of(folder) if name == drafts.SCENE else drafts.file_of(folder, name)).stat().st_mtime
        files = {style: [folder / styles.MADE / styles._file(name, style, view) for view in styles.VIEWS] for style in styles.styles()}
        waits = styles.waits_for(folder, [one.name for views in files.values() for one in views])
        mine = [style for style, views in files.items() if all(waits[one.name] != styles.NOBODY if one.name in waits else one.stat().st_mtime >= since for one in views)]
        there[name] = [style for style in mine if files[style][0].name not in waits]
        comes[name] = [style for style in mine if waits.get(files[style][0].name) == "" or waits.get(files[style][0].name) and style == question.REAL]
        can = question.REAL in there[name] + comes[name] if name == drafts.SCENE else bool(there[name])
        lacks += [] if can and len(there[name]) >= min(styles.ENOUGH, len(there[name] + comes[name])) else [name]
    begins = "The scene is there: docs/drafts/scene.cs. Commit it. " if names == [drafts.SCENE] else "The three are there: python tools/drafts.py show %s. Commit them. " % place
    if lacks:
        begins += "First python tools/styles.py show %s %s --in %s. Only when Godot cannot do that %s. " % (
            place, " ".join(lacks), ",".join(there[lacks[0]] + comes[lacks[0]]) if comes[lacks[0]] else question.REAL if any(there.values()) and names == [drafts.SCENE] else
            "<those that the designer has named>, or four to six that fit: %s" % ", ".join(styles.fits(names == [drafts.SCENE])),
            "the designer mends the scene" if has_look else "the designer draws three pictures and takes scene.cs away" if names == [drafts.SCENE] else "they are shown without styles")
    runs = [said for said in (speed.in_words(folder, name, some) for name, some in there.items()) if said]
    return begins + "".join("%s is drawn in %s%s. " % (name, ", ".join(some), ", and right now in %s: that comes onto the card by itself, so name it too" % ", ".join(comes[name]) if comes[name] else "")
                            for name, some in there.items() if some) + ("%s. One that runs smoothly comes first, unless they have asked for another. " % "; ".join(dict.fromkeys(runs)) if runs else "") + (
        "Each choice with a picture gets its \"styles\" in the question, four to six, first the one that the designer suggests for it. " if names != [drafts.SCENE] else
        "It gets its \"styles\" in the question, four to six, and %s is among them each time%s. " % (
            question.REAL, ", here as the first, for that is what they want" if real else ". First stands the one that the designer suggests"))


def _drafts(folder, place, told, tickets, form=None, nobody=False, like="", newer="", wished=None, had=False):
    """(text, how) of what is to be done about the three pictures of how the game may look, None when there is nothing. `how` is "" when they
    have only to be shown. told: the questions about the look that the person has answered. A game that is further along is not asked by
    itself, for something of it is seen already, unless they have seen pictures and wanted none of them. Neither is one that was being built before
    there were such pictures. form: the first questions, when they have stood open for so long that the idea has to do (sketch.waits). nobody: none
    of them was answered. like: the style that they liked when they sent the idea. One that is made for three dimensions only gets a scene from the start, and so
    does whoever clicks `real` beside the drawings. newer: they have taken a look on the page of their game since they were asked. wished: their wish to see a game that is
    there as real as it gets. It is built for them also when the game is further along, and a scene that they have not seen is shown to them. had: they have seen it, and wanted
    it or not. When not, the game stays as it is, and nobody builds another one unasked."""
    stages = {t["stage"] for t in tickets if t["kind"] not in NO_WORK}
    seen = {c.get("picture") for q in told for f in q["fields"] for c in f["choices"]} - {None, ""}
    if folder is None:
        return None
    scene, chosen = drafts.scene_of(folder), drafts.chosen(folder)
    unseen = scene and scene != chosen and question._print_of(folder, question.SCENE) not in {q["texts"].get(question.SCENE) for q in told}
    if wished or had or "done" in stages and not _wanted_none(told) or chosen or newer:
        if wished and not unseen and styles._leaves_it_out(folder):
            return "Build one scene of your game, as real as it gets", (
                "The designer agent, in the background, for %s: one scene in three dimensions, docs/drafts/scene.cs%s, and real comes first among its styles. It shows a moment that is "
                "in the game already, with its own place and people: %s/.studio/look.png. Go on with the next item meanwhile. When it is drawn they are asked about it. The game is "
                "drawn flat, and that cannot become what they want. python tools/wish.py show %s has their words, and it gets them" % (
                    place, ", another one in its place" if scene else "", place, wished["id"]))
        return ("Ask you in which style your game is to be drawn", "") if unseen else None
    number, there = drafts.newest(folder)
    if not there and stages & set(BEGUN) or not form and not _says_what(folder):
        return None
    fresh = [name for name in there if "%s/%s.svg" % (drafts.FOLDER, name) not in seen]
    if unseen:
        return "Ask you in which style your game is to be drawn", ""
    if scene:
        return "Build another scene of how your game may look", (
            "The designer agent, in the background, for %s: docs/drafts/scene.cs, another one in its place. Go on with the next item meanwhile" % place + _why_anew(folder, told) +
            ". python tools/question.py show %s has their words, and it gets them" % told[-1]["id"])
    real = question.wants_real(told)
    if real or not there and styles.styles().get(like, {}).get("for") == "deep" and styles._leaves_it_out(folder):
        return ("Build one scene of your game, as real as it gets" if real else "Build one scene of how your game may look") + (FROM_IDEA if nobody else ""), (
            "The designer agent, in the background, for %s: one scene in three dimensions, docs/drafts/scene.cs, and %s comes first among its styles. Go on with the next item meanwhile. "
            "When it is drawn they are asked about it" % (place, question.REAL if real else like)) + (
            ". They want it as real as it gets, and a drawing cannot become that. python tools/question.py show %s has their words, and it gets them" % told[-1]["id"] if real else "")
    if len(fresh) == drafts.OF_A_SET:
        return "Ask you which of three pictures your game is to look like", ""
    names = [name for name in drafts.set_of(number if fresh == there and there else number + 1) if name not in there]  # none that they have seen is drawn over
    return "Draw %s of how your game may look%s" % ("three other pictures" if seen else "three pictures", FROM_IDEA if nobody else ""), (
        "The designer agent, in the background, for %s: %s in docs/drafts%s. Go on with the next item meanwhile" % (
            place, _listed([n + ".svg" for n in names]), "" if there else ", or only scene.cs when the game has three dimensions")
        + (_why_anew(folder, told) if seen else "")
        + (". python tools/question.py show %s has their words, and it gets them" % told[-1]["id"] if told else ""))


def _pictures_of(q):
    """The names of the pictures of places that a question shows."""
    return {Path(f["picture"]).stem for f in q["fields"] if f.get("picture")}


def _outdated(asked, slug):
    """The names of the pictures of places that were shown before the person chose another story, or another look: they tell what is no more."""
    def other(f, one):
        return f["into"] == question.STORY and (one.get("choice") or one.get("words", "").strip() not in ("", f["now"].strip())) \
            or f["into"] == question.LOOK and bool(question._chosen(f, one, "picture"))
    since = max((q["answered"] for q in asked if q["project"] == slug and q["answered"] and any(other(f, q["answers"].get(f["id"], {})) for f in q["fields"])), default="")
    shown = [(q["asked"], name) for q in asked if "%s %s" % (slug, PLACES) in map(records.one_line, q["about"]) for name in _pictures_of(q)]
    return {name for ts, name in shown if ts < since} - {name for ts, name in shown if ts >= since}


def _places(folder, slug, place, asked, tickets, old, shown_old):
    """(text, how) of what is to be done about the pictures of the further places, None when there is nothing: in a game with one place, or none, as long
    as the look is not chosen or the first place is not being built, and when they have said yes to all of them. old: the pictures of an older story,
    and shown_old the open question that shows them."""
    names = drafts.places(folder) if folder else []
    if not names or not drafts.chosen(folder) or not any(t["stage"] in (*BEGUN, "done") and t["kind"] not in NO_WORK for t in tickets):
        return None
    told, there, yes = [q for q in asked if "%s %s" % (slug, PLACES) in map(records.one_line, q["about"])], drafts.drawn_places(folder), drafts.placed(folder)
    seen = set().union(old, *(_pictures_of(q) for q in told if q["answered"] or q["state"] != question.CLOSED))
    cut = _named_places(folder, tickets)  # what is being built already goes on: what the new story changes of it, the tech-lead says
    left = [n for n in range(2, len(names) + 1) if n not in yes or yes[n] in old and n not in cut][:AT_ONCE]
    draw = {n: drafts.next_place(n, there.get(n, "")) for n in left if there.get(n, "") in ("", *seen)}
    if draw:
        anew, again = any(there.get(n) in old for n in draw), [q["id"] for q in told if q["answered"]]
        by = "Draw %s anew, by what you have chosen since" if anew else "Draw %s again, by what you have said" if again and all(
            there.get(n) for n in draw) else "Draw %s, so that you see your whole game before it is built"
        return by % _in_line(names[n - 1] for n in draw), (
            "".join("First: " + question.TAKE_BACK % qid + ". " for qid in shown_old) +
            "The designer agent, in the background, for %s and its task \"The further places of the game\": %s. All of them by one agent. Go on with the next item meanwhile%s%s") % (
                place, _listed(["%s (docs/drafts/%s.svg)" % (names[n - 1], name) for n, name in draw.items()]),
                ". The person has chosen another story or another look since these were shown, so they are drawn by docs/design.md and docs/direction.md as they are now" if anew else "",
                ". What the person has written to the earlier ones: python tools/question.py show %s" % again[-1] if again else "")
    if not left:
        return None
    fields = ([{"id": "place-1", "label": names[0], "help": "<the designer's sentence about it>", "picture": question.GAME}] if not yes else []) + [
        {"id": "place-%d" % n, "picture": "%s/%s.svg" % (drafts.FOLDER, there[n])} for n in left]
    return "Show you %s before %s built" % (_in_line(names[n - 1] for n in left), "it is" if len(left) == 1 else "they are"), (
        "They are drawn: python tools/drafts.py show %s %s. Commit them. Then %s, as in the example \"Is this your whole game?\", and these fields first: %s") % (
            place, " ".join(there[n] for n in left), _ask(slug, [PLACES, OF_PLACES]), json.dumps(fields, ensure_ascii=False))


def _in_line(names):
    """The names of places in the middle of a sentence."""
    return _listed([re.sub(r"^The ", "the ", name) for name in names])


def _named_places(folder, tickets):
    """The numbers of the places whose picture a ticket names."""
    def text(t):
        try:
            return records.read_text(folder / "tickets" / (t["id"] + ".md"))
        except (OSError, ValueError):
            return ""
    return {int(n) for t in tickets for n in re.findall(r"docs/drafts/place-([1-9][0-9]?)[a-z]?\.svg", text(t))}


def of_places(folder, tickets):
    """{the number of a place: the tickets that build it}. What they wish there later on makes no new place of it."""
    found = {}
    for t in tickets:
        for n in _named_places(folder, [] if t["request_ref"] else [t]):
            found.setdefault(n, set()).add(t["id"])
    return found


def _uncut(folder, tickets, old):
    """{the name of a place: its picture} of those that they have said yes to and that no ticket names yet. Those of an older story are drawn anew first."""
    names, yes = drafts.places(folder) if folder else [], drafts.placed(folder) if folder else {}
    cut = _named_places(folder, tickets) if yes else set()
    return {names[n - 1] if n <= len(names) else picture: picture for n, picture in yes.items() if n not in cut and picture not in old}


def _why_anew(folder, told):
    """Why the pictures that they have seen are not enough. Only when they said so was none of them right."""
    one, field = [(q["answers"].get(f["id"], {}), f) for q in told for f in q["fields"] if question._has_pictures(f)][-1]
    picture = question._chosen(field, one, "picture")
    if picture:
        return ". They have chosen %s, and %s" % (picture, "it does not stand under \"Look\" of docs/direction.md" if (folder / picture).is_file() else "that file is gone")
    return ". None of the last three was right" if one.get("choice") else ". They have chosen none of the last three"


def _wanted_none(told):
    """Did they see pictures, and choose none of them the last time?"""
    clicked = [question._chosen(f, q["answers"].get(f["id"], {}), "picture") for q in told for f in q["fields"] if question._has_pictures(f)]
    return bool(clicked) and not clicked[-1]


def _not_chosen(folder, view, slug, tickets, told):
    """What is drawn goes by while they have chosen no picture, in sentences, "" when they have or there is none. tickets: those of the game,
    told: the questions about the look that they have answered."""
    if folder is None or drafts.chosen(folder):
        return ""
    if _wanted_none(told) and any(t["stage"] == "done" and t["kind"] not in NO_WORK for t in tickets):
        return "They want %s. Until they choose, what is drawn goes by how the game looks now" % (
            "it as real as it gets, and are shown one scene of it in three dimensions" if question.wants_real(told) else "none of the pictures that they have seen, and get others")
    of = next((c.get("picture") or "" for q in view.get("questions", [])
               if q["state"] == question.OPEN and "%s look" % slug in map(records.one_line, q["about"])
               for f in q["fields"] for c in f["choices"] if c["id"] == f.get("suggest")), "")
    return "They have not chosen how it is to look yet. What is drawn goes by the picture that you have suggested, " + of if of else ""


def _spec_begun(folder):
    """False while the spec is only the studio's empty page: the tickets that are there came of a fault or a wish then, and of no plan."""
    try:
        spec, empty = (records.read_text(p).splitlines()[1:] for p in (
            folder / "docs" / "spec.md", fc.studio_root() / "templates" / "docs" / "spec.md"))
    except (OSError, ValueError, TypeError):
        return True
    return spec != empty


def _no_look_planned(folder):
    """Is there a plan that says nothing of a look? So it is in a game that was planned before there were pictures (.claude/agents/tech-lead.md)."""
    try:
        return _spec_begun(folder) and not re.search(r"(?im)^#+ .*\blook\b", records.read_text(folder / "docs" / "spec.md"))
    except (OSError, ValueError):
        return False


def _bundles(folder, slug):
    """The bundles of F9 that nobody has taken up. Git leaves them out, so only this computer has them."""
    told = [e for e in studio_view.sound_events() if e.get("type") in ("bug.reported", "note") and e.get("project") == slug]
    known = {str((e.get("data") or {}).get("bundle")) for e in told} | {str(e.get("summary")).split(":")[0] for e in told}
    return [] if folder is None else sorted(p.parent.name for p in (folder / "bugs").glob("*/meta.json") if p.parent.name not in known)


def _built(ticket, tickets, requests, torn, aside):
    """Is everything else of the same wish finished, so that there is something to play? All that came from no request is one wish. What is small and was left
    over in a piece (tools/ticket.py `leave_over`) keeps nobody from playing."""
    ref = ticket["request_ref"]
    same = [t for t in tickets if t["kind"] != "playtest" and not t.get("left_of") and (t["request_ref"] == ref if ref else not t["request_ref"] and not t["experiment_ref"])]
    known = {t["id"] for t in tickets}
    lost = {i for r in requests if r["id"] == ref for i in r["tickets"]} - known if ref else {i for i in torn if records.is_ticket_id(i)} - known
    over = all(t["id"] not in torn and (t["stage"] == "done" or aside(t)) for t in same)
    return not lost and over and (not same or any(t["stage"] == "done" for t in same))


def _noes(slug, part, tickets, requests, since):
    """What the person has said no to in this part, and nothing after it: the same must not be put before them once more."""
    of = {r["id"]: [r["part"]] for r in requests}
    of.update({t["id"]: map_schema.parts_in(t["part"]) or of.get(t["request_ref"], []) for t in tickets})
    said = [((e.get("data") or {}).get("request") if e["type"] == "request.rejected" else e.get("ticket"), e.get("ts") or "", (e.get("data") or {}).get("reason"))
            for e in studio_view.sound_events() if e.get("project") == slug
            and (e["type"] == "request.rejected" or e["type"] == "ticket.moved" and (e.get("data") or {}).get("given_up"))]
    return sorted({one + (' with the words "%s"' % _short(why, 200) if why and one.startswith("R-") else "") for one, ts, why in said if part in of.get(one, ()) and ts > since})


def _nothing_to_play(ticket, tickets, aside):
    """Was everything given up that this ticket was to try? Nobody can play it then, and it would hold its part of the map open for ever."""
    same = [t for t in tickets if t["kind"] != "playtest" and t["request_ref"] == ticket["request_ref"]] if ticket["request_ref"] else []
    return bool(same) and all(map(aside, same))


def _as_it_was(slug, stage, gate, fresh):
    """Has the person sent this stage back, and has nothing come into the game or its map since? The same decision would be asked for once
    more then. In the first stage nothing is built, so what they have answered is the change. fresh: when something came into the game."""
    return gate["state"] == "rejected" and stage != map_schema.STAGES[0] and gate["ts"] >= max([fresh, *(
        e.get("ts") or "" for e in studio_view.sound_events() if e.get("project") == slug and e.get("type") in ("map.marked", "map.done", "map.reopened"))])


def _came_of_it(view, asked, slug, stage, since):
    """Has anything been made of the gate that was sent back? The page looks at it in the same way (nextStep). But a wish, an answer and a
    bug are taken up before it, and what was made of them says nothing about the person's note at the gate."""
    state, all_ = view["game"][slug], [e for e in studio_view.sound_events() if e.get("project") == slug]
    all_ = all_[max((i for i, e in enumerate(all_) if e["type"] == "project.created"), default=0):]  # an older game can have had this name
    bugs = {str(e.get("summary")).split(":")[0] for e in all_ if e["type"] == "bug.reported"}
    others = [(w["made"], w["taken"]) for w in view.get("wishes", [])]
    others += [(q["answered"], q["closed"]) for q in asked if q["answered"] and "%s %s" % (slug, stage) not in map(records.one_line, q["about"])]
    own = {t["id"] for t in state["tickets"]["list"] if t["request_ref"] or t["experiment_ref"] or t["kind"] == SKETCH or any(b and b in t["title"] for b in bugs)}
    return any((e["type"] in ("request.created", "experiment.created") or e["type"] == "ticket.created" and e.get("ticket") not in own)
               and not any(begun < e["ts"] < (over or "~") for begun, over in others) for e in all_ if (e.get("ts") or "") > since)


def _loose(tickets, requests, experiments, aside):
    """Is there open work that belongs to no part of the map? The gate waits for it too. What carries a part stands in the map's rows."""
    part_of = {r["id"]: r["part"] for r in requests}
    return any(t["stage"] != "done" and t["kind"] not in NO_WORK and not aside(t) and not (t["part"] or part_of.get(t["request_ref"]))
               for t in tickets) \
        or any(r["status"] == "draft" and not r["part"] for r in requests) \
        or any(x["status"] in ("draft", "approved", "ran") and not x["problem"] and not x["changed"] for x in experiments)


# ---------------------------------------------------------------- what the conversation reads

def tell(found, view=None, most=10):
    """The list for the conversation: what to do and how, then what waits for the person."""
    lines, now = [], found["now"]
    if view and (view.get("run") or running.status()).get("paused"):
        lines.append("The person holds the studio: begin nothing new.")
    for n, i in enumerate(now[:most], 1):
        lines.append("%d. %s%s: %s" % (n, i["kind"], " (%s)" % i["project"] if i["project"] else "", i["text"]))
        lines += ["   " + line for line in i["how"].splitlines()]
    lines += ["And %d more." % (len(now) - most)] if len(now) > most else []
    lines += ["Nothing can go on without the person."] if not now else []
    for slug, state in (view or {}).get("game", {}).items():  # it holds back a stage, or a ticket, and nobody else says so
        wrong = [] if state.get("stopped") else _wrong(state)
        lines += ["This holds the game back, so mend it first (%s): %s" % (slug, _short(p, 300)) for p in wrong[:3]]
    lost = [p for p in (view or {}).get("studio", {}).get("problems", []) if p.startswith("studio.json")]
    lost += ["%s: %s" % (g["slug"], g["problem"]) for g in (view or {}).get("games", []) if g["problem"]]
    lines += ["Nothing of this is on the list, so mend it first: %s" % _short(p, 300) for p in lost[:3]]
    busy = ["%s (%s)" % (a["role"], " ".join(filter(None, (a["project"], a["ticket"])))) for a in (view or {}).get("working", []) if not a["quiet"]]
    lines += ["At work now: %s" % "; ".join(busy)] if busy else []
    lines += ["Waits for the person:"] if found["waits"] else []
    lines += ["- %s" % _short("%s (%s) %s: %s" % (w["kind"], w["project"], " ".join(w["ids"]), w["text"]), 160) for w in found["waits"][:most]]
    lines += ["And %d more." % (len(found["waits"]) - most)] if len(found["waits"]) > most else []
    if _me() and not running.mine():  # the person sits there, and no bell would wake it
        other = running.status()["state"] in ("working", "resting", "asking")
        lines.append("This conversation does not run the studio, so it sets no bell. What a line above wants to ask on the page, ask the person here."
                     + (" Another one runs the studio by itself, so begin only what the person asks for here." if other else ""))
    elif not now:
        lines += ["Next, unless a bell waits already: " + SET_IT, "Then end your turn. The bell wakes you."]
    return "\n".join(lines)


# ---------------------------------------------------------------- the bell

def _me():
    """The conversation that asks, "" for one of its agents, which has the same number."""
    return running.session() if fc.current_role() == "human" else ""


def _marks(run):
    """What the list is made of, as it is now: it is worked out again when this is another one. The trace is left out: it grows with
    each call of an agent, and Claude Code wakes the conversation by itself when one of its agents ends."""
    def of(path):
        try:
            file = os.stat(path)
            return str(path), file.st_size, file.st_mtime_ns
        except (OSError, TypeError):
            return str(path), None
    files = [fc.studio_root() / "studio.json", *fc.log_files()[:2]]
    for game in studio_view.list_games(fc.load_studio_json())[0]:
        if game["dir"]:
            files += [game["dir"] / "game.json", game["dir"] / map_schema.MAP_FILE]
            for folder in (game["dir"] / name for name in ("tickets", "requests", "experiments", "bugs")):
                files += [folder, *sorted(folder.glob("*"))]
    return [[k, v] for k, v in sorted(run.items()) if k not in ("bell", "rung")], running.paused(), [of(p) for p in files]


def _view():
    studio_view._in_git.clear()  # what git said a minute ago may be from before the last commit
    return studio_view.build()


def new_among(found, keys):
    """The items that these keys do not name. Fewer of the same are nothing new, but each decision to save is."""
    keys = [k for k in keys if isinstance(k, str)]
    known = {(*k.split(" ")[:2], i) for k in keys for i in k.split(" ")[2:]}
    return [i for i in found if i["kind"] == "save" or i["key"] not in keys
            and not (i["ids"] and {(i["kind"], i["project"], one) for one in i["ids"]} <= known)]


def _shown(me, found):
    """Note what the conversation is about to read: only of this can it be said later that it left it lying (hooks/keep_going.py)."""
    told = {"newer": False} if any(i["kind"] == "newer" for i in found["now"]) else {}  # this comes once
    running.note(only=me, seen=[i["key"] for i in found["now"]], **told)
    return found


def _rings(me, run, found):
    """Is there something to ring for, and is it time? Then it is written down that it rang."""
    new = new_among(found["now"], _left(run))
    rung = run.get("rung") if isinstance(run.get("rung"), dict) else {}
    if not new:
        if rung and not run.get("helpers"):  # with an agent at work a thing is off the list only for as long as that takes
            running.note(only=me, rung={})
        return False
    what = [i["key"] for i in new]
    if "save" in what:  # it is always called the same, and each decision is something new
        what.append(max((e["ts"] for e in studio_view.sound_events() if studio_view._decided(e)), default=""))
    what = records.fingerprint(what)
    times = rung.get("times") if rung.get("what") == what and isinstance(rung.get("times"), int) else 0
    if times >= running.MOST_RINGS or times and 0 <= running.age(rung.get("at")) < LATER[min(times, len(LATER) - 1)]:
        return False
    return bool(running.note(only=me, rung={"what": what, "times": times + 1, "at": fc._now()}))


def bell(minutes, sleep=time.sleep, clock=time.monotonic):
    """Wait until the conversation has something to go on with. Returns what it is to read then."""
    me, pid, there = _me(), os.getpid(), running.window()
    if not me or not running.mine(who=me):
        return "This conversation does not run the studio, so it needs no bell."
    began, signed, looked, before, found, unread = clock(), None, None, None, None, 0
    while True:
        if not there():
            return "The window of Claude Code that this bell was for is gone. Should somebody read this all the same, set the next one: " + SET_IT
        run = running.read()
        unread = 0 if run else unread + 1
        if unread >= 5 or run and not running.mine(run, me):
            return "The studio does not work by itself in this conversation any more. Set no new bell."
        waits = run.get("bell") if isinstance(run.get("bell"), dict) else {}
        if signed is not None and waits.get("pid") not in (None, pid):
            return "Another bell waits already, so this one has ended. There is nothing to do about it."
        why = ""
        try:
            if run and (signed is None or clock() - signed >= SIGN or not waits):
                running.note(only=me, bell={"at": fc._now(), "pid": pid})
                signed = clock()
            if running.rests(run):
                marks = _marks(run)
                if marks != before or clock() - looked >= AGAIN:
                    before, looked, found = marks, clock(), None
                    view = _view()
                    found = items(view)
                    why = "There is something worth a call." if _calls_them(view, found) else ""
                if found and _rings(me, run, found):
                    why = "There is something to go on with."
            elif run.get("state") in (running.WORKING, running.ASKING) and running.age(running.heard(run)) > running.SILENT and not running.paused():
                # with Esc, also at a question in the window, or before a hook could note that it ended
                why = "Your last turn was cut off. Go on where you were."
        except Exception:  # noqa: BLE001  (a file that is half written, or held by another program: the next look finds it whole)
            pass
        if not why and clock() - began >= minutes * 60:
            why = "The bell has waited as long as it may."
        if why:
            view = _guarded(_view) or None
            found = items(view) if view else None
            if found:
                _guarded(lambda: _shown(me, found))
            told = tell(found, view) if view else "The list could not be worked out just now."
            return "\n".join([why, "First set the next bell: " + SET_IT,
                              "Then: .claude/skills/run-studio/SKILL.md, and python tools/whats_next.py", "", told])
        sleep(LOOK)


def main(argv=None):
    ap = argparse.ArgumentParser(description="What the studio can go on with now")
    ap.add_argument("--json", action="store_true", help="the list as JSON")
    ap.add_argument("--bell", action="store_true", help="wait until there is something to go on with")
    ap.add_argument("--minutes", type=int, default=110 if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else 720,
                    help="how long the bell waits at most (%(default)s here)")
    args = ap.parse_args(argv)
    if args.bell:
        print(bell(args.minutes))
        return 0
    if _me() and running.mine():
        try:
            running.note(only=_me(), here=False)  # it works by itself again
        except OSError as e:
            print("NOTE it could not be written down that you go on by yourself: %s" % e, file=sys.stderr)
    view = studio_view.build()
    found = items(view)
    if _me() and running.mine():
        _guarded(lambda: _shown(_me(), found))
    print(json.dumps(found, indent=1, ensure_ascii=False) if args.json else "\n".join(filter(None, [_call(view, found), tell(found, view)])))
    return 0


def _calls_them(view, found):
    """Is there something worth a call that came up, or became due, after the conversation had ended its turn?"""
    import calls  # here, as below
    return _guarded(lambda: calls.rings(view, found["now"]))


def _call(view, found):
    """What is worth a message to somebody who is not at the page, for the conversation that runs the studio, once (tools/calls.py)."""
    if not _me() or not running.mine():
        return ""
    import calls  # here: it asks this file what there is to play

    def words():
        calls.look(view, found["now"], True)
        return calls.to_send(view, found["now"])
    said = _guarded(words)
    return "Worth a call. First a PushNotification with these words: %s" % said if said else ""


if __name__ == "__main__":
    sys.exit(main())
