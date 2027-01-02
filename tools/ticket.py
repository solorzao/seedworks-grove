"""Create, move and list tickets inside a game repo.

Controls: C1 Ticket contract (enforced here), C25 Request contract (a ticket may only
link to an approved request), C27 Experiment contract (the ticket that applies an experiment's
winner names the experiment), C3 Spec change control (the builder role may not change a
request, so it may not link a ticket to one), C12 Worktree isolation (the builder hands its
ticket on and does not finish it), C16 Event log (ticket.created/moved).
Principles: P1 Spec before code, P2 whoever builds does not grade, P4 small steps, P5 evidence,
P6 humans decide.

  python tools/ticket.py new  --project-dir <game> --title "..." [--spec-ref "spec.md#3.2"]
                            [--request-ref R-0001] [--kind code|sim-test|godot-test|playtest]
                            [--part core-loop]
  python tools/ticket.py move --project-dir <game> T-0001 <stage>
  python tools/ticket.py move --project-dir <game> T-0001 ready --whole "<why it cannot be cut, for the person>"
  python tools/ticket.py move --project-dir <game> T-0001 blocked --given-up [--answer <Q-id>]
  python tools/ticket.py move --project-dir <game> T-0001 done [--answer <Q-id>]      (a ticket to play)
  python tools/ticket.py more-steps --project-dir <game> T-0001 [--answer <Q-id>]
  python tools/ticket.py list [--project-dir <game>]

<game> is the folder of the game itself, the one that holds game.json. Anything else is refused, also
a ticket's copy (games/.worktrees/pong-T-0001/...): a ticket's stage is kept in the game's own folder.

C1: a ticket cannot move to any stage but `backlog` and `blocked` unless its "Acceptance criteria"
and "Out of scope" sections both contain real text: a letter or a digit in a line that is no
heading. HTML comments, list marks, empty checkboxes, rules and signs that nobody sees do not
count. A refusal exits 1 and emits control.blocked.

Nor does it go on while it promises too much for one piece (MOST_PROMISES, MOST_WORDS; P4): more is refused on the way to `ready`, and once more
on the way to `building` when it has grown since. The person sees their game grow by what lands. In the trials the first pieces, with 15 to 23
promises, took one to more than three and a half hours, and nothing else could land meanwhile. `size_of` says what counts: each line under
Acceptance criteria that has a mark of a list, or begins a paragraph, once for each MOST_IN_A_LINE words that it has, for a long one holds several
promises; and every word but those of the title, Out of scope and the Evidence, wherever it stands. What the person wrote beside a picture counts for
nothing, for nobody may shorten it. `list` says the size of each that waits. `move ... ready` for one that is in `ready` counts anew.
What was in `ready` or further before the studio counted stays as it is. A piece that cannot be cut goes on with the tech lead's `--whole` and the reason, which
stands in its front matter (`whole:`) and on the person's page, beside the plan and beside the piece. Pieces that nobody builds from a list of promises
have no limit (NOT_BUILT).

What is small holds no piece back from the second look on (tools/worktree.py `wrong_verdict`). When the ticket lands, `leave_over` makes a piece of its own of that, "What was
left over in <title>", with `left_of: T-0001` in its front matter, in `ready`, and it is built before all others. The promises that are not wholly kept move there word for
word and are ticked nowhere, and under the heading `## Still to come` the ticket says what it lacks. Such a piece leaves nothing over itself.

C12: the builder moves its own ticket to `building`, `review` or `blocked` and to no other stage.
Whether the work is good is for qa, the reviewer or the person to say. In a session of Claude Code
without the studio's guards nobody can tell who asks, so there nobody moves one to `qa` or `done`.

A builder that thinks a test is wrong leaves its ticket in `blocked`. When QA has mended the test, anybody else moves it to `review` at once,
and no new builder reads everything again. That holds only when all is saved, nothing but tests has changed since the builder's last save,
and every check has passed on the copy as it stands, in Godot too (`_only_its_test`). Else a builder hands it over.

`--given-up` is for a ticket that the person does not want any more. It goes to `blocked`, and its front
matter says `given_up: yes`: nobody takes it up, and it does not hold its part of the map open (C28). The
file stays, for the request that it was made for needs it (C25). Only the person gives a ticket up (P6;
factory_common.not_the_person). A studio that works by itself names with `--answer` the question on the dashboard in whose
answer they said so, and the event names it too. The same holds for `done` of a ticket of kind `playtest`. And only the person takes it up again, in the
same ways, with a move to any other stage or to `blocked` without that word: then the line says `no`. Agents can still be at work on it when it is given
up. The next move of each is refused, and tells it to end its work. The ticket of an experiment is given up with the experiment
(tools/experiment.py abandon).

C14: `more-steps` is the person's word, as a ticket given up is. Builders may make as many tool calls again for this one ticket as each
gets (hooks/budget_guard.py), and studio.json stays as it is. It can be said more than once, and each time counts.

C25: `--request-ref` must look like R-0001 and name an approved request in the game's
requests/ directory. The new ticket id is then appended to that request's `tickets`
list. Anything else is refused before a ticket is written, and emits control.blocked.

C3: what is to be built is not the builder's to decide, so for the builder role `new` is refused
(control.blocked, C3) before any file is touched. With `--request-ref` it would also write in
requests/, and hooks/protect_tests.py keeps the builder out of there.

A linked ticket and its request change together or not at all: the request is replaced in
one step, and if that fails the new ticket is removed and the tool stops with a message.
Commands that change one request take turns (`request_held`), so tickets linked to it at the
same moment all land on its list.

A ticket id on the command line names a file, so `move` accepts only an id of the form the
tool hands out (T-0001; see tools/records.py) and refuses anything else before touching a
file. `move` changes the `stage` line in the ticket's front matter, and `given_up` where that
applies, and nothing else; only a byte order mark in front of the text goes. Two moves of one
ticket take turns, so the log has them in the order in which they happened.

A number is given out once. A new ticket gets the one behind the highest that this game has
had: in its folder, in the event log since the game was begun, and in the copies of its tickets.
Two computers cannot know of each other: when both have made a T-0002, `list` says so.

When the event log cannot be written, the ticket is made or moved all the same, and one line on
stderr says that the log lacks it and why.

A title and a spec ref are written as one line: every run of whitespace, line breaks
included, becomes a single space, so neither can add a front-matter line. Braces in them
are kept as typed.

When `--request-ref` is given and the studio's templates/docs/ticket.md has no request_ref
line, the line is added to the new ticket's front matter, so a linked ticket always says
which request it came from.

`--kind` says how the ticket is verified: `code` (the default), `sim-test`, `godot-test` or
`playtest`. tools/request.py creates a request's tickets with their kind, acceptance
criteria and out of scope already written.

C27: a fifth kind, `tuning`, is the ticket that applies the winner of an experiment. Only
tools/experiment.py creates it, when the human decides (`new_ticket(..., kind="tuning",
experiment_ref="E-0001")`): the command line offers neither the kind nor the reference, and
`new_ticket` refuses the kind without an experiment. Its front matter has one more line,
`experiment_ref: E-0001`. Every other ticket has no such line: the template's line is left
out when there is no experiment.

A sixth kind, `sketch`, is the first sketch of a game: something to play before there is a plan. Only tools/sketch.py makes it. Its
`done` means that it is there to be played, and is refused while something in its copy is not saved, or no whole picture of it lies there.
When something was changed after that picture, it has to be known that the sketch builds and that its stand-in comes to its end, and a new picture is made behind
the person's back: drawing one without a graphics card takes minutes, and nobody waits for it.

A seventh kind, `look`, changes how one model looks or sounds and nothing else (LOOKS): new versions of it, of which the person takes one. Only
tools/versions.py makes it. Nobody writes tests first, for no rule changes. What it has changed elsewhere, tools/worktree.py neither saves nor lands.

C28: `--part` labels the ticket with the part of the game map that it builds (catalog/game-map.json), or with
several, `--part core-loop-playable,controls`. They are written as a last front-matter line,
`part: core-loop-playable, controls`. A ticket with no part has no such line. A
ticket made from a request (`--request-ref`) always carries that request's part and needs no
`--part`; a different one is refused. On the command line a part that is not on the map is
refused before a ticket is written.
"""
import argparse
import contextlib
import datetime
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_schema  # noqa: E402
import factory_common as fc  # noqa: E402
import records  # noqa: E402
from records import section_text, split_front_matter  # noqa: E402,F401  (the parsers have one home)

STILL = "Still to come"  # the heading under which a ticket that is in the game says what it lacks (`leave_over`)
MENDED = "This is mended: "  # so begins a promise that is a small point of somebody who looked, word for word

STAGES = ("backlog", "ready", "building", "review", "qa", "done", "blocked")
FINISHED_STAGES = ("done",)  # work that is over: nothing moves such a ticket on its own
UNWRITTEN_STAGES = ("backlog", "blocked")  # a ticket may be here before it says what is wanted (C1)
BUILDER_STAGES = ("building", "review", "blocked")  # where the builder may move its ticket (C12)
UNGUARDED = " Nobody can tell here whether an agent asks or the person, so the builder's rules hold: %s."  # why: fc.guards_seen()
REQUIRED_SECTIONS = ("Acceptance criteria", "Out of scope")
KINDS = ("code", "sim-test", "godot-test", "playtest", "tuning", "sketch", "look")
EXPERIMENT_KIND = "tuning"  # applies an experiment's winner: never without an experiment_ref
SKETCH_KIND = "sketch"  # something to play before there is a plan. It never lands (tools/sketch.py)
ITS_CHECKS = ("C7", "C8", "C9", "C25", "C27", "C28")  # all that tools/checks.py runs when nobody names any
LOOK_KIND = "look"  # changes how a model looks and nothing else (tools/versions.py)
LOOKS = ("Assets/Game/", "Assets/Art/")  # and so it changes nothing outside of these
DRAWN = (".cs", ".svg")  # what a sketch is made of. Godot writes files of its own beside them
# What may have changed when a ticket goes to review without the builder that had stopped over a test.
QAS = ("tests/", "SimTests/", "Assets/Tests/", "tickets/")
NOT_BUILT = ("playtest", EXPERIMENT_KIND, SKETCH_KIND, LOOK_KIND)  # these begin before the person's yes to the plan, and are no sign of one
# What one piece may promise. The middle lies at five to nine promises in 150 to 350 words: thinner ones pay for tests, review and landing all the same.
# Of two plans that fresh agents cut, this count found the two pieces that were too thick, with 9 and 10 lines, and none of the other 17.
MOST_PROMISES, MOST_WORDS, MOST_IN_A_LINE = 10, 400, 40
FEWEST_WORDS, MOST_OF_WHY = 5, 40  # words of the reason why a piece is not cut: a sentence that the person reads
CLI_KINDS = tuple(kind for kind in KINDS if kind not in (EXPERIMENT_KIND, SKETCH_KIND, LOOK_KIND))  # what `new --kind` offers
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}|\{(\w+)\}")
_FIELDS = ("id", "title", "stage", "spec_ref", "request_ref", "kind")  # front matter, in order
# The template's optional line, as it stands before any placeholder is filled in.
_EXPERIMENT_LINE = re.compile(r"^experiment_ref:[ \t]*(?:\{\{experiment_ref\}\}|\{experiment_ref\})[ \t]*\r?\n", re.M)
# The same for the game map label: a ticket with no part has no `part:` line.
_PART_LINE = re.compile(r"^part:[ \t]*(?:\{\{part\}\}|\{part\})[ \t]*\r?\n", re.M)

BUILTIN_TEMPLATE = """---
id: {id}
title: {title}
stage: {stage}
spec_ref: {spec_ref}
request_ref: {request_ref}
experiment_ref: {experiment_ref}
kind: {kind}
part: {part}
---

# {id}: {title}

## Acceptance criteria
<!-- Observable, testable statements. One per line, each a checkbox. -->

## Out of scope
<!-- What this ticket must NOT do. -->

## Evidence
<!-- Filled in at handoff: check output, test names, replay hashes. -->
"""


def _read_game(project_dir):
    """What game.json holds, as C7 reads it. Raises OSError, ValueError or RecursionError."""
    return json.loads((Path(project_dir) / "game.json").read_text(encoding="utf-8-sig"))


def game_info(project_dir):
    try:
        game = _read_game(project_dir)
    except (OSError, ValueError, RecursionError):
        return {}
    return game if isinstance(game, dict) else {}


def slug_of(project_dir):
    """The game's slug for the event log. Never raises on a malformed game.json."""
    slug = game_info(project_dir).get("slug")
    if isinstance(slug, str) and slug:
        return slug
    try:
        return fc.project_slug(project_dir)
    except (AttributeError, TypeError):  # game.json holds something that is not an object
        return "studio"


def refuse_builder(project_dir, what, data=None):
    """C3 for the tools that write under requests/.

    Returns None when the current role may go on. For the builder it emits control.blocked
    and returns the message to show; `what` names the command that was tried. When
    STUDIO_ROLE names no role (and so is held to the builder's rules) the message says so
    and lists the roles there are (factory_common.role_note).
    """
    if fc.current_role() != "builder":
        return None
    msg = "C3 spec change control (P1): role 'builder' " + (
        "makes no tickets (%s). Say in your answer what is missing: tech-lead or the human decides what is built."
        if what.startswith("ticket.py new") else
        "may not edit requests/ (%s). Escalate to tech-lead or the human; do not change the request.") % what
    fc.emit("control.blocked", msg, project=slug_of(project_dir), actor="builder", control="C3",
            status="blocked", data=dict(data or {}, command=what))
    return "BLOCKED [C3] %s%s" % (msg, fc.role_note())


def fill_section(text, name, lines):
    """Insert lines under '## name', after its guidance comment if it has one.

    When the text has no such heading, the heading and the lines are added at the end.
    """
    block = "\n".join(lines) + "\n"
    pattern = r"(^##[ \t]+%s[ \t]*\r?\n(?:<!--.*?-->[ \t]*\r?\n)?)" % re.escape(name)
    out, n = re.subn(pattern, lambda m: m.group(1) + block, text, count=1, flags=re.M | re.S)
    if n:
        return out
    return "%s\n## %s\n%s" % (text if text.endswith("\n") else text + "\n", name, block)


def folder_problem(project_dir):
    """None when this is the folder of a game, else a sentence that says which folder to give instead.

    A slip of the finger made a ticket in a folder that nobody looks into. One that was made in a folder inside the game
    was another T-0001 of that game in the event log. And in a ticket's copy the game has a second set of tickets, which
    nobody sees either. A game whose game.json cannot be read has no name, and the log would tell of it under another one.
    """
    try:
        folder = Path(project_dir).resolve()
        slug, tid = fc.copy_of(str(folder))
        if not tid and (folder / "game.json").is_file():
            try:
                fault = None if isinstance(_read_game(folder), dict) else "it holds no { ... }"
            except (OSError, ValueError, RecursionError) as e:
                fault = str(e)
            return fault and ("the game.json of %s cannot be read (%s), so the log could not say which game this is. Put it in "
                              "order first; git has it as it was last saved." % (fc.typed(folder), fault))
    except (OSError, ValueError, RuntimeError) as e:  # ValueError: a null character; RuntimeError: links that go in a circle
        return "%s cannot be a game's folder (%s)." % (ascii(str(project_dir)), e)
    if tid:
        own = fc.own_game(folder)
        return "%s lies in the copy of %s, and a ticket is kept in the game's own folder%s." % (
            fc.typed(folder), tid, ": " + fc.typed(own.resolve()) if own else "")
    own = fc.find_game_root(folder)
    if own:
        return "%s holds no game.json. The game's own folder is %s." % (fc.typed(folder), fc.typed(own))
    games = fc.load_studio_json().get("projects")
    games = [fc.studio_root() / p["path"] for p in (games if isinstance(games, list) else ())
             if isinstance(p, dict) and isinstance(p.get("path"), str)]
    games = [fc.typed(g.resolve()) for g in games if (g / "game.json").is_file()]
    known = "The games of this studio are: %s." % ", ".join(games) if games else "This studio has no game yet."
    return "%s holds no game.json, so it is no game's folder. %s" % (fc.typed(folder), known)


def _told(project_dir):
    """What the event log tells of the tickets of this game, since a game was last begun under its name."""
    slug, told = slug_of(project_dir), []
    for event in fc.read_log(tool_calls=False, quietly=True)[0]:
        if event.get("project") != slug:
            continue
        if event.get("type") == "project.created":
            told = []
        elif str(event.get("type")).startswith("ticket.") and records.is_ticket_id(event.get("ticket")):
            told.append(event)
    return told


def _in_copies(project_dir):
    """The ids of the tickets of this game that have a copy, and of those that lie in one."""
    game, slug = Path(project_dir).resolve(), slug_of(project_dir).lower()
    try:
        copies = [copy for copy in (game.parent / ".worktrees").iterdir() if (fc.copy_of(str(copy))[0] or "").lower() == slug]
    except OSError:  # there are none
        return
    for copy in copies:
        yield fc.copy_of(str(copy))[1]
        for deep in range(len(game.parts)):  # the game lies in it as it does in its repository: games/pong, or at the top
            inside = copy.joinpath(*game.parts[len(game.parts) - deep:])
            if (inside / "game.json").is_file():
                yield from (path.stem for path in (inside / "tickets").glob("T-*.md"))
                break


def logged_ids(project_dir, kind):
    """The ids of a game's requests ("request") or experiments ("experiment") that the log's own events of them speak of, since
    the game was begun. A number is given out once, also when its file is gone: the new one would take over the old one's work.
    """
    slug, found = slug_of(project_dir), []
    for event in fc.read_log(tool_calls=False, quietly=True)[0]:
        if event.get("project") == slug:
            data = event.get("data")
            if event.get("type") == "project.created":
                found = []
            elif str(event.get("type")).startswith(kind + ".") and isinstance(data, dict):
                found.append(data.get(kind))
    return found


def next_id(tickets_dir):
    """The id for a new ticket: one more than the highest that a ticket of this game has, or once had."""
    game = Path(tickets_dir).parent
    ids = [p.stem for p in tickets_dir.glob("T-*.md")] + [e["ticket"] for e in _told(game)] + list(_in_copies(game))
    return "T-%04d" % (max((int(tid[2:]) for tid in ids if re.fullmatch(r"T-[0-9]+", tid)), default=0) + 1)


def _say_when_unlogged(event, tid, done):
    """One line when the event log could not be written: what was done stands, and the log lacks it (C16)."""
    why = fc.not_written(event)
    if why:
        sys.stderr.write("NOTE %s was %s, but the event log has no line about it: %s. Put that right before you go on.\n"
                         % (tid, done, why))


@contextlib.contextmanager
def request_held(project_dir, rid):
    """Hold a request's lock while a command reads the request, changes it and writes it.

    Two commands on one request then take turns, and the second sees what the first did: the
    ticket it put on the list, or the yes or no it recorded. Raises records.Busy when the lock
    cannot be had. Nothing is locked for the builder, who may not change a request, or when
    there is no such request: the command itself then says so, and no file is touched.
    """
    path = Path(project_dir) / "requests" / ("%s.json" % rid)
    if fc.current_role() == "builder" or not records.is_request_id(rid) or not path.is_file():
        yield
    else:
        with records.locked(path):
            yield


def _approved_request(project_dir, request_ref):
    """Return (path, request) for an approved request, or refuse under C25.

    A refusal emits control.blocked and exits with the message, before anything is written.
    """
    def refuse(why):
        msg = "C25 request contract (P1): %s" % why
        slug = slug_of(project_dir)
        fc.emit("control.blocked", msg, project=slug, actor=fc.current_role(), control="C25",
                status="blocked", data={"request_ref": request_ref})
        raise SystemExit("BLOCKED [C25] %s" % msg)

    if not records.is_request_id(request_ref):
        refuse("%r is not a request id. Use the form R-0001." % (request_ref,))
    path = Path(project_dir) / "requests" / (request_ref + ".json")
    req = records.read_json(path)[0]
    if not isinstance(req, dict) or req.get("status") != "approved":
        refuse("%s is not an approved request. Approve it with tools/request.py first." % request_ref)
    if req.get("id") != request_ref:
        refuse("%s holds request id %r, not %s." % (path.name, req.get("id"), request_ref))
    if not isinstance(req.get("tickets", []), list):
        refuse("the tickets field of %s is not a list." % request_ref)
    import request_schema  # here, not at the top: only a ticket for a request needs it
    fault = request_schema.approval_fault(req)
    if fault:
        refuse("%s %s." % (request_ref, fault))
    return path, req


def _request_part(request_ref, req, part):
    """The part a ticket made from this request carries: the request's own, or "" when it has none.

    `part` is what the caller asked for. A ticket never carries a different part from its
    request, so anything but "" or the request's own part stops here, before a file is written.
    """
    theirs = req.get("part")
    if theirs is not None and not catalog_schema._slug(theirs):
        raise SystemExit("The ticket was not created: the part of %s is %r, which is not a part id. "
                         "Fix the request first." % (request_ref, theirs))
    theirs = theirs or ""
    if part not in ("", theirs):
        raise SystemExit("The ticket was not created: %s %s, and a ticket made from a request carries that "
                         "request's part. Leave --part out."
                         % (request_ref, "is labelled part %s" % theirs if theirs else "has no part"))
    return theirs


def parts_in(label):
    """The parts of the game map that a ticket's `part` line names, [] without one: "controls, one-round" names two (C28)."""
    return list(dict.fromkeys(p.strip() for p in (label if isinstance(label, str) else "").split(",") if p.strip()))


def _pointed_at(project_dir, texts, req):
    """The pictures on which the person has pointed at what this ticket is about, when it or its request names their wish or says their words."""
    import request  # here, as the next one: both need this file
    import wish
    events = request._of_this_game(project_dir)
    if req:
        texts = [*texts, json.dumps(req, ensure_ascii=False), request.words_of(req, events)]
    return wish.pointed_lines(project_dir, texts, events)


def new_ticket(project_dir, title, spec_ref="", request_ref="", kind="code", acceptance=None,
               out_of_scope=None, experiment_ref="", part="", left_of=""):
    """Write a new backlog ticket and return its id.

    acceptance and out_of_scope are lists of lines for those two sections; a ticket given
    both already meets C1. title and spec_ref are written as one line each, and braces in
    them are never treated as placeholders. experiment_ref, an id like E-0001, is written as
    its own front-matter line; without one the ticket has no such line. part, a game map
    part id like core-loop or several with commas between them, is written as the last front-matter line, and likewise left out
    when there is none; a ticket made from a request takes the request's part. Only the form
    of the part is checked here, never the map.
    """
    project_dir = Path(project_dir)
    title, spec_ref = records.one_line(title), records.one_line(spec_ref)
    wrong = folder_problem(project_dir)
    if wrong:
        raise SystemExit("STOP the ticket was not created: %s" % wrong)
    refused = refuse_builder(project_dir, "ticket.py new" + (" --request-ref %s" % request_ref if request_ref else ""),
                             {"request_ref": request_ref} if request_ref else None)
    if refused:
        raise SystemExit(refused)
    if kind not in KINDS:
        raise SystemExit("%r is not a ticket kind. Use one of: %s" % (kind, ", ".join(KINDS)))
    if experiment_ref != "" and not records.is_experiment_id(experiment_ref):
        raise SystemExit("%r is not an experiment id. Use the form E-0001." % (experiment_ref,))
    if kind == EXPERIMENT_KIND and not experiment_ref:
        raise SystemExit("A tuning ticket applies the winner of an experiment, so it needs an experiment_ref; "
                         "`experiment.py decide` creates it.")
    for one in (parts_in(part) or [part]) if part != "" else ():
        if not catalog_schema._slug(one):
            # The wording of map_schema._NOT_AN_ID; that module imports this one, so it is written out.
            raise SystemExit("The ticket was not created: %r is not a part id; a part id looks like core-loop."
                             % (one,))
    part = ", ".join(parts_in(part))
    linked = _approved_request(project_dir, request_ref) if request_ref else None
    if linked:
        part = _request_part(request_ref, linked[1], part)
    pointed = [] if kind == LOOK_KIND else _pointed_at(  # that one has it already (tools/versions.py)
        project_dir, [title, *(acceptance or ()), *(out_of_scope or ())], linked[1] if linked else None)
    tdir = project_dir / "tickets"
    template = fc.studio_root() / "templates" / "docs" / "ticket.md"
    try:
        blank = template.read_text(encoding="utf-8")
    except OSError:
        blank = BUILTIN_TEMPLATE
    for _ in range(20):  # another command may take the id between choosing it and writing it
        text, tid = blank, next_id(tdir)
        tpath = tdir / (tid + ".md")
        values = {"id": tid, "title": title, "stage": "backlog", "spec_ref": spec_ref,
                  "request_ref": request_ref, "kind": kind, "experiment_ref": experiment_ref,
                  "part": part}
        if not experiment_ref:
            # Before anything is filled in, so no title or spec ref can be taken for the line.
            text = _EXPERIMENT_LINE.sub("", text, count=1)
        if not part:
            text = _PART_LINE.sub("", text, count=1)
        # One pass over the template: what a placeholder becomes is never read again, so a
        # brace in the title or the spec ref stays a brace.
        text = _PLACEHOLDER.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), text)
        if acceptance:
            text = fill_section(text, "Acceptance criteria", [*acceptance, *pointed])
        elif pointed:  # what is wanted is still to be written, and C1 goes on asking for it
            text = fill_section(text, "Evidence", pointed[1:])
        if out_of_scope:
            text = fill_section(text, "Out of scope", out_of_scope)
        if request_ref and records.request_refs(text) != [request_ref]:
            # The studio's template has no usable request_ref line. A linked ticket without
            # one fails C25, so the line is put there rather than left to the template.
            fixed = records.set_front_matter(text, "request_ref", request_ref)
            if fixed is None:  # no front matter at all: give the ticket one
                fixed = "---\n%s---\n\n%s" % ("".join("%s: %s\n" % (k, values[k]) for k in _FIELDS), text)
            text = fixed
        if experiment_ref and split_front_matter(text)[0].get("experiment_ref") != experiment_ref:
            # The same for a template without an experiment_ref line: C27 reads the link there.
            fixed = records.set_front_matter(text, "experiment_ref", experiment_ref)
            if fixed is None:
                fixed = "---\n%s---\n\n%s" % ("".join(
                    "%s: %s\n" % (k, values[k]) for k in _FIELDS + ("experiment_ref",)), text)
            text = fixed
        if part and split_front_matter(text)[0].get("part") != part:
            # The same for a template without a part line: C28 and the game map read the label there.
            fixed = records.set_front_matter(text, "part", part)
            if fixed is None:
                fixed = "---\n%s---\n\n%s" % ("".join("%s: %s\n" % (k, values[k]) for k in _FIELDS + ("part",)), text)
            text = fixed
        if left_of:
            text = records.set_front_matter(text, "left_of", left_of) or text
        try:
            tdir.mkdir(parents=True, exist_ok=True)
            records.write_new(tpath, text.encode("utf-8"))
            break
        except (OSError, ValueError) as e:  # ValueError: half a character in the title, which no file can hold
            if not (isinstance(e, FileExistsError) and tdir.is_dir()):
                raise SystemExit("STOP the ticket was not created: cannot write in %s: %s" % (tdir, e))
    else:
        raise SystemExit("STOP the ticket was not created: could not find a free ticket id in %s" % tdir)
    if linked:
        path, req = linked
        req["tickets"] = req.get("tickets", []) + [tid]
        try:
            records.write_atomic(path, records.request_bytes(req))
        except (OSError, ValueError, RecursionError) as e:
            why = "cannot write %s: %s" % (path.name, getattr(e, "strerror", None) or e)
            try:  # the ticket and the link go together: without the link there is no ticket
                tpath.unlink()
            except OSError as left:
                raise SystemExit("STOP %s was not linked: %s. tickets/%s could not be removed (%s); delete it "
                                 "by hand." % (tid, why, tpath.name, left))
            raise SystemExit("STOP %s was not created: %s. Nothing was changed." % (tid, why))
    slug = slug_of(project_dir)
    data = {"title": title, "spec_ref": spec_ref, "request_ref": request_ref, "kind": kind}
    if experiment_ref:
        data["experiment_ref"] = experiment_ref
    if part:
        data["part"] = part
    if left_of:
        data["left_of"] = left_of
    _say_when_unlogged(fc.emit("ticket.created", "%s: %s" % (tid, title), project=slug, actor=fc.current_role(),
                               ticket=tid, data=data), tid, "created")
    return tid


_LIST_MARK, _TICKED = re.compile(r"(?:[-*+]|[0-9]+[.)])[ \t]+"), re.compile(r"^((?:[-*+]|[0-9]+[.)])[ \t]+)\[[xX]\]")


def _promise_lines(text):
    """[(first line, the line behind it)] of each promise under Acceptance criteria that has a mark of a list at the margin, with all that is set in below it."""
    lines, found, inside = text.splitlines(), [], False
    for at, line in enumerate(lines):
        if re.match(r"##[ \t]", line):
            inside = bool(re.fullmatch(r"##[ \t]+Acceptance criteria[ \t]*", line, re.I))
        elif inside and _LIST_MARK.match(line) and line.strip("-*+ \t"):
            found.append([at, at + 1])
        elif inside and found and found[-1][1] == at and line[:1].isspace() and line.strip():
            found[-1][1] = at + 1
    return [tuple(one) for one in found]


def promises_of(text):
    """What a ticket promises, a line for each, as its agents name them by number: the first is 1."""
    lines = text.splitlines()
    return [records.one_line(re.sub(r"^\[[ xX]?\][ \t]*", "", lines[a][_LIST_MARK.match(lines[a]).end():]) + " " + " ".join(lines[a + 1:b])) for a, b in _promise_lines(text)]


def for_the_page(point):
    """A small point as the person reads it: without where it lies, which stands behind it in brackets."""
    while (shorter := re.sub(r"\s*\((?:[^()]|\([^()]*\))*\)\s*(?=[.!]?$)", "", point.strip())) != point:
        point = shorter
    return point


def left_in(text):
    """The small points of a piece that holds what was left over, as the person reads them. [] for every other ticket."""
    return [for_the_page(one[len(MENDED):]) for one in promises_of(text) if one.startswith(MENDED)] if split_front_matter(text)[0].get("left_of") else []


def left_from(project_dir, tid):
    """The piece that holds what was left over in this ticket and is not in the game yet, "" when there is none."""
    for path in sorted((Path(project_dir) / "tickets").glob("T-*.md")):
        meta = split_front_matter(records.read_text(path))[0]
        if meta.get("left_of") == tid and meta.get("stage") != "done" and not given_up(meta):
            return path.stem
    return ""


def leave_over(project_dir, tid, small, unkept=()):
    """Make a piece of its own of what a ticket comes into the game without, in `ready`, and say in the ticket what it lacks. Returns the id of that piece.

    small: points that keep nobody from playing, word for word. unkept: promises of the ticket that are not wholly kept for them: these move there, for nobody has seen them done.
    All of it is in the plan that the person has said yes to, so it needs no other yes. Only the landing calls this (tools/worktree.py `finish`), and when it was cut off, once more."""
    path = Path(project_dir) / "tickets" / (tid + ".md")
    text = records._past_a_meeting(path.read_bytes).decode("utf-8-sig")
    lines, meta = text.splitlines(keepends=True), split_front_matter(text)[0]
    its = [span for span, promise in zip(_promise_lines(text), promises_of(text)) if promise in unkept]
    moved = [_TICKED.sub(r"\1[ ]", "".join(lines[a:b]).strip("\r\n")) for a, b in its]
    there = left_from(project_dir, tid)
    if not there:
        title, ref = "What was left over in %s" % meta.get("title", tid), meta.get("request_ref", "")
        how = dict(spec_ref=meta.get("spec_ref", ""), acceptance=moved + ["- [ ] %s%s" % (MENDED, one) for one in small],
                   out_of_scope=["- All else that %s has brought stays as it is, and nothing new comes with this." % tid], left_of=tid)
        try:
            with request_held(project_dir, ref):
                there = new_ticket(project_dir, title, request_ref=ref, part="" if ref else meta.get("part", ""), **how)
        except (SystemExit, records.Busy):  # its request was replaced meanwhile. What is left over is no less so
            there = new_ticket(project_dir, title, part=meta.get("part", ""), **how)
    brings = "This is not in the game yet, and %s brings it:" % there
    if brings not in text:
        for a, b in reversed(its):
            del lines[a:b]
        eol, rest = "\r\n" if "\r\n" in text else "\n", "".join(lines)
        said = "## %s%s" % (STILL, eol) + "".join(one + eol for one in [
            brings, *moved, *("- " + one for one in small), ""])
        at = re.search(r"(?m)^##[ \t]+(?:Out of scope|Evidence)[ \t]*$", rest)
        rest = rest[:at.start()] + said + rest[at.start():] if at else rest.rstrip() + eol * 2 + said
        records.write_atomic(path, rest.encode("utf-8"), own_temp=True)
    now, body = split_front_matter(records.read_text(path.with_name(there + ".md")))
    if now.get("stage") == "backlog":
        move_ticket(project_dir, there, "ready", whole=None if _fits(size_of(body)) else "These are the small things of one piece that is in the game, and each of them is soon mended.")
    return there


# What can stand in a section and say nothing. A comment, also one that nobody closed: it goes on to the end.
_COMMENTS = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_HEADING = re.compile(r"[ ]{0,3}#{1,6}(?:[ \t]|\Z)")
_MARKS = re.compile(  # of a list or a quotation, and a checkbox
    r"\s*(?:(?:[-*+>]|[0-9]+[.)])(?=[\s\[]|\Z)\s*|\[\s*[xX]?\s*\](?=\s|\Z)\s*)*")
_UNSEEN = str.maketrans("", "", "\u115f\u1160\u3164\uffa0")  # they count as letters, and nobody can see them
_NO_SPACES = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\u0e00-\u0e7f]")  # letters of a writing without spaces between the words: two are about one word


def _bare_body(body):
    return _COMMENTS.sub("", re.sub(r"\r\n?", "\n", body))


def c1_problems(body):
    """The names of the required sections that hold no real text (C1)."""
    body = _bare_body(body)
    return [s for s in REQUIRED_SECTIONS if not any(
        sign.isalnum() for line in section_text(body, s).translate(_UNSEEN).splitlines() if not _HEADING.match(line)
        for sign in line[_MARKS.match(line).end():])]


def size_of(body, theirs=()):
    """(how much a ticket promises, in how many words): what one builder gets at one go, QA tests and a reviewer reads (C1, P4).

    A promise is each line under Acceptance criteria with a mark of a list, at whatever depth, and each paragraph there that leads to no list. One
    of more than MOST_IN_A_LINE words counts as often as these go into it. So files, order and notes stand under a heading of their own. Words count
    wherever they stand, else what is too much would only move: all but the title, Out of scope, the Evidence, and the lines of `theirs`, the person's own.
    """
    promises, words, section, last = [], 0, "", ""  # promises: how many words each of them has
    lines = _bare_body(body).translate(_UNSEEN).split("\n")
    for at, line in enumerate(lines):
        bare, above, last = line.strip(), last, line.strip()
        head = re.match(r"##[ \t]+(.*?)[ \t#]*$", line)
        if head:
            section = head[1].lower()
        if _HEADING.match(line):
            last = ""  # what comes right behind it begins a paragraph
        if head or section in ("out of scope", "evidence") or bare in theirs or re.match(r"#[ \t]", line):
            continue
        said = [word for word in line[_MARKS.match(line).end():].split() if any(sign.isalnum() for sign in word)]
        its = sum(max(1, len(_NO_SPACES.findall(word)) // 2) for word in said)
        words += its
        if section != "acceptance criteria" or not said or _HEADING.match(line):
            continue
        if _marked(line):
            promises.append(its)
        elif not above and not line[:1].isspace():  # a paragraph. What only leads to a list promises nothing
            promises.append(0 if bare.endswith(":") and _marked(next((one for one in lines[at + 1:] if one.strip()), "")) else its)
        elif promises:
            promises[-1] += its  # the same one goes on in this line
    return sum(-(-one // MOST_IN_A_LINE) for one in promises), words


def _marked(line):
    """Does this line begin with a mark of a list or a quotation, or with a checkbox?"""
    return _MARKS.match(line).end() > len(line) - len(line.lstrip())


def _theirs(project_dir, body, meta):
    """The lines in a ticket that the tool has laid in from a picture on which the person has pointed (`_pointed_at`)."""
    req, rid = None, meta.get("request_ref")
    if records.is_request_id(rid):
        with contextlib.suppress(OSError, ValueError, RecursionError):
            req = records.read_json(Path(project_dir) / "requests" / (rid + ".json"))[0]
    return {line.strip() for line in _pointed_at(project_dir, [body], req if isinstance(req, dict) else None) if line.strip()}


def _under_way(project_dir, tid, old):
    """Is this ticket left as it is, however much it promises: one whose work was begun, or that went to ready before the studio counted? Since then
    the first move out of the backlog says the numbers. Of one that the log does not know nobody can tell. One whose stage was only written by hand is none."""
    its = [e for e in _told(project_dir) if e["ticket"] == tid]
    on = [e["data"] for e in its if e["type"] == "ticket.moved" and isinstance(e.get("data"), dict) and e["data"].get("to") not in UNWRITTEN_STAGES]
    return any(data.get("to") != "ready" for data in on) or bool(on) and "promises" not in on[0] or not its and old not in UNWRITTEN_STAGES


def _fits(size):
    return size[0] <= MOST_PROMISES and size[1] <= MOST_WORDS


def fits(body):
    """Is that what one piece may promise? For the tools that write tickets themselves."""
    return _fits(size_of(body))


def _too_much(project_dir, tid, meta, body, stage, why):
    """(why this ticket promises too much to go on as one piece, or None; its size). why: the reason for not cutting it, from this call or from before."""
    old, size = meta.get("stage", "backlog").strip().lower(), size_of(body)
    if stage in UNWRITTEN_STAGES or old not in (*UNWRITTEN_STAGES, "ready") or meta.get("kind") in NOT_BUILT or _fits(size):
        return None, size
    size = size_of(body, _theirs(project_dir, body, meta))
    if _fits(size) or why or _under_way(project_dir, tid, old):
        return None, size
    game, rid = fc.typed(Path(project_dir).resolve()), meta.get("request_ref")
    return ("C1 ticket contract (P4): %s is too large for one piece%s: it promises %d things in %d words, and there is room for %d in %d. That is work for at least %s pieces, "
            "and the person sees their game grow with each that lands.\n"
            "Which promises go into a piece of their own is the tech lead's to decide. Each piece takes one thing of the game that is there, such as one errand or one person, puts the real "
            "one in its place, and leaves the game whole; until then that thing stays as it is now. The next piece:\n"
            "  python tools/ticket.py new --project-dir %s --title \"...\" %s\n"
            "%sFiles, order and notes are no promises: they stand under a heading `## Notes`, where only their words count. A line counts once for each %d words, for a long "
            "one holds several promises.\n"
            "Would every cut leave a game that does not work? Then the tech lead says why, in a sentence that the person reads beside it:\n"
            "  python tools/ticket.py move --project-dir %s %s ready --whole \"...\"" % (
                tid, ", for it has grown since it went to ready" if old == "ready" else "", *size, MOST_PROMISES, MOST_WORDS,
                max(2, -(-size[0] // MOST_PROMISES), -(-size[1] // MOST_WORDS)), game,
                "--request-ref %s --kind %s" % (rid, meta.get("kind") or "code") if rid else '--spec-ref "..." --part ...',
                "The lines of the outcomes of %s go over word for word, and Out of scope with them. " % rid if rid else "", MOST_IN_A_LINE, game, tid)), size


def too_large(project_dir, tid):
    """Would the move to `building` refuse this ticket, for it promises too much for one piece? For the list of what goes on (tools/whats_next.py)."""
    try:
        meta, body = split_front_matter(records.read_text(Path(project_dir) / "tickets" / (tid + ".md")))
    except OSError:
        return False
    return bool(_too_much(project_dir, tid, meta, body, "building", meta.get("whole"))[0])


def _may_say_whole():
    """May whoever types `--whole` give that reason: the tech lead, or a person in a window of their own? The conversation that builds would wave
    through what has grown. The builder is refused anyhow (C12), and a tool that leaves something over gives a reason of its own (`leave_over`)."""
    role = fc.current_role()
    return role in ("tech-lead", "builder") or role == "human" and not os.environ.get("CLAUDECODE")


def _no_reason(why):
    """What is wrong with the reason why a piece is not cut, or None."""
    return None if FEWEST_WORDS <= len(re.findall(r"\w[^\s]*", why)) <= MOST_OF_WHY else (
        "--whole takes the reason why this piece cannot be cut, in a sentence of %d to %d words that the person reads beside it" % (FEWEST_WORDS, MOST_OF_WHY))


def _c1_hint(body, missing):
    """What to look at when there is text, but not where C1 looks for it. It begins with a space; "" when there is nothing."""
    hints = []
    if re.search(r"<!--(?!.*?-->)", body, re.S):
        hints.append("A comment is not closed: from its <!-- on everything counts as comment, until a --> comes.")
    lines = [line.strip() for line in _bare_body(body).split("\n")]
    for name in missing:
        heads, others = 0, []
        for line in lines:
            said = " ".join(re.findall(r"\w+", line.replace("_", " "))).lower()
            if re.fullmatch(r"##[ \t]+%s" % re.escape(name), line, re.I):
                heads += 1
            elif said == name.lower() or line[:1] in ("#", "*", "_") and said.startswith(name.lower()):
                others.append(line[:60])
        if others:
            hints.append("The heading must read exactly `## %s`; here it reads `%s`." % (name, others[0]))
        elif heads != 1:
            hints.append("The heading `## %s` %s." % (
                name, "stands there %d times, and only the first one counts" % heads if heads else "is missing"))
    return "".join(" " + hint for hint in hints)


def stage_now(project_dir, tid):
    """The stage of a ticket as the game's own folder has it."""
    return split_front_matter(records.read_text(Path(project_dir) / "tickets" / (tid + ".md")))[0].get("stage", "backlog").strip().lower()


def given_up(meta):
    """True when a ticket's front matter says that the person does not want it any more."""
    return meta.get("given_up") == "yes"


def _give_up_problem(project_dir, meta):
    """Why this ticket cannot be given up, and what to do instead, or None."""
    if meta.get("stage", "").strip().lower() in FINISHED_STAGES:
        return "it is done. When what it brought into the game is not wanted any more, that is a new wish: /request."
    if meta.get("kind") == EXPERIMENT_KIND:
        import experiment_schema  # here, not at the top: it asks this file for the stages
        eid = meta.get("experiment_ref") or "E-0001"
        exp = experiment_schema.load_all(project_dir).get(eid)
        exp = exp if isinstance(exp, dict) else {}  # what is wrong with it says the command below
        if exp.get("applied") is not None:
            return "the pick of %s is in the game. When it is not wanted any more, that is a new question: /experiment." % eid
        if exp.get("status") != "abandoned":
            return ("it puts the pick of an experiment into the game. Give the experiment up, and the ticket goes to blocked with it:  "
                    "python tools/experiment.py abandon --project-dir %s %s --reason \"...\"" % (
                        fc.typed(Path(project_dir).resolve()), eid))
    return None


def _no_plan_yet(project_dir, slug, meta):
    """Why a studio that works by itself may not begin this ticket, or None: nothing is built before the person's yes to the plan, or before
    the plan stands on the dashboard when they have decided that this is enough. And the first piece not while words of theirs lie unread, such as those
    about the sketch: they change the plan. What is begun goes on. The pick of an experiment is a yes of its own."""
    import question  # here, as the next two: they import this file
    import running
    import whats_next
    if meta.get("kind") in NOT_BUILT or meta.get("stage") in whats_next.BEGUN or not running.alone():
        return None
    metas = [split_front_matter(records.read_text(path))[0] for path in (Path(project_dir) / "tickets").glob("T-*.md")]
    asked, stages = list(question.everything().values()), [(m.get("kind"), m.get("stage")) for m in metas if m.get("kind") not in NOT_BUILT]
    if whats_next.may_begin(asked, slug, stages):
        import wish
        unread = [] if any(stage in (*whats_next.BEGUN, "done") for _, stage in stages) else whats_next.unheard(asked, wish.everything().values(), slug)
        return ("C19 human gates (P6): nothing of %s is built yet, and the person has said something that nobody has taken up: %s. The plan is changed by it first: "
                "run-studio, answered and wish (.claude/skills/run-studio/SKILL.md)" % (slug, ", ".join(unread))) if unread else None
    return ("C19 human gates (P6): nothing of %s is built yet, for the person has not said yes to its plan, and here the studio works by itself. "
            "Show it to them first: run-studio, plan (.claude/skills/run-studio/SKILL.md)" % slug)


def _sketch_to_play(project_dir, tid):
    """(why the sketch in the copy of this ticket is not there to be played yet, or None; the game in its copy when its picture is an older one, else None; was it
    changed after that picture?). Without a graphics card a picture takes minutes, and the person could be playing it. So any that shows something will do, when
    it is known without one that the sketch builds, and that one comes to its end."""
    import godot_names  # here, as the next ones: they import this file
    import godot_run
    import sketch
    import studio_view
    import worktree
    try:
        game = worktree.settled_copy(worktree.find_place(project_dir), tid, "nobody can play it as it is").game
    except (worktree.Stop, OSError) as e:
        return str(e), None, False
    look, seen = game / godot_run.LOOK, studio_view.seen_in(game)
    half = next((name for name in (godot_run.LOOK, godot_run.FILM, godot_run.OLD_FILM) if (game / name).is_file() and not godot_run.whole(game / name)), None)
    if half or not seen:
        return "%s:  python tools/sketch.py try %s\nand then the line that this gives." % (
            "%s was cut off in the middle, so it has to be made once more" % half if half else "there is nothing to see on its picture" if look.is_file() else
            "no picture of it is there, so nobody has seen it yet", fc.typed(game)), None, False
    moment = not studio_view._picture(game)  # one of a picture that never came to its end. The page shows it until there is a better one
    if moment:
        records.write_atomic(look, seen[0].read_bytes(), own_temp=True)
        os.utime(look, (seen[0].stat().st_mtime,) * 2)
    since, made = look.stat().st_mtime, {path: path.stat().st_mtime for path in (game / "Assets").rglob("*") if path.suffix in DRAWN}
    later = [path for path in made if made[path] > since]
    if not later:
        return None, game if moment else None, False

    def newest(files):
        return max((path.stat().st_mtime for path in files if path.is_file()), default=0)
    known = [("whether it builds:  dotnet build %s -v q" % fc.typed(game / godot_run.PROJECT), [game / godot_names.BUILT], [path for path in made if path.suffix == ".cs"]),
             ("whether one comes to its end:  python tools/sketch.py try %s" % fc.typed(game), [game / sketch.ROUND], sketch._files(game / "Assets" / "Sim"))]
    lacks, changed = [how for how, shown, of in known if newest(shown) < newest(of)], len(later) < len(made)  # else all of it was laid out here after that
    return ("%s, and nobody knows\n  %s\nThen this once more. No new picture is needed for it." % (
        "%s was changed after its picture was made" % later[0].relative_to(game).as_posix() if changed else "its copy is newer than its picture", "\n  ".join(lacks))
        if lacks else None), game, changed


def _only_its_test(project_dir, slug, tid):
    """Why a ticket whose builder has left it in `blocked` cannot go to review without another builder, or None. A builder itself hands over what it
    has checked with all that has come since (tools/worktree.py `not_heard`)."""
    if fc.current_role() == "builder":
        import worktree
        return worktree.not_heard(project_dir, tid)
    its, saved, runs = {}, None, {}
    for e in fc.read_log(tool_calls=False, quietly=True)[0]:
        kind, data = e.get("type"), e.get("data")
        if e.get("project") != slug or not isinstance(data, dict):
            continue
        if kind == "project.created":  # an older game of that name
            its, saved, runs = {}, None, {}
        elif kind in ("ticket.moved", "ticket.saved") and e.get("ticket") == tid and e.get("actor") == "builder":
            its, saved = data, data.get("commit", saved)
        elif kind == "check.run" and data.get("run"):
            runs.setdefault(data["run"], []).append(e)
    if its.get("to") != "blocked":  # it has handed the ticket over, or another one has been at work since
        return None
    import worktree  # here: it imports this file
    otherwise = "its builder has not handed it over"
    try:
        place = worktree.find_place(project_dir)
        copy = worktree.settled_copy(place, tid, otherwise)
        if not saved or not worktree.commit_of(copy.folder, str(saved)):
            return otherwise + ", and nothing that it has saved is there. A fresh builder goes on with it."
        since = [worktree.in_game(place, change.path) for change in worktree.between(copy.folder, str(saved), "HEAD")]
    except (worktree.Stop, OSError) as e:
        return str(e)
    other = [path for path in since if not path.startswith(QAS)]
    if other:
        return "%s, and not only a test is another one since its last save, but also %s. A fresh builder goes on with it." % (
            otherwise, ", ".join(other[:3]))
    last = next((run for run in reversed(runs.values()) if Path(str(run[0]["data"].get("game_dir"))) == copy.game.resolve()), [])
    green = {e.get("control") for e in last if e.get("status") == "pass" and (e.get("control") != "C8" or " boot tests" in str(e.get("summary")))}
    again = "  python tools/checks.py %s --godot" % fc.typed(copy.game)
    if not green >= set(ITS_CHECKS) or len(green) != len(last):
        return "%s, and not every check has passed there since:%s" % (otherwise, again)
    newest = max((path.stat().st_mtime for top in ("Assets", *QAS[:2]) for path in (copy.game / top).rglob("*")
                  if path.is_file() and not {"bin", "obj"} & set(path.parts)), default=0)
    if newest > datetime.datetime.fromisoformat(last[0]["ts"].replace("Z", "+00:00")).timestamp():
        return "%s, and something was changed after the last checks. They have to pass on what is there now:%s" % (otherwise, again)
    return None


def _c12_problem(tid, stage):
    """Why the builder may not make this move, or None (C12). For every other role None, but where nobody can tell who asks."""
    mine, builder = os.environ.get("STUDIO_TICKET"), fc.current_role() == "builder"
    unguarded = None if builder or stage not in ("qa", "done") else fc.guards_seen()
    if not builder and not unguarded:
        return None
    if records.is_ticket_id(mine) and mine != tid:
        return "C12 worktree isolation (P4): this builder is at work on %s, so it leaves %s alone." % (mine, tid)
    if stage in BUILDER_STAGES:
        return None
    return ("C12 worktree isolation (P4, P2): role 'builder' moves its ticket to %s and not to %s. When the work is ready, "
            "move %s to review and end your work: whoever builds does not grade.%s" % (
                ", ".join(BUILDER_STAGES[:-1]) + " or " + BUILDER_STAGES[-1], stage, tid,
                UNGUARDED % unguarded.rstrip(".") if unguarded else ""))


def move_ticket(project_dir, tid, stage, reason=None, give_up=False, answer=None, whole=None):
    """Return 0 on success, 1 on refusal/error. A refusal changes nothing.

    reason, when given, is recorded in the ticket.moved event: tools/request.py gives one
    when it blocks the tickets of a superseded request. give_up: the person does not want the ticket any more. answer: the
    question on the dashboard in whose answer they said so, or that it is wanted after all. whole: why a ticket that promises too much for one piece is not cut.
    """
    if not records.is_ticket_id(tid):  # the id names a file: nothing else may reach the file system
        sys.stderr.write("%r is not a ticket id. Use the form T-0001.\n" % (tid,))
        return 1
    if stage not in STAGES:
        sys.stderr.write("Unknown stage '%s'. Use one of: %s\n" % (stage, ", ".join(STAGES)))
        return 1
    wrong = folder_problem(project_dir)
    if wrong:
        sys.stderr.write("STOP %s was not moved: %s\n" % (tid, wrong))
        return 1
    kept = fc.not_the_person("Giving up %s" % tid, answer, slug_of(project_dir), tid) if give_up else None
    wrong = ("C12 worktree isolation (P6): %s A ticket is given up in the conversation, in a terminal of the person's own, or with "
             "--answer Q-... when they have answered a question about it on the dashboard." % kept if kept else _c12_problem(tid, stage))
    if wrong:
        fc.emit("control.blocked", wrong, project=slug_of(project_dir), actor=fc.current_role(), ticket=tid,
                control="C12", status="blocked", data={"to": stage})
        sys.stderr.write("BLOCKED [C12] %s%s\n" % (wrong, "" if kept else fc.role_note()))  # not_the_person has added it already
        return 1
    if give_up and stage != "blocked":
        sys.stderr.write("%s was not moved: --given-up goes with the stage blocked and with no other. To give the ticket up:  "
                         "python tools/ticket.py move --project-dir %s %s blocked --given-up\n" % (
                             tid, fc.typed(Path(project_dir).resolve()), tid))
        return 1
    whole = None if whole is None else records.one_line(whole)
    wrong = whole is not None and ("--whole goes with the stage ready and with no other" if stage != "ready" else _no_reason(whole))
    if wrong:
        sys.stderr.write("%s was not moved: %s\n" % (tid, wrong))
        return 1
    path = Path(project_dir) / "tickets" / (tid + ".md")
    if not path.is_file():
        sys.stderr.write("No such ticket: %s\nThis shows the tickets there are:  python tools/ticket.py list --project-dir "
                         "%s\n" % (path, fc.typed(Path(project_dir).resolve())))
        return 1
    try:
        with records.locked(path):  # another command may be moving it too: then one of the two sees what the other did
            return _move(project_dir, path, tid, stage, reason, give_up, answer, whole)
    except records.Busy as e:
        sys.stderr.write("%s was not moved: %s\n" % (tid, e))
        return 1


def _not_taken_up(slug, tid, meta, stage, answer):
    """Why this move does not take up again what the person has given up, or None (C12, P6). An agent that was still at work on it did that with its
    next move, without a word, and the studio landed what they did not want."""
    if fc.current_role() != "human":
        return "the person has given %s up, so nothing of it goes on. End your work now, and say so in your answer.%s" % (tid, fc.role_note())
    if stage == "done" and meta.get("kind") not in NOT_BUILT:  # it was landing at that very moment (tools/worktree.py `finish`), and is in the game
        return None
    kept = fc.not_the_person("Taking up %s again, which they have given up," % tid, answer, slug, tid)
    return kept and ("%s It is taken up again in the conversation, in a terminal of the person's own, or with --answer Q-... when they have answered a question "
                     "about it on the dashboard." % kept)


def _ask_for_the_moment(project_dir, meta, stage):
    """A NOTE while the great moment of the plan stands in the criteria of no ticket, or a plan that tells a story has no line for it."""
    if stage != "ready" or meta.get("kind") in NOT_BUILT:
        return
    moment, folder = records.great_moment(project_dir), Path(project_dir)
    if moment:
        for path in folder.glob("tickets/T-*.md"):
            with contextlib.suppress(OSError):
                if "great moment" in records.section_text(split_front_matter(records.read_text(path))[1], "Acceptance criteria").lower():
                    return
        print('NOTE The great moment of the plan stands in no ticket: "%s". The one that brings it, mostly a piece of its own soon after the first, needs a criterion for it: '
              '"The great moment: %s."' % (moment, records.GREAT))
        return
    with contextlib.suppress(OSError):
        if records.section_text(records.read_text(folder / "docs" / "design.md"), "Story"):
            print('NOTE This game tells a story, and docs/spec.md has no line "The great moment: ..." yet: what one sees in the one picture that everything '
                  "leads to, from where, in which light, and who is in it. The ticket that brings it, each picture and the film are held to it.")


def _move(project_dir, path, tid, stage, reason, give_up, answer, whole=None):
    """The move itself, for move_ticket, which holds the ticket's lock."""
    try:
        text = records._past_a_meeting(path.read_bytes).decode("utf-8-sig")  # with its own line ends: nothing else changes
    except OSError as e:
        sys.stderr.write("%s cannot be read, so it was not moved: %s\n" % (tid, e))
        return 1
    except UnicodeDecodeError as e:
        sys.stderr.write("%s cannot be read, so it was not moved: %s is not saved as UTF-8 (byte %d). Save it as UTF-8 and "
                         "move it again.\n" % (tid, path, e.start))
        return 1
    new_text = records.set_front_matter(text, "stage", stage)
    if new_text is None:
        sys.stderr.write("%s has no front matter, so its stage cannot be set. Its first line must be ---, "
                         "with a closing --- line after the fields.\n" % tid)
        return 1
    meta, body = split_front_matter(text)
    old, was_given_up = meta.get("stage", "backlog"), given_up(meta)
    slug = slug_of(project_dir)
    wrong = _not_taken_up(slug, tid, meta, stage, answer) if was_given_up and not give_up else None
    if wrong:
        wrong = "C12 worktree isolation (P6): " + wrong
        fc.emit("control.blocked", wrong, project=slug, actor=fc.current_role(), ticket=tid, control="C12", status="blocked", data={"to": stage})
        sys.stderr.write("BLOCKED [C12] %s\n" % wrong)
        return 1
    wrong = _no_plan_yet(project_dir, slug, meta) if stage == "building" else None
    if wrong:
        fc.emit("control.blocked", wrong, project=slug, actor=fc.current_role(), ticket=tid, control="C19", status="blocked", data={"to": stage})
        sys.stderr.write("BLOCKED [C19] %s\n" % wrong)
        return 1
    if stage == "building" and old in ("review", "qa") and fc.current_role() in ("qa", "reviewer"):
        import worktree
        wrong = worktree.not_sent_back(project_dir, tid)
        if wrong:
            sys.stderr.write("%s was not moved: %s\n" % (tid, wrong))
            return 1
    played = stage == "done" and meta.get("kind") == "playtest"
    if answer is not None and not (give_up or was_given_up or played):
        sys.stderr.write("%s was not moved: --answer goes with --given-up, with a ticket that was given up, and with the stage done of a ticket to play.\n" % tid)
        return 1
    wrong = fc.not_the_person("To say that %s was played, and is as it should be," % tid, answer, slug, tid) if played else None
    if wrong:
        fc.emit("control.blocked", "C19 human gates (P6): " + wrong, project=slug, actor=fc.current_role(), ticket=tid, control="C19",
                status="blocked", data={"to": stage})
        sys.stderr.write("BLOCKED [C19] %s\n" % wrong)
        return 1
    wrong, older, changed = _sketch_to_play(project_dir, tid) if stage == "done" and old != "done" and meta.get("kind") == SKETCH_KIND else (None, None, False)
    if wrong:
        sys.stderr.write("%s was not moved: %s\n" % (tid, wrong))
        return 1
    wrong = _only_its_test(project_dir, slug, tid) if stage == "review" and old not in ("review", "qa") and meta.get("kind") != SKETCH_KIND else None
    if wrong:
        sys.stderr.write("%s was not moved: %s\n" % (tid, wrong))
        return 1
    wrong = _give_up_problem(project_dir, meta) if give_up else None
    if wrong:
        sys.stderr.write("%s was not given up: %s\n" % (tid, wrong))
        return 1
    too_much, size = _too_much(project_dir, tid, meta, body, stage, whole or meta.get("whole"))
    why = "" if _fits(size) else whole or meta.get("whole", "")  # the reason for not cutting it goes again once it is small enough
    new_why = stage == "ready" and why != meta.get("whole", "")
    if old == stage and was_given_up == give_up and not too_much and not new_why:
        print("%s: is %s already" % (tid, "given up" if give_up else "in stage %s" % stage))
        return 0
    if give_up or "given_up" in meta:
        new_text = records.set_front_matter(new_text, "given_up", "yes" if give_up else "no")
    if stage not in UNWRITTEN_STAGES:
        missing = c1_problems(body)
        if missing:
            msg = ("C1 ticket contract (P1): %s cannot move to %s; empty section(s): %s. "
                   "Write them first.%s" % (tid, stage, ", ".join(missing), _c1_hint(body, missing)))
            fc.emit("control.blocked", msg, project=slug, actor=fc.current_role(), ticket=tid,
                    control="C1", status="blocked", data={"missing": missing, "to": stage})
            sys.stderr.write("BLOCKED [C1] %s\n" % msg)
            return 1
        if too_much:
            fc.emit("control.blocked", too_much.split("\n")[0], project=slug, actor=fc.current_role(), ticket=tid,
                    control="C1", status="blocked", data={"promises": size[0], "words": size[1], "to": stage})
            sys.stderr.write("BLOCKED [C1] %s\n" % too_much)
            return 1
    if new_why:
        new_text = records.set_front_matter(new_text, "whole", why or None)
    try:
        records.write_atomic(path, new_text.encode("utf-8"), own_temp=True)
    except OSError as e:
        sys.stderr.write("%s was not moved: cannot write %s: %s\n" % (tid, path, e))
        return 1
    _ask_for_the_moment(project_dir, meta, stage)
    title = meta.get("title", "")
    data = {"title": title, "from": old, "to": stage}
    if reason:
        data["reason"] = reason
    if give_up:
        data["given_up"] = True
    if answer:
        data["answer"] = answer
    if changed:
        data["older_picture"] = True
    if stage == "ready":
        data.update(promises=size[0], words=size[1])
    if why and stage == "ready":
        data["whole"] = why
    said = "%s: %s -> %s%s" % (tid, old, stage, " (given up)" if give_up else " (not given up any more)" if was_given_up else "")
    _say_when_unlogged(fc.emit("ticket.moved", said, project=slug, actor=fc.current_role(), ticket=tid, data=data), tid, "moved")
    print(said)
    if whole and not why:
        print("NOTE It is small enough for one piece, so nobody has to read a reason: --whole was left out.")
    if older:  # after the event: the page tells by the two times whether the new picture is there
        import worktree
        anew = fc.godot_bin()
        try:
            worktree.look_anew(older) if anew else None
        except OSError:  # the sketch is there to be played all the same
            anew = None
        print("Its picture is %s%s" % ("from before its last change" if changed else "an older one, or only a moment of it",
                                       ". A new one for the page is being made now, and nobody waits for it." if anew else ", and the page says from when it is."))
    return 0


def _more_steps_problem(meta):
    """Why no builder needs more steps for this ticket, or None."""
    return ("it is done" if meta.get("stage", "").strip().lower() in FINISHED_STAGES else "it was given up" if given_up(meta)
            else "it is there to be played, and nobody builds it" if meta.get("kind") == "playtest" else None)


def more_steps(project_dir, tid, answer=None):
    """The person lets builders make as many tool calls again for this ticket (C14). Return 0 on success, 1 on a refusal or an error, which
    changes nothing. The line in the log is all there is of it. answer: as for move_ticket."""
    path = Path(project_dir) / "tickets" / ("%s.md" % tid)
    wrong = "%r is not a ticket id. Use the form T-0001" % (tid,) if not records.is_ticket_id(tid) else folder_problem(project_dir)
    if not wrong:
        try:
            wrong = _more_steps_problem(split_front_matter(records.read_text(path))[0])
        except OSError as e:
            wrong = "it cannot be read: %s" % (e.strerror or e)
    if wrong:
        sys.stderr.write("%s gets no more steps: %s\n" % (tid, wrong))
        return 1
    slug = slug_of(project_dir)
    wrong = fc.not_the_person("To give %s more steps" % tid, answer, slug, tid)
    if wrong:
        fc.emit("control.blocked", "C14 budget (P4, P6): " + wrong, project=slug, actor=fc.current_role(), ticket=tid, control="C14", status="blocked")
        sys.stderr.write("BLOCKED [C14] %s\n" % wrong)
        return 1
    said = "%s: as many steps again" % tid
    lost = fc.not_written(fc.emit("ticket.more_steps", said, project=slug, actor=fc.current_role(), ticket=tid, control="C14", data={"answer": answer} if answer else {}))
    if lost:
        sys.stderr.write("%s gets no more steps: %s\n" % (tid, lost))
        return 1
    print(said)
    return 0


def note_made_twice(project_dir, kind, words, here):
    """What `list` says of a number that was given out more than once, while one of those that got it is not here.

    kind: "ticket", "request" or "experiment"; words: the field of its `created` event by which a person knows it; here:
    {id: the same of its file, or None when nobody can read that, and then its own problem is named}.
    """
    if folder_problem(project_dir):  # a ticket's copy has the files of the day on which it was made
        return
    slug, made = slug_of(project_dir), {}
    for event in fc.read_log(tool_calls=False, quietly=True)[0]:
        if event.get("project") != slug:
            continue
        data = event.get("data")
        if event.get("type") == "project.created":
            made = {}
        elif event.get("type") == kind + ".created" and isinstance(data, dict):
            made.setdefault(str(data.get(kind, event.get("ticket"))), []).append(str(data.get(words, "")))
    for one, names in made.items():
        lost = [name for name in dict.fromkeys(names) if name not in here.values()]
        if len(names) > 1 and lost and here.get(one, "") is not None:
            each = "" if kind == "ticket" else ': "%s"' % '" and "'.join(dict.fromkeys(names))
            print(records.one_line('NOTE %s was made %d times, on different computers or after its file was deleted%s. No %s here '
                                   'is called "%s". If that work is still wanted, make a new %s for it.' % (
                                       one, len(names), each, kind, '" or "'.join(lost), kind)))


def list_tickets(project_dir):
    wrong = folder_problem(project_dir)
    if wrong:
        raise SystemExit("STOP %s" % wrong)
    tdir, titles = Path(project_dir) / "tickets", {}
    for p in sorted(tdir.glob("T-*.md")):
        try:
            meta, body = split_front_matter(records.read_text(p))
        except OSError as e:  # one that is held or damaged hides none of the others
            print("%s  %-9s %s" % (p.stem, "?", "cannot be read: %s" % (e.strerror or e)))
            continue
        titles[p.stem] = meta.get("title", "")
        size = size_of(body) if meta.get("stage") in ("backlog", "ready") and meta.get("kind") not in NOT_BUILT else (0, 0)
        large = "" if _fits(size) else ", whole: " + meta["whole"] if meta.get("whole") else ": too much for one piece"
        print("%s  %-9s %s%s%s" % (meta.get("id", p.stem), meta.get("stage", "?"), meta.get("title", ""),
                                   " (given up)" if given_up(meta) else "",
                                   "" if not any(size) else " (%d promise%s in %d words%s)" % (size[0], "" if size[0] == 1 else "s", size[1], large)))
    note_made_twice(project_dir, "ticket", "title", titles)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ticket tool (C1).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("--project-dir", required=True)
    n.add_argument("--title", required=True)
    n.add_argument("--spec-ref", default="")
    n.add_argument("--request-ref", default="")
    n.add_argument("--kind", default="code", choices=CLI_KINDS)
    n.add_argument("--part", default="", help="the game map part this ticket works on, for example core-loop, or several: a,b,c")
    m = sub.add_parser("move")
    m.add_argument("--project-dir", required=True)
    m.add_argument("ticket")
    m.add_argument("stage")
    m.add_argument("--given-up", action="store_true", help="the person does not want it any more; only with the stage blocked")
    m.add_argument("--answer", metavar="Q-ID", help="with --given-up, or with done for a ticket to play: the question on the dashboard in whose answer the person has said so")
    m.add_argument("--whole", metavar="WHY", help="with ready, for one that promises too much: why it cannot be cut, in a sentence that the person reads beside it")
    s = sub.add_parser("more-steps")
    s.add_argument("--project-dir", required=True)
    s.add_argument("ticket")
    s.add_argument("--answer", metavar="Q-ID", help="the question on the dashboard in whose answer the person has said so")
    ls = sub.add_parser("list")
    ls.add_argument("--project-dir", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "new":
        if a.part:
            import map_schema  # here, not at the top: map_schema imports this module
            for part in parts_in(a.part) or [a.part]:
                problem = map_schema.label_problem(part)
                if problem:
                    raise SystemExit("The ticket was not created: %s." % problem)
        try:
            with request_held(a.project_dir, a.request_ref):
                print(new_ticket(a.project_dir, a.title, a.spec_ref, a.request_ref, kind=a.kind, part=a.part))
                for part in [map_schema.part_by_id(map_schema.load_map(), one) for one in parts_in(a.part)]:
                    if (map_schema.brought(part, a.project_dir) or {}).get("whole"):
                        sys.stderr.write("NOTE %s. In the game already: %s A ticket is only for what goes beyond that.\n" % (
                            part["id"], map_schema.has_already(part, a.project_dir)))
        except records.Busy as e:
            raise SystemExit("STOP the ticket was not created: %s" % e)
        return 0
    if a.cmd == "move":
        if a.whole is not None and not _may_say_whole():
            sys.stderr.write("%s was not moved: whether a piece can be cut is the tech lead's to say. Start the `tech-lead` agent: it cuts this one, or gives the reason.\n" % a.ticket)
            return 1
        return move_ticket(a.project_dir, a.ticket, a.stage, give_up=a.given_up, answer=a.answer, whole=a.whole)
    if a.cmd == "more-steps":
        return more_steps(a.project_dir, a.ticket, a.answer)
    list_tickets(a.project_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
