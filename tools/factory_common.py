"""Shared helpers for the factory's own scripts (hooks and tools).

Controls: C16 (event log: emit with a fallback writer), C12 (guards_seen), supports C1, C5, C14, C19, C24.
Principles: P5 (everything leaves evidence), P3 (enforce, don't ask).

emit() uses tools/studio_events.py when it imports and works. If it does not
(missing, broken, or raising), the same JSON line is appended directly, per the
schema in docs/layout.md. emit() never raises: evidence must not break the session.

Who is asking. A builder can be a session of its own, with STUDIO_ROLE set, or an ordinary agent
of any session. A hook sees which agent makes a call: `asker` reads it from what the hook is given.
A studio tool that an agent starts from the shell cannot see it, so hooks/shell_guard.py writes it
into the command: `python tools/ticket.py --as qa/T-0001 move ...`. Importing this module takes
those two words out of sys.argv again and sets STUDIO_ROLE and STUDIO_TICKET, so every tool only has
to import it before it reads its arguments, and goes on asking `current_role`.
"""
import collections
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ACTORS = ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "human", "system")
STATUSES = ("info", "pass", "fail", "blocked", "waiting", "skipped")
ROLE_SHOWN = 40  # characters of a STUDIO_ROLE that names no role repeated in a message

# A game's SimTests are built and run from their own project file alone (C5). MSBuild also takes these files from the
# folders above it: Directory.Build.props, .targets and .rsp, and Directory.Packages.props. The compiler takes
# .editorconfig and .globalconfig from there, which can turn a warning off. They lie outside SimTests/, and any of them
# can swap the tests for others.
_ALONE = ("ImportDirectoryBuildProps=false", "ImportDirectoryBuildTargets=false", "ImportDirectoryPackagesProps=false",
          "DiscoverEditorConfigFiles=false", "DiscoverGlobalAnalyzerConfigFiles=false")
DOTNET_BUILD_ALONE = ("-noAutoResponse",) + tuple("-p:" + p for p in _ALONE)
DOTNET_RUN_ALONE = tuple("--property:" + p for p in _ALONE)  # `dotnet run` has no -noAutoResponse: build first, then run
# The events that go to the trace and not to the log that is kept. Keep in step with studio_events.TRACE_TYPES.
TRACE_TYPES = ("tool.used", "agent.started", "agent.stopped", "check.run", "control.blocked", "budget.exceeded")
_TICKET = r"T-[0-9]{4,}"
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")  # how _now() begins; such texts sort by time
_COPY = re.compile(r"[.]worktrees[\\/]+([A-Za-z0-9._-]+?)-(%s)(?![0-9])" % _TICKET)  # a ticket's copy, in a path or a command
# shutil.which on Windows looks in the folder a tool is started from before it looks on PATH, unless this is set (Python
# 3.12 and later): a dotnet.cmd left in a game's folder would answer for dotnet, and say that every test passed.
os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"


def build_folder():
    """A new folder to build a game's SimTests in (dotnet's --artifacts-path), removed when this program ends.

    MSBuild compiles again only what is newer than the last build. The build that lies in SimTests/ may have been
    made by hand, with such a file or with warnings let through, or before an older file was put back.
    """
    import atexit, shutil, tempfile  # noqa: E401  here: every hook loads this file, and none of them builds
    folder = tempfile.mkdtemp(prefix="simtests-")
    atexit.register(shutil.rmtree, folder, True)
    return folder


def studio_root():
    """STUDIO_ROOT, else nearest dir above cwd with studio.json, else this repo."""
    env = os.environ.get("STUDIO_ROOT")
    if env:
        return Path(env).resolve()
    try:
        cur = Path.cwd().resolve()
        for d in [cur] + list(cur.parents):
            if (d / "studio.json").is_file():
                return d
    except OSError:
        pass
    return TOOLS_DIR.parent


def events_path():
    """The log of what was decided and done, kept in git."""
    env = os.environ.get("STUDIO_EVENTS")
    if env:
        return Path(env)
    return studio_root() / "log" / "events.jsonl"


def trace_path():
    """The log of what can be measured again: tool calls, checks, blocks, who is at work. Not kept in git.

    With STUDIO_EVENTS set and STUDIO_TRACE not, both are that one file.
    """
    env = os.environ.get("STUDIO_TRACE") or os.environ.get("STUDIO_EVENTS")
    if env:
        return Path(env)
    return studio_root() / ".studio" / "trace.jsonl"


def load_studio_json():
    """studio.json as a dict; {} when it is missing, unreadable, not JSON or not an object."""
    try:  # new_game.py replaces the file, and a look that meets that instant must not take it for an empty studio
        studio = json.loads(_past_a_meeting(lambda: (studio_root() / "studio.json").read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, RecursionError):
        return {}
    return studio if isinstance(studio, dict) else {}


def find_game_root(path):
    """Nearest ancestor (or self) of path containing game.json, else None."""
    try:
        p = Path(path).resolve()
    except (OSError, ValueError, TypeError):  # TypeError: path is not a string or a Path
        return None
    for d in [p] + list(p.parents):
        if (d / "game.json").is_file():
            return d
    return None


def game_slug(game_dir):
    """The slug stated in game_dir/game.json, or None. Never raises.

    None for a file that is missing, unreadable, not JSON, nested too deep to parse, not a
    JSON object, or whose slug is not a non-empty string. The builder may write game.json,
    and the hooks call this, so nothing in that file may be able to stop a hook (C3, C5,
    C14, C24).
    """
    try:
        game = json.loads((Path(game_dir) / "game.json").read_text(encoding="utf-8-sig"))  # as C7 reads it
    except (OSError, ValueError, RecursionError):
        return None
    slug = game.get("slug") if isinstance(game, dict) else None
    return slug if isinstance(slug, str) and slug else None


def project_slug(path=None):
    """Project slug: env STUDIO_PROJECT, else nearest game.json slug above path, else 'studio'.

    Never raises on anything game.json holds: see game_slug.
    """
    env = os.environ.get("STUDIO_PROJECT")
    if env:
        return env
    for candidate in (path, os.getcwd()):
        if not candidate:
            continue
        root = find_game_root(candidate)
        if root:
            slug = game_slug(root)
            if slug:
                return slug
    return "studio"


def _role_as_set():
    """(STUDIO_ROLE as it is set, the same trimmed and in lower case). ("", "") when it is not set."""
    raw = os.environ.get("STUDIO_ROLE") or ""
    return raw, raw.strip().lower()  # "Builder " is still the builder


def current_role():
    """The role this session runs as: one of ACTORS.

    STUDIO_ROLE that is not set, or is empty once trimmed, is the human at the keyboard. One
    that is set and names no role ("bulder", "tech lead") is the builder, the role with the
    fewest rights: a misspelt role must never lift a rule (P3). `unknown_role` gives what was
    written.
    """
    role = _role_as_set()[1]
    if not role:
        return "human"
    return role if role in ACTORS else "builder"


def unknown_role():
    """STUDIO_ROLE as it is set when it names no role (current_role then says builder), else None."""
    raw, role = _role_as_set()
    return raw if role and role not in ACTORS else None


def _take_as():
    """Take `--as <role>` or `--as <role>/T-0001` out of sys.argv and into the environment.

    Only as the first argument, where the hook writes it. A role that is not known is the builder, as everywhere. It can
    make a session stricter and never the reverse: a session that is the builder's stays that.
    """
    if len(sys.argv) < 3 or sys.argv[1] != "--as":
        return
    role, _, ticket = sys.argv[2].partition("/")
    del sys.argv[1:3]
    if current_role() != "builder":
        os.environ["STUDIO_ROLE"] = role.strip() or "builder"
    if re.fullmatch(_TICKET, ticket) and not os.environ.get("STUDIO_TICKET"):
        os.environ["STUDIO_TICKET"] = ticket


Asker = collections.namedtuple("Asker", "role ticket project agent_id agent_type session_id")


def copy_of(*texts):
    """(slug, ticket) of the first ticket's copy named in one of the texts (a path, a command), else (None, None)."""
    for text in texts:
        found = _COPY.search(text) if isinstance(text, str) else None
        if found:
            return found.group(1), found.group(2)
    return None, None


def asker(payload):
    """Who makes the call that a hook is told about: an Asker. Never raises.

    role: STUDIO_ROLE, or what kind of agent it is (agent_type), whichever is stricter: when either says builder it is the
    builder. An agent that is none of the studio's is held to the builder's rules in a ticket's copy, and is "system"
    elsewhere: it is not the person. The conversation itself, with no STUDIO_ROLE, is the human.
    ticket: STUDIO_TICKET, else the copy of a ticket that the call names or runs in, else the ticket this agent worked
    on last (the trace knows it). project: the game's slug, as project_slug gives it, or from the name of that copy.
    """
    payload = payload if isinstance(payload, dict) else {}
    tool_input = payload.get("tool_input")
    tool_input = tool_input if isinstance(tool_input, dict) else {}

    def text(value):
        return value if isinstance(value, str) and value else None
    agent_id, agent_type = text(payload.get("agent_id")), text(payload.get("agent_type"))
    target = text(tool_input.get("file_path")) or text(tool_input.get("notebook_path"))
    cwd = text(payload.get("cwd"))
    slug, in_copy = copy_of(target, text(tool_input.get("command")), cwd)
    ticket = os.environ.get("STUDIO_TICKET") or in_copy
    if not ticket and agent_id:
        slug, ticket = _last_ticket(agent_id)
    role = current_role()
    if role != "builder" and (agent_id or agent_type):
        kind = (agent_type or "").rsplit(":", 1)[-1].strip().lower()  # an agent of a plugin is called plugin:name
        if kind in ACTORS and kind not in ("human", "system"):
            role = kind
        elif in_copy:
            role = "builder"
        elif role == "human":
            role = "system"
    project = os.environ.get("STUDIO_PROJECT") or slug or project_slug(target or cwd)
    return Asker(role, ticket, project, agent_id, agent_type, text(payload.get("session_id")))


def _last_ticket(agent_id):
    """(project, ticket) of the last call of this agent that had a ticket, else (None, None)."""
    for event in reversed(_read(trace_path())):
        data = event.get("data")
        if isinstance(data, dict) and data.get("agent_id") == agent_id and isinstance(event.get("ticket"), str):
            project = event.get("project")
            return (project if isinstance(project, str) and project != "studio" else None), event["ticket"]
    return None, None


def note_guards(session_id):
    """Leave a mark that the guards run in this session (hooks/shell_guard.py calls it before every command)."""
    if isinstance(session_id, str) and re.fullmatch(r"[A-Za-z0-9-]{1,100}", session_id):
        mark = trace_path().parent / "sessions" / session_id
        if not mark.exists():
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.touch()


def guards_seen():
    """None when this program may rely on the guards, else a sentence that says why not (C12).

    Outside Claude Code nobody needs them: the person works alone. Inside, the hooks of this very session must have left
    their mark. They do not run when Claude Code was started in another folder, or in the cloud with more than one repository.
    """
    if not os.environ.get("CLAUDECODE"):
        return None
    session = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if re.fullmatch(r"[A-Za-z0-9-]{1,100}", session) and (trace_path().parent / "sessions" / session).exists():
        return None
    return ("the studio's guards do not run in this session, so nothing would keep a builder away from the tests. Start "
            "Claude Code in the studio's own folder (%s); in the cloud, start a session with this one repository and add no "
            "other" % studio_root())


def role_note():
    """What a builder refusal adds when STUDIO_ROLE is set and names no role; "" otherwise.

    It starts with a space, to go straight after the refusal: " STUDIO_ROLE is set to
    'tech_lead', which names no role, so this session is held to the builder's rules. Known
    roles: ...". The value is shown as Python writes it (quotes, escapes, ASCII only) and cut
    to ROLE_SHOWN characters. hooks/protect_tests.py has its own copy; keep the two in step.
    """
    raw = unknown_role()
    if raw is None:
        return ""
    return (" STUDIO_ROLE is set to %s, which names no role, so this session is held to the builder's rules. "
            "Known roles: %s." % (ascii(raw[:ROLE_SHOWN]), ", ".join(ACTORS)))


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def emit(type, summary, *, project="studio", actor="system", ticket=None,
         control=None, status="info", data=None):
    """Append one event. Never raises. Returns the event dict.

    An event with status "blocked" written while STUDIO_ROLE names no role carries that
    value as data.studio_role: the actor is then the builder the session was held to, and
    the log still shows what was written.
    """
    if status == "blocked":
        try:
            raw = unknown_role()
            if raw is not None:
                data = dict(data or {}, studio_role=raw)
        except Exception:
            pass
    event = {"ts": _now(), "project": project, "actor": actor, "type": type,
             "ticket": ticket, "control": control, "status": status,
             "summary": summary, "data": data or {}}
    try:
        if str(TOOLS_DIR) not in sys.path:
            sys.path.insert(0, str(TOOLS_DIR))
        import studio_events  # owner: B
        return studio_events.emit(type, summary, project=project, actor=actor,
                                  ticket=ticket, control=control, status=status, data=data)
    except Exception:
        pass
    try:
        path = trace_path() if type in TRACE_TYPES else events_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _append_line(path, (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8"))
    except Exception:
        pass
    return event


def _open_append(path):
    """Open path (creating it) and return an fd whose writes the OS appends atomically.

    Copy of studio_events._open_append, kept here so the fallback writer works
    when that module does not import. Keep the two in step.
    """
    if os.name != "nt":
        return os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    # Windows: O_APPEND (and open(path, "a")) is "seek to end, then write" in
    # the C runtime, which loses lines when processes race. FILE_APPEND_DATA
    # without FILE_WRITE_DATA makes the kernel append atomically.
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


def _past_a_meeting(action):
    """Run action(); while another program has the file for a moment, run it again. Copy of
    records._past_a_meeting, kept here so that a fault in records.py stops no hook. Keep the two in step.
    """
    for pause in (0.005, 0.01, 0.02, 0.04, 0.08, 0.16):
        try:
            return action()
        except PermissionError:
            time.sleep(pause)
    return action()


def _torn(path):
    """True when the file ends in the middle of a line. Copy of studio_events._torn; keep the two in step."""
    try:
        with open(path, "rb") as fh:
            if fh.seek(0, os.SEEK_END) == 0:
                return False
            fh.seek(-1, os.SEEK_END)
            return fh.read(1) != b"\n"
    except OSError:
        return False


def _append_line(path, line_bytes):
    if _torn(path):  # or this line would be glued to the torn one, and both would be lost
        line_bytes = b"\n" + line_bytes
    fd = _past_a_meeting(lambda: _open_append(path))
    try:
        view = memoryview(line_bytes)
        while view:
            view = view[os.write(fd, view):]
    finally:
        os.close(fd)


def _read(path):
    """The events of one file. A line that is not JSON is passed over, and so is one with bytes that are not UTF-8 (a line
    torn by two writers): errors="replace" lets every other line still be read."""
    out = []
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(obj, dict):
                    out.append(obj)
    except OSError:
        pass
    return out


def _with_time(events):
    """[(time, event)]. A line without a time that can be read has that of the line it stands behind."""
    keyed, last = [], ""
    for event in events:
        ts = event.get("ts")
        if isinstance(ts, str) and _TIME.match(ts):
            last = ts
        keyed.append((last, event))
    return keyed


def in_order(*logs):
    """The events of one or more logs in the order of time. Keep in step with studio_events.in_order.

    The two files are written side by side. And two machines may have written to the kept one at the same time: git then
    puts one's lines behind the other's.
    """
    keyed = [pair for events in logs for pair in _with_time(events)]
    return [event for _, event in sorted(keyed, key=lambda pair: pair[0])]


def read_events_raw():
    """Every event of both logs, in the order of time (used by the hooks without depending on studio_events)."""
    kept, trace = events_path(), trace_path()
    return in_order(_read(kept)) if kept == trace else in_order(_read(kept), _read(trace))


_take_as()
