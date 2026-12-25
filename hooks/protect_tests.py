"""Hook: block edits the factory forbids.

Controls: C5 Test protection, C3 Spec change control, C24 Scene safety, C16 Event log
(protects it), C12 Worktree isolation, C14 Budgets (protects the cap and what the count hangs on).
Principles: P2 (builder never grades own work), P1 (spec before code),
P3 (enforce, don't ask: the rule lives here, not in a prompt), P5 (evidence is not edited).

PreToolUse for Edit|Write|NotebookEdit. Reads hook JSON on stdin. hooks/shell_guard.py asks the same
`decide` about the files that a shell command would write.

Who is asking: tools/factory_common.py `asker`. The builder is a session with STUDIO_ROLE=builder or
any agent named builder; "the builder" below means both.

- C24: for every role, deny writes to the files that only Godot writes: project.godot, *.tscn,
  *.scn, *.tres, *.res, *.import, *.uid, export_presets.cfg, override.cfg and anything under a
  .godot/ folder. They change through a script that Godot runs (tools/godot_run.py edit).
  project.binary too: Godot takes the settings from it and not from project.godot when both are there.
- C16: for every role, deny writes to the event log (log/events.jsonl of the studio, and the files
  STUDIO_EVENTS and STUDIO_TRACE name) and to anything under a .studio/ directory. The log holds
  what the person decided. It is written by the factory's tools, never edited. What would stand in
  its way is denied too: a file named log, a folder named events.jsonl.
- C12: a builder that is an ordinary agent, or has STUDIO_TICKET, writes inside a game in a ticket's
  copy (.worktrees/<slug>-T-0001) only, as far as the studio and its games go, and in no other than
  that of its own ticket, where STUDIO_TICKET or `asker` says which it is. A .worktrees folder
  inside a game is an ordinary folder.
- C12: when STUDIO_ROLE=builder, deny writes to anything under a .git folder and to a file of that
  name: a hook or a setting in there runs for whoever uses git next.
- C5/C3: when STUDIO_ROLE=builder, deny writes inside a game's tests/, SimTests/,
  Assets/Tests/, docs/, requests/ or experiments/ directory, and to the directory itself.
- C5: when STUDIO_ROLE=builder, deny writes to any file that says how the tests are built, in
  any folder: *.csproj, *.props, *.targets, *.rsp, *.user, global.json and nuget.config. MSBuild takes
  Directory.Build.props and the like from the folders above SimTests/, and one of them can swap
  the tests for others. tools/checks.py does not read those either. Game.csproj.user is read with
  Game.csproj and can take the boot test out. global.json and nuget.config are read by dotnet
  itself, and a wrong one stops every build.
- C3: when STUDIO_ROLE=builder, deny writes to any .claude/ folder, to any CLAUDE.md, AGENTS.md or
  .mcp.json, and to the hooks/, tools/, catalog/, templates/, dashboard/ and log/ folders of the
  studio: the builder does not edit its guards, what the agents that grade it are told, the engine
  catalog or the game template. The studio is every folder above the file that holds a studio.json,
  the one this hook runs from, and a ticket's copy that is no game itself: it is a copy of the
  studio's own repository, and what lies there becomes the studio's when the ticket lands.
- The path is judged as the write tools act on it: trimmed of whitespace and byte order
  marks, with a leading ~ expanded. It is judged as written, as the system resolves it, and
  as the tools do, who take .. out first and follow links then, and blocked if any of them is:
  a protected folder that is a junction to a folder of another name is still that protected folder.
- Every folder above the file that holds a game.json is a game root, and the file is judged
  against each: a game.json inside docs/ or experiments/ does not lift the rule of the game
  above it. The same holds for a studio.json and the rules of the studio.
- Every path the tool input carries (file_path, notebook_path) is judged; one block blocks.
- C3: when STUDIO_ROLE=builder, deny writes to any file named game.json (the game's
  identity) or studio.json (the studio's settings and the C14 budget). Any, not only the
  one at the root: a new game.json becomes the game root for every file below it, and a
  new studio.json above a working directory becomes the studio root.
- C3: when STUDIO_ROLE=builder, deny writes to any file named tuning.json (the values the
  game plays with), in any folder, and to anything inside a game's experiments/ directory
  (the record of what was tried and what won). Winning values are applied by
  `python tools/experiment.py apply`, run by QA or the tech lead.
- C3: when STUDIO_ROLE=builder, deny writes to any file named game-map.json, in any folder:
  in a game it holds the person's decisions about which parts the game needs and which are
  done, and `python tools/game_map.py` writes it on the person's own word. The studio's
  catalog/game-map.json is caught by the same rule. Other roles are not blocked here.
- The values a person plays when a variant of an experiment is tried lie in the game's .studio/play/
  and are covered by the rule for .studio/ above.
Names are read the way Windows reads them: case does not matter, trailing dots and spaces
are dropped, and an alternate data stream (name:stream) is a write to the file itself. On Windows
a path as Git Bash writes it (/c/games/pong) is read as the write tools read it: C:\\games\\pong.
The builder writes through no path that does not say for certain which folder it is in, such as
/proc/self/cwd/ or a Windows volume without a letter.
Block = exit code 2 and a reason on stderr.

Fails closed (P3): once decide() says block, the exit code is 2. Writing the reason,
naming the project and recording the event all come after that and cannot undo it,
whatever they raise. The decision itself needs only the path and who asks: if
tools/factory_common.py cannot be imported or its helpers raise, the role is read from
the environment and the hook's own input, and the resolved path is judged without looking for the game root (stricter).
An error before any decision exists (hook input that is not JSON, or has no usable
file path) is exit 0: there is no write to judge. An error while a path is being judged is
a block for the builder (exit 2, C5): a path nobody could judge is not known to be allowed.
The input is read as UTF-8, whatever the system's code page is: on Windows a curly quote in the text
to be written would otherwise be an error, and the write would go through.

The role: STUDIO_ROLE that is not set, or empty once trimmed, is the human. One that is set
and names no role ("bulder", "tech lead") is held to the builder's rules, here and in
tools/factory_common.py; the control.blocked event then carries what was written as
data.studio_role, and the reason on stderr ends by saying that STUDIO_ROLE names no role and
which roles there are (role_note).
"""
import json
import ntpath
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

PROTECTED_DIRS = ("tests", "simtests", "docs", "requests", "experiments")
GODOT_SUFFIXES = (".tscn", ".scn", ".tres", ".res", ".import", ".uid")  # with GODOT_FILES and GODOT_DIR: Godot's own (C24)
GODOT_FILES = ("project.godot", "project.binary", "export_presets.cfg", "override.cfg")
GODOT_DIR = ".godot"
BUILDER_FILES = ("game.json", "studio.json")
BUILD_FILES = ("global.json", "nuget.config")  # with BUILD_SUFFIXES, any folder: how the tests are built (C5)
BUILD_SUFFIXES = (".csproj", ".props", ".targets", ".rsp", ".user")
TUNING_FILE = "tuning.json"  # any folder: the game reads it from Assets/
MAP_FILE = "game-map.json"  # any folder: a game's decisions about its parts. Keep in step with tools/map_schema.py MAP_FILE.
# The roles there are, for when tools/factory_common.py cannot say: keep in step with its ACTORS.
KNOWN_ROLES = ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "human", "system")
ROLE_SHOWN = 40  # characters of a STUDIO_ROLE that names no role repeated in a message
EXPERIMENTS_DIR = "experiments"  # C3, with its own reason
SPEC_DIRS = ("docs", "requests")  # blocked under C3; the other protected folders are C5
PATH_FIELDS = ("file_path", "notebook_path")
STUDIO_DIR = ".studio"
KEPT_LOG = ("log", "events.jsonl")  # below the studio's folder
CLAUDE_DIR = ".claude"
CLAUDE_FILES = ("claude.md", "claude.local.md", "agents.md", ".mcp.json")  # any folder: read by every agent that works there
GIT_DIR = ".git"  # a folder, or in a copy a file that says where the folder is
WORKTREES_DIR = "worktrees"  # .claude/worktrees/<name> holding a game is a place to work
ENGINE_TESTS = ("assets", "tests")  # the tests that Godot runs
COPY = re.compile(r".+-(t-[0-9]{4,})")  # the folder of a ticket's copy, below COPIES_DIR
COPIES_DIR = ".worktrees"
GUARD_DIRS = ("hooks", "tools", "catalog", "templates", "dashboard", "log")  # in a studio's folder
STUDIO_HOME = Path(__file__).resolve().parent.parent
DEVICE_PREFIX = re.compile(r"^(?:[\\/]{2}[?.]|[\\/]\?\?)[\\/](UNC[\\/])?", re.IGNORECASE)
SHELL_DRIVE = re.compile(r"(?:(?:/proc)?/cygdrive|/mnt)?/([A-Za-z])(?:[\\/]|$)")  # /c/games: C:\games as Git Bash writes it
HALF_A_PATH = re.compile(r"[A-Za-z]:(?![\\/])|[\\/](?![\\/])")  # C:games, \games: Windows adds a folder or a drive to them
# /proc/self/cwd/ is another folder for each program: this hook runs in the studio's, a shell where the conversation is by
# now, and the program that writes stays where it was started.
OF_A_PROCESS = re.compile(r"/(?:proc/(?:self|thread-self|\d+)/(?:task/\d+/)?(?:cwd|root|fd/\d+)|dev/fd/\d+)/", re.IGNORECASE)
# Whitespace and byte order marks as trim() of JavaScript knows them. Python's \s takes \x1c to \x1f and \x85 as well:
# "\x1c/../a" is a file in the current folder to the write tools, and would be /../a here.
WHITE = r"[\t-\r \xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+"
TRIMMED = re.compile("^%s|%s$" % (WHITE, WHITE))


def plain(path_str):
    r"""The path without a \\?\, \\.\ or \??\ prefix: \\?\C:\x is C:\x, and \\?\UNC\host\share is \\host\share."""
    text = str(path_str)
    found = DEVICE_PREFIX.match(text)
    if not found:
        return text
    return ("\\\\" if found.group(1) else "") + text[found.end():]


def unplaceable(path_str):
    r"""True for such a path that names neither a drive nor a share (\\?\GLOBALROOT\..., \\?\Volume{...}\...).

    Windows opens such a path, but nothing here can say which folder it is in.
    """
    text = str(path_str)
    found = DEVICE_PREFIX.match(text)
    return bool(found) and not found.group(1) and not re.match(r"[A-Za-z]:([\\/]|$)", text[found.end():])


def as_the_tool_reads(path_str):
    """The path the write tools act on: they trim it and expand a leading ~ before writing.

    Whitespace and U+FEFF are trimmed together, so a mark behind a space goes too.
    """
    text = TRIMMED.sub("", str(path_str))
    if text == "~" or text.startswith(("~/", "~\\")):
        text = os.path.expanduser(text)
    return text


def readings(path_str, windows=os.name == "nt"):
    """Every path that path_str can stand for, the one as_the_tool_reads gives first.

    The write tools put an accent and its letter together (NFC), a shell does not. On Windows /c/games is C:\\games to
    them and to Git Bash, and the folder c of the current drive to everything else. C:games and \\games begin where the
    program that opens them was started, and that is the studio. ~\\games is in the home folder or in one named ~.
    """
    text = as_the_tool_reads(path_str)
    out = [text]
    if not text.isascii():
        import unicodedata
        out.append(unicodedata.normalize("NFC", text))
    if windows:
        drive, untouched = SHELL_DRIVE.match(text), TRIMMED.sub("", str(path_str))
        if drive:
            out.append(drive.group(1) + ":\\" + text[drive.end():])
        elif HALF_A_PATH.match(text):
            out.append(ntpath.join(STUDIO_HOME, text))
        if untouched.startswith("~\\"):
            out.append(untouched)
    return list(dict.fromkeys(out))


def holding(p, file):
    """How deep each folder above p is that holds this file: the count of names between the drive and it, nearest first."""
    depths = []
    for folder in p.parents:
        try:
            if (folder / file).is_file():
                depths.append(len(names(folder)))
        except (OSError, ValueError):
            pass
    return depths


def studios_above(p):
    """How deep each studio above p is: every folder that holds a studio.json, this hook's own studio and STUDIO_ROOT.

    The last two are known by name, and by the folder itself where p reaches it by another spelling (a junction, a
    short name, a share).
    """
    depths, parts = holding(p, "studio.json"), names(p)
    for home in (STUDIO_HOME, os.environ.get("STUDIO_ROOT")):
        if not home:
            continue
        home = located(home)
        known = names(home)
        if parts[:len(known)] == known:
            depths.append(len(known))
            continue
        for folder in p.parents:
            try:
                if os.path.samefile(folder, home):
                    depths.append(len(names(folder)))
            except (OSError, ValueError):
                pass
    return sorted({depth for depth in depths if depth < len(parts)}, reverse=True)


def copies_above(parts, games, studios):
    """How deep each ticket's copy above a file is: .worktrees/<slug>-T-0001.

    parts are the file's names; games and studios say how deep those above it are. A .worktrees folder inside a game is
    an ordinary folder, and so is one that the studio itself lies in.
    """
    return [at + 2 for at in range(min(studios, default=0), len(parts) - 2)
            if parts[at] == COPIES_DIR and COPY.fullmatch(parts[at + 1]) and not any(depth <= at for depth in games)]


def guards_the_studio(parts, studios, roots):
    """True if the file with these names is one of those the builder works under.

    In each studio above it: the hooks/, tools/, catalog/, templates/, dashboard/ and log/ folders. And any .claude
    folder between the outermost studio or game above it and the file. A .claude folder above them does not
    count, and neither does .claude/worktrees/<name> where <name> is a studio or a game: that is a place to work.
    Where neither is known (roots is None where no game is), a .claude folder anywhere in the path counts.
    """
    if any(parts[depth] in GUARD_DIRS for depth in studios):  # first: the game template is itself a game
        return True
    known = studios + (roots or [])
    worktrees = {depth - 3 for depth in known if depth >= 3 and parts[depth - 3:depth - 1] == [CLAUDE_DIR, WORKTREES_DIR]}
    return any(part == CLAUDE_DIR and at not in worktrees
               for at, part in enumerate(parts) if at >= min(known, default=0))


def name_of(part):
    """One path component as Windows would open it: no stream, no trailing dots or spaces, lower case."""
    return part.split(":", 1)[0].rstrip(" .").lower()


def here():
    """The folder this process runs in, or "" when that is gone."""
    try:
        return os.getcwd()
    except OSError:
        return ""


def located(path_str, cwd=None):
    """The absolute path for path_str, resolved when the system can resolve it."""
    p = Path(plain(path_str))
    if not p.is_absolute():
        p = Path(cwd or here()) / p
    try:
        return p.resolve()
    except (OSError, ValueError):
        return p


def as_written(path_str, cwd=None):
    """The absolute path for path_str with . and .. taken out and nothing resolved, or None if it cannot be made."""
    try:
        return Path(os.path.normpath(os.path.join(here(), cwd or "", plain(path_str))))
    except (OSError, ValueError):
        return None


def names(p):
    """Every component of p below its drive or share, each read by name_of."""
    return [name_of(part) for part in (p.parts[1:] if p.anchor else p.parts)]


def is_event_log(p, studios):
    """True if p is log/events.jsonl of a studio above it, or one of the files STUDIO_EVENTS and STUDIO_TRACE name.

    So is what stands in the way of the first: a file named log, and anything in a folder named events.jsonl.
    """
    parts = names(p)
    if any(tuple(parts[depth:depth + 2]) in (KEPT_LOG, KEPT_LOG[:1]) for depth in studios):
        return True
    for variable in ("STUDIO_EVENTS", "STUDIO_TRACE"):
        env = os.environ.get(variable)
        if not env:
            continue
        log = located(env)
        # Same folders and name. A different drive is a different file; a share (//host/C$/...)
        # may be the same disk under another name, so it is taken to be the same file.
        anchors = (log.anchor.lower(), p.anchor.lower())
        if names(log) == parts and (anchors[0] == anchors[1] or any(a.startswith(("\\\\", "//")) for a in anchors)):
            return True
    return False


def current_role():
    """The role that is asking. A STUDIO_ROLE that is set and names no role is the builder; unset or empty is human."""
    try:
        import factory_common as fc
        return fc.current_role()
    except (Exception, SystemExit):  # helper missing or broken: the environment still says who is asking
        role = (os.environ.get("STUDIO_ROLE") or "").strip().lower()
        if not role:
            return "human"
        return role if role in KNOWN_ROLES else "builder"


def who_asks(payload):
    """(role, ticket, whether it is the builder of a ticket's copy). Never raises.

    The last one is true for a builder that is an ordinary agent, or a session that has a STUDIO_TICKET: C12 holds for it.
    Where its ticket is known it is that ("T-0001"), and with the game the name of its copy ("pong-T-0001"): it writes in no
    other. An agent_type without an agent_id is the conversation itself (`claude --agent <name>`): it counts as the role of
    that name, and with any other name it is the person.
    """
    payload = payload if isinstance(payload, dict) else {}
    agent, kind = payload.get("agent_id"), payload.get("agent_type")
    kind = kind.rsplit(":", 1)[-1].strip().lower() if isinstance(kind, str) else ""
    ours = kind in KNOWN_ROLES and kind not in ("human", "system")
    if not agent and not ours:
        payload = dict(payload, agent_type=None)
    try:
        import factory_common as fc
        who = fc.asker(payload)
        role, ticket, game = who.role, who.ticket, who.project
    except (Exception, SystemExit):  # helper missing or broken: the environment and the hook's own input still say who is asking
        role, ticket, game = current_role(), os.environ.get("STUDIO_TICKET") or None, None
        if kind == "builder" or (agent and not ours):
            role = "builder"  # nothing here can say where an unknown agent works, so it gets the fewest rights
    own = (os.environ.get("STUDIO_TICKET") or "").strip()  # what is no ticket's id has no copy, and the message shows it
    if role != "builder" or not (agent or ours or own):
        return role, ticket, False
    own = own or ticket
    return role, ticket, "%s-%s" % (game, own) if own and game not in (None, "studio") else own or True


def in_a_copy(p, mine=True):
    """True if p lies in a game in a ticket's copy: in the one that mine names (see who_asks), and in that of STUDIO_TICKET."""
    if len(names(p)) in holding(p / "x", "game.json"):  # the game's own folder: what is put into it lies in the game
        p = p / "x"
    parts, games = names(p), holding(p, "game.json")
    wanted = [name.strip().lower() for name in (mine, os.environ.get("STUDIO_TICKET")) if isinstance(name, str) and name.strip()]
    for copy in copies_above(parts, games, studios_above(p)):
        name = parts[copy - 1]
        if all(one in (name, COPY.fullmatch(name).group(1)) for one in wanted) and any(depth >= copy for depth in games):
            return True
    return False


def in_the_studio(p):
    """True if p lies in a studio. hooks/shell_guard.py asks this, in_a_copy and game_roots which folders matter."""
    return bool(studios_above(p))


def role_note():
    """What a block adds when STUDIO_ROLE is set and names no role; "" otherwise. Starts with a space.

    The hook's own copy of tools/factory_common.py role_note: a block must not wait on the
    tools. Keep the two in step. Never raises.
    """
    try:
        raw = os.environ.get("STUDIO_ROLE") or ""
        role = raw.strip().lower()
        if not role or role in KNOWN_ROLES:
            return ""
        return (" STUDIO_ROLE is set to %s, which names no role, so this session is held to the builder's rules. "
                "Known roles: %s." % (ascii(raw[:ROLE_SHOWN]), ", ".join(KNOWN_ROLES)))
    except Exception:
        return ""


def game_roots(p, ask_helper):
    """How deep each game root above p is: the count of names between the drive and the root, nearest first.

    Every folder above p that holds a game.json is a game root, not only the nearest: a
    game.json inside a protected folder must not lift the rule of the game above it.
    None where no game is known or the roots cannot be trusted; decide() then judges the
    whole path, which is stricter. With ask_helper, tools/factory_common.py is asked for the
    nearest root as well: if it cannot be asked, or names a game p is not in, the answer is None.
    """
    depths = holding(p, "game.json")
    if ask_helper:
        try:
            import factory_common as fc
            nearest = fc.find_game_root(p.parent)
            if nearest is not None:
                p.relative_to(nearest)  # ValueError: the helper named a game this path is not in
                depths.append(len(names(Path(nearest))))
        except (Exception, SystemExit):
            return None
    return sorted(set(depths), reverse=True) or None


def decide(path_str, role, cwd, of_a_ticket=False):
    """Return (control, reason) if the write must be blocked, else None.

    The path is judged as the system resolves it and, where that differs, as it is written, and where that leads: the
    write tools take .. out of a path first and follow its links then. of_a_ticket: see who_asks.
    """
    cwd = cwd if isinstance(cwd, str) and cwd else None
    for text in readings(path_str):
        written, judged = as_written(text, cwd), []
        followed = located(str(written)) if written is not None and ".." in text else None
        for p in (located(text, cwd), written, followed):
            if p is None or (p.anchor.lower(), names(p)) in judged:
                continue
            judged.append((p.anchor.lower(), names(p)))
            result = judge(p, text, role, p is not written, of_a_ticket)
            if result is not None:
                return result
    return None


def judge(p, path_str, role, ask_helper, of_a_ticket=False):
    """Return (control, reason) if a write to the absolute path p must be blocked, else None."""
    parts = names(p)
    name = parts[-1] if parts else ""

    if name in GODOT_FILES or name.endswith(GODOT_SUFFIXES) or GODOT_DIR in parts:
        return ("C24", "C24 scene safety (P3): only Godot writes %s. A scene, a resource or a project setting changes "
                "through a script in the game's Assets/Editor/ that Godot runs: `python tools/godot_run.py edit <game> "
                "<script.gd>`. The .uid and .import files of scripts and pictures come and go with `python "
                "tools/godot_run.py sync <game>`." % p.name)

    games, studios = holding(p, "game.json"), studios_above(p)
    lost = unplaceable(path_str) or OF_A_PROCESS.search(str(p).replace("\\", "/"))
    copies = copies_above(parts, games, studios)
    # The copy of a game in the studio's own repository: what lies beside that game there becomes the studio's.
    guarded = studios + [copy for copy in copies if copy not in games]

    # .studio as the last name too: a file put where the folder belongs stops the log being made.
    if STUDIO_DIR in parts or is_event_log(p, guarded) or (lost and tuple(parts[-2:]) == KEPT_LOG):
        return ("C16", "C16 event log (P5, P3): nobody edits the event log or anything under .studio/ (%s). It holds what "
                "was decided and what was seen, and the factory's tools write it (tools/studio_events.py emit)." % p.name)

    if role != "builder":
        return None

    if lost:
        return ("C5", "C5/C3 test and spec protection (P2, P1): role 'builder' may not write through a "
                "path that does not say for certain which folder it is in (%s): it cannot be checked "
                "against the protected folders. Use the file's ordinary path." % path_str)

    if name in BUILDER_FILES:
        return ("C3", "C3 spec change control (P1, P3): role 'builder' may not edit %s. game.json is "
                "the game's identity and studio.json holds the studio's settings and budgets; both "
                "belong to the human. If one looks wrong, stop and escalate to tech-lead or the "
                "human." % name)

    if name in BUILD_FILES or os.path.splitext(name)[1] in BUILD_SUFFIXES:
        return ("C5", "C5 test protection (P2): role 'builder' may not write %s files (%s). They say how the tests are "
                "built, in the folder they are in and in every folder below it, and the builder does not grade its own "
                "work. If the build itself has to change, stop and escalate to tech-lead or qa."
                % (name if name in BUILD_FILES else os.path.splitext(name)[1], p.name))

    if name == TUNING_FILE:
        return ("C3", "C3 spec change control (P1, P3): role 'builder' may not edit tuning.json (%s). It holds "
                "the values the game plays with, and they change only as the result of an experiment: "
                "`python tools/experiment.py apply`, run by qa or tech-lead, writes them. If a value "
                "looks wrong, stop and escalate to tech-lead or the human." % p.name)

    if name == MAP_FILE:
        return ("C3", "C3 spec change control (P1, P3): role 'builder' may not edit game-map.json (%s). In a game it "
                "holds the person's decisions about which parts the game needs and which are done, and they change "
                "only on the person's own word, through `python tools/game_map.py`. In the studio's catalog it is "
                "the list of parts itself. If something in it looks wrong, stop and escalate to tech-lead or the "
                "human." % p.name)

    if name in CLAUDE_FILES:
        return ("C3", "C3 spec change control (P1, P2): role 'builder' may not write %s. Every agent that works in the "
                "folder reads it as its instructions, also the ones that grade this work. If something in it is wrong, "
                "stop and escalate to tech-lead or the human." % p.name)

    if GIT_DIR in parts:
        return ("C12", "C12 worktree isolation (P4): role 'builder' may not write git's own files (%s): a hook or a "
                "setting in there runs for whoever uses git next. Work is committed with `python tools/worktree.py "
                "save`. If git itself looks wrong, stop and say so." % p.name)

    roots = game_roots(p, ask_helper)  # None: no game known, so the whole path is judged

    # Each root is judged by the names between it and the file (nearest root first). The last name counts too: who
    # writes a file where the folder belongs, or deletes the folder, takes the tests away.
    if roots is None:
        hits = [part for part in parts if part in PROTECTED_DIRS]
        engine_tests = any(pair == ENGINE_TESTS for pair in zip(parts, parts[1:]))
    else:
        hits = [parts[depth] for depth in roots if parts[depth] in PROTECTED_DIRS]
        engine_tests = any(tuple(parts[depth:depth + 2]) == ENGINE_TESTS for depth in roots)

    if guards_the_studio(parts, guarded, roots):
        return ("C3", "C3 spec change control (P1, P3): role 'builder' may not edit the studio's hooks, "
                "tools, catalog, templates, dashboard, log or .claude settings (%s). They are the rules the "
                "builder works under and belong to the human. If one is wrong, stop and escalate." % p.name)
    if engine_tests:
        return ("C5", "C5 test protection (P2): role 'builder' may not edit Assets/Tests/ (%s). Those are "
                "the tests Godot runs to grade this work; qa writes them. If one fails, escalate to qa "
                "or tech-lead with the failing output." % p.name)
    if hits and hits[0] == EXPERIMENTS_DIR:
        return ("C3", "C3 spec change control (P1, P2): role 'builder' may not edit experiments/ (%s). "
                "Experiment records are written by tools/experiment.py, and the winning values are "
                "applied by `python tools/experiment.py apply`, run by qa or tech-lead. If a record "
                "looks wrong, stop and escalate to tech-lead or the human." % p.name)
    if hits:  # the first is not experiments/, but a later one may be where the whole path is judged
        control = "C3" if hits[0] in SPEC_DIRS else "C5"
        return (control, "C5/C3 test and spec protection (P2, P1): role 'builder' may not "
                "edit tests/, SimTests/, docs/, requests/ or experiments/ (%s). If a test fails, escalate to "
                "qa or tech-lead with the failing output; do not change the test, the spec, "
                "the request or the record." % p.name)
    if of_a_ticket and (games or studios) and not in_a_copy(p, of_a_ticket):
        return ("C12", "C12 worktree isolation (P4): the builder writes only in the game in its ticket's copy, a folder "
                "like games/.worktrees/<game>-T-0001/games/<game>/ (%s is not in %s). `python tools/worktree.py list` "
                "shows the copies there are. If the ticket has none, stop and say so."
                % (p.name, "that of " + of_a_ticket if isinstance(of_a_ticket, str) else "one"))
    return None


def report(result, path_str, role, payload, ticket=None):
    """Tell the agent why, then record control.blocked.

    A failure to write the reason does not skip the event, and a failure to name the
    project does not either (the event then says "studio"). Anything else that raises
    here is caught in main(), after the exit code is already settled.
    """
    control, reason = result
    try:  # Claude Code reads UTF-8, and on Windows python would write a file's name in the system's code page
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        pass
    try:
        sys.stderr.write("BLOCKED [%s] %s%s\n" % (control, reason, role_note()))
    except Exception:
        pass
    import factory_common as fc
    try:
        project = fc.project_slug(path_str)
    except BaseException:
        project = "studio"
    fc.emit("control.blocked", reason, project=project, actor=role,
            ticket=ticket, control=control, status="blocked",
            data={"tool_name": payload.get("tool_name"), "file_path": path_str, "agent_id": payload.get("agent_id")})


def read_input():
    """What the hook is given, read as UTF-8 also where the system reads a pipe in a code page of its own."""
    pipe = getattr(sys.stdin, "buffer", None)
    return sys.stdin.read() if pipe is None else pipe.read().decode("utf-8-sig", "replace")


def main():
    try:
        raw = read_input()
        payload = json.loads(raw) if raw.strip() else {}
        tool_input = payload.get("tool_input") or {}
        paths = [tool_input.get(field) for field in PATH_FIELDS]
        paths = [path for path in paths if path and isinstance(path, str)]
        if not paths:
            return 0
        role, ticket, of_a_ticket = who_asks(payload)
    except Exception:
        return 0  # no decision was reached: nothing here said block
    result = None
    for path_str in paths:  # every path the tool was given: one block blocks
        try:
            result = decide(path_str, role, payload.get("cwd"), of_a_ticket)
        except Exception as e:
            # A path that cannot be judged is not known to be allowed. For the builder that is a
            # block; for the other roles there is no decision on this one, and the rest are judged.
            result = None if role != "builder" else (
                "C5", "C5/C3 test and spec protection (P2, P1): role 'builder' may not write %s: the path "
                "could not be judged (%s), so it cannot be checked against the protected folders. "
                "Stop and escalate to tech-lead or the human." % (path_str, e.__class__.__name__))
        if result is not None:
            break
    if result is None:
        return 0
    try:
        report(result, path_str, role, payload, ticket)
    except BaseException:  # even SystemExit: a block is not undone by what follows it
        pass
    return 2


if __name__ == "__main__":
    sys.exit(main())
