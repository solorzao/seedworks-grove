"""Hook: block edits the factory forbids.

Controls: C5 Test protection, C3 Spec change control, C24 Scene safety, C16 Event log
(protects it), C25 Request contract, C27 Experiment contract and C28 Map contract (protects what the
person decided), C12 Worktree isolation, C14 Budgets (protects the cap and what the count hangs on).
Principles: P2 (builder never grades own work), P1 (spec before code), P6 (the person decides),
P3 (enforce, don't ask: the rule lives here, not in a prompt), P5 (evidence is not edited).

PreToolUse for Edit|Write|NotebookEdit. Reads hook JSON on stdin. hooks/shell_guard.py asks the same
`decide` about the files that a shell command would write.

Who is asking: tools/factory_common.py `asker`. The builder is a session with STUDIO_ROLE=builder or
any agent named builder; "the builder" below means both. The human is the conversation with the
person, and "an agent" is every other role. An agent that is none of the studio's roles is "system".

- C24: for every role, deny writes to the files that only Godot writes: project.godot, *.tscn,
  *.scn, *.tres, *.res, *.lmbake, *.import, *.uid, export_presets.cfg, override.cfg and anything
  under a .godot/ folder. They change through a script that Godot runs (tools/godot_run.py edit).
  project.binary too: Godot takes the settings from it and not from project.godot when both are there.
  And *.remap, which nobody writes: Boot.tscn.remap puts another scene in the place of Boot.tscn, and
  Godot itself makes such a file only in a game that it exports.
  Not so in a place where somebody only tries something, see below: there nothing of it comes into a game. The deny list in
  .claude/settings.json holds these files in the studio's own folder, and this hook everywhere else.
- C16: for every role, deny writes to the event log (log/events.jsonl of the studio, and the files
  STUDIO_EVENTS and STUDIO_TRACE name) and to anything under a .studio/ directory. The log holds
  what the person decided. It is written by the factory's tools, never edited. What would stand in
  its way is denied too: a file named log, a folder named events.jsonl.
- C25, C27, C28: for every agent, deny writes to what holds the person's decisions: a game's
  requests/ folder (C25), its experiments/ folder and any file named tuning.json, the values the game
  plays with (C27), and any file named game-map.json: which parts the game needs, and which are done
  (C28). tools/request.py, tools/experiment.py and tools/game_map.py write them. The conversation
  with the person writes a draft by hand; an agent says in its answer what it advises. The builder
  is kept from these names in any folder, every other agent inside a game. The template of a game
  and the map in the studio's catalog hold no decision of a game: there the next rule counts.
- C3: for every agent, deny writes to the person's own pages in a game's docs/: concept.md, design.md,
  direction.md and kill-criteria.md. The conversation with the person writes there what they say. While
  it runs the studio by itself (tools/running.py) nobody is there who says anything, and it is denied
  too: `tools/question.py write` puts there what the person has answered on the dashboard. So are then
  a game's game-map.json (C28) and tuning.json (C27): the tools ask for the person's answer or their pick.
- C3: the story of a game, docs/story.txt, is written by hand by the tech-lead alone, and only until the person has said yes to the plan or
  has changed something in it (tools/story.py may_write). After that `tools/story.py` writes it, and asks for the person's word.
- C3: how a game looks, Assets/STYLE.txt and the pictures in docs/star/, is the person's choice. Nobody writes these by hand, in any role and in any copy, and
  neither does the conversation: they belong together, and `python tools/styles.py take` lays all of them with the person's click.
- C3: for every agent that is one of the studio's roles, deny writes to the studio's own hooks/,
  tools/, tests/, catalog/, templates/ and dashboard/ folders, to any .claude/ folder, and to the
  CLAUDE.md, CLAUDE.local.md, AGENTS.md or .mcp.json in the studio's folder: no agent edits its guards,
  what the agents that grade it are told, the engine catalog or the game template. Nor does one write a studio.json
  anywhere in a studio: it holds the limits that stop an agent (C14), and the nearest one counts. Who works on the studio
  itself is the conversation, or an agent of another kind ("system"). The studio is every folder
  above the file that holds a studio.json, the one this hook runs from, and a ticket's copy that is
  no game itself: it is a copy of the studio's own repository, and what lies there becomes the
  studio's when the ticket lands.
- C12: a builder that is an ordinary agent, or has STUDIO_TICKET, writes in the game in its ticket's
  copy (.worktrees/<slug>-T-0001) only, as far as the studio and its games go. Where neither
  STUDIO_TICKET nor `asker` says which ticket it has, that is the copy of any ticket. A session with
  STUDIO_ROLE=builder and no STUDIO_TICKET is not held to this rule, only to the others. A .worktrees
  folder inside a game is an ordinary folder. The place where the file is written counts, and not
  the links on the way there.
- A copy of a game that somebody made to try something is nobody's: its game.json names a game that
  studio.json has elsewhere, and it lies in no studio, no ticket's copy, no game that studio.json
  names and under no .git. In it only C16 holds. The builder of a ticket may make one and
  write in it with a single command: where no game is above a file in such a place, the names of the
  folders say nothing to it, and those of the files still do, but for Godot's own and for a *.csproj:
  that is a program of its own there, and no build of the tests looks for one in the folders above it.
  A file there that has a second name (a hard link) may be the game's own, and all the rules hold for it.
- C12: for the builder, deny writes to anything under a .git folder and to a file of that name: a
  hook or a setting in there runs for whoever uses git next. Git's settings (.git/config, ~/.gitconfig) are written by no agent at
  all, and by nobody while the studio works by itself: one line sends the next fetch to another place.
- C5/C3: for the builder, deny writes inside a game's tests/, SimTests/, Assets/Tests/ or docs/
  directory, and to the directory itself.
- C5: for qa, deny writes in the Assets/ of a ticket's copy to all that the builder may write there. The builder's next save would take it in as
  the builder's own work, and qa would say yes to code that it has written itself. In a game of its own that it copied it may change what it likes.
- C5: for the builder, deny writes to any file that says how the tests are built, in any folder:
  *.csproj, *.props, *.targets, *.rsp, *.user, global.json and nuget.config. MSBuild takes
  Directory.Build.props and the like from the folders above SimTests/, and one of them can swap
  the tests for others. tools/checks.py does not read those either. Game.csproj.user is read with
  Game.csproj and can take the boot test out. global.json and nuget.config are read by dotnet
  itself, and a wrong one stops every build.
- C5: for the builder, deny writes to .gitattributes, in any folder. With a line in it git takes both
  versions of a test that two have changed, or one of them, and asks nobody.
- C3: for the builder, deny writes to any CLAUDE.md, CLAUDE.local.md, AGENTS.md or .mcp.json, in any
  folder, and to the log/ folder of the studio.
- The path is judged as the write tools act on it: trimmed of whitespace and byte order
  marks, with a leading ~ expanded. It is judged as written, as the system resolves it, and
  as the tools do, who take .. out first and follow links then, and blocked if any of them is:
  a protected folder that is a junction to a folder of another name is still that protected folder.
- Every folder above the file that holds a game.json is a game root, and the file is judged
  against each: a game.json inside docs/ or experiments/ does not lift the rule of the game
  above it. The same holds for a studio.json and the rules of the studio.
- Every path the tool input carries (file_path, notebook_path) is judged; one block blocks.
- C3: for the builder, deny writes to any file named game.json (the game's identity) or
  studio.json (the studio's settings and the C14 budget). Any, not only the
  one at the root: a new game.json becomes the game root for every file below it, and a
  new studio.json above a working directory becomes the studio root.
- The values a person plays when a variant of an experiment is tried lie in the game's .studio/play/
  and are covered by the rule for .studio/ above.
Names are read the way Windows reads them: case does not matter, trailing dots and spaces
are dropped, and an alternate data stream (name:stream) is a write to the file itself. On Windows
a path as Git Bash writes it (/c/games/pong) is read as the write tools read it: C:\\games\\pong.
No agent writes through a path that does not say for certain which folder it is in, such as
/proc/self/cwd/ or a Windows volume without a letter.
Block = exit code 2 and a reason on stderr.

Fails closed (P3): once decide() says block, the exit code is 2. Writing the reason,
naming the project and recording the event all come after that and cannot undo it,
whatever they raise. The decision itself needs only the path and who asks: if
tools/factory_common.py cannot be imported or its helpers raise, the role is read from
the environment and the hook's own input, and the resolved path is judged without looking for the game root (stricter).
An error before any decision exists (hook input that is not JSON, or has no usable
file path) is exit 0: there is no write to judge. An error while a path is being judged is
a block for every agent (exit 2, C5): a path nobody could judge is not known to be allowed.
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
GODOT_SUFFIXES = (".tscn", ".scn", ".tres", ".res", ".lmbake", ".import", ".uid")  # with GODOT_FILES and GODOT_DIR: Godot's own (C24)
GODOT_FILES = ("project.godot", "project.binary", "export_presets.cfg", "override.cfg")
GODOT_DIR = ".godot"
REMAP = ".remap"  # C24 too: what Godot makes only in an exported game, and nobody in the game's folder
SETTINGS = "studio.json"
BUILDER_FILES = ("game.json", SETTINGS)
BUILD_FILES = ("global.json", "nuget.config")  # with BUILD_SUFFIXES, any folder: how the tests are built (C5)
PROJECT = ".csproj"
BUILD_SUFFIXES = (PROJECT, ".props", ".targets", ".rsp", ".user")
# Five builders wanted a small program of their own, to ask the rules something, and two wrote the rules again in Python instead.
A_PROGRAM = (" To try out the game you need no program of your own: `python tools/godot_run.py picture <copy> --walk <your folder>/a.txt` plays what the lines "
             "of your file say (the head of templates/godot-game/SimTests/Walk.cs has them all) and shows the state at each `mark`, and `dotnet run "
             "--project <copy>/SimTests -- --play=<your folder>/a.json` lets the stand-in play a round and keeps it, without a picture.")
# A refusal says what one does instead: two agents who only wanted to try something gave it up, and the person said yes to what does not work.
IN_A_COPY = (" To try something out, work in a copy of the game outside of the studio: there these files may be written too, by a command that "
             "names the place and makes no link.")
MY_OWN = (" What you make for yourself, such as a recording or a sheet of pictures, goes into a folder of your own outside of the studio: the scratch "
          "folder that Claude Code names, or `mktemp -d`.")
# What a studio that works by itself reads where no click of the person's would open anything. Nine questions were asked there once, and the game stood still.
NO_YES = ("No yes on the page opens this, and the person does not see this window, so do not ask for it. Go on with what does not need it. When a piece of a "
          "game cannot go on without it, put it aside and write the fault down: `python tools/studio_events.py fault \"<one sentence for the person: what is put "
          "aside>\" --why \"<what went wrong, and where>\" --about \"<slug> T-0001\"`.")
GIT_ATTRIBUTES = ".gitattributes"  # any folder: how git brings two changes of a file together (C5)
TUNING_FILE = "tuning.json"  # any folder: the game reads it from Assets/
MAP_FILE = "game-map.json"  # any folder: a game's decisions about its parts. Keep in step with tools/map_schema.py MAP_FILE.
# The roles there are, for when tools/factory_common.py cannot say: keep in step with its ACTORS.
KNOWN_ROLES = ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "human", "system")
ROLE_SHOWN = 40  # characters of a STUDIO_ROLE that names no role repeated in a message
REQUESTS_DIR = "requests"  # C25, and for every agent
EXPERIMENTS_DIR = "experiments"  # C27, the same
SPEC_DIRS = ("docs",)  # blocked under C3; the other protected folders are C5
RECORD_DIRS = (REQUESTS_DIR, EXPERIMENTS_DIR, "tickets")
DECIDED = re.compile(r'"status"\s*:\s*"(?!draft")\w+"|^given_up:[ \t]*yes\b', re.M)  # in a record: what only the person's word may bring about
PERSONS_PAGES = ("concept.md", "design.md", "direction.md", "kill-criteria.md")  # in a game's docs/: C3 for every agent
STORY = "story.txt"  # in a game's docs/: what happens in it is the person's, and the tech-lead writes it down first. Keep in step with tools/story.py FILE
STYLE, STAR = ("assets", "style.txt"), ("docs", "star")  # in a game: how all of it looks, and the pictures in which the person has chosen that. Keep in step with tools/styles.py
PATTERN_DIRS = ("templates", "catalog")  # in a studio's folder: what lies there is no game of its own
PATH_FIELDS = ("file_path", "notebook_path")
STUDIO_DIR = ".studio"
KEPT_LOG = ("log", "events.jsonl")  # below the studio's folder
CLAUDE_DIR = ".claude"
CLAUDE_FILES = ("claude.md", "claude.local.md", "agents.md", ".mcp.json")  # any folder: read by every agent that works there
GIT_DIR = ".git"  # a folder, or in a copy a file that says where the folder is
GIT_SETTINGS = ("config", "config.worktree", ".gitconfig")  # the last one in the home folder, where .config/git/config is another
WORKTREES_DIR = "worktrees"  # .claude/worktrees/<name> holding a game is a place to work
ENGINE_TESTS = ("assets", "tests")  # the tests that Godot runs
COPY = re.compile(r".+-(t-[0-9]{4,})")  # the folder of a ticket's copy, below COPIES_DIR
COPIES_DIR = ".worktrees"
GUARD_DIRS = ("hooks", "tools", "tests", "catalog", "templates", "dashboard", "log")  # in a studio's folder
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


def plain(path_str, windows=os.name == "nt"):
    r"""The path without a \\?\, \\.\ or \??\ prefix: \\?\C:\x is C:\x, and \\?\UNC\host\share is \\host\share.

    Only Windows has them. Elsewhere //./tmp is /tmp, and without its beginning it would be a folder of the current one.
    """
    text = str(path_str)
    found = DEVICE_PREFIX.match(text) if windows else None
    if not found:
        return text
    return ("\\\\" if found.group(1) else "") + text[found.end():]


def unplaceable(path_str, windows=os.name == "nt"):
    r"""True for such a path that names neither a drive nor a share (\\?\GLOBALROOT\..., \\?\Volume{...}\...).

    Windows opens such a path, but nothing here can say which folder it is in.
    """
    text = str(path_str)
    found = DEVICE_PREFIX.match(text) if windows else None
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


def depths_of(home, p):
    """How deep the folder home is above p, or []. It is known by name, and by the folder itself where p reaches it by
    another spelling (a junction, a short name, a share)."""
    home, depths = located(home), []
    known = names(home)
    if names(p)[:len(known)] == known:
        return [len(known)]
    for folder in p.parents:
        try:
            if os.path.samefile(folder, home):
                depths.append(len(names(folder)))
        except (OSError, ValueError):
            pass
    return depths


def studios_above(p):
    """How deep each studio above p is: every folder that holds a studio.json, this hook's own studio and STUDIO_ROOT."""
    depths = holding(p, "studio.json")
    for home in (STUDIO_HOME, os.environ.get("STUDIO_ROOT")):
        depths += depths_of(home, p) if home else []
    return sorted({depth for depth in depths if depth < len(names(p))}, reverse=True)


def copies_above(parts, games, studios):
    """How deep each ticket's copy above a file is: .worktrees/<slug>-T-0001.

    parts are the file's names; games and studios say how deep those above it are. A .worktrees folder inside a game is
    an ordinary folder, and so is one that the studio itself lies in.
    """
    return [at + 2 for at in range(min(studios, default=0), len(parts) - 2)
            if parts[at] == COPIES_DIR and COPY.fullmatch(parts[at + 1]) and not any(depth <= at for depth in games)]


def guards_the_studio(parts, studios, roots, folders=GUARD_DIRS):
    """True if the file with these names is one of those the studio's agents work under.

    In each studio above it: its hooks/, tools/, catalog/, templates/, dashboard/ and log/ folders, or those of them that
    `folders` names. And any .claude folder between the outermost studio or game above it and the file. A .claude folder
    above them does not count, and neither does .claude/worktrees/<name> where <name> is a studio or a game: that is a
    place to work. Where neither is known (roots is None where no game is), a .claude folder anywhere in the path counts.
    """
    if any(parts[depth] in folders for depth in studios):  # first: the game template is itself a game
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


def of_the_look(parts, games):
    """True for the style of a game and for the pictures of its star, or the folder itself."""
    return any(tuple(parts[depth:]) == STYLE or tuple(parts[depth:depth + 2]) == STAR for depth in games)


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
    # STUDIO_PROJECT is the conversation's: it names no game that an agent of its works on.
    project = os.environ.pop("STUDIO_PROJECT", None) if agent else None
    try:
        import factory_common as fc
        who = fc.asker(payload)
        role, ticket, game = who.role, who.ticket, who.project
    except (Exception, SystemExit):  # helper missing or broken: the environment and the hook's own input still say who is asking
        role, ticket, game = current_role(), os.environ.get("STUDIO_TICKET") or None, None
        if kind == "builder" or (agent and not ours):
            role = "builder"  # nothing here can say where an unknown agent works, so it gets the fewest rights
        elif ours and role != "builder":
            role = kind  # and never the human: that is the one role that may write what the person decides
    finally:
        if project is not None:
            os.environ["STUDIO_PROJECT"] = project
    own = (os.environ.get("STUDIO_TICKET") or "").strip()  # what is no ticket's id has no copy, and the message shows it
    if role != "builder" or not (agent or ours or own):
        return role, ticket, False
    own = own or ticket
    return role, ticket, "%s-%s" % (game, own) if own and game not in (None, "studio") else own or True


def in_a_copy(p, mine=True):
    """True if p lies in a ticket's copy, in the game that it is a copy of: in the one that mine names (see who_asks), and in
    that of STUDIO_TICKET.

    The copy of a game with a repository of its own is that game. In a copy of the studio's repository it is the one with
    the name that the copy begins with: tools/worktree.py takes the slug for that, or the name of the game's folder.
    """
    if len(names(p)) in holding(p / "x", "game.json"):  # the game's own folder: what is put into it lies in the game
        p = p / "x"
    parts, games = names(p), holding(p, "game.json")
    wanted = [name.strip().lower() for name in (mine, os.environ.get("STUDIO_TICKET")) if isinstance(name, str) and name.strip()]
    for copy in copies_above(parts, games, studios_above(p)):
        name = parts[copy - 1]
        ticket = COPY.fullmatch(name).group(1)
        slug = name[:-len(ticket) - 1]
        if all(one in (name, ticket) for one in wanted) and any(
                depth == copy or depth > copy and slug in (parts[depth - 1], slug_of(p, depth)) for depth in games):
            return True
    return False


def slug_of(p, depth):
    """The slug in the game.json of the folder above p that is this deep, in lower case, or None."""
    try:
        import factory_common as fc
        return fc.game_slug(next(folder for folder in p.parents if len(names(folder)) == depth)).lower()
    except (Exception, SystemExit):  # the helper is broken, or no slug stands there: the name of the folder has to do
        return None


def is_scratch(p, games):
    """True if p is a place where somebody only tries something: it lies in no game that studio.json names and under no .git,
    and the game above it, if there is one, is a copy of a game that studio.json names. judge has looked for a studio and a
    ticket's copy above it. False where nobody can say, and for a file with a second name, which `cp -al` gives it: then the
    stricter rules hold.
    """
    try:
        if not p.is_absolute() or os.path.isfile(p) and os.stat(p).st_nlink > 1:
            return False
        import factory_common as fc
        named = fc.load_studio_json()["projects"]
        slugs = [game["slug"].lower() for game in named]
        return (all(slug_of(p, depth) in slugs for depth in games) and not any(depths_of(fc.studio_root() / game["path"], p) for game in named)
                and not any(os.path.lexists(folder / GIT_DIR) for folder in (p, *p.parents)))
    except (Exception, SystemExit):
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


def alone(session):
    """True if this conversation runs the studio by itself, or did, and the person has not written into it since (tools/running.py
    `alone`). Never raises: when that file is broken, the person is there."""
    try:
        import running
        return running.alone(session)
    except (Exception, SystemExit):
        return False


def may_not_write(game):
    """Why the tech-lead may not write the story of this game by hand any more, None while it may. When nobody can say, it may not."""
    try:
        import story
        return story.may_write(game)
    except (Exception, SystemExit) as e:
        return "it cannot be seen whether the person has said yes to it (%s)" % type(e).__name__


def decide(path_str, role, cwd, of_a_ticket=False, session=None, certain=True):
    """Return (control, reason) if the write must be blocked, else None.

    The path is judged as the system resolves it and, where that differs, where it leads as it is written: the write tools
    take .. out of a path first and follow its links then. If its last name is a link, that link is judged too, because rm
    and mv take it and not what it leads to. And the path is judged as it is written, though not for C12: where the
    builder's own copy is reached through a link, the way there lies elsewhere. of_a_ticket: see who_asks. session: the
    conversation that asks, for what it may not do while it works by itself. certain: False when the path is only what is known
    of it before a command runs. Then no file of Godot's counts as one in a place where somebody only tries something.
    """
    cwd = cwd if isinstance(cwd, str) and cwd else None
    for text in readings(path_str):
        resolved, written, judged = located(text, cwd), as_written(text, cwd), []
        followed = located(str(written)) if written is not None and ".." in text else None
        itself = located(str(written.parent)) / written.name if written is not None and written != resolved else None
        for p in (resolved, followed, itself, written):
            if p is None or (p.anchor.lower(), names(p)) in judged:
                continue
            judged.append((p.anchor.lower(), names(p)))
            result = judge(p, text, role, p is not written, of_a_ticket, session, certain)
            if result is not None:
                return result
    return None


def judge(p, path_str, role, real, of_a_ticket=False, session=None, certain=True):
    """Return (control, reason) if a write to the absolute path p must be blocked, else None.

    real: p is a place that the system has resolved. False for the path as it is written, where a link may lie on the way.
    """
    parts = names(p)
    name = parts[-1] if parts else ""

    games, studios = holding(p, "game.json"), studios_above(p)
    lost = unplaceable(path_str) or OF_A_PROCESS.search(str(p).replace("\\", "/"))
    copies = copies_above(parts, games, studios)
    scratch = not studios and not copies and not lost and is_scratch(p, games)
    tried = scratch and certain

    if name.endswith(REMAP) and not tried:
        return ("C24", "C24 scene safety (P3): nobody writes a .remap file (%s). It puts another scene or resource in the place of "
                "the one that it is named after, and Godot itself makes it only in a game that it exports. A scene or a project setting "
                "changes through a script in the game's Assets/Editor/ that Godot runs: `python tools/godot_run.py edit <game> "
                "<script.gd>`.%s" % (p.name, IN_A_COPY))

    if (name in GODOT_FILES or name.endswith(GODOT_SUFFIXES) or GODOT_DIR in parts) and not tried:
        return ("C24", "C24 scene safety (P3): only Godot writes %s. A scene, a resource or a project setting changes "
                "through a script in the game's Assets/Editor/ that Godot runs: `python tools/godot_run.py edit <game> "
                "<script.gd>`. The .uid and .import files of scripts and pictures come and go with `python "
                "tools/godot_run.py sync <game>`.%s" % (p.name, IN_A_COPY))

    # The copy of a game in the studio's own repository: what lies beside that game there becomes the studio's.
    guarded = studios + [copy for copy in copies if copy not in games]

    # .studio as the last name too: a file put where the folder belongs stops the log being made.
    if STUDIO_DIR in parts or is_event_log(p, guarded) or (lost and tuple(parts[-2:]) == KEPT_LOG):
        return ("C16", "C16 event log (P5, P3): nobody edits the event log or anything under .studio/ (%s). It holds what "
                "was decided and what was seen, and the factory's tools write it (tools/studio_events.py emit).%s" % (p.name, MY_OWN))

    if name in GIT_SETTINGS and (GIT_DIR in parts[:-1] or name == GIT_SETTINGS[2] or parts[-3:-1] == [".config", "git"]) and (
            role != "human" or alone(session)):
        return ("C12", "C12 worktree isolation (P4, P3): %s writes git's settings (%s). One line in them can send the next fetch or push to "
                "another place, or start a program. %s" % (
                    ("while the studio works by itself, nobody", p.name, NO_YES) if role == "human" else
                    ("no agent", p.name, "If one is missing or wrong, say so in your answer: the person decides.")))

    page = name in PERSONS_PAGES and any(parts[depth:-1] == list(SPEC_DIRS) for depth in games)
    tale = name == STORY and next((Path(*p.parts[:depth + 1]) for depth in games if parts[depth:-1] == list(SPEC_DIRS)), None)
    theirs = games and (page or tale or name in (MAP_FILE, TUNING_FILE)) and not any(parts[depth] in PATTERN_DIRS for depth in guarded)
    if role == "human" and guards_the_studio(parts, guarded, games, ("hooks", "tools", "dashboard")) and alone(session):
        return ("C3", "C3 spec change control (P6, P3): while the studio works by itself nobody changes its own programs, hooks or .claude "
                "settings (%s). They keep what is the person's to decide, and nobody is there who would see it. %s" % (p.name, NO_YES))
    look = of_the_look(parts, games) and not any(parts[depth] in PATTERN_DIRS for depth in guarded)
    if role == "human" and not look and not (theirs and alone(session)):
        return None
    if scratch and games:  # a copy of the game that is thrown away: nothing in it is a test or a decision
        return None

    if look:
        return ("C3", "C3 spec change control (P6, P3): nobody writes by hand how the game looks (%s). The style and the pictures of its star belong together, and "
                "the person has chosen them: only their click changes them, or `python tools/styles.py take` with their answer. If something cannot be told in this "
                "style, say so in your answer." % p.name)
    if tale and theirs:
        why = None if role == "tech-lead" else "the tech-lead writes it" if role != "human" else "here the studio works by itself, and the tech-lead writes it"
        why = why or may_not_write(tale)
        return why and ("C3", "C3 spec change control (P6, P1): role %r may not write the story in docs/%s by hand: %s. What happens in it is the person's: they change it "
                        "on their page, or you ask them with two or three ways for it (`python tools/question.py ask`). What the studio knows of a moment goes in "
                        "with `python tools/story.py add <game> \"<moment>\"`." % (role, p.name, why))
    if role == "human" and not page:
        return ("C28" if name == MAP_FILE else "C27", "%s (P6, P3): nobody writes %s by hand while the studio works by itself. It holds what the "
                "person decided, and %s." % (("C28 map contract", p.name, "only their answer on the dashboard changes it: `python "
                                              "tools/question.py ask`, with `decides` in the choices") if name == MAP_FILE else (
                    "C27 experiment contract", p.name, "only their pick changes it: `python tools/experiment.py apply`")))
    if role == "human":
        return ("C3", "C3 spec change control (P1, P6): nobody writes docs/%s by hand while the studio works by itself. This page holds the "
                "person's own words, and they come from their answer on the dashboard: ask there (`python tools/question.py ask`, with a "
                "field that has `into`), and once it is answered, `python tools/question.py write <Q-id>` puts their words here." % p.name)

    if lost:
        return ("C5", "C5/C3 test and spec protection (P2, P1): role %r may not write through a "
                "path that does not say for certain which folder it is in (%s): it cannot be checked "
                "against the protected folders. Use the file's ordinary path." % (role, path_str))

    builder = role == "builder"
    # None: no game known, so the whole path is judged. An agent that is not the builder is held inside a game only.
    roots = game_roots(p, real) if builder else games
    # Each root is judged by the names between it and the file (nearest root first). The last name counts too: who
    # writes a file where the folder belongs, or deletes the folder, takes the tests away.
    hits = [part for part in (parts if roots is None else [parts[depth] for depth in roots]) if part in PROTECTED_DIRS]

    if not any(parts[depth] in PATTERN_DIRS for depth in guarded):
        if name == MAP_FILE and (builder or games):
            return ("C28", "C28 map contract (P6, P3): role %r may not edit game-map.json (%s). It holds the person's decisions about "
                    "which parts the game needs and which are done, and they change only on the person's own word, through "
                    "`python tools/game_map.py` in the conversation with them. If something in it looks wrong, say so in your "
                    "answer: the person decides." % (role, p.name))
        if REQUESTS_DIR in hits:
            return ("C25", "C25 request contract (P1, P6): role %r may not write in requests/ (%s). A request holds what the person "
                    "asked for and their yes or no to it. It is written in the conversation with them, and `python "
                    "tools/request.py` records what they say. If something in it looks wrong, say so in your answer: the person "
                    "decides." % (role, p.name))
        if EXPERIMENTS_DIR in hits or name == TUNING_FILE and (builder or games):
            return ("C27", "C27 experiment contract (P6, P3): role %r may not edit experiments/ or tuning.json (%s). Only `python "
                    "tools/experiment.py` writes the record of an experiment and the values the game plays with: the person "
                    "decides which values win, and then qa or tech-lead runs `python tools/experiment.py apply --project-dir "
                    "<game> E-0001`. If something in them looks wrong, say so in your answer: the person decides."
                    % (role, p.name))
        if page:
            return ("C3", "C3 spec change control (P1, P6): role %r may not write docs/%s. This page holds the person's own words. Write what "
                    "you propose into your report: the conversation with the person writes down here what they say." % (role, p.name))

    if role == "system":  # an agent of no studio role: it works for the conversation, also on the studio itself
        return None

    if name in CLAUDE_FILES and (builder or len(parts) - 1 in guarded):
        return ("C3", "C3 spec change control (P1, P2): role %r may not write %s. Every agent that works in the "
                "folder reads it as its instructions, also the ones that grade the work. If something in it is wrong, "
                "stop and escalate to tech-lead or the human." % (role, p.name))

    if name == SETTINGS and guarded and not builder:  # the builder writes none anywhere, see below
        return ("C3", "C3 spec change control (P1, P3): role %r may not edit studio.json. It holds the studio's settings and the limits that "
                "stop an agent (C14), also yours, and belongs to the human. If one is wrong, say so in your answer." % role)

    folders = GUARD_DIRS if builder else tuple(folder for folder in GUARD_DIRS if folder != KEPT_LOG[0])
    if guards_the_studio(parts, guarded, roots, folders):
        return ("C3", "C3 spec change control (P1, P3): role %r may not edit the studio's %s or .claude settings (%s). They are "
                "the rules that the studio's agents work under and belong to the human. If one is wrong, stop and escalate."
                % (role, ", ".join(folders), p.name))

    if role == "qa" and any(parts[depth:depth + 1] == ["assets"] for depth in games) and in_a_copy(p) and judge(p, path_str, "builder", real, False, session, certain) is None:
        return ("C5", "C5 test protection (P2): role 'qa' writes the tests of a ticket and no code of its game. Whoever judges does not build, and a "
                "builder may be at work in the same copy. What is wrong in it you say in your verdict. To see whether a test can fail, copy the game into a "
                "folder of your own outside of the studio, and change it there. From there only your tests come back.")
    if not builder:
        return None

    if GIT_DIR in parts:
        return ("C12", "C12 worktree isolation (P4): role 'builder' may not write git's own files (%s): a hook or a "
                "setting in there runs for whoever uses git next. Work is committed with `python tools/worktree.py "
                "save --project-dir <game> T-0001 -m \"...\"`. If git itself looks wrong, stop and say so." % p.name)

    if name in BUILDER_FILES:
        return ("C3", "C3 spec change control (P1, P3): role 'builder' may not edit %s. game.json is "
                "the game's identity and studio.json holds the studio's settings and budgets; both "
                "belong to the human. If one looks wrong, stop and escalate to tech-lead or the "
                "human." % name)

    if (name in BUILD_FILES or os.path.splitext(name)[1] in BUILD_SUFFIXES) and not (name.endswith(PROJECT) and scratch and of_a_ticket):
        return ("C5", "C5 test protection (P2): role 'builder' may not write %s files (%s). They say how the tests are "
                "built, in the folder they are in and in every folder below it, and the builder does not grade its own "
                "work. If the build itself has to change, stop and escalate to tech-lead or qa.%s"
                % (name if name in BUILD_FILES else os.path.splitext(name)[1], p.name, A_PROGRAM if name.endswith(PROJECT) else ""))

    if name == GIT_ATTRIBUTES:
        return ("C5", "C5 test protection (P2): role 'builder' may not write .gitattributes. It tells git how to bring two changes of the same "
                "file together, also in the tests, and then nobody is asked which of them is right. If git has to treat a file in another "
                "way, stop and escalate to tech-lead or qa.")

    if scratch and of_a_ticket:  # no game above it: such a builder may make the copy and write in it with one command
        return None

    if any(pair == ENGINE_TESTS for pair in zip(parts, parts[1:])) if roots is None else any(
            tuple(parts[depth:depth + 2]) == ENGINE_TESTS for depth in roots):
        return ("C5", "C5 test protection (P2): role 'builder' may not edit Assets/Tests/ (%s). Those are "
                "the tests Godot runs to grade this work; qa writes them. If one fails, escalate to qa "
                "or tech-lead with the failing output." % p.name)
    if hits:
        return ("C3" if hits[0] in SPEC_DIRS else "C5", "C5/C3 test and spec protection (P2, P1): role 'builder' may not "
                "edit tests/, SimTests/ or docs/ (%s). If a test fails, escalate to "
                "qa or tech-lead with the failing output; do not change the test or the spec." % p.name)
    if of_a_ticket and real and (games or studios) and not in_a_copy(p, of_a_ticket):
        return ("C12", "C12 worktree isolation (P4): the builder writes only in the game in its ticket's copy, a folder "
                "like games/.worktrees/<game>-T-0001/games/<game>/ (%s is not in %s). `python tools/worktree.py list "
                "--project-dir <game>` shows the copies there are. An agent keeps the first ticket that it did something for. "
                "If your ticket has no copy, or this is not your ticket, stop and say so."
                % (p.name, "that of " + of_a_ticket if isinstance(of_a_ticket, str) else "one"))
    return None


def runs_on(text):
    """What a game.json says that the game shall run on. One that cannot be read says all that looks like it."""
    try:
        game = json.loads(text.lstrip("\ufeff"))
        return game.get("for") if isinstance(game, dict) else None
    except (ValueError, RecursionError):
        return re.findall(r'"for"\s*:\s*([^,}\n]*)', text) or None


def by_hand(path_str, role, cwd, session, tool_input):
    """(control, reason) when an edit writes a decision of the person's into a record of a game: that a request or an experiment has its yes or
    its no, that a ticket is given up, or what the game shall run on. For every agent, and for a studio that works by itself. The studio's tools
    write that."""
    p = located(as_the_tool_reads(path_str), cwd if isinstance(cwd, str) and cwd else None)
    identity = name_of(p.name) == "game.json"
    if role == "human" and not alone(session) or not identity and (
            p.parent.name.lower() not in RECORD_DIRS or not (p.parent.parent / "game.json").is_file()):
        return None
    try:
        there = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        there = ""
    old, new = tool_input.get("old_string"), tool_input.get("new_string")
    after = tool_input.get("content") if isinstance(tool_input.get("content"), str) else (
        there.replace(old, new, -1 if tool_input.get("replace_all") is True else 1) if old and isinstance(old, str) and isinstance(new, str) else "")
    if identity:
        return None if runs_on(after) == runs_on(there) else (
            "C19", "C19 human gates (P6): nobody writes into game.json by hand what kind of computer a game shall run on (\"for\"). That is the person's: their click on the "
            "game's card, or their answer on the dashboard, with `\"decides\": [\"runs-on laptop\"]` in that choice (`python tools/question.py ask`).")
    if set(DECIDED.findall(after)) <= set(DECIDED.findall(there)):
        return None
    return ("C25", "C25 request contract (P1, P6): nobody writes into %s by hand that it was approved, turned down or given up. That is the person's: "
            "their click on the dashboard, or their answer there, which `python tools/question.py ask` asks for." % p.name)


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
            result = decide(path_str, role, payload.get("cwd"), of_a_ticket, payload.get("session_id")) or by_hand(
                path_str, role, payload.get("cwd"), payload.get("session_id"), tool_input)
        except Exception as e:
            # A path that cannot be judged is not known to be allowed. For every agent that is a
            # block; for the person there is no decision on this one, and the rest are judged.
            result = None if role == "human" else (
                "C5", "C5/C3 test and spec protection (P2, P1): role %r may not write %s: the path "
                "could not be judged (%s), so it cannot be checked against the protected folders. "
                "Stop and escalate to tech-lead or the human." % (role, path_str, e.__class__.__name__))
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
