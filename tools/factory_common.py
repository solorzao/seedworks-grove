"""Shared helpers for the factory's own scripts (hooks and tools).

Controls: C16 (event log: the one place that writes and reads its files), C12 (guards_seen, the ticket an agent keeps),
C19 (not_the_person), supports C1, C5, C14, C24, C25, C27, C28.
Principles: P5 (everything leaves evidence), P3 (enforce, don't ask), P6 (the person decides).

The files of the event log are written and read here and nowhere else (write_event, read_log), so no two programs can
disagree about what stands in them, and a hook needs no other file of the tools. tools/studio_events.py says what lies
where, and is what everybody else goes through. emit() never raises: evidence must not break the session. Whoever has
to know whether the line was written asks not_written().

Who is asking. A builder can be a session of its own, with STUDIO_ROLE set, or an ordinary agent
of any session. A hook sees which agent makes a call: `asker` reads it from what the hook is given.
A studio tool that an agent starts from the shell cannot see it, so hooks/shell_guard.py writes it
into the command: `python tools/ticket.py --as qa/T-0001 move ...`. Importing this module takes
those two words out of sys.argv again and sets STUDIO_ROLE and STUDIO_TICKET, so every tool only has
to import it before it reads its arguments, and goes on asking `current_role`.

An agent keeps its ticket. The first thing that it has done for one is written down in .studio/agents/<its id>, once, and
holds for as long as the agent lives (see `asker`). A look into another ticket's copy changes nothing about it, nor does a
call that was refused or that failed.
"""
import collections
import datetime
import errno
import io
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

if sys.version_info < (3, 11):  # every tool and every hook comes by here. An older one goes wrong later, with words that lead nowhere
    sys.exit("The studio needs Python 3.11 or newer, and the word python starts %d.%d here (%s). `python tools/setup_computer.py` says "
             "how to get it." % (sys.version_info[:2] + (sys.executable,)))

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
# The events that go to the trace and not to the log that is kept.
TRACE_TYPES = ("tool.used", "agent.started", "agent.stopped", "check.run", "control.blocked")
_TICKET = r"T-[0-9]{4,}"
# A ticket's copy, in a path or in a command. Windows does not mind capitals; elsewhere that can only hold somebody to
# more rules.
_COPY = re.compile(r"[.]worktrees[\\/]+([A-Za-z0-9._-]+?)-(%s)(?![\w-])" % _TICKET, re.I)
_TIME = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?"  # _now() without its Z. Such texts sort by time
_TIME_OF = re.compile(_TIME)
_TIME_OF_LINE = re.compile((r'\{\s*"ts"\s*:\s*"(%s)' % _TIME).encode("ascii"))
# How emit() begins the line of a tool call. A quote inside a value has a backslash before it, so no other line
# begins like this.
_TOOL_CALL = re.compile(rb'\{"ts": "([^"]*)", "project": "[^"]*", "actor": "[^"]*", "type": "tool\.used"')
_TRACE_END = 256 * 1024  # bytes at the end of the trace in which its latest time is looked for
_MARK_HOLDS = 10 * 60  # seconds that a mark of the guards is believed (guards_seen)
# What the agents of other makers set for the commands that they run: OpenAI's Codex, Cursor, Google's Gemini CLI and Antigravity,
# GitHub's Copilot, OpenCode, Augment. The last one several set, Claude Code too, but that is known by CLAUDECODE.
OTHER_AGENTS = ("CODEX_THREAD_ID", "CODEX_CI", "CURSOR_AGENT", "GEMINI_CLI", "ANTIGRAVITY_AGENT", "COPILOT_CLI", "COPILOT_AGENT_SESSION_ID",
                "OPENCODE", "AUGMENT_AGENT", "AI_AGENT")


class _Pipe(io.FileIO):
    """A pipe whose reader may stop reading, as `head` does: the tool ends its work all the same, and nobody hears the rest."""

    def write(self, data):
        try:
            return super().write(data)
        except OSError as e:
            if e.errno not in (errno.EPIPE, errno.EINVAL):  # the second is what Windows says
                raise
            return memoryview(data).nbytes


# What a tool of the studio prints is read as UTF-8, by Claude Code and by the dashboard. Windows' Python writes the code page
# of the computer into a pipe, and ended a tool with an error over a sign that it lacks, after its work was done. Each line goes
# out at once: a tool says where it keeps what it is about to delete, and that has to be read also when it is killed then.
for _name in ("stdout", "stderr"):
    _stream = getattr(sys, _name)
    try:
        if stat.S_ISFIFO(os.fstat(_stream.fileno()).st_mode):
            _stream.flush()
            _stream = io.TextIOWrapper(io.BufferedWriter(_Pipe(_stream.fileno(), "w", closefd=False)))
            setattr(sys, _name, _stream)
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace", line_buffering=True)
    except (AttributeError, ValueError, OSError):  # a stream of another kind, as in a test, or none at all
        pass
# Windows looks for a program in the folder a tool is started from before it looks on PATH, unless this is set: a dotnet.cmd
# left in a game's folder would answer for dotnet, and say that every test passed.
os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"


def _which(cmd, mode=os.F_OK | os.X_OK, path=None):
    """shutil.which for Windows, as Python 3.12 has it: with the line above it looks on PATH and nowhere else."""
    if not isinstance(cmd, str) or os.path.dirname(cmd):  # no name but a path
        return _which_of_python(cmd, mode, path)
    endings = [e for e in (os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(";") if e]
    if os.path.splitext(cmd)[1].lower() in [e.lower() for e in endings]:
        endings = [""]
    for folder in (os.environ.get("PATH", "") if path is None else path).split(os.pathsep):
        for ending in endings if os.path.isabs(folder) else ():
            found = os.path.join(folder, cmd + ending)
            if os.path.isfile(found) and os.access(found, mode):
                return found
    return None


if os.name == "nt" and sys.version_info < (3, 12):  # Python 3.11 does not know that line. All tools ask shutil.which
    import shutil
    _which_of_python, shutil.which = shutil.which, _which


def build_folder(prefix="simtests-"):
    """A new folder to build a game's SimTests in (dotnet's --artifacts-path), removed when this program ends. One that was killed leaves
    its own behind: the next one takes that away when it is a day old and no program holds its lock any more.

    MSBuild compiles again only what is newer than the last build. The build that lies in SimTests/ may have been
    made by hand, with such a file or with warnings let through, or before an older file was put back.
    """
    import atexit, contextlib, records, shutil, tempfile, time  # noqa: E401  here: every hook loads this file, and none of them builds
    for left in Path(tempfile.gettempdir()).glob(prefix + "*"):
        with contextlib.suppress(OSError):  # records.Busy: somebody is at work in it
            if left.is_dir() and not left.is_symlink() and time.time() - left.stat().st_mtime > 24 * 3600:
                with records.locked(left, 0):
                    shutil.rmtree(left, ignore_errors=True)
    folder = tempfile.mkdtemp(prefix=prefix)
    lock = records.locked(Path(folder))
    with contextlib.suppress(OSError):  # without it the folder only looks forsaken after a day
        lock.__enter__()
        atexit.register(lock.__exit__, None, None, None)
    atexit.register(shutil.rmtree, folder, True)  # before the lock is let go: what is registered last runs first
    return folder


def _is_file(path):
    """Path.is_file, and False for one that may not be looked at."""
    try:
        return path.is_file()
    except (OSError, ValueError):
        return False


def studio_root(start=None):
    """STUDIO_ROOT, else nearest dir above `start`, or above cwd, with studio.json, else this repo."""
    env = os.environ.get("STUDIO_ROOT")
    if env:
        return Path(env).resolve()
    try:
        cur = Path(start or Path.cwd()).resolve()
    except OSError:  # that folder was taken away meanwhile
        return TOOLS_DIR.parent
    return next((d for d in [cur] + list(cur.parents) if _is_file(d / "studio.json")), TOOLS_DIR.parent)


def _main_folder(root):
    """The studio's own folder, also for a second working folder of Claude Code's that lies in it: <studio>/.claude/worktrees/<name>."""
    while [d.name.lower() for d in (root.parent, root.parent.parent)] == ["worktrees", ".claude"] and _is_file(
            root.parent.parent.parent / "studio.json"):
        root = root.parent.parent.parent
    return root


def _dot_studio(root=None):
    """The folder .studio/ for what is not kept in git: the trace, the second copy of the kept log, marks, agents.

    A second working folder of Claude Code's has none of its own. The program deletes such a folder when its agent is done, and
    what was measured there belongs to the studio.
    """
    return _main_folder(root or studio_root()) / ".studio"


def second_folder(cwd=None):
    """None, or what is wrong when somebody makes a game in a second working folder of Claude Code's, and what helps, to stand
    behind a colon (C12). The app works in one when its switch Worktree is on."""
    here = studio_root(cwd)
    main = _main_folder(here)
    return None if main == here else (
        "this is a second working folder of Claude Code's, %s . What is made here does not arrive in the studio's own folder, and a game "
        "that was made there may be missing here. Go on in a new session in %s , in the app with Worktree off" % (here, main))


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
    return _dot_studio() / "trace.jsonl"


def godot_note():
    """The file that says where Godot is on this computer: .studio/godot.txt in the studio's main folder.

    A ticket's copy and a second working folder of Claude Code's lie inside the main folder, with tools of their own. There
    .git is a file, and in the main folder it is a folder.
    """
    main = next((f for f in TOOLS_DIR.parents if (f / ".git").is_dir() and _is_file(f / "studio.json")), TOOLS_DIR.parent)
    return main / ".studio" / "godot.txt"


def on_its_own(words, said, waited_for=False):
    """Start one of the studio's programs, and wait for nothing: what it prints lies in the file `said`. Nobody who asks for it is asked to stay.
    It steps back behind all else, because the next piece is being built meanwhile. Not when it is waited_for: then the person sits before an empty place."""
    import subprocess  # here: the hooks need none of it
    env = {name: value for name, value in os.environ.items() if name not in ("CLAUDECODE", "STUDIO_GOES_ON", *OTHER_AGENTS)}
    with open(said, "wb") as out:
        how = {"cwd": str(studio_root()), "env": {**env, "PYTHONIOENCODING": "utf-8"}, "stdin": subprocess.DEVNULL, "stdout": out, "stderr": out,
               "start_new_session": os.name != "nt"}
        quiet = ("CREATE_NO_WINDOW",) if waited_for else ("CREATE_NO_WINDOW", "BELOW_NORMAL_PRIORITY_CLASS")
        cmd, quiet = [sys.executable, *map(str, words)], sum(getattr(subprocess, name, 0) for name in quiet)
        try:  # as in tools/goes_on.py: what the shell started may end with the shell
            its = subprocess.Popen(cmd, creationflags=quiet | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), **how)
        except PermissionError:
            its = subprocess.Popen(cmd, creationflags=quiet, **how)
    if hasattr(os, "PRIO_PROCESS") and not waited_for:  # not on Windows
        try:
            os.setpriority(os.PRIO_PROCESS, its.pid, 10)
        except OSError:
            pass


def godot_bin():
    """The path of Godot's .NET build on this computer, or None: what GODOT_BIN names, else what tools/setup_computer.py has
    written down, or tools/cloud_setup.sh in the cloud. GODOT_BIN=none is a computer without Godot, whatever is written down."""
    named = os.environ.get("GODOT_BIN")
    if named:
        return None if named == "none" else named
    for note in (godot_note(), Path("/opt/godot/godot.txt")):
        try:
            written = note.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            continue
        if written:
            return str(note.parent / written)  # a whole path stays what it is
    return None


def _one_file(a, b):
    """True when two paths name the same file, however they are written, also when it is not there yet."""
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def log_files():
    """(kept log, its second copy or None, trace or None): the files of the event log, each once.

    The second copy, .studio/kept.jsonl, belongs to the studio's own log/events.jsonl, whether STUDIO_EVENTS names that
    file or nothing does. Another file has none. The trace is None when it is the same file as the kept log.
    """
    kept, trace = events_path(), trace_path()
    copy = _dot_studio() / "kept.jsonl" if _one_file(kept, studio_root() / "log" / "events.jsonl") else None
    return kept, copy, None if _one_file(kept, trace) else trace


def typed(path, start=None):
    """A path as a command takes it that runs in `start`, the working folder when nothing is said."""
    try:
        text = Path(path).relative_to(Path(start or ".").resolve()).as_posix()
    except (OSError, ValueError):
        text = Path(path).as_posix()
    return _quoted(text)


def _quoted(text):
    """Between double quotes bash and PowerShell put something else for $ and `, and bash also for !."""
    if text[:1] in ("-", ":"):  # an option for every command, and a pattern for git
        text = "./" + text
    if re.fullmatch(r"[A-Za-z0-9_./:-]+", text):
        return text
    if not re.search(r"[$`!\"]", text):
        return '"%s"' % text
    if os.name == "nt":
        return "'%s'" % text.replace("'", "''")
    import shlex  # no hook needs it
    return shlex.quote(text)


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
    except (OSError, ValueError, TypeError, RuntimeError):  # TypeError: path is not a string or a Path; RuntimeError: a loop
        return None
    return next((d for d in [p] + list(p.parents) if _is_file(d / "game.json")), None)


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
    env = (os.environ.get("STUDIO_PROJECT") or "").strip()  # Windows' `set X=y && ...` leaves a blank behind it
    if env:
        return env
    for candidate in (path, "."):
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


def _as_ticket(text):
    """A ticket's id as it is written in a file's name ("T-0001"), else None. " t-0001" is one too."""
    text = text.strip().upper() if isinstance(text, str) else ""
    return text if re.fullmatch(_TICKET, text) else None


def _take_as():
    """Take `--as <role>` or `--as <role>/T-0001` out of sys.argv and into the environment.

    Only as the first argument, where the hook writes it. A role that is not known is the builder, as everywhere. It can
    make a session stricter and never the reverse: only the person's own session takes the role that it names. A session
    that has a role keeps it, unless this says builder.
    """
    ticket = _as_ticket(os.environ.get("STUDIO_TICKET"))
    if len(sys.argv) > 2 and sys.argv[1] == "--as":
        role, _, named = sys.argv[2].partition("/")
        del sys.argv[1:3]
        role = role.strip().lower()
        if current_role() == "human" or role == "builder" or role not in ACTORS:
            os.environ["STUDIO_ROLE"] = role or "builder"
        ticket = ticket or _as_ticket(named)
    if ticket:  # as it has to be written: Windows' `set STUDIO_TICKET=T-0001 && ...` leaves a blank behind it
        os.environ["STUDIO_TICKET"] = ticket


Asker = collections.namedtuple("Asker", "role ticket project agent_id agent_type session_id")


def copy_of(*texts):
    """(slug, ticket) of the first ticket's copy named in one of the texts (a path, a command), else (None, None)."""
    for text in texts:
        found = _COPY.search(text) if isinstance(text, str) else None
        if found:
            return found.group(1), found.group(2).upper()
    return None, None


def own_game(folder):
    """The game's own folder, for one that lies in a ticket's copy; else None, also when it is not to be found.

    The copy lies beside the game: games/.worktrees/pong-T-0001/games/pong is that of games/pong.
    """
    folder = Path(folder).resolve()
    slug, ticket = copy_of(str(folder))
    if not ticket:
        return None
    games = load_studio_json().get("projects")
    games = [studio_root() / p["path"] for p in (games if isinstance(games, list) else ())
             if isinstance(p, dict) and isinstance(p.get("path"), str)]
    beside = Path(str(folder)[:str(folder).lower().rindex(".worktrees")])
    return next((g for g in games + [beside / slug, beside / folder.name] if (game_slug(g) or "").lower() == slug.lower()), None)


def asker(payload):
    """Who makes the call that a hook is told about: an Asker. Never raises.

    role: STUDIO_ROLE, or what kind of agent it is (agent_type), whichever is stricter: when either says builder it is the
    builder. An agent that is none of the studio's is the builder in every call once it keeps a ticket, and before that in a
    call that is at work in a ticket's copy; else it is "system": it is not the person. Without an agent_id it is the
    conversation itself, which has an agent_type too when it was begun with `claude --agent <name>`: the name of a role
    counts as that role. With any other name, and with no STUDIO_ROLE, it is the human.

    ticket: STUDIO_TICKET, else the one that this agent keeps, else the one that this call has to do with (_calls_for).
    An agent keeps the first ticket for which it has done something: it wrote in the ticket's copy, or it ran
    tools/ticket.py or tools/worktree.py for it. That is written down once, in .studio/agents/<agent_id>, and holds for as
    long as the agent lives. Only a call that went through counts (PostToolUse: hooks/emit_event.py asks then): a slip that
    a guard refused, or a command that failed over a mistyped number, would shut the agent out of its own copy for good.

    project: STUDIO_PROJECT, else the game of that ticket, else the one that the command names, else what project_slug says.

    hooks/shell_guard.py reads what a shell command does and adds it to the payload: "writes", a list of files, which count like
    the file that an edit tool names, and "tickets", a list of (game's folder, ticket) for which it runs one of the two tools.
    """
    payload = payload if isinstance(payload, dict) else {}
    agent_id, agent_type, cwd = (_text(payload.get(key)) for key in ("agent_id", "agent_type", "cwd"))
    kind = (agent_type or "").rsplit(":", 1)[-1].strip().lower()  # an agent of a plugin is called plugin:name
    kind = kind if kind in ACTORS and kind not in ("human", "system") else None
    path, calls = _calls_for(payload, kind)
    kept = _ticket_kept(agent_id)
    role = current_role()
    if role != "builder" and kind:
        role = kind
    elif role != "builder" and agent_id:
        if kept or any(call.at_work for call in calls):
            role = "builder"
        elif role == "human":
            role = "system"
    if agent_id and not kept and payload.get("hook_event_name") == "PostToolUse":
        kept = next((_keep_ticket(agent_id, role, call) for call in calls if call.keep), None)
    if kept:
        calls.insert(0, _Call(kept["project"], kept["ticket"], True, True))
    ticket = _as_ticket(os.environ.get("STUDIO_TICKET")) or (calls[0].ticket if calls else None)
    game = next((_as_listed(call.project) for call in calls if call.project and call.ticket == ticket), None)
    named = None if ticket else _game_named(_dict(payload.get("tool_input")).get("command"))
    project = (os.environ.get("STUDIO_PROJECT") or "").strip() or game or named or project_slug(path or cwd)
    return Asker(role, ticket, project, agent_id, agent_type, _text(payload.get("session_id")))


def _text(value):
    return value if isinstance(value, str) and value else None


def _dict(value):
    return value if isinstance(value, dict) else {}


def _game_named(command):
    """The slug of the one game of studio.json whose folder a command names, else None.

    An agent's commands run in the studio's folder, and it reads with `cat games/pong/docs/design.md`. While it has no ticket
    nothing else says which game it is at work on: the page said "ask for the plan" while the tech lead was writing it.
    """
    projects, found = load_studio_json().get("projects") if _text(command) else None, set()
    for game in projects if isinstance(projects, list) else ():
        folder, slug = (_text(_dict(game).get(key)) for key in ("path", "slug"))
        folder = re.escape((folder or "").replace("\\", "/").rstrip("/"))
        if slug and folder and re.search(r"(?<![\w.-])%s(?![\w.-])" % folder, command.replace("\\", "/"), re.I):
            found.add(slug)
    return found.pop() if len(found) == 1 else None


# A ticket that a call has to do with. keep: the agent that makes the call keeps it, once the call has gone through.
# at_work: the call may change something there, so an agent that is none of the studio's is held to the builder's rules.
_Call = collections.namedtuple("_Call", "project ticket keep at_work")
_EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")  # the tools that write the file they name
_PLANNERS = ("designer", "tech-lead", "producer")  # they look after many tickets: a command for one binds them to none


def _calls_for(payload, kind):
    """(the path that the call names or None, [_Call]): the tickets it has to do with, the one that says most first.

    1. The copy in which it writes a file. 2. The ticket for which it runs tools/ticket.py or tools/worktree.py. 3. The copy
    that it names in any other way: it reads there, or its command speaks of it. 4. The folder it runs in: that says least,
    for an agent begins in the folder of whoever started it.
    """
    tool_input = payload.get("tool_input")
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    path = next(filter(None, (_text(tool_input.get(key)) for key in ("file_path", "notebook_path", "path"))), None)
    command, cwd = _text(tool_input.get("command")), _text(payload.get("cwd"))
    writes = [path] if path and payload.get("tool_name") in _EDITS else payload.get("writes")
    known = isinstance(writes, list)  # else a command may write anywhere
    calls = []

    def add(project, ticket, keep=False, at_work=bool(command) and not known):
        if ticket:
            calls.append(_Call(project, ticket, keep, at_work))
    for one in writes if known else ():
        project, ticket, there = _copy_at(one, cwd)
        add(project, ticket, there, True)
    for game, ticket in payload.get("tickets") or ():
        there = _is_file(Path(game) / "tickets" / (ticket + ".md"))
        add(_copy_at(game, None)[0] or game_slug(game), ticket, there and kind not in _PLANNERS, True)
    if command:  # it may write the path in two pieces: cd games/.worktrees && git -C pong-T-0001 commit
        name = ".worktrees" in command.lower() and re.search(r"(?<![\w.-])[\w.-]{1,64}-%s(?![\w-])" % _TICKET, command, re.I)
        add(*copy_of(command, name and ".worktrees/" + name.group()))
    if path:
        add(*_copy_at(path, cwd)[:2])
    add(*copy_of(cwd))
    return path, calls


def _copy_at(path, folder):
    """(slug, ticket, whether that copy is there) of the copy in which a file really lies, else (None, None, False)."""
    try:
        real = os.path.realpath(os.path.join(folder or "", path))
        found = _COPY.search(real)
        return (found.group(1), found.group(2).upper(), os.path.isdir(real[:found.end()])) if found else (None, None, False)
    except (OSError, ValueError, TypeError):  # the folder is gone; half a character or a null one in the path; no path at all
        return copy_of(path) + (False,)


def _as_listed(slug):
    """A game's slug as studio.json has it. On Windows a path to its copy can be written in other letters."""
    projects = load_studio_json().get("projects")
    slugs = [p.get("slug") for p in projects if isinstance(p, dict)] if isinstance(projects, list) else []
    return slug if slug in slugs else next((s for s in slugs if isinstance(s, str) and s.lower() == slug.lower()), slug)


def _agent_file(agent_id):
    """Where the ticket of an agent is written down, or None for an id that could not be the name of a file."""
    if isinstance(agent_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", agent_id):
        return trace_path().parent / "agents" / agent_id
    return None


def _ticket_kept(agent_id):
    """{"role", "ticket", "project"} as it is written down for this agent, else None."""
    path = _agent_file(agent_id)
    for pause in (0, 0.005, 0.01, 0.02, 0.04) if path else ():  # another hook may be writing it at this moment
        time.sleep(pause)
        try:
            kept = json.loads(path.read_bytes())
        except FileNotFoundError:
            return None
        except (OSError, ValueError, RecursionError):
            continue
        if isinstance(kept, dict) and _as_ticket(kept.get("ticket")):
            return dict(kept, ticket=_as_ticket(kept["ticket"]), project=_text(kept.get("project")))
    return None


def _keep_ticket(agent_id, role, call):
    """Write down that this agent works on the ticket of this call, and give back what stands there then: an agent can make
    several calls at once, and the first of them wins. When nothing can be written, it holds for this call."""
    path, kept = _agent_file(agent_id), {"role": role, "ticket": call.ticket, "project": call.project}
    if path is None:
        return kept
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(path, "xb")
    except FileExistsError:
        return _ticket_kept(agent_id) or kept
    except OSError:
        return kept
    try:
        with fh:
            fh.write(json.dumps(kept).encode("ascii"))
    except OSError:  # a full disk: half of it would say nothing for as long as the agent lives
        try:
            path.unlink()
        except OSError:
            pass
    return kept


def _mark(session):
    """The file whose time says when the guards last ran in a session, or None for a name that cannot be one."""
    if isinstance(session, str) and re.fullmatch(r"[A-Za-z0-9-]{1,100}", session):
        return trace_path().parent / "sessions" / session
    return None


def note_guards(session_id):
    """Leave a mark that the guards run in this session, or renew it: hooks/shell_guard.py calls this before every command.

    Never raises: the command is to be judged all the same. Returns None, or why there is no mark.
    """
    mark = _mark(session_id)
    if mark is None:
        return "the hook was given no session id"
    try:
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.touch()
    except OSError as e:
        return "%s: %s" % (mark, e.strerror or e)
    return None


def _not_writable(folder):
    """Why no file can be made in a folder, else None. It tries it with a file of its own, which it takes away again."""
    probe = folder / (".probe-%d" % os.getpid())
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe.touch()
        probe.unlink()
    except OSError as e:
        return "%s: %s" % (folder, e.strerror or e)
    return None


def guards_seen():
    """None when this program may rely on the guards, else what is wrong and what helps, to stand behind a colon (C12).

    Where no agent is at work nobody needs them: the person is alone. An agent of another maker's never has them. In Claude
    Code the hooks of this very session must have left their mark a short while ago: they run before every command, so also
    before the one that started this program. They do not run when Claude Code was started in another folder and nobody has
    brought it here with /cd, in the cloud with more than one repository, or when the settings were changed meanwhile.
    """
    if not os.environ.get("CLAUDECODE"):
        other = next((name for name in OTHER_AGENTS if os.environ.get(name)), None)
        return other and ("an agent asks here that is not Claude Code (%s is set), and the studio's guards run in Claude Code alone, so "
                          "nothing would keep it to the rules. Start Claude Code in the studio's own folder (%s)" % (other, studio_root()))
    mark, last = _mark(os.environ.get("CLAUDE_CODE_SESSION_ID")), None
    try:
        last = mark.stat().st_mtime
        if abs(time.time() - last) <= _MARK_HOLDS:
            return None
    except (OSError, AttributeError):  # there is none; AttributeError: this session has no name
        pass
    start = ("so nothing would keep a builder away from the tests. Start Claude Code in the studio's own folder, or type into the "
             "one that runs in a terminal: /cd %s . In the cloud, start a session with this one repository, not in a Project, and add no "
             "other" % studio_root())
    held = _not_writable(trace_path().parent / "sessions")
    if held:
        return ("nobody can tell whether the studio's guards run in this session, because the mark that they leave before "
                "every command cannot be written (%s). Put that right and run the same command again" % held)
    if last is not None:
        return ("the studio's guards last left their mark in this session at %s, and it counts for %d minutes. Let Claude "
                "run the same command once more, with nothing else in the call. If this comes again, the studio's guards do "
                "not run in this session any more, %s" % (
                    datetime.datetime.fromtimestamp(last).strftime("%Y-%m-%d %H:%M"), _MARK_HOLDS // 60, start))
    return ("the studio's guards have left no mark in this session yet. A command that is typed with ! goes past them: let "
            "Claude run it. If Claude did run it, the studio's guards do not run in this session, %s" % start)


def not_the_person(what, answer=None, project=None, about=None):
    """None when a decision may be recorded as the person's, else why not (P6; C12, C19, C25, C27, C28).

    what: the decision, as the sentence begins: "The approval of R-0001".
    answer: the question on the dashboard in whose answer the person has said it (tools/question.py). It has to be answered and not
    closed, and to be about this very thing: project is the game, and about the part of the map or the ticket.

    An agent never records one: `--as` or STUDIO_ROLE says that it is asking. And where Claude Code runs this program and
    the guards do not (guards_seen), nobody can tell an agent from the person, so there it is refused for everybody. In the
    conversation of a studio that works by itself nobody is there who could have said anything (tools/running.py `alone`):
    there only what the person has answered on the dashboard counts, as long as the question is not closed.
    """
    role = current_role()
    if role != "human":
        return ("%s is for the person alone, and here the role %r asks. Say what you advise and why, and end your work with "
                "that: the person decides in the conversation, on the dashboard or in a terminal of their own.%s"
                % (what, role, role_note()))
    unseen = guards_seen()
    if unseen:
        return ("%s is for the person alone, and nobody can tell here whether the person asks or an agent: %s. Two ways are "
                "always open to the person: the dashboard, and a terminal outside Claude Code." % (what, unseen))
    if answer is not None:  # also with the person there: the log will name this question as where the word came from
        import question  # here, and not above, as below: both import this file
        asked, thing = question.everything().get(answer), "%s %s" % (project, about)
        if asked and asked["state"] == question.ANSWERED and asked["project"] == project and thing in asked["about"]:
            if question.passed_over(asked, about):
                return ("%s is for the person alone, and in %s they clicked something else. Ask them again when it has to be "
                        "decided" % (what, answer))
            return None if question.in_words(asked) else (
                "%s is for the person alone, and they have sent %s without a choice and without a word: that is no yes. Ask them again, "
                "with a field that has to be answered" % (what, answer))
        return ("%s is for the person alone, and what they said on the dashboard about something else does not count for it: %s. Ask them "
                "with tools/question.py, with \"%s\" in `about`" % (what, (
                    "there is no question %s" % ascii(answer[:ROLE_SHOWN]) if not asked else "%s is %s" % (answer, asked["state"])
                    if asked["state"] != question.ANSWERED else "%s is not about \"%s\"" % (answer, thing)), thing))
    import running
    if not running.alone():
        return None
    return ("%s is for the person alone, and here the studio works by itself: nobody is there who could have said it. It waits on the "
            "dashboard. What stands on no card there goes into a question (tools/question.py). If the person has just written it into this "
            "conversation, ask them to write it once more, and record it before anything else" % what)


def role_note():
    """What a builder refusal adds when STUDIO_ROLE is set and names no role, or STUDIO_TICKET and is no ticket's id; ""
    otherwise.

    It starts with a space, to go straight after the refusal: " STUDIO_ROLE is set to
    'tech_lead', which names no role, so this session is held to the builder's rules. Known
    roles: ...". The value is shown as Python writes it (quotes, escapes, ASCII only) and cut
    to ROLE_SHOWN characters. hooks/protect_tests.py has its own copy; keep the two in step.
    """
    note, raw, ticket = "", unknown_role(), os.environ.get("STUDIO_TICKET") or ""
    if raw is not None:
        note = (" STUDIO_ROLE is set to %s, which names no role, so this session is held to the builder's rules. "
                "Known roles: %s." % (ascii(raw[:ROLE_SHOWN]), ", ".join(ACTORS)))
    if ticket.strip() and not _as_ticket(ticket):
        note += (" STUDIO_TICKET is set to %s, which is no ticket's id, so it counts as not set. Use the form T-0001."
                 % ascii(ticket[:ROLE_SHOWN]))
    return note


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Event(dict):
    """An event as emit() gives it back. `unwritten` says why it is not in the log, when it is not."""
    unwritten = None


def not_written(event):
    """None when the event that emit() gave back stands in the log, else why it does not."""
    why = getattr(event, "unwritten", None)
    return why if isinstance(why, str) else None


def emit(type, summary, *, project="studio", actor="system", ticket=None,
         control=None, status="info", data=None):
    """Append one event. Never raises. Returns the event dict; not_written(event) says whether it is in the log.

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
    event = Event(ts=_now(), project=project, actor=actor, type=type, ticket=ticket, control=control, status=status,
                  summary=summary, data=data or {})
    try:
        return write_event(event)
    except Exception as e:
        event.unwritten = "%s could not be written: %s" % (
            trace_path() if type in TRACE_TYPES else events_path(), getattr(e, "strerror", None) or e)
    return event


def write_event(event):
    """Append one event, a dict with the fields of emit(), to the log it belongs to. Returns it as it stands there, and
    raises OSError when it cannot be written.

    The log is read in the order of time, so a new line gets a time that is later than that of every line there is, also
    when a clock went wrong, here or on the machine that a pulled line comes from.

    A line of the studio's own kept log is written into its second copy as well (log_files). Git does not know that file, and
    `git stash`, `git checkout -- .` or `git reset --hard` take the lines that are not committed out of the log. What is
    missing there goes back with the next line that is written.

    No agent writes as the person: a decision that a program of its own puts down in their name gets the agent's.
    """
    if event.get("actor") == "human" and current_role() != "human":
        event = dict(event, actor=current_role())
    kept, copy, trace = log_files()
    # One file for both is as long as a trace, so its end has to do; but not where the copy is held against it.
    lines, copied = _lines(kept, None if trace or copy else _TRACE_END), _lines(copy) or []
    latest = max(map(_time_of_line, (lines or []) + copied + (_lines(trace, _TRACE_END) or [])), default="")
    text = json.dumps(dict(event, ts=_time_after(latest)), ensure_ascii=False)
    # No file can hold half a character, as a text has it that was cut. It is written out, as \ud83d, for everybody to read.
    line = re.sub("[\ud800-\udfff]", lambda half: "\\\\u%04x" % ord(half.group()), text).encode("utf-8")
    if event["type"] in TRACE_TYPES:
        _append_line(trace or kept, line + b"\n")
        return json.loads(line)
    _append_line(kept, b"".join(one + b"\n" for one in _missing(lines, copied) + [line]))
    if copy:
        try:
            _append_line(copy, line + b"\n")
        except OSError:  # the event is in the log all the same
            pass
    return json.loads(line)


def _missing(lines, copied):
    """The events of `copied` that these lines of a log lack. lines: None when it cannot be read at this moment; then nothing is missing."""
    there = set(copied if lines is None else lines)
    return [one for one in dict.fromkeys(copied) if one not in there and _event_in(one)]


def put_back(lines=()):
    """Give the kept log the events that it lacks: those among these lines, and those that its second copy has."""
    kept, copy, _ = log_files()
    back = _missing(_lines(kept), [*map(_bare, lines), *(_lines(copy) or [])])
    if back:
        _append_line(kept, b"".join(one + b"\n" for one in back))


def _time_of_line(line):
    """The time of a line of the log, as text without its Z; "" when it has none."""
    found = _TIME_OF_LINE.match(line)
    return found.group(1).decode("ascii") if found else _time_of(_event_in(line) or {})


def _time_of(event):
    """The time of an event, as text without its Z; "" when it has none that can be read."""
    ts = event.get("ts")
    found = _TIME_OF.match(ts) if isinstance(ts, str) else None
    return found.group() if found else ""


def _time_after(latest):
    """The time for a new event: the clock's, or a microsecond after the latest one there is when the clock is not past it."""
    now = _now()
    if _time_of({"ts": now}) > latest:
        return now
    try:
        after = datetime.datetime.fromisoformat(latest[:26]) + datetime.timedelta(microseconds=1)
        return after.isoformat(timespec="microseconds") + "Z"
    except (ValueError, OverflowError):  # no day of any calendar, written by hand
        return now


def _open_append(path):
    """Open path (creating it) and return an fd whose writes the OS appends atomically."""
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
    """True when the file ends in the middle of a line: its writer was stopped, or the disk was full."""
    try:
        with _past_a_meeting(lambda: open(path, "rb")) as fh:
            if fh.seek(0, os.SEEK_END) == 0:
                return False
            fh.seek(-1, os.SEEK_END)
            return fh.read(1) != b"\n"
    except OSError:
        return False


def _append_line(path, line_bytes):
    """Append bytes that end with a line, in one write that nobody else's can come into."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if _torn(path):  # or this line would be glued to the torn one, and both would be lost
        line_bytes = b"\n" + line_bytes
    fd = _past_a_meeting(lambda: _open_append(path))
    try:
        view = memoryview(line_bytes)
        while view:
            view = view[os.write(fd, view):]
    finally:
        os.close(fd)


def _bare(line):
    """A line without the white space around it, and without the byte order mark that some editors put into a file."""
    line = line.strip()
    return line[3:].strip() if line.startswith(b"\xef\xbb\xbf") else line


def _lines(path, end=None):
    """The lines of a file as bytes; with `end`, only the whole ones in so many bytes at its end. [] when there is no such
    file, None when there is one and it cannot be read."""
    if path is None:
        return []
    try:
        with _past_a_meeting(lambda: open(path, "rb")) as fh:
            if end and fh.seek(0, os.SEEK_END) > end:
                fh.seek(-end, os.SEEK_END)
                fh.readline()
            else:
                fh.seek(0)
            return [line for line in map(_bare, fh.read().split(b"\n")) if line]
    except FileNotFoundError:
        return []
    except OSError:
        return None


def _event_in(line):
    """The event that a line holds, or None: it was cut off, or is no JSON object. A line with bytes that are not UTF-8 (two
    writers got into one another, or an editor saved the file in another code) is still read, with a sign in their place."""
    try:
        event = json.loads(line.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        return None
    return event if isinstance(event, dict) else None


def _events_of(path, seen=None, tool_calls=True):
    """([event], how many lines hold none) of one file. No file is no event.

    seen: a set, for the kept log: a line that is in it already is passed over, and each new one is put into it. Git writes
    a line twice when two branches with it come together, and a second copy is there on purpose; it happened once.
    """
    events, lost = [], 0
    if not Path(path).is_file():
        return events, lost
    try:
        fh = _past_a_meeting(lambda: open(path, "rb"))
    except FileNotFoundError:  # git puts a new file in the place of the old one, and for a moment there is none
        return events, lost
    with fh:
        for line in fh:
            line = line.strip()
            call = None if tool_calls is True else _TOOL_CALL.match(line)
            if not line or (call and (not tool_calls or call.group(1) < tool_calls.encode("ascii"))):
                continue
            if line[0] == 0xEF:
                line = _bare(line)
            if seen is not None:
                if line in seen:
                    continue
                seen.add(line)
            event = _event_in(line)
            if event is None:
                lost += 1
            else:
                events.append(event)
    return events, lost


def read_log(path=None, tool_calls=True, quietly=False):
    """([event], how many lines hold none), in the order of time: of all files of the log, or of the one that is named.

    A line that was cut off, or is no JSON object, is passed over. What stands twice in the kept log, byte for byte, happened
    once. With tool_calls=False the lines of single tool calls are passed over, without parsing them, and with a time (as
    text, in the form of `ts`) those from before it. The hook writes one for each call, so in time they are nearly the
    whole trace, and nothing makes it shorter: a reader that comes back every few seconds would get slower and slower.

    Raises OSError when a file cannot be read; with quietly=True such a file is passed over.
    """
    kept, copy, trace = log_files()
    seen, logs, lost = set(), [], 0
    for file in (kept, copy, trace) if path is None else (path,):
        if file is None:
            continue
        try:
            events, broken = _events_of(file, seen if file == copy or _one_file(file, kept) else None, tool_calls)
        except OSError:
            if not quietly:
                raise
            continue
        logs.append(events)
        lost += broken if file != copy else 0  # the log itself holds what the copy lost
    return in_order(*logs), lost


def _read(path):
    """The events of one file, [] when it cannot be read."""
    try:
        return _events_of(path)[0]
    except OSError:
        return []


def _with_time(events):
    """[(time, event)]. A line without a time that can be read has that of the line it stands behind."""
    keyed, last = [], ""
    for event in events:
        last = _time_of(event) or last
        keyed.append((last, event))
    return keyed


def in_order(*logs):
    """The events of one or more logs in the order of time.

    The two files are written side by side. And two machines may have written to the kept one at the same time: git then
    puts one's lines behind the other's.
    """
    keyed = [pair for events in logs for pair in _with_time(events)]
    return [event for _, event in sorted(keyed, key=lambda pair: pair[0])]


def read_events_raw():
    """Every event of the log, in the order of time. Never raises: a file that cannot be read is passed over."""
    return read_log(quietly=True)[0]


_take_as()
