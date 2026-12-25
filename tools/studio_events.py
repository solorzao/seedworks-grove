#!/usr/bin/env python3
"""Studio event log: emit, read and derive board state.

Implements control C16 (event log) and principle P5 (Everything leaves evidence).

Two append-only JSONL files under the studio root:

  log/events.jsonl      what was decided and done: games, tickets, gates, requests, experiments,
                        bugs. Kept in git, because in the cloud the machine is thrown away.
  .studio/trace.jsonl   what can be measured again: tool calls, checks, blocks, who is at work
                        (TRACE_TYPES). Not kept.

STUDIO_EVENTS and STUDIO_TRACE name other files; STUDIO_EVENTS alone is one file for
everything. Studio root: env STUDIO_ROOT, else walk up from cwd to a directory containing
studio.json, else the studio this file belongs to.

Whoever reads the log gets both files as one, in the order of time and not of the lines: two
machines may have written to the kept file at the same time, and git puts the lines of one
behind those of the other (.gitattributes: merge=union).

Each event is written as ONE os.write() on an append-only file descriptor so
that several processes can append concurrently without losing or interleaving
lines: O_APPEND on POSIX, a FILE_APPEND_DATA handle on Windows (see
_open_append; plain O_APPEND is not atomic there).

CLI:
  python tools/studio_events.py emit --type T --summary S [--project --actor
        --ticket --control --status --data JSON]
  python tools/studio_events.py state

When STUDIO_ROLE says who is asking, or the `--as` that a hook puts into an agent's command,
that is the actor, whatever --actor says: an agent cannot write in another's name.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROLES = ["designer", "tech-lead", "builder", "qa", "producer", "reviewer"]
GATES = ["concept", "slice", "milestone", "release"]
STAGES = ["backlog", "ready", "building", "review", "qa", "done", "blocked"]
DECISIONS = {"approve": "approved", "reject": "rejected", "kill": "killed"}
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")  # what a route of the dashboard accepts as a game
# The events that go to the trace. Keep in step with factory_common.TRACE_TYPES.
TRACE_TYPES = ("tool.used", "agent.started", "agent.stopped", "check.run", "control.blocked", "budget.exceeded")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")  # how _now() begins; such texts sort by time
# How emit() begins the line of a tool call. A quote inside a value has a backslash before it, so no other line
# begins like this.
_TOOL_CALL = re.compile(rb'\{"ts": "([^"]*)", "project": "[^"]*", "actor": "[^"]*", "type": "tool\.used"')


def find_root():
    """The studio's folder. Keep in step with factory_common.studio_root: what one writes the other reads."""
    env = os.environ.get("STUDIO_ROOT")
    if env:
        return Path(env)
    cwd = Path.cwd().resolve()
    for d in [cwd] + list(cwd.parents):
        if (d / "studio.json").is_file():
            return d
    return Path(__file__).resolve().parent.parent


def log_path():
    env = os.environ.get("STUDIO_EVENTS")
    if env:
        return Path(env)
    return find_root() / "log" / "events.jsonl"


def trace_path():
    """Keep in step with factory_common.trace_path."""
    env = os.environ.get("STUDIO_TRACE") or os.environ.get("STUDIO_EVENTS")
    if env:
        return Path(env)
    return find_root() / ".studio" / "trace.jsonl"


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _open_append(path):
    """Open path (creating it) and return an fd whose writes the OS appends atomically.

    Keep in step with the copy in factory_common.py.
    """
    if os.name != "nt":
        return os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    # Windows: os.open(..., O_APPEND) is emulated by the C runtime as "seek to
    # end, then write". Two processes can seek to the same offset and one
    # overwrites the other's line. A handle opened with FILE_APPEND_DATA and
    # without FILE_WRITE_DATA makes the kernel pick the end-of-file offset as
    # part of the write itself.
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateFileW(
        str(path),
        0x0004,         # FILE_APPEND_DATA
        0x1 | 0x2 | 0x4,  # share read, write, delete
        None,
        4,              # OPEN_ALWAYS
        0x80,           # FILE_ATTRIBUTE_NORMAL
        None)
    if handle is None or handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, os.O_BINARY)
    except OSError:
        kernel32.CloseHandle(handle)
        raise


def _open_when_free(path):
    """_open_append, past a program that has the log open for a moment.

    Windows refuses to open a file that another program reads and does not share. The pauses are
    those of records.py, a third of a second in all; after them the refusal is believed.
    Keep in step with factory_common._past_a_meeting.
    """
    for pause in (0.005, 0.01, 0.02, 0.04, 0.08, 0.16):
        try:
            return _open_append(path)
        except PermissionError:
            time.sleep(pause)
    return _open_append(path)


def _torn(path):
    """True when the file ends in the middle of a line: its writer was stopped, or the disk was full.

    Keep in step with the copy in factory_common.py.
    """
    try:
        with open(path, "rb") as fh:
            if fh.seek(0, os.SEEK_END) == 0:
                return False
            fh.seek(-1, os.SEEK_END)
            return fh.read(1) != b"\n"
    except OSError:
        return False


def append_line(path, line_bytes):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if _torn(path):  # or this line would be glued to the torn one, and both would be lost
        line_bytes = b"\n" + line_bytes
    fd = _open_when_free(path)
    try:
        view = memoryview(line_bytes)
        while view:
            view = view[os.write(fd, view):]
    finally:
        os.close(fd)


def emit(type, summary, *, project="studio", actor="system", ticket=None,
         control=None, status="info", data=None):
    event = {
        "ts": _now(),
        "project": project,
        "actor": actor,
        "type": type,
        "ticket": ticket,
        "control": control,
        "status": status,
        "summary": summary,
        "data": data if data is not None else {},
    }
    line = (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
    append_line(trace_path() if type in TRACE_TYPES else log_path(), line)
    return event


def read_events(path=None):
    return read_log(path)[0]


def in_order(*logs):
    """The events of one or more logs in the order of time. Keep in step with factory_common.in_order.

    A line without a time that can be read has that of the line it stands behind.
    """
    keyed = []
    for events in logs:
        last = ""
        for event in events:
            ts = event.get("ts")
            if isinstance(ts, str) and _TIME.match(ts):
                last = ts
            keyed.append((last, event))
    return [event for _, event in sorted(keyed, key=lambda pair: pair[0])]


def read_log(path=None, tool_calls=True):
    """([event], how many lines hold none), in the order of time: both files, or the one that is named.

    A line that was cut off, or is no JSON object, is passed over. With tool_calls=False so are
    the lines of single tool calls, without parsing them, and with a time (as text, in the form
    of `ts`) those from before it. The hook writes one for each call, so in time they are nearly
    the whole trace, and nothing makes it shorter: a reader that comes back every few seconds
    would get slower and slower.
    """
    files = [Path(path)] if path else list(dict.fromkeys((log_path(), trace_path())))
    logs, lost = [], 0
    for p in files:
        if not p.is_file():
            continue
        events = []
        with open(p, "rb") as f:
            for chunk in f:
                chunk = chunk.strip()
                call = None if tool_calls is True else _TOOL_CALL.match(chunk)
                if not chunk or (call and (not tool_calls or call.group(1) < tool_calls.encode("ascii"))):
                    continue
                try:
                    obj = json.loads(chunk.decode("utf-8-sig"))  # the first line may begin with a byte order mark
                except (ValueError, UnicodeDecodeError, RecursionError):
                    obj = None
                if isinstance(obj, dict):
                    events.append(obj)
                else:
                    lost += 1
        logs.append(events)
    return in_order(*logs), lost


def _data(e):
    d = e.get("data")
    return d if isinstance(d, dict) else {}


def state(events):
    projects = {}
    waiting = {}  # (project, gate) -> entry
    agents = {}
    metrics = {"tickets_done": 0, "checks_pass": 0, "checks_fail": 0,
               "controls_blocked": 0, "bugs_reported": 0, "bugs_fixed": 0}

    def proj(slug):
        if slug not in projects:
            projects[slug] = {
                "tickets": {},
                "gates": {g: "none" for g in GATES},
                "checks": {},
                "open_bugs": 0,
                "last_event": None,
            }
        return projects[slug]

    for e in events:
        t = e.get("type")
        slug = e.get("project") or "studio"
        ts = e.get("ts")
        actor = e.get("actor")
        d = _data(e)
        # "studio" pseudo-project only gets a board entry if it is a real one
        # (i.e. has anything beyond agent/info noise); keep it simple: skip it
        # for project views, but still count metrics and agents.
        is_project = slug != "studio"
        if t == "project.created" and is_project:  # made again under a name that was in use: nothing of the old game counts
            projects.pop(slug, None)
            for key in [k for k in waiting if k[0] == slug]:
                del waiting[key]
            agents = {role: agent for role, agent in agents.items() if agent["project"] != slug}
        p = proj(slug) if is_project else None
        if p is not None:
            p["last_event"] = ts

        if t == "ticket.created" and p is not None and e.get("ticket"):
            p["tickets"][e["ticket"]] = {
                "title": d.get("title") or e.get("summary") or "",
                "stage": "backlog", "actor": actor, "updated": ts}
        elif t == "ticket.moved" and p is not None and e.get("ticket"):
            tk = p["tickets"].setdefault(e["ticket"], {"title": e.get("summary") or ""})
            tk["stage"] = d.get("to") or tk.get("stage", "backlog")
            tk["actor"] = actor
            tk["updated"] = ts
        elif t == "gate.requested" and p is not None:
            g = d.get("gate")
            if g in GATES:
                p["gates"][g] = "waiting"
                waiting[(slug, g)] = {"project": slug, "gate": g, "ts": ts,
                                      "summary": e.get("summary", "")}
        elif t == "gate.decided" and p is not None:
            g = d.get("gate")
            if g in GATES and d.get("decision") in DECISIONS:
                p["gates"][g] = DECISIONS[d["decision"]]
                waiting.pop((slug, g), None)
        elif t == "check.run":
            c = e.get("control")
            if p is not None and c:
                p["checks"][c] = {"status": e.get("status"), "ts": ts,
                                  "summary": e.get("summary", "")}
            if e.get("status") == "pass":
                metrics["checks_pass"] += 1
            elif e.get("status") == "fail":
                metrics["checks_fail"] += 1
        elif t == "control.blocked":
            metrics["controls_blocked"] += 1
        elif t == "bug.reported":
            metrics["bugs_reported"] += 1
            if p is not None:
                p["open_bugs"] += 1
        elif t == "bug.fixed":
            metrics["bugs_fixed"] += 1
            if p is not None:
                p["open_bugs"] = max(0, p["open_bugs"] - 1)
        elif t in ("agent.started", "agent.stopped") and actor:
            agents[actor] = {
                "project": slug, "ticket": e.get("ticket"),
                "status": "working" if t == "agent.started" else "idle",
                "summary": e.get("summary", ""), "ts": ts}

    metrics["tickets_done"] = sum(
        1 for p in projects.values() for tk in p["tickets"].values()
        if tk.get("stage") == "done")
    waiting_list = sorted(waiting.values(), key=lambda w: w["ts"] or "")
    return {
        "projects": projects,
        "waiting_on_human": waiting_list,
        "agents": agents,
        "metrics": metrics,
        "recent": list(reversed(events[-50:])),
    }


def _cli(argv=None):
    import factory_common  # takes `--as` out of the arguments; here, because that module loads this one
    ap = argparse.ArgumentParser(description="Studio event log (C16)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    em = sub.add_parser("emit")
    em.add_argument("--type", required=True)
    em.add_argument("--summary", required=True)
    em.add_argument("--project", default="studio")
    em.add_argument("--actor", default="system")
    em.add_argument("--ticket")
    em.add_argument("--control")
    em.add_argument("--status", default="info")
    em.add_argument("--data", default=None, help="JSON object")
    sub.add_parser("state")
    args = ap.parse_args(argv)
    if args.cmd == "emit":
        if args.type == "project.created":
            print("Only tools/new_game.py writes it. With it a game begins anew: nothing that was approved, asked for or "
                  "checked under the name %r before it counts any more. If the log lacks the line of a game, it can only be "
                  "put in by hand, with a time (ts) before that of the game's other lines, in %s"
                  % (args.project, log_path()), file=sys.stderr)
            return 2
        no_game = args.project in ("", "studio")
        if (args.type == "gate.requested" and (no_game or not SLUG_RE.match(args.project))
                or args.type == "gate.decided" and no_game):
            print("a gate needs --project <slug>, the game's slug in studio.json. %r is not one, so %s"
                  % (args.project, "nobody could decide this gate on the dashboard" if args.type == "gate.requested"
                     else "this would decide no gate"), file=sys.stderr)
            return 2
        data = None
        if args.data:
            try:
                data = json.loads(args.data)
            except ValueError as ex:
                print("invalid --data JSON: %s" % ex, file=sys.stderr)
                return 2
            if not isinstance(data, dict):
                print("--data must be a JSON object", file=sys.stderr)
                return 2
        said = data or {}
        if args.type in ("gate.requested", "gate.decided") and said.get("gate") not in GATES:
            print("--data must name the gate, one of: %s. Nothing would read this event" % ", ".join(GATES), file=sys.stderr)
            return 2
        if args.type == "gate.decided" and said.get("decision") not in list(DECISIONS):
            print("--data must name the decision, one of: %s. Without it the gate would go on waiting" % ", ".join(DECISIONS),
                  file=sys.stderr)
            return 2
        role = factory_common.current_role()
        ev = emit(args.type, args.summary, project=args.project, actor=args.actor if role == "human" else role,
                  ticket=args.ticket, control=args.control, status=args.status,
                  data=data)
        print(json.dumps(ev, ensure_ascii=False))
    else:
        sys.stdout.buffer.write(
            (json.dumps(state(read_events()), indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
