"""Everything the dashboard shows about the studio, read again each time it is asked.

Controls: C16 (event log, read side), and the read side of C19, C25, C27 and C28.
Principles: P5 (everything leaves evidence), P6 (humans judge what machines can't: this says
what waits for the person and decides nothing).

  build() -> the answer of GET /api/studio (dashboard/server.py)

This module only reads. It writes no file, emits no event and locks none. A read that meets
a write of the studio's own tools is tried again (records.read_json, records.read_text). What a tool
has a rule for is not worked out here a second time: the map comes from map_schema, requests from
request_schema and request.py, experiments from experiment_schema and experiment.py, tickets from
records, gates and the crew from studio_events.state, questions, wishes and the run from question.py,
wish.py and running.py, and the word of a check run from checks.summarize. So the page and the command
line cannot disagree about them.

Four things no tool says, so they are worked out here: every single agent that is at work (`_working`;
the crew has one entry for each role), whether the work on a game goes on between two agents
(`_going_on`), which of the person's decisions the last git commit lacks (`_unsaved`, which asks git),
and what has happened that still is so (`_news`).

Every piece of a game is built inside its own guard (`_piece`). A file that cannot be used
puts a plain sentence in that piece's `problems` and leaves the other pieces, and the other
games, alone.

Text out of a file is passed on as text. A value that should be text and is not is passed on
as its JSON. One text is cut at MAX_TEXT characters and says so. What the page does with text
is the page's rule: it never becomes markup there.

Python stdlib only.
"""
import contextlib
import filecmp
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import album  # noqa: E402
import catalog_schema  # noqa: E402
import checks  # noqa: E402
import drafts  # noqa: E402
import experiment as experiment_tool  # noqa: E402
import experiment_schema  # noqa: E402
import factory_common as fc  # noqa: E402
import game_map  # noqa: E402
import game_schema  # noqa: E402
import godot_run  # noqa: E402
import grow  # noqa: E402
import map_schema  # noqa: E402
import models  # noqa: E402
import older  # noqa: E402
import question  # noqa: E402
import reached  # noqa: E402
import records  # noqa: E402
import request as request_tool  # noqa: E402
import request_schema  # noqa: E402
import running  # noqa: E402
import sketch  # noqa: E402
import speed  # noqa: E402
import star  # noqa: E402
import story  # noqa: E402
import studio_events  # noqa: E402
import styles  # noqa: E402
import ticket  # noqa: E402
import versions  # noqa: E402
import wish  # noqa: E402

SLUG_RE = studio_events.SLUG_RE  # what a route accepts as a game
MAX_TEXT = 4000    # characters of one text
MAX_BRIEF = 20000  # characters of a gate brief, or of a text that a question shows: a document, not a field
MAX_NOTE = 5000    # characters of the person's note at a gate: about a thousand words
RECENT = 50        # events listed for one game, and for the whole studio
NEWS = 200         # things that have happened, for the whole studio
RUNS = 8           # check runs shown for a game
NOT_A_GAME = "%s is not a game folder (no game.json)"
NO_FOLDER = "studio.json gives no folder for this game"
_UNSAFE_IN_COMMAND = re.compile(r"[\"\u201c\u201d\u201e`$%\x00-\x1f\x7f-\x9f\u2028\u2029]")
LONGEST_WORK = timedelta(hours=6)  # far more than an agent takes for one ticket (budgets.tool_calls_per_ticket)
KNOWN_WORK = timedelta(hours=36)   # how far back it is told when the studio was at work: from one evening to the next, and some more
BREATH = timedelta(minutes=2)      # between the end of an agent and the next step of the conversation nobody rests
WEEK = timedelta(days=7)           # how long a question that was closed, or a wish that was taken up, is listed
QUIET = timedelta(minutes=15)      # an agent is heard of after each of its calls, and none of its commands runs longer than ten


# --------------------------------------------------------------------------- time, in the log's own form
def _log_time(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _moment(ts):
    """The time that a line of the log has, or None."""
    try:
        return datetime.fromisoformat(ts[:-1] + "+00:00")  # strptime takes twenty times as long, and a night has thousands of lines
    except (TypeError, ValueError):
        return None


def _ago(span):
    """The time that long ago."""
    return _log_time(datetime.now(timezone.utc) - span)


def _by_now(ts):
    """The time of a line, or now when it lies ahead: a clock ran ahead once, here or where a pulled log comes from, and a new
    line gets a time after that of every line before it (factory_common.write_event)."""
    return min(ts, _ago(timedelta()))


# --------------------------------------------------------------------------- text
def _text(value, limit=MAX_TEXT):
    """A value out of a file as text: a string as it is, None as "", anything else as its JSON."""
    if value is None:
        return ""
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError, RecursionError):
            value = str(type(value).__name__)
    if len(value) > limit:
        return "%s ... (cut here; the whole text is %d characters)" % (value[:limit], len(value))
    return value


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _seen(value):
    """The fingerprint that a click brings back (records.fingerprint), or "" when there can be none."""
    try:
        return records.fingerprint(value)
    except (TypeError, ValueError, RecursionError):
        return ""


def _piece(empty, build):
    """build(), or `empty` with one plain sentence in its problems when something unforeseen happens."""
    try:
        return build()
    except Exception as e:  # noqa: BLE001  (one broken piece must not take the page with it)
        return dict(empty, problems=["this could not be read: %s: %s" % (type(e).__name__, _text(str(e), 300))])


# --------------------------------------------------------------------------- the event log
def _sound(event):
    """True for an event whose fields have the types studio_events.state counts on."""
    if not all(event.get(k) is None or isinstance(event.get(k), str)
               for k in ("ts", "project", "actor", "type", "ticket", "control", "status")):
        return False
    data = _dict(event.get("data"))
    return all(data.get(k) is None or isinstance(data.get(k), str) for k in ("gate", "decision", "to"))


# The page tells some events in its own words, from these facts: a gate's or a part's id, where a ticket went, which
# folder was checked.
_FACTS = ("gate", "decision", "note", "part", "needed", "reason", "stage", "to", "title", "experiment", "variant",
          "choice", "game_dir", "left")


def _shown_event(event):
    """What the activity list needs of one event. The rest of `data` stays behind: it can be any size. Only what the person
    wrote at a gate comes whole: when that gate is decided again, it stands nowhere else on the page."""
    shown = {k: _text(event.get(k)) for k in ("ts", "project", "actor", "type", "ticket", "control", "status")}
    shown["summary"] = _text(event.get("summary"), 600)
    data = _dict(event.get("data"))
    shown["facts"] = {k: _text(data[k], MAX_NOTE if k == "note" else 600) for k in _FACTS if isinstance(data.get(k), str)}
    return shown


_WHOLE_TIME = re.compile(rb'\{"ts": "[^"]+"')  # how a line begins; no two lines have the same time
_read = {}  # what was read -> (its files as they were then, what was found)
_reading = threading.Lock()  # two pages that ask at the same moment: one reads, and the other gets what it found


def _again(what, files, read):
    """read(), or what it found last time when none of these files has changed since.

    The page asks every three seconds, and nothing makes the trace shorter: read whole each time, it would keep the
    computer busy for as long as the page is open. Nobody may change what comes back.
    """
    def as_it_is(path):
        try:
            file = os.stat(path)
        except (OSError, TypeError):  # TypeError: there is no such file for this log (None)
            return str(path), None
        return str(path), file.st_ino, file.st_size, file.st_mtime_ns
    with _reading:
        now = [as_it_is(path) for path in files]  # before it is read: what is written meanwhile is a change
        before, found = _read.get(what, (None, None))
        if before != now:
            found = read()
            _read[what] = now, found
        return found


def _read_all():
    """({"events", "worked", "lost", "trace_lost"}) of both logs: the events in the order of time, and how many lines hold none.

    A tool call from before KNOWN_WORK tells nothing here, and there are very many. One from before LONGEST_WORK tells only
    when somebody was at work, and that is found out here, once for each change of the log. A line of the kept log that was cut
    off stays in it for good. It is lost only while its whole text stands nowhere: the next kept event brings that back out
    of the second copy (factory_common.write_event).
    """
    kept, copy, _ = fc.log_files()
    events, lost = studio_events.read_log(tool_calls=_ago(KNOWN_WORK))
    torn, whole = [], []
    if lost:
        for line in dict.fromkeys(fc._lines(kept) or ()):
            (torn if fc._event_in(line) is None else whole).append(line)
        whole += fc._lines(copy) or ()
    begun = [line.split(b"\0")[0] for line in torn]  # a power cut can leave zero bytes behind the first half
    events, old = [e for e in events if _sound(e)], _ago(LONGEST_WORK)
    return {"events": [e for e in events if e.get("type") != "tool.used" or str(e.get("ts") or old) >= old],
            "worked": _worked(events), "trace_lost": max(0, lost - len(torn)),
            "lost": sum(1 for part in begun if not (_WHOLE_TIME.match(part) and any(line.startswith(part) for line in whole)))}


def _log():
    return _again("log", fc.log_files(), _read_all)


def sound_events():
    """Every event of the log that can be used, in the order of time, but none of the old tool calls. Not to be changed."""
    return _log()["events"]


def _noise(event):
    """One line per tool call, and one per turn of Claude Code whose only words are the hook's name
    (hooks/emit_event.py). They would push everything else off the list. An agent's own "builder done" stays."""
    return event.get("type") == "tool.used" or "hook_event" in _dict(event.get("data"))


def _recent(events):
    kept = [e for e in events if not _noise(e)]
    return [_shown_event(e) for e in reversed(kept[-RECENT:])]


def _board(events, *kinds):
    """studio_events.state of these kinds of events alone. With those of tickets it would read every ticket file of the
    game, each time, and nothing here takes a ticket from there (_tickets)."""
    kinds += ("project.created",)
    return studio_events.state([e for e in events if e.get("type") in kinds])


AGENTS = ("agent.started", "agent.stopped")


def _crew(events):
    """{role: what its last start or stop says}.

    An agent that was cut off never says that it stopped. So one that began longer ago than LONGEST_WORK
    counts as idle: else the page would call it at work for good, and never say that its ticket waits for somebody.
    """
    longest_ago = _ago(LONGEST_WORK)
    crew = {}
    for role, agent in _board(events, *AGENTS)["agents"].items():
        said = crew[_text(role, 60)] = {k: _text(v, 600) for k, v in agent.items()}
        said["ts"] = _by_now(said["ts"])
        if said["ts"] < longest_ago:
            said["status"] = "idle"
    return crew


def _ids(event):
    """(agent_id, session_id) that the hook wrote into an event, "" for what is not there."""
    data = _dict(event.get("data"))
    return tuple(v if isinstance(v, str) else "" for v in (data.get("agent_id"), data.get("session_id")))


def _working(events, cut=(), known=""):
    """Every agent that is at work, the one that began first in front:
    [{role, agent_type, project, ticket, agent_id, since, last, quiet, summary}].

    A crew has one entry for each role, and two builders can be at work, each on a ticket of its own. hooks/emit_event.py
    writes down when an agent starts, each of its calls and when it stops, with its id. Only by that id can two agents of
    one session be told apart: without it they are one entry here, which ends with the session's turn. So it is with a
    session that has a STUDIO_ROLE: it has no agent_id, and it is one agent. At its start an agent names neither a game nor
    a ticket. Its calls do: the last game counts, and of its tickets the one that was named most often, and last. A single look
    at the ticket next door made its own one seem left alone, and the bell woke the conversation for nothing. Before all that it is
    at the game that its conversation named last: the turn of that is over by then, and nobody seemed to be at work on the game.
    The summary is its last call.

    role says whose rules hold for it, and agent_type what Claude Code calls it. An agent that is none of the studio's goes
    by the builder's rules as soon as it works in a ticket's copy (factory_common.asker), and is no builder for that.

    One that was cut off never says that it stopped. last is when it was heard of last, quiet that this is longer
    ago than QUIET, and after LONGEST_WORK it is not listed any more. cut: {conversation: until when} of those whose Claude Code
    is known to be gone (running.cut_off): what was at work in them until then is not listed. known: the conversation whose agents
    are at work also when they are silent (running.knows_of): a long command and the answer that wrote it can take longer than QUIET.
    """
    found, named = {}, {}  # by the agent's id, or the session's; the game that each session named last
    for e in events:
        kind, data, ts = e.get("type"), _dict(e.get("data")), e.get("ts") or ""
        aid, session = _ids(e)
        if session and e.get("project") not in ("studio", "", None):
            named[session] = e["project"]
        if kind == "project.created":  # as in studio_events.state: nothing of an older game with this name counts
            found = {key: a for key, a in found.items() if a["project"] != e.get("project")}
        elif kind == "agent.stopped" or data.get("tool_name") == "SubagentHandback":  # its last call: the line comes just after its end
            found.pop(aid or session, None)
        elif kind in ("agent.started", "tool.used") and (aid or session) and e.get("actor") in studio_events.ROLES:
            was = found.get(aid or session, {"project": named.get(session, ""), "tickets": {}, "since": ts})
            project = was["project"] if e.get("project") in ("studio", "", None) else e["project"]
            tickets = was["tickets"] if project == was["project"] else {}  # a number says nothing without its game
            if e.get("ticket"):
                tickets[e["ticket"]] = tickets.pop(e["ticket"], 0) + 1  # the last one that was named stands last
            called = data.get("agent_type") if isinstance(data.get("agent_type"), str) else ""
            found[aid or session] = {
                "role": e["actor"], "agent_type": called.rsplit(":", 1)[-1].strip().lower(),  # of a plugin: plugin:name
                "project": project, "agent_id": aid, "since": ts if kind == "agent.started" else was["since"],
                "tickets": tickets, "ticket": max(reversed(tickets), key=tickets.get, default=""),
                "summary": "" if "hook_event" in data else e.get("summary"), "last": ts,  # at the start it is only the hook's name
                "session": session}
    longest_ago, quiet, out = _ago(LONGEST_WORK), _ago(QUIET), []
    for a in sorted(found.values(), key=lambda a: a["since"]):
        last = _by_now(a["last"])
        if last >= longest_ago and not (a["session"] in cut and last <= cut[a["session"]]):
            out.append({"role": _text(a["role"], 60), "agent_type": _text(a["agent_type"], 60),
                        "project": _text(a["project"], 600) or "studio", "ticket": _text(a["ticket"], 600),
                        "agent_id": _text(a["agent_id"], 600), "since": _text(min(a["since"], last), 60),
                        "last": _text(last, 60), "quiet": last < quiet and a["session"] != (known or None), "summary": _text(a["summary"], 600)})
    return out


def at_work(silent=timedelta(hours=1)):
    """Who is at work now, as `build` has it (_working), for a tool that leaves their files alone. One that is `quiet` counts as well, for a long
    command can take longer than that, and after so much silence nobody waits for it any more."""
    return [one for one in _working(_log()["events"], running.cut_off(), running.knows_of()) if one["last"] >= _ago(silent)]


def written(copy, role):
    """(path) -> when a call of this role wrote a file last in the copy of that name, such as "pong-T-0001", else "". By what the hooks can read in a call
    (hooks/emit_event.py `wrote`): what a program of its own writes nobody knows. path: as git names it in the copy."""
    head, found = copy.lower() + "/", []
    for e in _log()["events"]:
        its = _dict(e.get("data")).get("wrote")
        if e.get("type") == "tool.used" and e.get("actor") == role and isinstance(its, list):
            found += [(one.lower()[len(head):].rstrip("/"), e["ts"]) for one in its if isinstance(one, str) and one.lower().startswith(head)]
    ways = [(re.compile(".*".join(map(re.escape, one.split("*"))) + "(?:/.*)?"), ts) for one, ts in found if one]  # a folder stands for what lies in it
    return lambda path: max((ts for way, ts in ways if way.fullmatch(path.lower())), default="")


def _worked(events):
    """[[from, until]]: when somebody was at work in the studio, the oldest first, as far back as KNOWN_WORK.

    An agent is at work from its start to its stop, and a conversation from the first call of its turn to the end of that turn. Neither is once
    nothing was heard of it for longer than QUIET: then it was cut off, or it waited for somebody. What was begun together counts once.
    """
    last, spans = {}, []
    for e in events:
        who = _ids(e)
        ts = _moment(e.get("ts")) if any(who) and e.get("type") in ("agent.started", "tool.used", "agent.stopped") else None
        if not ts:
            continue
        if who in last and ts - last[who] <= QUIET:
            spans.append([last[who], ts])
        last[who] = ts
        if e["type"] == "agent.stopped":
            del last[who]
    out = []
    for begun, ended in sorted(spans):
        if out and begun - out[-1][1] <= BREATH:
            out[-1][1] = max(out[-1][1], ended)
        else:
            out.append([begun, ended])
    return [[_log_time(begun), _log_time(ended)] for begun, ended in out if _log_time(ended) >= _ago(KNOWN_WORK)]


def _going_on(events, rests=None, cut=()):
    """{game: time of the last step} of each game on whose tickets Claude Code is at work, also between two agents.

    The conversation that runs /build is no agent, and it does much by itself: it moves a ticket, or lands one, and that
    takes minutes of checks. In that time nobody is in `_working`, and a page that says "nobody works on it" would make the
    person start a second /build beside the first. The turn of a conversation that had to do with a ticket goes on until its
    hook says that it is over. One that was cut off never says so: after QUIET without a sign of its own it counts no more,
    also when somebody else does something in that game. What a tool writes down is no such sign: it names no conversation.
    rests: the conversation that runs the studio while it is not at work itself (_rests). It may have ended with an error, and no hook says then
    that its turn is over. Its agents may be at work all the same, and they are in `_working`. cut: as in `_working`.
    """
    turns, own, steps = {}, {}, {}  # session -> the games it had to do with in this turn, and its own last sign; game -> its last step
    for e in events:
        (aid, session), kind, game, ts = _ids(e), e.get("type"), e.get("project"), e.get("ts") or ""
        if kind == "agent.stopped" and session and not aid:
            turns.pop(session, None)
            continue
        if session in cut and ts <= cut[session]:
            continue
        own[session] = ts
        about = game not in ("studio", "", None) and bool(e.get("ticket") or kind == "check.run")
        if session and about and kind != "agent.stopped":  # the end of a session stops its agents after itself: that is no new turn
            turns.setdefault(session, set()).add(game)
        for one in turns.get(session, ()) if session else (game,) if about else ():
            steps[one] = ts
    quiet = _ago(QUIET)
    return {game: _by_now(steps[game]) for session, games in turns.items() if session != rests and own[session] >= quiet for game in games}


def _rests(run):
    """The conversation that runs the studio, when it is not at work: it waits for its bell or for the person, or nothing is heard of it.
    None also when the run ended: what is done in that conversation from then on is work like any other."""
    return running.read().get("session") if run["state"] in (running.RESTING, running.ASKING, running.FAILED, "silent") else None


# What the person decides or says, as the tools write it down.
DECISIONS = ("gate.decided", "request.approved", "request.rejected", "experiment.approved", "experiment.decided",
             "experiment.abandoned", "map.marked", "map.done", "map.reopened", "question.answered", "wish.made", "plans.set", "awake.set", "numbers.set", "calls.set", "quiet.set", "photos.set", "story.changed", "story.taken",
             "pulse.for", "style.taken")
_in_git = {}  # log file -> (when git was asked, what it said: _committed)


def _decided(event):
    """Is this what the person decided? A move of a ticket is it only when they gave the ticket up, or said of one to play that it is done. One that went with its
    experiment has a reason, and the line of the experiment counts already."""
    data = _dict(event.get("data"))
    return event.get("actor") == "human" and (event.get("type") in DECISIONS or (
        event.get("type") == "ticket.moved" and (data.get("given_up") is True or data.get("answer")) and not data.get("reason")))


def _in_full(event):
    """The summary of a decision, for a conversation that knows nothing of it. An answer and a wish are the person's bare words, so what
    they belong to stands in front. All in one line: a list in an answer would look like more decisions."""
    said, data = _text(event.get("summary"), MAX_NOTE + 200), _dict(event.get("data"))
    if event.get("type") == "question.answered":
        said = records.one_line(said)
        return "answered the question %s (python tools/question.py show %s): %s" % ((_text(data.get("question"), 60),) * 2 + (said,))
    if event.get("type") == "wish.made":
        return "told the studio something, %s (python tools/wish.py show %s): %s" % ((_text(data.get("wish"), 60),) * 2 + (said,))
    return said


def _decisions(events):
    """{(ts, project, type, summary)}: a summary has the person's note in it, so it can be longer than other texts.
    A yes that was given in an answer is one click with it, and the line of the answer says both."""
    mine = [e for e in events if _decided(e)]
    told = {_text(_dict(e.get("data")).get("question")) for e in mine if e.get("type") == "question.answered"}
    return {tuple(_text(e.get(k)) for k in ("ts", "project", "type")) + (_in_full(e),) for e in mine
            if not (e.get("type") == "gate.decided" and _text(_dict(e.get("data")).get("question")) in told - {""})}


def _committed(log):
    """The person's decisions that the last commit holds, and in the middle of a merge also the commit that comes in. None when git
    cannot say: no repository, no commit yet, no git."""
    try:
        for commits in (["HEAD", "MERGE_HEAD"], ["HEAD"]):  # git refuses the first when no merge is under way
            got = subprocess.run(["git", "grep", "--no-color", "-h", "-a", "-F", "-e", "human", *commits, "--", log.name],
                                 cwd=log.parent, timeout=10, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if got.returncode in (0, 1):
                break
    except (OSError, subprocess.SubprocessError):
        return None
    events = []
    for line in got.stdout.splitlines():
        try:
            events.append(_dict(json.loads(line[line.index(b"{"):])))
        except (ValueError, RecursionError):
            pass
    return _decisions(events) if got.returncode in (0, 1) else None  # 1: there is no such line in it


def not_committed(log):
    """[(time, game, kind, summary)] of the person's decisions that this file holds and the last commit does not, the oldest
    first. [] also when git cannot say. For hooks/session_facts.py, which hands them to the conversation."""
    there = _decisions(studio_events.read_log(log, tool_calls=False)[0])
    saved = _committed(log) if there else None
    return [] if saved is None else sorted(there - saved)


def _unsaved(events):
    """(how many of the person's decisions the last commit does not hold, how many of those the log itself lacks too).

    A click is written into the log, and nobody commits it there and then. Until somebody does, only this computer knows
    it. (One that only another branch holds counts here too.) The first is None when git cannot say. git is asked once a
    minute at most, and also while nothing is missing: a commit can be taken back.

    What git takes out of the log, with a checkout or a stash, is still in the second copy and counts. But a commit does not
    save it: there is nothing to commit until the next kept event has brought it back (factory_common.write_event).
    """
    mine, (log, copy, _) = _decisions(events), fc.log_files()
    if not mine:
        return 0, 0
    asked, saved = _in_git.get(log, (-math.inf, None))
    if time.monotonic() - asked > 60:
        saved = _committed(log)
        _in_git[log] = time.monotonic(), saved
    if saved is None:
        return None, 0
    unsaved, there = mine - saved, mine
    if unsaved and copy:
        there = _again("kept", [log], lambda: _decisions(studio_events.read_log(log, tool_calls=False)[0]))
    return len(unsaved), len(unsaved - there)


def _times(events, kind, field, what="ts"):
    """{record id: time of the last event of this kind that names it in data[field]}, or its actor with what="actor"."""
    found = {}
    for e in events:
        rid = _dict(e.get("data")).get(field)
        if e.get("type") == kind and isinstance(rid, str):
            found[rid] = e.get(what) or ""
    return found


# --------------------------------------------------------------------------- the games
def list_games(studio):
    """The games of studio.json, in its order: ([{slug, title, dir, problem}], problems).

    The only place a game's folder comes from. `dir` is an absolute Path, or None when the
    entry gives no usable path; `problem` is "" for a folder that is a game. One entry that
    cannot be read sets its own `problem` and leaves the others alone.
    """
    games, problems, seen = [], [], set()
    projects = studio.get("projects", [])
    if not isinstance(projects, list):
        return [], ["studio.json: 'projects' must be a list, so no game is listed"]
    for i, entry in enumerate(projects):
        slug = _dict(entry).get("slug")
        if not isinstance(slug, str) or not SLUG_RE.match(slug) or slug == "studio":
            problems.append("studio.json: projects[%d] has no usable slug, so it is not listed" % i)
            continue
        if slug in seen:
            problems.append("studio.json: the slug %s is listed twice; only the first is shown" % slug)
            continue
        seen.add(slug)
        path, game_dir, info = entry.get("path"), None, {}
        problem = NOT_A_GAME % _text(path, 400) if path else NO_FOLDER
        try:
            game_dir = fc.studio_root() / path if path else None  # a path that is already whole stays as it is
            if (game_dir / "game.json").is_file():
                info, problem = _dict(ticket.game_info(game_dir)), ""
        except (OSError, TypeError, ValueError):
            pass
        except Exception as e:  # noqa: BLE001  (one broken game must not take the others with it)
            problem = "this game could not be read: %s: %s" % (type(e).__name__, _text(str(e), 300))
        title = next((t for t in (info.get("title"), entry.get("title")) if isinstance(t, str) and t.strip()), slug)
        games.append({"slug": slug, "title": _text(title, 200), "dir": game_dir, "problem": problem})
    return games, problems


def game_dir(slug):
    """The folder of a listed game, or None. This is how a route turns a slug into a folder."""
    for game in list_games(fc.load_studio_json())[0]:
        if game["slug"] == slug and not game["problem"]:
            return game["dir"]
    return None


def command_path(path):
    """A folder as it may stand between double quotes in a command, or "" when it may not.

    The command is pasted into Claude Code or a terminal, so a folder whose name holds a
    quote (a curly double one too: PowerShell reads it as a plain one), a line break or a
    sign a shell reads ($, %, `) is left out, never escaped.
    """
    text = str(path)
    return "" if _UNSAFE_IN_COMMAND.search(text) or text.endswith("\\") else text


def terminal_path(path):
    """The same for a terminal that is opened in the studio's folder. A game that lies in it is named from there, so what the
    folders above are called does not matter. For bash and zsh "!" is a sign as well, also between double quotes."""
    try:
        path = path.relative_to(fc.TOOLS_DIR.parent).as_posix()
    except ValueError:
        pass
    return "" if "!" in str(path) else command_path(path)


# --------------------------------------------------------------------------- the pieces of one game
NO_GATES = {"problems": [], "stages": {}}


def _gates(slug, dir_, board, events):
    """Each gate's state from studio_events.state, with when, by whom and what was said at the last decision.

    Which decision counts is state's to say, for the page as for the command line. Only the person
    may decide (C19), so the page has to know when one counts that the log gives to somebody else.
    """
    def gates(board):
        return _dict(board["projects"].get(slug)).get("gates", {})
    states, decided = gates(board), {}
    for e in events:
        data = _dict(e.get("data"))
        if (e.get("type") == "gate.decided" and e.get("project") == slug
                and set(gates(studio_events.state([e])).values()) - {"none"}):  # it counts: alone, it moves a gate
            decided[data.get("gate")] = {"ts": e.get("ts") or "", "by": _text(e.get("actor"), 60),
                                         "note": _text(data.get("note"), MAX_NOTE)}
    stages = {}
    for gate in map_schema.STAGES:
        state = states.get(gate, "none")
        stages[gate] = dict({"state": state, "ts": "", "by": "", "note": "", "brief": ""},
                            **(decided.get(gate, {}) if state != "none" else {}))
        if state == "waiting":
            stages[gate]["brief"] = _brief(dir_, gate)
    return {"problems": [], "stages": stages}


def _brief(dir_, gate):
    """The text of docs/gates/<gate>-brief.md, "" when it is not there, or why it cannot be read."""
    try:
        text = records.read_text(dir_ / "docs" / "gates" / (gate + "-brief.md"))
    except FileNotFoundError:
        return ""
    except OSError as e:
        return "The brief cannot be read: %s" % _text(str(e), 300)
    return _text(text, MAX_BRIEF)


def current_stage(gates):
    """(the stage the game is in, or None when all four are approved; True when a gate was killed).

    Nothing stores a game's stage. It is the first one whose gate is not approved. This is a
    way of showing the gate record, not a rule, and this is its one home.
    """
    stages = gates["stages"]
    states = [(gate, _dict(stages.get(gate)).get("state", "none")) for gate in map_schema.STAGES]
    killed = next((gate for gate, state in states if state == "killed"), None)
    if killed:
        return killed, True
    return next((gate for gate, state in states if state != "approved"), None), False


NO_MAP = {"problems": [], "has_file": False, "rows": [], "next": None, "why": "", "what": "", "enough": ""}


def _map(dir_, studio_map, map_problems, requests, tickets):
    """The game map as `game_map.py show` works it out: the same rows and the same suggestion."""
    if studio_map is None:
        return dict(NO_MAP, problems=[_text(p, 600) for p in map_problems])
    game_file, problems = map_schema.read_game_map(dir_, studio_map)
    if problems:
        return dict(NO_MAP, has_file=True, problems=[_text(p, 600) for p in problems])
    rows = map_schema.rows(studio_map, game_file, requests, tickets)
    pick = map_schema.next_part(rows)
    part = map_schema.part_by_id(studio_map, pick["id"]) if pick else {}
    return {"problems": [], "has_file": game_file is not None,
            "rows": [dict(row, reason=_text(row["reason"]), has=has, whole=bool(has) and one["brought"].get("whole", False))
                     for row, one in zip(rows, studio_map["parts"]) for has in [map_schema.has_already(one, dir_)]],
            "next": pick["id"] if pick else None, "why": map_schema.WHY_NEXT[pick["state"]] if pick else "",
            "what": part.get("what", ""), "enough": part.get("enough", "")}


def _lost(dir_, name):
    """Every game is made with this folder. One that is gone, or that may not be opened, looks like an empty one to a glob."""
    try:
        os.scandir(dir_ / name).close()
    except OSError as e:
        return ["the folder %s of this game cannot be opened: %s" % (name, _text(str(e), 300))]
    return []


NO_TICKETS = {"problems": [], "by_stage": {}, "list": []}


def _tickets(dir_, tickets):
    """Every ticket file, by its own `stage` line (not by the event log).

    `ticket.py list` shows a file whose name is no ticket id, and every other tool passes over it.

    in_copy is always "". In Studio a builder moves its ticket in its own copy of the game (C12). Here the game's own folder
    alone holds the stage (tools/worktree.py), and what a copy says can be an old one: a ticket that QA sent back to
    building was told as being in QA.
    """
    out = []
    problems = _lost(dir_, "tickets") + ["%s: file name must look like T-0001.md" % p.name
                                         for p in sorted((dir_ / "tickets").glob("T-*.md")) if not records.is_ticket_id(p.stem)]
    by_stage = {stage: 0 for stage in ticket.STAGES}
    for tid, text in tickets.items():
        if isinstance(text, OSError):
            problems.append("tickets/%s.md cannot be read: %s" % (tid, _text(str(text), 300)))
            continue
        meta = records.split_front_matter(text)[0]
        if "stage" not in meta:  # the tools count such a ticket in the backlog too, but a lost stage must not look fine
            problems.append("%s: it has no %s, so it is counted in the backlog"
                            % (tid, "stage line" if meta else "front matter (the lines at its top)"))
        elif map_schema.ticket_fault(text):  # two versions of it in one file: each has a stage of its own
            problems.append("%s: %s" % (tid, _text(map_schema.ticket_fault(text), 300)))
        stage = meta.get("stage", "backlog").strip().lower()
        if stage in by_stage:
            by_stage[stage] += 1
        else:
            problems.append("%s: its stage is '%s', which is not a stage" % (tid, _text(stage, 60)))
        out.append({"id": tid, "title": _text(meta.get("title", "")), "stage": _text(stage, 60),
                    "kind": _text(meta.get("kind", ""), 60), "request_ref": _text(meta.get("request_ref", ""), 60),
                    "experiment_ref": _text(meta.get("experiment_ref", ""), 60),
                    "part": _text(meta.get("part", "")), "in_copy": "", "whole": _text(meta.get("whole", ""), 300),
                    "left_of": _text(meta.get("left_of", ""), 60), "left": [_text(one, 300) for one in ticket.left_in(text)],
                    "given_up": ticket.given_up(meta)})
    return {"problems": problems, "by_stage": by_stage, "list": out}


NO_REQUESTS = {"problems": [], "list": []}


def _pairs(value, *fields):
    """The objects of a list, each with only these fields, as text."""
    return [{f: _text(item.get(f)) for f in fields} for item in _list(value) if isinstance(item, dict)]


def _plain_names(req):
    """{technique id: its name in plain words} for the topic of a request, out of the studio's catalog."""
    topic = catalog_schema.load_topic(_dict(req.get("engine")).get("name"), req.get("topic"))
    return {t["id"]: _text(t.get("name")) for t in _list(_dict(topic).get("techniques"))
            if isinstance(t, dict) and isinstance(t.get("id"), str)}


def _requests(dir_, requests, problems, stage_of, events):
    """Every request, newest first. `ready` is what `request.py check <id>` would say of a draft. `goes`: a ready one that the studio begins
    by itself, for it stands in the person's own words and they want no second question (request.py `begin`). `begun`: one that began so.
    `agreed`: the question in whose answer they have said yes to it, before it was written out, "" without one."""
    held = running.paused()
    at_once = running.wishes_at_once(sound_events()) and running.status()["state"] in running.ON and not held
    asked = _times(events, "request.created", "request")
    said = dict(_times(events, "request.approved", "request"), **_times(events, "request.rejected", "request"))
    who = _times(events, "request.rejected", "request", "actor")
    replaced = {r.get("supersedes"): rid for rid, r in sorted(requests.items())
                if isinstance(r.get("supersedes"), str) and r.get("status") in ("approved", "superseded")}
    out = []
    for rid, req in sorted(requests.items(), reverse=True):
        status = req.get("status")
        not_ready = request_tool.approval_problems(dir_, rid, req)[0] if status == "draft" else []
        yes, lacks = request_tool.agreed(req, events) if status == "draft" else ("", "")
        not_ready += [request_tool.not_held(lacks)] if lacks else []
        own = [t for t in _list(req.get("tickets")) if records.is_ticket_id(t)]
        choice, names = _dict(req.get("choice")), _plain_names(req)
        begun = request_tool.begun_by(rid, events) if status == "approved" else {}
        out.append({
            "id": rid, "status": _text(status, 60), "ask": _text(req.get("ask")), "goal": _text(req.get("goal")),
            "topic": _text(req.get("topic"), 60), "part": _text(req.get("part"), 60),
            "choice": dict({f: _text(choice.get(f)) for f in ("technique", "engine_name", "reason", "cost")},
                           name=names.get(_text(choice.get("technique")), "")),
            "ruled_out": [dict(x, name=names.get(x["technique"], "")) for x in _pairs(req.get("ruled_out"), "technique", "reason")],
            "done_when": _pairs(req.get("done_when"), "outcome", "check", "evidence"),
            "answers": _pairs(req.get("answers"), "question", "answer"), "offer": older.is_offer(req),
            "tickets": own, "tickets_done": sum(1 for t in own if stage_of.get(t) in ticket.FINISHED_STAGES),
            "supersedes": _text(req.get("supersedes"), 60), "superseded_by": replaced.get(rid, ""),
            "waits_for": [t for t in _list(req.get("waits_for")) if records.is_ticket_id(t)] if status == "draft" else [],
            "ready": status == "draft" and not not_ready, "not_ready": [_text(p, 600) for p in not_ready],
            "goes": bool((yes and not held or at_once and request_tool.words_of(req, events)) and status == "draft" and not not_ready
                         and not request_schema.needs_yes(req, bool(yes))),
            "agreed": yes or (_text(begun.get("words"), 20) if begun.get("agreed") else ""), "needs_yes": _text(request_schema.needs_yes(req, bool(yes))) if status == "draft" and "needs_yes" in req else "",
            "added": request_tool.added(dir_, req) if status == "draft" and not older.is_offer(req) else
            [_text(one, 60) for one in _list(begun.get("added"))] if begun else [],  # as the log has it: by now it may stand on the game's pages too
            "begun": bool(begun),
            "seen": _seen(req), "asked": asked.get(rid, ""), "decided": said.get(rid, ""), "by": _text(who.get(rid), 60),
            "reason": _text(req.get("reject_reason"), MAX_NOTE) if status == "rejected" else ""})
    # with the folder gone, each ticket that names a request of it would be called damaged, and the folder never
    return {"problems": _lost(dir_, "requests") or [_text(p, 600) for p in problems], "list": out}


NO_EXPERIMENTS = {"problems": [], "list": []}


def _table(exp):
    """A sound record's results, in the columns `experiment.py run` prints: the current values, then each variant.

    A ratio that not one run of a version has is None, where the tool prints `-`: the 0 in the record is no number of hits.
    """
    values, measures = experiment_schema.columns(exp)
    runs = len(exp["fixed"]["seeds"])
    return {"values": values, "measures": measures,
            "rows": [{"variant": row["variant"], "values": [row["values"][n] for n in values],
                      "measures": [None if (row.get("left_out") or {}).get(n) == runs else row["measures"][n] for n in measures]}
                     for row in exp["results"]["rows"]]}


def _plain(name):
    """The name of a value or a counter as words. Neither a record nor a game has another name for it."""
    return _text(name, 200).replace("_", " ")


def _versions(exp, now):
    """What each version of an experiment tries, and what it changes: [name, the game's value, the version's value]. now: the game's values."""
    def number(value):
        return value if isinstance(value, int) and not isinstance(value, bool) else _text(value, 60)
    return [{"id": _text(v.get("id"), 10), "tests": _text(v.get("tests"), 600),
             "values": [[_plain(name), number(now.get(name)), number(then)] for name, then in sorted(_dict(v.get("values")).items())
                        if then != now.get(name)]} for v in _list(exp.get("variants")) if isinstance(v, dict)]


def _experiments(dir_, limits, events):
    """Every experiment, newest first.

    A record that experiment.py would refuse (its shape, its id, a plan or a table changed by
    hand) is listed with `problem` set and without its table. A file whose name is no
    experiment id is a problem too, as it is for C27, and so is a pick whose ticket is gone, or is
    done without it. A tuning file that is gone or broken is one more. What else C27 says of that
    file is left to the checks: while a pick goes into the game, the file and its record do not
    fit for some seconds. So the file is read once, before the records. `changed` says that the
    game's values are not the ones the experiment was opened with: a version that is not in the
    game yet cannot go in any more. `lost` says that a version went into the game, and that the
    file it went into is gone or broken. `stalled` says that it had its yes QUIET ago and did not
    run: the same conversation runs it at once, and in some minutes. `ready` is what `experiment.py check
    <id>` would say of a draft. One that is `changed` can be `ready`: `approve` would refuse it, and only the person can give it up.
    `refused`: {why, ts} while the draft is the very one that the game refused at the person's yes, else None. Such a one is not ready.
    """
    ran, approved, quiet = _times(events, "experiment.ran", "experiment"), _times(events, "experiment.approved", "experiment"), _ago(QUIET)
    opened = _times(events, "experiment.created", "experiment")
    who = dict(_times(events, "experiment.approved", "experiment", "actor"),
               **_times(events, "experiment.decided", "experiment", "actor"))
    out, problems = [], _lost(dir_, "experiments") + [
        _text(experiment_schema.MISNAMED % name, 600) for name in experiment_schema.misnamed(dir_)]
    tuning, broken = experiment_schema.read_tuning(dir_)
    for eid, exp in sorted(experiment_schema.load_all(dir_).items(), reverse=True):
        if not isinstance(exp, dict):  # the reason it cannot be read
            problems.append("%s.json: %s" % (eid, _text(exp, 600)))
            continue
        status = exp.get("status")
        faults = experiment_schema.record_faults(eid, exp, limits)
        decision, applied = _dict(exp.get("decision")), exp.get("applied")
        # an abandoned record is sound whatever its baseline is
        changed = not faults and status != "abandoned" and experiment_schema.values_changed(exp, tuning)
        not_ready = experiment_tool._approval_problems(dir_, eid, exp, limits) if status == "draft" else []
        no = experiment_tool.refusal(events, eid, exp) if status == "draft" else None
        why = _dict(no["data"]) if no else {}
        changed = changed or why.get("changed") is True  # the numbers in the game's rules, which the tuning file does not show
        if no and not changed:
            not_ready = not_ready + ["the game did not take it: %s" % _text(why.get("reason"), 500)]
        now = dict(_dict(exp.get("baseline")), **(tuning if tuning and status == "draft" and changed else {}))
        out.append({
            "id": eid, "status": _text(status, 60), "question": _text(exp.get("question")),
            "request_ref": _text(exp.get("request_ref"), 60),
            "variants": [_text(v.get("id"), 10) for v in _list(exp.get("variants")) if isinstance(v, dict)],
            "tests": {_text(v.get("id"), 10): _text(v.get("tests"), 600) for v in _list(exp.get("variants")) if isinstance(v, dict)},
            "table": _table(exp) if not faults and status in ("ran", "decided") else None,
            "shortlist": [v for v in _list(exp.get("shortlist")) if isinstance(v, str)
                          and experiment_schema.VARIANT_ID.fullmatch(v)],
            "decision": {"choice": _text(decision.get("choice"), 10), "reason": _text(decision.get("reason"))},
            "ticket": _text(exp.get("ticket"), 60), "applied": applied is not None,
            "lost": applied is not None and tuning is None, "stalled": status == "approved" and approved.get(eid, "") < quiet,
            "abandon_reason": _text(exp.get("abandon_reason")), "ran": ran.get(eid, ""),
            "by": _text(who.get(eid, "human"), 60),  # the pick is the person's, unless the log has it under another name
            "changed": changed, "ready": status == "draft" and not not_ready, "not_ready": [_text(p, 600) for p in not_ready],
            "refused": {"why": _text(why.get("reason"), 600), "ts": _text(no.get("ts"), 60)} if no else None,
            "seen": _seen(exp), "asked": opened.get(eid, ""), "versions": _versions(exp, now),
            "measures": [{"name": _plain(m.get("name")), "kind": _text(m.get("kind"), 60), "of": [_plain(c) for c in _list(m.get("of"))]}
                         for m in _list(exp.get("measures")) if isinstance(m, dict)],
            "problem": _text("; ".join(faults), 1200)})
    problems += [_text(p, 600) for p in experiment_schema.link_problems(dir_, limits)]
    if tuning is None:  # rightly so while no pick was put into the game
        problems += [_text(p, 600) for p in experiment_schema.tuning_problems(dir_, limits, (tuning, broken))]
    return {"problems": problems, "list": out}


NO_CHECKS = {"problems": [], "verdict": "", "line": "", "controls": [], "runs": [], "bugs": 0}


def _verdict(rows):
    """(PASS, FAIL or INCOMPLETE, the whole RESULT line) by the rule checks.py itself ends a run with."""
    line = checks.summarize(rows)[0]
    return line.split()[1], line


def _landed(event):
    """What a landing says about the checks, as the events of a check run: [event].

    tools/worktree.py runs them in a folder of the ticket's copy, on exactly what the game is from then on, and lands
    nothing when one does not pass. Those runs stand in the trace with that folder and count for nothing here, as the check
    of a copy does. That the ticket is in the game stands in the kept log, with what each check found.
    """
    found = _dict(_dict(event.get("data")).get("checks"))  # None when the work was in the game already: nothing was checked
    ran = [c for c in checks.NAMES if isinstance(found.get(c), str)]
    return [dict(event, type="check.run", control=c, status="pass", summary="%s %s pass: %s" % (c, checks.NAMES[c], found[c]),
                 data={"run": "%s landed, %s" % (event.get("ticket"), event.get("ts")), "controls": ran}) for c in ran]


def _checks(slug, dir_, events):
    """The latest result of every control that runs, and the last runs, in the game's own folder.

    A builder checks its ticket's worktree (C12) under the game's slug. What that finds says nothing yet about the
    game, so a check of another folder is left out here. It stays in the activity. When the ticket has landed, what was
    checked is the game (_landed).

    The verdict is over the latest result of each control in checks.NAMES. A control that was
    never run counts as skipped: PASS here means that every one of them ran and passed. In the
    same way a run that is still going, or was stopped, is INCOMPLETE until each control it was
    asked for has a result.
    """
    home = dir_.resolve()  # checks.py logs its folder in this form

    def elsewhere(event):
        folder = _dict(event.get("data")).get("game_dir")
        return event.get("type") == "check.run" and isinstance(folder, str) and Path(folder) != home
    events = [one for e in events for one in (_landed(e) if e.get("type") == "ticket.landed" else () if elsewhere(e) else (e,))]
    project = _dict(_board(events, "check.run", "bug.reported", "bug.fixed")["projects"].get(slug))
    latest = _dict(project.get("checks"))
    controls = []
    for cid, name in checks.NAMES.items():
        got = _dict(latest.get(cid))
        controls.append({"id": cid, "name": name, "status": _text(got.get("status"), 20) or "never",
                         "ts": _text(got.get("ts"), 60), "summary": _text(got.get("summary"), 1200)})
    verdict, line = _verdict([(c["id"], c["name"], c["status"], "") for c in controls]) \
        if any(c["status"] != "never" for c in controls) else ("", "")
    runs = {}  # run id -> its events, in the order the runs began
    for e in events:
        run = _dict(e.get("data")).get("run")
        if e.get("type") == "check.run" and e.get("project") == slug and isinstance(run, str) and e.get("control"):
            runs.setdefault(run, []).append(e)
    shown = []
    for found in list(runs.values())[-RUNS:]:
        asked, done = _list(_dict(found[0].get("data")).get("controls")), [e["control"] for e in found]
        word, whole = _verdict([(e["control"], "", e.get("status"), "") for e in found]
                               + [(c, "", "", "") for c in asked if isinstance(c, str) and c not in done])
        shown.append({"began": found[0].get("ts") or "", "ts": found[-1].get("ts") or "", "verdict": word, "line": _text(whole, 200)})
    return {"problems": [], "verdict": verdict, "line": line, "controls": controls, "runs": shown,
            "bugs": project.get("open_bugs", 0)}


def _facts_of_game(dir_, slug):
    """What is wrong with game.json, in the words check C7 uses."""
    problems = game_schema.validate_file(dir_ / "game.json")
    said = _dict(ticket.game_info(dir_)).get("slug")
    if isinstance(said, str) and said and said != slug:
        problems.append("game.json says the slug is %s, but studio.json says %s; events are logged under the first"
                        % (_text(said, 80), slug))
    return [_text(p, 600) for p in problems]


def _history(events):
    """Every game that tools/new_game.py makes begins with this event. Without it the log is another one, or a new one."""
    if any(e.get("type") == "project.created" for e in events):
        return []
    return ["The event log does not say when this game was made, so a part of its history is missing: a stage you "
            "approved, a decision that waits or a check may not be shown here. The log is %s. If no older copy of it is left, "
            "this game needs a project.created line, with a time (ts) before that of all its other lines."
            % _text(str(studio_events.log_path()), 400)]


def _unsure(state):
    """True when something is broken that may hold an item for the person: the log, game.json (no draft can be judged
    without it), a request, an experiment, or all the tickets at once. Then the page may lack one, and says so. A stopped
    game asks for none of the last three, so nothing is hidden there."""
    tickets, experiments = state["tickets"], state["experiments"]
    return bool(state["problems"] or not state["stopped"] and (
        state["requests"]["problems"] or experiments["problems"] or any(e["problem"] for e in experiments["list"])
        or tickets["problems"] and not tickets["list"]))


def _game(game, board, events, studio_map, map_problems, limits):
    slug, dir_ = game["slug"], game["dir"]
    mine = [e for e in events if e.get("project") == slug]
    made = [i for i, e in enumerate(mine) if e.get("type") == "project.created"]
    if made:  # what stands before it is about an older game with the same short name
        mine = mine[made[-1]:]
    try:
        requests, tickets = request_schema.load_all(dir_)[0], request_schema.read_tickets(dir_)
        request_problems = request_schema.validate_game(dir_)  # with the links: a folder that is lost shows in what names it
    except Exception as e:  # noqa: BLE001  (both promise not to raise; the page does not rely on it)
        requests, tickets, request_problems = {}, {}, ["this could not be read: %s" % _text(str(e), 300)]
    held = _piece(NO_TICKETS, lambda: _tickets(dir_, tickets))
    stage_of = {t["id"]: t["stage"] for t in held["list"]}
    gates = _piece(NO_GATES, lambda: _gates(slug, dir_, board, mine))
    stage_now, stopped = current_stage(gates)
    return _still_waiting({
        "problems": _piece(NO_REQUESTS, lambda: {"problems": _facts_of_game(dir_, slug)})["problems"] + _history(mine),
        "stage_now": stage_now, "stopped": stopped, "gates": gates,
        "map": _piece(NO_MAP, lambda: _map(dir_, studio_map, map_problems, requests, tickets)),
        "tickets": held,
        "requests": _piece(NO_REQUESTS, lambda: _requests(dir_, requests, request_problems, stage_of, mine)),
        "experiments": _piece(NO_EXPERIMENTS, lambda: _experiments(dir_, limits, mine)),
        "checks": _piece(NO_CHECKS, lambda: _checks(slug, dir_, mine)),
        "agents": _crew(mine), "recent": _recent(mine)})


def over(state):
    """The requests and experiments that nobody wants any more. A blocked ticket of theirs waits for nobody."""
    requests, experiments = state["requests"]["list"], state["experiments"]["list"]
    return {r["id"] for r in requests + experiments if r["status"] in ("superseded", "rejected", "abandoned")} | {
        r["supersedes"] for r in requests if r["supersedes"] and r["status"] in ("approved", "superseded")}  # the file of the old one may be damaged


def _still_waiting(state):
    """What each draft of a request waits for, only as long as it does: the tickets that it names (`request.py new --waits-for`) until they
    are in the game or put aside, and an experiment that was opened for it until the person has picked. Nothing can be done about it before.
    A ticket whose request was replaced is no longer to come: what the new request builds comes in its place.
    `waited_for`: those of its tickets that were put aside."""
    nobodys = over(state)
    to_come = {t["id"] for t in state["tickets"]["list"] if t["stage"] not in ticket.FINISHED_STAGES
               and not (t["stage"] == "blocked" and (t["given_up"] or {t["request_ref"], t["experiment_ref"]} & nobodys))}
    all_, by = {t["id"]: t for t in state["tickets"]["list"]}, {r["id"]: r["superseded_by"] for r in state["requests"]["list"]}

    def instead(tid):
        """The ticket itself, or those that build the request which replaced its own."""
        one, seen = all_.get(tid), set()
        ref = one["request_ref"] if one and one["stage"] == "blocked" and not one["given_up"] else ""
        while by.get(ref) and ref not in seen:
            seen.add(ref)
            ref = by[ref]
        return [t for t in to_come if all_[t]["request_ref"] == ref and all_[t]["kind"] != "playtest"] if seen else [tid]
    trials = [x for x in state["experiments"]["list"] if x["status"] in ("draft", "approved", "ran") and not (x["problem"] and x["status"] != "draft")]
    for r in state["requests"]["list"]:
        if r["status"] == "draft":
            r["waited_for"] = [t["id"] for t in state["tickets"]["list"]
                               if t["id"] in r["waits_for"] and t["stage"] == "blocked" and t["id"] not in to_come]
            r["waits_for"] = sorted({t for tid in r["waits_for"] for t in instead(tid) if t in to_come}) + [
                x["id"] for x in trials if x["request_ref"] == r["id"]]
    return state


# --------------------------------------------------------------------------- what is asked and told
def _of_these_games(found, events, begun):
    """These questions or wishes without those about an older game with the same short name."""
    made = {e.get("project"): e.get("ts") or "" for e in events if e.get("type") == "project.created"}
    return [one for one in found.values() if one[begun] >= made.get(one["project"], "")]


def _shown(dir_, name):
    """A text of the game that a question shows. The front matter of a ticket is for the tools."""
    if dir_ is None:
        return "This text cannot be read, because its game cannot be read."
    file = question.shown_file(dir_, name)
    if file is None:
        return "This text is not there any more."
    try:
        text = records.read_text(file)
    except OSError as e:
        return "This text cannot be read: %s" % _text(str(e), 300)
    return _text(records.split_front_matter(text)[1].lstrip() if records.is_ticket_id(file.stem) else text, MAX_BRIEF)


def _questions(asked, dirs):
    """The questions that are not closed, and those closed in the last days, the oldest first. dirs: {game: its folder}.

    Their texts and the answers come whole: question.py keeps them short, and nobody may answer half a question. `changed`: a text that
    an open one shows is another by now, so question.py takes no answer to it, and the studio asks anew."""
    keys = ("id", "project", "title", "state", "text", "fields", "play", "about", "asked", "answers", "answered", "outcome", "closed", "seen")
    return [dict({k: q[k] for k in keys}, said=[list(one) for one in question.in_words(q)],
                 changed=q["state"] == question.OPEN and bool(question.changed(q)),
                 shown=[{"name": name, "text": _shown(dirs.get(q["project"]), name)} for name in q["show"]] if q["state"] == question.OPEN else [])
            for q in asked if q["state"] != question.CLOSED or q["closed"] >= _ago(WEEK)]


def _coming(asked, dirs):
    """What the open cards still lack: {question: {the name of a picture in a style: "" while it is being drawn, else why it does not come}}. It stands beside the
    questions and not in them, so that no card is another one when a picture comes."""
    lacks = {q["id"]: styles.waits_for(dirs[q["project"]], [Path(name).name for name in question._in_styles(q)]) for q in asked if q["state"] == question.OPEN and dirs.get(q["project"])}
    return {qid: {Path(name).stem: why for name, why in some.items()} for qid, some in lacks.items() if some}


def _speeds(asked, dirs):
    """How quickly each look on the open cards runs on this computer, as far as it was measured: {question: {"scene-real": {"fps", "tone", "says"}}} (tools/speed.py). It
    stands beside the questions for the same reason: a look is timed behind its picture, when its card can be open."""
    known = {q["id"]: speed.looks(dirs[q["project"]], [(Path(c["picture"]).stem, style) for f in q["fields"] for c in f["choices"] for style in c["styles"]])
             for q in asked if q["state"] == question.OPEN and dirs.get(q["project"])}
    return {qid: {"-".join(pair): one for pair, one in some.items()} for qid, some in known.items() if some}


# --------------------------------------------------------------------------- waiting for the person
def _waiting(games, states, board, asked):
    """Every item whose next move is the person's: gates, questions, requests, plans of experiments (`trial`), then experiments
    that have run.

    Inside a kind the oldest comes first; one whose time is not in the log comes last. The
    order does not depend on which game is on the page. A gate that waits for a game
    studio.json does not list is still here, under its slug: a decision is never hidden. A
    game that was stopped asks for nothing but a gate that was asked for again, and a
    question: the studio may have one about what the person said to it since. An
    experiment does not wait once the game's values changed: experiment.py would refuse the pick.
    A plan does wait then. No yes to it counts any more, but only the person can give it up.
    `parts` of a gate are those that a yes makes done, and `yes` the sentence that says so.
    `seen` of a gate stands for all that its panel shows: how it was asked, its brief, the
    parts of its stage and that sentence. The click brings it back, and dashboard/server.py compares it again.
    """
    titles = dict({g["slug"]: g["title"] for g in games}, studio="The studio")
    items = []

    def add(kind, slug, item, text, ts):
        items.append({"kind": kind, "game": _text(slug, 200), "title": _text(titles.get(slug, slug), 200),
                      "id": item, "text": text, "ts": ts})

    dirs = {g["slug"]: g["dir"] for g in games}
    for w in board["waiting_on_human"]:
        add("gate", w["project"], w["gate"], _text(w["summary"]), w["ts"] or "")
        state = _dict(states.get(w["project"]))
        yes = game_map.carried(dirs[w["project"]], w["gate"], sound_events()) if dirs.get(w["project"]) else []
        items[-1].update(parts=[{"id": r["id"], "title": r["title"]} for r in yes], yes=map_schema.with_your_yes(yes))
        items[-1]["seen"] = _seen([items[-1]["text"], items[-1]["ts"], _dict(_dict(state.get("gates")).get("stages")).get(w["gate"]),
                                   [[r["title"], r["state"]] for r in _list(_dict(state.get("map")).get("rows")) if r["stage"] == w["gate"]], yes])
    for q in asked:
        if q["state"] == question.OPEN:
            add("question", q["project"], q["id"], q["title"], q["asked"])
            items[-1]["seen"] = q["seen"]
    states = {slug: state for slug, state in states.items() if not state["stopped"]}
    for slug, state in states.items():
        for r in state["requests"]["list"]:
            if r["ready"] and not r["goes"]:
                add("request", slug, r["id"], r["goal"], r["asked"])  # two of them can come from the same words
    for slug, state in states.items():
        for e in state["experiments"]["list"]:
            if e["ready"]:
                add("trial", slug, e["id"], e["question"], e["asked"])
            if e["status"] == "ran" and not e["problem"] and not e["changed"]:
                add("experiment", slug, e["id"], e["question"], e["ran"])
    order = ("gate", "question", "request", "trial", "experiment")
    return sorted(items, key=lambda i: (order.index(i["kind"]), i["ts"] == "", i["ts"], i["game"], i["id"]))


# --------------------------------------------------------------------------- what has happened
def _news(events, states, asked, told, sketches):
    """What has happened in the games and still is so, the newest first, for somebody who comes back to the page.

    The files of the games say what is so, and `states` has read them. The log says since when, and all of it is read: its
    last lines can be from one hour of work. So a ticket is here once at most, with its last move, while its file has the
    stage that this move gave it. One that is blocked is no news when it was put aside: its request was replaced or rejected,
    its experiment abandoned, or the person gave the ticket up. An experiment is here while its record says that it has run,
    or that a version of it is in the game, and while experiment.py would take that record.

    No file says which bugs are open. The line that calls one fixed names its bundle (.claude/skills/build/SKILL.md). Where it
    does not, the newest ones count as open. There are never more here than studio_events.state counts. One that the person
    has reported is open, and no news to them. The name of the bundle, which /bug writes in front, is for the tools.

    What became of a question and of a wish is news, also of one that is about no game. That one was asked is none: it waits.
    So is what was left undone because nobody answered in Claude Code's own window (hooks/keep_going.py).

    A first sketch is no piece of its game. That it is there is news of its own (`sketch.there`), as long as it can be played.
    """
    still = {}  # (game, type of the line in the log that says since when, id) -> (kind, text)
    for slug, state in states.items():
        tried, nobodys = state["experiments"]["list"], over(state)
        for t in state["tickets"]["list"]:
            aside = t["given_up"] or {t["request_ref"], t["experiment_ref"]} & nobodys
            if t["kind"] == "sketch" and t["stage"] == "done":
                its = sketches.get(slug)
                if its and its["state"] == "there" and its["ticket"] == t["id"]:
                    still[slug, "ticket.moved", t["id"]] = "sketch.there", t["title"]
            elif t["stage"] == "done" or t["stage"] == "blocked" and not aside:
                still[slug, "ticket.moved", t["id"]] = "ticket." + t["stage"], t["title"]
        for x in tried:
            if x["status"] in ("ran", "decided") and not x["problem"]:
                still[slug, "experiment.ran", x["id"]] = "experiment.ran", x["question"]
                if x["applied"]:
                    still[slug, "experiment.applied", x["id"]] = "experiment.applied", x["question"]
    still.update({(q["project"], "question.closed", q["id"]): ("question.closed" if q["answered"] else "question.taken-back", q["outcome"])
                  for q in asked if q["state"] == question.CLOSED})
    still.update({(w["project"], "wish.taken", w["id"]): ("wish.taken", w["answer"]) for w in told if w["state"] == wish.TAKEN})
    bugs = {slug: state["checks"]["bugs"] for slug, state in states.items()}
    news, older, fixed = [], set(), set()
    for e in reversed(events):
        slug, kind, data = e.get("project"), e.get("type"), _dict(e.get("data"))
        if slug not in states and slug != "studio" or slug in older:
            continue
        named = {"question.closed": "question", "wish.taken": "wish"}.get(kind, "experiment")
        rid, one = e.get("ticket") if kind == "ticket.moved" else _text(data.get(named)), None
        if kind == "project.created":  # what stands before it is about an older game with the same short name
            older.add(slug)
        elif kind == "bug.fixed":
            fixed |= {(slug, word) for word in re.findall(r"[\w-]+", _text(e.get("summary")))}
        elif kind == "bug.reported" and bugs.get(slug) and (slug, _text(data.get("bundle"))) not in fixed:
            bugs[slug] -= 1
            if e.get("actor") != "human":
                said, name = e.get("summary"), "%s: " % data.get("bundle")
                rid, one = "", ("bug", said.removeprefix(name) if isinstance(said, str) else said)
        elif kind == "control.blocked" and data.get("left_undone"):
            rid, one = "", ("left-undone", data["left_undone"])
        elif not data.get("dropped"):  # with this word no new version goes into the game (experiment.py, _apply_again)
            one = still.pop((slug, kind, rid), None)  # the last line about it counts, and no older one
        if one and (kind != "ticket.moved" or one[0] in ("ticket.%s" % data.get("to"), "sketch.there")):
            news.append({"ts": e.get("ts") or "", "project": slug, "kind": one[0], "id": rid, "text": _text(one[1], 600)})
    return news[:NEWS]


# --------------------------------------------------------------------------- the whole answer
def _picture(dir_):
    """When the last picture of the game was made (tools/godot_run.py picture), "" while there is none, or one with nothing to see on it."""
    look = dir_ / godot_run.LOOK
    try:
        if godot_run.whole(look) and not _shows(look):
            return ""
        return _log_time(datetime.fromtimestamp(look.stat().st_mtime, timezone.utc))
    except (OSError, ValueError, OverflowError):
        return ""


IS_PONG = ("Assets/Sim/GameFactory.cs", "Assets/Sim/Pong/PongGame.cs", "Assets/Game/PongView.cs")


def _built(dir_, state):
    """Is there something of the game itself in its folder? Every new game begins as the small Pong of the template, and that is nothing to show
    or to play under its name. A game can also have been made without tickets: then these files are not those of the template."""
    if any(t["stage"] == "done" and t["kind"] != ticket.SKETCH_KIND for t in state["tickets"]["list"]):
        return True
    try:
        return any(records.read_text(dir_ / name) != records.read_text(fc.studio_root() / "templates" / "godot-game" / name) for name in IS_PONG)
    except (OSError, ValueError):
        return True


def _to_come(dir_, slug, state, asked, its_sketch):
    """What somebody who has answered the first form sees next of their game (tools/whats_next.py, _drafts and the sketch): {"since": when they
    answered, "pictures", "sketch": does it still come?}, or None."""
    since = max((q["answered"] for q in sketch._forms(asked, slug)), default="")
    of_sketch = [t["stage"] for t in state["tickets"]["list"] if t["kind"] == ticket.SKETCH_KIND]
    others = [t["stage"] for t in state["tickets"]["list"] if t["kind"] not in (ticket.SKETCH_KIND, "playtest", "tuning")]
    if not since or state["stopped"] or {"done", *sketch.BEGUN} & {*others}:
        return None

    def asked_about(what):
        return any("%s %s" % (slug, what) in q["about"] for q in asked)
    pictures = not asked_about("look") and not drafts.chosen(dir_)
    plays = its_sketch["state"] == "making" if its_sketch else not of_sketch and not others and not asked_about("sketch")
    return {"since": since, "pictures": pictures, "sketch": plays} if pictures or plays else None


def _talk(dir_, built):
    """What is said in the game (Assets/Talk.txt), as the person reads it: out of its sketch while there is nothing else of it, "" when nobody talks."""
    try:
        there = None if built else sketch.of(dir_)
        file = (there["copy"] if there else dir_) / godot_run.TALK
        return _text(records.read_text(file), MAX_BRIEF) if file.is_file() else ""
    except (OSError, ValueError, TypeError):
        return ""


_SOUND = {}  # a chosen picture -> its time and size when nothing was wrong with it: the page asks every few seconds


def _chosen(dir_):
    """The picture that the person has chosen for a game: {"name": "b", "at": when it was drawn}, or None. With a north star it is the star's own picture, for that is
    the one which they saw, and `name` is "". The page shows it until the game has a picture of its own."""
    its_star = styles.star(dir_)
    if its_star:
        try:
            return {"name": "", "at": _log_time(datetime.fromtimestamp(its_star[0].stat().st_mtime, timezone.utc))}
        except (OSError, ValueError, OverflowError):  # it is being exchanged
            return None
    file = drafts.chosen(dir_)
    if file and file.suffix != ".svg":  # a scene is no picture before it is drawn in a style
        return None
    try:
        its = file and file.stat()
        if not file or _SOUND.get(file) != (its.st_mtime_ns, its.st_size) and drafts.problems(file):
            return None
        _SOUND[file] = its.st_mtime_ns, its.st_size
        return {"name": file.stem, "at": _log_time(datetime.fromtimestamp(its.st_mtime, timezone.utc))}
    except (OSError, ValueError, OverflowError):
        return None


def _is_sketch(dir_, tid):
    """Was this ticket the first sketch of its game? One that cannot be read any more is none."""
    try:
        return records.split_front_matter(records.read_text(dir_ / "tickets" / (tid + ".md")))[0].get("kind") == ticket.SKETCH_KIND
    except (OSError, ValueError):
        return False


def seen_on(dir_, which, at, second=None):
    """What is to be seen on a picture of a game at which the person pointed, in a sentence for the agent that looks at the same moment again, or None when there is no
    such picture. which: as `about` of their wish names it (tools/wish.py). at: when the picture was made that they saw. second: how far the film had come, if it was one."""
    moment, held = which.partition("story/")[2], album.of(dir_)
    if moment:
        tick = reached.played(dir_).get(moment)
        return "the moment %s of the story (docs/story.txt)%s" % (moment, ", a good second after tick %d, at which one comes to it" % tick if tick else "") if reached.picture_of(dir_, moment) else None
    if which == "draft":
        chosen = _chosen(dir_)
        return "the picture that they chose for how the game is to look, %s" % ("docs/drafts/%s.svg" % chosen["name"] if chosen["name"] else "docs/star/whole.webp") if chosen else None
    there = sketch.of(dir_) if which != "now" and which not in held else None
    if which == "now":
        look, film = dir_ / godot_run.LOOK, godot_run.film_of(dir_)
        last = next((tid for tid in sorted(set(held) - {album.BEFORE}, reverse=True) if album.same(dir_, tid)), "")
        says = "the game as it is now" + (", with %s in it" % last if last else "")
    elif there and there["ticket"] == which:
        look, film, says = there["copy"] / godot_run.LOOK, godot_run.film_of(there["copy"]), "the first sketch, %s" % which
    elif which in held:
        look, film = held[which]["file"], held[which]["film"]
        says = ("the game as it was before its pictures were kept" if which == album.BEFORE else "the first sketch, %s" % which if _is_sketch(dir_, which)
                else "the game as it was when %s had come into it" % which)
    else:
        return None
    try:
        made = _log_time(datetime.fromtimestamp(look.stat().st_mtime, timezone.utc))
    except (OSError, ValueError, OverflowError):
        return None
    if made != at:
        return says + ". That picture is from %s, and there is a newer one by now" % at
    tick = godot_run.tick_in(film, second) if second is not None and film else godot_run.tick_in(look) if second is None else None
    return says + (", %.1f seconds into its film" % second if second is not None else "") + (", at tick %d of its recording" % tick if tick is not None else "")


def _found(folder, asks=False):
    """The numbers that the person has found while playing and wants to keep (experiment.numbers_found): `numbers` is empty when there are none.
    asks: those of a game that wait for their yes or no, also when they have found them in its sketch (experiment.numbers_for)."""
    found = (experiment_tool.numbers_for(folder)[0] if asks else experiment_tool.numbers_found(folder)) or {"numbers": [], "at": "", "seen": ""}
    return {"numbers": [dict(n, name=_text(n["name"], 80), words=_text(n["words"], 200)) for n in found["numbers"]], "at": _text(found["at"], 40), "seen": found["seen"]}


def _sketch(dir_, asked):
    """The first sketch of a game (tools/sketch.py): the one that can be played, or the one that is being made, or None. `at` and `film` are
    those of the picture in its copy, as the game itself has them. `alone`: it was begun before the person had answered what the game is. `assumed`: what its builder had to choose.
    `late`: the names of those numbers that the game which is being built does not begin with, for it was begun before (grow.since). `older` is there, and true, while
    its picture is from before its last change: one can play it, and a new one is being made (tools/ticket.py)."""
    try:
        there = sketch.of(dir_)
        if there:
            at = _picture(there["copy"])
            return {"ticket": there["ticket"], "state": "there", "since": there["done"], "at": at, **({"older": True} if there.get("older") and "" < at <= there["done"] else {}),
                    "film": godot_run.film_in(godot_run.film_of(there["copy"])), "alone": sketch.made_alone(asked, dir_, there["ticket"]),
                    "assumed": [_text(line, 300) for line in sketch.assumed(there["copy"])], "numbers": _found(there["copy"])["numbers"],
                    "late": [_text(one["name"], 80) for one in grow.since(dir_)[0]]}
        making = sketch.making(dir_)
        return making and {"ticket": making["ticket"], "state": "making", "since": making["since"], "at": "", "film": None,
                           "alone": sketch.made_alone(asked, dir_, making["ticket"]), "assumed": [], "numbers": [], "late": []}
    except (OSError, ValueError):  # the game says itself what is damaged in it
        return None


def _album(dir_, slug, events, state, its_sketch, now):
    """Every picture that there is of how a game has grown, the newest first (tools/album.py): [{"id": "now", a ticket, or "draft", "what": its name, or ""
    when nobody knows it, "ts": when the piece went into the game, "at": when the picture was made, "film"}]. now: the picture of the game as it is, under the name
    of its piece, and first as long as no piece with a picture went into the game after it. Of a piece without a picture there is nothing, and no gap either.
    `sketch`: is it the first sketch? `older`: as in `_sketch`. The first one and that of now have `behind` too: how many pieces went into the game after the picture was made, besides its own."""
    titles = {t["id"]: t for t in state["tickets"]["list"]}
    landed = {e.get("ticket"): e.get("ts") for e in events if e.get("type") == "ticket.landed" and e.get("project") == slug}
    out = []
    for tid, one in album.of(dir_).items():
        its = titles.get(tid, {})
        try:
            at = _log_time(datetime.fromtimestamp(one["file"].stat().st_mtime, timezone.utc))
        except (OSError, ValueError, OverflowError):  # it is being exchanged
            continue
        out.append({"id": tid, "what": _text(its.get("title"), 300), "sketch": its.get("kind") == ticket.SKETCH_KIND, "ts": landed.get(tid) or at, "at": at, "film": one["moves"]})
    if its_sketch and its_sketch["at"] and its_sketch["ticket"] not in [one["id"] for one in out]:
        out.append({"id": its_sketch["ticket"], "what": "", "sketch": True, "ts": its_sketch["at"], "at": its_sketch["at"], "film": its_sketch["film"],
                    **({"older": True} if its_sketch.get("older") else {})})
    out.sort(key=lambda one: one["ts"], reverse=True)
    if now["at"]:
        same = next((one for one in out if one["at"] == now["at"]), None)
        if not same and out and album.same(dir_, out[0]["id"]):  # somebody has made it once more, and nothing looks different
            same = out[0]
        same = same or {"id": "", "what": "", "sketch": False, "ts": now["at"]}
        out = [{**same, "id": "now", **now}] + [one for one in out if one is not same]
        if titles.get(same["id"]) or not same["id"]:  # one from before the album, or a piece that is there no more, has no place in the order
            out.sort(key=lambda one: one["ts"], reverse=True)
    for one in out:
        if one is out[0] or one["id"] == "now":
            its = same["id"] if one["id"] == "now" else one["id"]
            one["behind"] = sum(1 for tid, ts in landed.items() if ts > one["at"] and tid != its)
    chosen = _chosen(dir_)
    return out + ([{"id": "draft", "what": "", "sketch": False, "ts": chosen["at"], "at": chosen["at"], "film": None}] if chosen else [])


def _in_hand(one):
    """Is this ticket one that is being made now, or that has stopped on the way? A sketch is no piece of its game, and the page has its own words for it."""
    return one.get("stage", "").strip().lower() in (*sketch.BEGUN, "blocked") and not one.get("given_up") and one.get("kind") not in (ticket.SKETCH_KIND, "playtest")


_CLEAR = {}  # a picture -> its time and size, and whether it is whole and shows something: the page asks every few seconds


def _shows(file):
    its = file.stat()
    if _CLEAR.get(file, ())[:2] != (its.st_mtime_ns, its.st_size):
        _CLEAR[file] = its.st_mtime_ns, its.st_size, godot_run.whole(file) and not godot_run.blank(file)
    return _CLEAR[file][2]


def seen_in(copy):
    """The newest picture of a game in the copy of a ticket: (the file, when it was made), or None. That is the one that was made for the page, or one of a walk
    or of moments that came to no end (tools/godot_run.py, WALKED and KEPT), and of several that belong together the one with the most in it. One that is not whole
    or shows nothing is passed over, and so is that of the spot where a walk could not go on."""
    look, walk, found = copy / godot_run.LOOK, copy / godot_run.WALKED, []
    with contextlib.suppress(OSError):
        if look.is_file():
            found.append((look.stat().st_mtime, 1, 0, look))
    for folder in (walk.with_suffix(""), *(copy / godot_run.KEPT).glob("*")):
        with contextlib.suppress(OSError):  # it is being exchanged
            files = [file for file in folder.glob("*.png") if not file.is_symlink() and not file.name.endswith("-it-stopped-here.png")]
            sheet = walk if folder == walk.with_suffix("") and walk.is_file() else None  # as old as the game that it shows
            made = (sheet or max(files, key=lambda one: one.stat().st_mtime)).stat().st_mtime if files else 0
            found += [(made, 0, file.stat().st_size, file) for file in files]
    for made, _, _, file in sorted(found, reverse=True):
        with contextlib.suppress(OSError, ValueError, OverflowError):
            if _shows(file):
                return file, _log_time(datetime.fromtimestamp(made, timezone.utc))
    return None


def copy_in_hand(dir_, tid):
    """The game in the copy of a ticket that is being made now, or None: only of these the dashboard gives out a picture."""
    one = dict(sketch._tickets(dir_)).get(tid, {})
    return sketch.copy_of(dir_, tid) if _in_hand(dict(one, given_up=ticket.given_up(one))) else None


def _alike(one, other):
    """Are these two the very same picture, or film?"""
    try:
        return filecmp.cmp(one, other, shallow=False)
    except OSError:
        return False


def _making(dir_, slug, events, state, asked, worked):
    """The pieces that are being made now, the one that was begun first in front: [{"id", "what": its title, "stage", "since": when its building began, "moved":
    when it came into this stage, "back": who has sent it back to its builder, "review" or "qa", or "", "at": when the picture in its copy was made, "" while
    there is none that looks different from the game, "film", "same": is only its film another one?, "minutes": how long the studio has been at it (`_worked_on`), None
    when nobody knows, "stopped": why it does not go on, "asked", "steps" or "other", or "", "whole": why it is a large one, or "", "left": the small things of an
    earlier piece that it puts right}]. What one sees there nobody has checked, and nobody can play it yet."""
    begun, last, steps = {}, {}, set()
    open_ = {records.one_line(a) for q in asked if q["state"] == question.OPEN for a in q["about"]}
    for e in events:
        tid, data = e.get("ticket"), _dict(e.get("data"))
        if e.get("project") != slug:
            continue
        if e.get("type") == "project.created":  # what stands before it is about an older game with the same short name
            begun, last, steps = {}, {}, set()
        elif e.get("type") == "control.blocked" and e.get("control") == "C14" and "used" in data:
            steps.add(tid)
        elif e.get("type") == "ticket.more_steps":
            steps.discard(tid)
        elif e.get("type") == "ticket.moved":
            last[tid] = data.get("from"), data.get("to"), e.get("ts") or ""
            if data.get("to") == "building":
                begun.setdefault(tid, e.get("ts") or "")
            elif data.get("to") == "done":
                begun.pop(tid, None)
    out = []
    for t in state["tickets"]["list"]:
        if not _in_hand(t) or state["stopped"]:
            continue
        came, to, moved = last.get(t["id"], ("", "", ""))
        copy, since, stopped = sketch.copy_of(dir_, t["id"]), begun.get(t["id"], ""), t["stage"] == "blocked"
        if stopped and not since:
            continue
        file, at = copy and seen_in(copy) or (None, "")
        film = godot_run.film_in(godot_run.film_of(copy)) if file and file == copy / godot_run.LOOK else None
        same = bool(file) and _alike(file, dir_ / godot_run.LOOK)
        if same and (not film or _alike(godot_run.film_of(copy), godot_run.film_of(dir_))):
            at, film = "", None
        out.append({"id": t["id"], "what": _text(t["title"], 300), "stage": t["stage"], "since": since, "moved": moved if to == t["stage"] else "",
                    "back": came if to == t["stage"] == "building" and came in ("review", "qa") else "",
                    "at": at, "film": film, "same": same, "minutes": _worked_on(worked, since, _log_time(datetime.now(timezone.utc))) if since else None,
                    "stopped": "" if not stopped else "asked" if "%s %s" % (slug, t["id"]) in open_ else "steps" if t["id"] in steps else "other", "whole": t["whole"], "left": t["left"]})
    return sorted(out, key=lambda one: (one["since"], one["id"]))


# ------------------------------------------------------------- what the game is made of
MODEL_ID, VERSION_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,59}"), re.compile(r"([0-9]{1,3})([a-z])")
MODEL_KINDS = ("people", "animals", "buildings", "things", "drawings", "sounds", "music")
MODEL_FILES = {"turn": "turn.webp", "poses": "poses.webp", "sound": "sound.wav"}


def _sheet(value, *more):
    """A picture with many sides in it, as tools/models.py describes it: whole numbers that somebody can divide by, or None."""
    value = _dict(value)
    numbers = {k: value.get(k) for k in ("across", "wide", "high", *more)}
    return numbers if all(isinstance(n, int) and not isinstance(n, bool) and 0 < n <= 4096 for n in numbers.values()) else None


def _parts_of_model(one):
    poses, sound = _sheet(one.get("poses")), _dict(one.get("sound")).get("seconds")
    names = [_text(n, 60) for n in _list(_dict(one.get("poses")).get("names")) if isinstance(n, str)]
    return {"turn": _sheet(one.get("turn"), "steps"), "poses": dict(poses, names=names) if poses and names else None,
            "sound": {"seconds": sound} if isinstance(sound, (int, float)) and not isinstance(sound, bool) and 0 <= sound < 36000 else None}


def models_of(dir_, events=None):
    """`.studio/models/models.json` of a game (tools/models.py), each model with what its versions say, the first round first, and with the name that the person has
    given it. {"made": "", "models": []} while there is none. events: of the log, when somebody has read it already."""
    top = dir_ / ".studio" / "models"
    try:
        whole = _dict(json.loads(records.read_text(top / "models.json")))
    except (OSError, ValueError):
        return {"made": "", "models": []}
    out, named = {}, versions.named(fc.game_slug(dir_), events)
    for one in _list(whole.get("models")):
        mid = _dict(one).get("id")
        if not isinstance(mid, str) or not MODEL_ID.fullmatch(mid) or one.get("kind") not in MODEL_KINDS:
            continue
        its, kept = _parts_of_model(one), []
        folders = [f.name for f in (top / mid).glob("*") if VERSION_ID.fullmatch(f.name)] if (top / mid).is_dir() else []
        for name in sorted(folders, key=lambda n: (int(n[:-1]), n[-1])):
            try:
                about = _dict(json.loads(records.read_text(top / mid / name / "version.json")))
            except (OSError, ValueError):  # it is being made
                continue
            own = {k: v for k, v in _parts_of_model(about).items() if v}
            kept.append(dict({**its, **own}, id=name, **{k: _text(about.get(k), 600) for k in ("says", "from", "ticket")}))
        out[mid] = dict(its, id=mid, name=_text(named.get(mid) or one.get("name"), 120) or mid, named=mid in named, like=_text(one.get("like"), 60), kinds=_whole(one.get("kinds")), kind=one["kind"], size=_text(one.get("size"), 60), print=_text(one.get("print"), 60),
                        count=_whole(one.get("count")), versions=kept, **{"from": _text(one.get("from"), 300)})
    why = "" if out else _text(whole.get("why"), 300)  # in a sentence, why there is nothing to show
    return {"made": _text(whole.get("made"), 60), **({"why": why} if why else {}), **({"more": whole["more"]} if out and _whole(whole.get("more"), 0) else {}), "models": list(out.values())}


def _whole(value, without=1):
    return value if isinstance(value, int) and not isinstance(value, bool) and value > without else without


def model_file(mid, version, what):
    """The name of one file of a model inside the game, or None for what is no name of one."""
    if not MODEL_ID.fullmatch(mid) or version and not VERSION_ID.fullmatch(version) or what not in MODEL_FILES:
        return None
    return Path(".studio", "models", mid, version, MODEL_FILES[what])


def _models(dir_, slug, asked, told, events, tickets):
    """For the shelf on the page: what the game is made of, and how each stands. `state`: "choose" while new versions wait for the person, "asked" from
    their words until the studio has taken them up, "making" while it is at them, also at the one that they took. `taken`: that one, and `anew` when the builder has to make
    it once more, for the game has changed. `there`: the version that is in the game now."""
    whole, begun = models_of(dir_, events), versions.of(slug, events)
    stages = {t["id"]: t["stage"] for t in tickets if not t["given_up"]}
    shown = {c.get("model", "").partition("/")[0] for q in asked if q["project"] == slug and q["state"] == question.OPEN for f in q["fields"] for c in f["choices"]}
    said = {w["about"].partition(" ")[2].partition("/")[0] for w in told if w["project"] == slug and w["kind"] == "model" and w["state"] == wish.WAITS}
    out = []
    for one in whole["models"]:
        mid, its = one["id"], begun.get(one["id"], {})
        out.append({"id": mid, "name": one["name"], "kind": one["kind"], "count": one["count"], "print": one["print"], "versions": [v["id"] for v in one["versions"]],
                    "like": one["like"], "kinds": one["kinds"], "named": one["named"],
                    "taken": _text(its.get("taken"), 10), "anew": bool(its.get("taken")) and not its.get("laid"), "there": versions.in_the_game(dir_, its),
                    "state": "choose" if mid in shown else "asked" if mid in said else "making" if stages.get(its.get("ticket"), "done") not in ("done", "backlog") else ""})
    return {"made": whole["made"], "making": models.being_made(dir_), "models": out, **{key: whole[key] for key in ("why", "more") if whole.get(key)}}


# ---------------------------------------------------------------- how a whole game is drawn (tools/styles.py)

STYLED = re.compile(r"(?:[a-z]{1,2}|scene|now)-[a-z][a-z0-9]*-(?:whole|evening|near|[1-3])")


STATIC = Path(__file__).resolve().parent.parent / "dashboard" / "static"
FIRST = ("water", "real", "pixel")  # of the gallery, which shows three at a time: so far apart can the look of a game be, and what is real is found without looking for it


def _example(name, static):
    """The addresses of the studio's own pictures in a style, in all views, or [] when one of them is missing."""
    files = [Path(static) / "styles" / ("%s-%s.webp" % (name, view)) for view in styles.VIEWS]
    return ["/styles/%s?at=%d" % (file.name, file.stat().st_mtime) for file in files] if all(file.is_file() for file in files) else []


def gallery(static):
    """Every style with the studio's own example of it, for whoever begins a game: [{"id", "name", "says", "for", "views": [their addresses]}].
    One without all its pictures is not among them."""
    known = styles.styles()
    return [{"id": name, "name": _text(known[name]["name"], 60), "says": _text(known[name]["says"], 300), "for": known[name]["for"], "views": views}
            for name in sorted(known, key=lambda name: FIRST.index(name) if name in FIRST else len(FIRST)) for views in [_example(name, static)] if views]


def style_file(name, view=""):
    """The name of one of the pictures in which the person chooses, such as b-water-near, or of a view of the star, inside the game. None for what is no name of one."""
    if view:
        return Path("docs", "star", view + ".webp") if view in styles.VIEWS else None
    return Path(styles.MADE, name + ".webp") if STYLED.fullmatch(name) else None


def _known_styles(static=STATIC):
    """{short name: its name, and what one sees}, for the cards that show pictures in them. `real` has the studio's own example with it: no drawing shows that look,
    so the card of a game with drawings shows the example instead."""
    known = {name: {"name": _text(one["name"], 60), "says": _text(one["says"], 300)} for name, one in styles.styles().items()}
    views = _example("real", static)
    return {**known, "real": {**known["real"], "views": views}} if views and "real" in known else known


def _newest(slug, at, its_sketch):
    """The address of the newest picture of a game, or of its sketch while there is none, or ""."""
    of_sketch = not at and its_sketch and its_sketch["at"]
    return "/api/picture?project=%s&at=%s%s" % (slug, at or of_sketch, "&sketch=1" if of_sketch else "") if at or of_sketch else ""


def _star(dir_, slug, now, events=()):
    """The north star of a game: the style that the person has taken, its three views, "" for one that is still being drawn, `now`, the address of the newest picture of the
    game itself, `said`, what whoever checked the newest piece has said of the two: "" for close, a sentence, None while nobody has, and `later`: is the game still drawn
    flat, and the style is one that is built in three dimensions. None while they have taken none."""
    files, known = styles.star(dir_), _known_styles()
    if not files:
        return None
    name = styles.chosen(dir_)
    there = {file.stem: "/api/picture?project=%s&star=%s&at=%d" % (slug, file.stem, file.stat().st_mtime) for file in files}
    later = styles.styles()[name]["for"] == "deep" and not styles.is_deep(dir_)
    return dict(known[name], style=name, now=now, said=star.last_said(events, slug), later=later, views=[there.get(view, "") for view in styles.VIEWS])


NOW = re.compile(r"now-([a-z][a-z0-9]*)-([1-3])")


def in_styles(dir_, slug):
    """The moments of a game in other styles (tools/styles.py again): {"shown": [{"id", "views": {which moment: its address}, "speed": how quickly the game runs in it on
    this computer, None when nobody has measured that}]}, in the order of all styles. None for a game whose files know no styles."""
    if not (dir_ / KNOWS_STYLES).is_file():
        return None
    found = {}
    for file in sorted((dir_ / styles.MADE).glob("now-*.webp")):
        about = NOW.fullmatch(file.stem)
        if about:
            found.setdefault(about[1], {})[about[2]] = "/api/picture?project=%s&style=%s&at=%d" % (slug, file.stem, file.stat().st_mtime)
    runs = speed.looks(dir_, [(speed.GAME, name) for name in found])
    return {"shown": [{"id": name, "views": found[name], "speed": runs.get((speed.GAME, name))} for name in styles.styles() if "1" in found.get(name, ())]}  # a short round has fewer moments


KNOWS_STYLES = older.LOOKS


def look_taken(events, slug):
    """(when the person has taken a look for this game the last time, the question in which they did: "" when it was on the page of their game), ("", "") when they never did."""
    found = [(e.get("ts") or "", e["data"].get("answer") or "") for e in events
             if (e.get("type"), e.get("actor"), e.get("project")) == ("style.taken", "human", slug) and isinstance(e.get("data"), dict)]
    return found[-1] if found else ("", "")


def _with_real(its, dir_, slug, told, asked, events):
    """`in_styles` with "real": can they wish to see a game that is drawn flat as real as it gets? One scene of it has to be built for that. "ask": they can. "asked": they
    have, and it is not there yet. "": the game is in three dimensions or has that look, or the scene waits for their word."""
    if its is None:
        return None
    no = styles.is_deep(dir_) or styles.chosen(dir_) == question.REAL or any(
        q["project"] == slug and q["state"] == question.OPEN and question.SCENE in q["texts"] for q in asked)
    return dict(its, real="" if no else "asked" if wish.for_real(slug, told, asked, look_taken(events, slug)[0]) else "ask")


def styles_to_come(dir_, state):
    """How a game that began before there were styles gets them: {"state": "ask", when nobody has asked the person, "waits", when their yes is missing, or "comes", "id": the
    request that waits for it, or the ticket that brings them}. None for a game that has them, and where the studio's own new games have none."""
    if (dir_ / KNOWS_STYLES).is_file() or not (fc.studio_root() / older.TEMPLATE / KNOWS_STYLES).is_file():
        return None
    how, which = older.on_its_way({one["id"]: one for one in state["requests"]["list"]}, {t["id"]: (t["stage"], t["given_up"]) for t in state["tickets"]["list"]})
    return {"state": how or "ask", "id": which}


PIECES = 5  # so many of the last ones say how long one takes


def _worked_on(worked, since, until):
    """How many minutes the studio was at work (`_worked`) between the two, so that a night with the computer off makes no piece longer. None when that
    began before anything is known."""
    if not worked or worked[0][0] > since:
        return None
    spans = [(_moment(max(a, since)), _moment(min(b, until))) for a, b in worked if a < until and b > since]
    return round(sum((b - a).total_seconds() for a, b in spans) / 60)


def _took(events, worked, slug):
    """How many minutes each of the last pieces of a game took on this computer, from its first step to the game, the newest last. One that was made
    elsewhere is not among them."""
    begun, out = {}, []
    for e in events:
        tid = e.get("ticket")
        if e.get("project") != slug:
            continue
        if e.get("type") == "ticket.moved" and _dict(e.get("data")).get("to") == "building":
            begun.setdefault(tid, e.get("ts"))
        elif e.get("type") == "ticket.landed" and tid in begun:
            minutes = _worked_on(worked, begun.pop(tid), e.get("ts"))
            if minutes:
                out.append(minutes)
    return out[-PIECES:]


def build():
    """The whole answer of GET /api/studio, as plain JSON values. Reads only."""
    studio = fc.load_studio_json()
    games, problems = list_games(studio)
    if not studio:
        problems.append("studio.json is missing or cannot be read, so no game is listed")
    log = _log()
    if log["lost"]:
        problems.append("%d line%s of the event log cannot be read, so what was written there is missing on this page (%s)"
                        % (log["lost"], "" if log["lost"] == 1 else "s", _text(str(studio_events.log_path()), 400)))
    problems += ["catalog " + _text(p, 600) for p in catalog_schema.validate_all()[1]]  # no request can be judged by it then
    run, cut = running.status(), running.cut_off()
    working, going_on = _working(log["events"], cut, running.knows_of()), _going_on(log["events"], _rests(run), cut)
    events = [e for e in log["events"] if e.get("type") != "tool.used"]  # nothing else here tells a single tool call
    board = _board(events, "gate.requested", "gate.decided")
    studio_map, map_problems = map_schema.read_map()
    limits = experiment_schema.limits_from(studio)
    states = {g["slug"]: _game(g, board, events, studio_map, map_problems, limits)
              for g in games if not g["problem"]}
    asked = _piece({"list": []}, lambda: {"problems": [], "list": _of_these_games(question.read(events), events, "asked")})
    told = _piece({"list": []}, lambda: {"problems": [], "list": _of_these_games(wish.read(events), events, "made")})
    problems += ["the questions to you: " + p for p in asked["problems"]] + ["what you told the studio: " + p for p in told["problems"]]
    asked, told = asked["list"], told["list"]
    waiting = _waiting(games, states, board, asked)
    stages = [{"id": s["id"], "title": s["title"], "leaves_out": s["leaves_out"]} for s in studio_map["stages"]] \
        if studio_map else [{"id": s, "title": s.capitalize(), "leaves_out": ""} for s in map_schema.STAGES]
    agents = _crew(events)
    sketches = {g["slug"]: _sketch(g["dir"], asked) for g in games if g["dir"] and not g["problem"]}
    shows = {g["slug"]: bool(g["dir"]) and not g["problem"] and _built(g["dir"], states[g["slug"]]) for g in games}
    pictures = {g["slug"]: _album(g["dir"], g["slug"], events, states[g["slug"]], sketches[g["slug"]], {
        "at": _picture(g["dir"]) if shows[g["slug"]] else "", "film": godot_run.film_in(godot_run.film_of(g["dir"]))}) for g in games if g["slug"] in sketches}
    unsaved, taken_out = _unsaved(events)
    dirs = {g["slug"]: g["dir"] for g in games if not g["problem"]}
    return {
        "studio": {"name": _text(studio.get("name"), 200), "folder": _text(str(fc.TOOLS_DIR.parent), 600),  # where Claude Code finds the commands
                   "problems": problems + [_text(p, 600) for p in map_problems], "unsaved": unsaved, "taken_out": taken_out,
                   # which hurts nothing but the checks and the crew: no decision and nothing that waits stands in that file
                   "trace_lost": log["trace_lost"], "trace": _text(str(studio_events.trace_path()), 400)},
        "stages": stages, "styles": _piece({}, _known_styles),
        "games": [{"slug": g["slug"], "title": g["title"], "folder": command_path(g["dir"]) if g["dir"] else "",
                   "terminal": terminal_path(g["dir"]) if g["dir"] else "", "going_on": _text(going_on.get(g["slug"]), 60),
                   "problem": g["problem"], "stage_now": _dict(states.get(g["slug"])).get("stage_now"),
                   "stopped": _dict(states.get(g["slug"])).get("stopped", False),
                   "unsure": g["slug"] not in states or _unsure(states[g["slug"]]),
                   "built": shows[g["slug"]],  # without it there is a picture of Pong at most
                   "picture": _picture(g["dir"]) if shows[g["slug"]] else "",
                   "film": godot_run.film_in(godot_run.film_of(g["dir"])) if shows[g["slug"]] else None,
                   "chosen": _chosen(g["dir"]) if g["dir"] and not g["problem"] else None,
                   "sketch": sketches.get(g["slug"]),
                   "tried": _found(g["dir"], True) if g["dir"] and not g["problem"] else None,  # numbers that wait for a yes or a no of the person
                   "talk": _talk(g["dir"], shows[g["slug"]]) if g["dir"] and not g["problem"] else "",
                   "album": pictures.get(g["slug"], []),
                   "story": _piece(None, lambda g=g: story.seen(g["dir"], states[g["slug"]]["tickets"]["list"], events=events)) if g["slug"] in sketches else None,
                   "star": _piece(None, lambda g=g: _star(g["dir"], g["slug"], _newest(g["slug"], _picture(g["dir"]) if shows[g["slug"]] else "", sketches[g["slug"]]), events)) if g["slug"] in sketches else None,
                   "styles": _piece(None, lambda g=g: _with_real(in_styles(g["dir"], g["slug"]), g["dir"], g["slug"], told, asked, events)) if shows[g["slug"]] else None,
                   "to_styles": _piece(None, lambda g=g: styles_to_come(g["dir"], states[g["slug"]])) if shows[g["slug"]] else None,
                   "models": _piece({"made": "", "making": False, "models": []}, lambda g=g: _models(g["dir"], g["slug"], asked, told, events, states[g["slug"]]["tickets"]["list"])) if shows[g["slug"]] else None,
                   "making": _making(g["dir"], g["slug"], events, states[g["slug"]], asked, log["worked"]) if g["slug"] in sketches else [],
                   "took": _took(events, log["worked"], g["slug"]),
                   "to_come": _to_come(g["dir"], g["slug"], states[g["slug"]], asked, sketches[g["slug"]]) if g["slug"] in sketches else None,
                   "waiting": sum(1 for w in waiting if w["game"] == g["slug"])} for g in games],
        "waiting": waiting, "game": states, "run": dict(run, why=_text(run["why"])),
        # what waits because of the studio itself. Nobody is asked about it, and it goes away with a newer studio
        "faults": [dict(one, text=_text(one["text"], 300)) for one in studio_events.faults(events)[0]],
        "questions": _questions(asked, dirs), "coming": _piece({}, lambda: _coming(asked, dirs)), "speeds": _piece({}, lambda: _speeds(asked, dirs)),
        "wishes": sorted((dict(w, seen=bool(dirs.get(w["project"]) and wish.seen_by_them(dirs[w["project"]], w))) for w in told if w["state"] == wish.WAITS or w["answered"] >= _ago(WEEK)), key=lambda w: (w["state"] == wish.WAITS, w["answered"] or w["made"]), reverse=True),
        "agents": agents, "working": working, "worked": log["worked"], "recent": _recent(events), "news": _news(events, states, asked, told, sketches)}
