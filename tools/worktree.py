"""One ticket, one copy of the game, one way back.

Controls: C12 (worktree isolation). On the way back C3, C5, C16 and C24 once more, for what has really changed, and the
checks of tools/checks.py (C7 to C9) for exactly what lands. C1 (no copy for a ticket that was never ready, no landing for
one that has lost what C1 asks for).
Principles: P2 (who builds does not grade), P3 (enforce, don't ask), P4 (small reversible steps), P5 (evidence).

  python tools/worktree.py create --project-dir <game> T-0001
  python tools/worktree.py save   --project-dir <game> T-0001 -m "what changed" [--put-back]
  python tools/worktree.py update --project-dir <game> T-0001 [--put-back]
  python tools/worktree.py verify --project-dir <game> T-0001 [--commit <id>]
  python tools/worktree.py land   --project-dir <game> T-0001 [--without-godot]
  python tools/worktree.py list   --project-dir <game>
  python tools/worktree.py remove --project-dir <game> T-0001 [--force]

<game> is always the game's own folder, never a copy. "The main branch" is the branch that this folder is on, whatever
its name, and "the main folder" is where that branch lies. The copy is the git worktree <game>/../.worktrees/<slug>-T-0001
on a branch of its own, ticket/<slug>-T-0001. Of a repository that holds more than the game (games/<slug> in the studio) it
has the game's folder at its place, <copy>/games/<slug>, and .gitattributes. A game with a repository of its own is the
whole copy.

create  makes the copy from the last commit. Refused when the studio's guards do not run in this session (C12), when the
        ticket was never ready (C1), and when something of the game is not committed, for the copy would lack it. A branch
        that is still there with work that has not landed is taken up again. A copy whose making was cut off is made anew.
save    commits everything in the copy, for whoever asks (factory_common.current_role). Each file that changed is judged
        first, by hooks/protect_tests.py and for that role, however it was written: what a builder's own program wrote went
        past the hooks and ends here. What only Godot writes (C24) may be saved, for tools/godot_run.py writes it; when such
        a file lies in a folder that this role may not write, that folder's rule holds. In tickets/ the builder may fill in
        the Evidence of its own ticket and nothing else. In the stages review and qa the builder saves nothing: there somebody
        looks at what it has handed over. The commit ends with the lines Studio-Ticket and Studio-Role. --put-back takes back
        what this role may not change, and saves the rest. What .gitignore names is never saved, and is named.
update  brings the main branch into the copy. Where both changed the same lines, the places are marked in the files, and
        whoever solves them saves. land does the same by itself as long as there is nothing to solve. --put-back takes back
        what was brought in and is not saved.
verify  records the yes of qa, the reviewer or the person, for what is saved at that moment (event ticket.verified). What is
        saved later has no yes, and to send the ticket back takes the yes back. qa says it in stage qa only. Some things a yes
        would take in without a word: a test that was saved and is gone, a merge that takes work of the main branch back, what
        came while somebody looked, what the one who says yes has built itself. Then nothing is recorded at first and they are
        named. With --commit and the id of the newest commit whoever has looked at them says yes all the same.
land    brings the ticket into the game, one ticket at a time; see `land` below. The builder may not (C12).
list    shows each copy: the ticket's stage, whether all is saved, how far it is ahead of the main branch and behind it.
remove  takes the copy away. Refused while it holds something that is not saved or has not landed. With --force the branch
        stays when it has commits of its own, and what was not saved is kept for some weeks in a commit without a name. When
        that is not possible nothing is deleted. While a program has a file of the copy open, all of it stays, and the same
        command does it later.

What was saved for a ticket lands with it, and nothing else. Work of another ticket that the main branch does not have is
refused (C12). And the main branch counts as it is now: "Squash and merge" and git commit --amend write it anew, and what a
copy still holds of the old one does not come back with the ticket.

A program that a builder writes and starts reaches past the hooks, and further than the ticket's copy: to what judges the
ticket. So `verify` and `land` stop (C3) when the studio's own files (STUDIO_OWN below), or tests/, SimTests/ and Assets/ in
the game's own folder, hold a change that is not committed, and when the ticket itself asks for something else there than in
the last commit.

A ticket's stage is kept in the game's own folder and nowhere else (tools/ticket.py move). So `save` puts the stage line
of a ticket in the copy back as it was, and Evidence written in the copy never meets another stage at the landing. And the
checks of a landing see every ticket in the stage that it has there.

Where the studio's guards do not run in a session, nobody can tell an agent from the person. There the builder's rules hold
for everybody: no test is saved, nobody says yes, nothing lands.

Every refusal ends with exit code 1 and says what to do next. Whatever stops a landing, the main branch and the files in
the main folder are then as they were before. When a console was closed or a computer went off while git wrote them, the
next command of this tool puts them in order first (`mend`).
"""
import argparse
import collections
import contextlib
import functools
import glob
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402
import studio_events  # noqa: E402
import ticket as ticket_tool  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import protect_tests  # noqa: E402

CHECKS = Path(__file__).resolve().parent / "checks.py"
MAY_HAVE_A_COPY = ("ready", "building", "review", "qa")  # C1 was checked on the way to ready
MAY_LAND = ("review", "qa")
JUDGES = ("qa", "reviewer", "human")  # whose yes counts
ONE_TICKET = ("builder", "qa", "reviewer")  # an agent in such a role keeps one ticket for as long as it lives
ROUNDS = 3  # how often a landing begins again because the main branch has moved
BESIDE = (".uid", ".import")  # what Godot writes beside a script and beside a picture, whoever made that
# What judges a ticket and what every agent and every new game begins with; and of a game what it is tested by and made of.
STUDIO_OWN = ("hooks", "tools", "catalog", "templates", "dashboard", "tests", ".claude", "CLAUDE.md", "studio.json")
GAME_OWN = ("tests", "SimTests", "Assets")
# In .claude, and never committed: what this person allowed for good, and a whole studio that Claude Code made to work in.
NOT_KEPT = (".claude/settings.local.json", ".claude/worktrees/")
LONG_PATHS = os.name == "nt"  # there many programs open no file whose path is longer than about 260 characters
LONGEST = 240
SHOWN = 10  # files named in a message
GONE = ".gone-"  # so begins the name of a folder that was a copy and is to be deleted. No game's slug begins with a dot
UNKNOWN = ("%s is no copy that git knows, so it was left alone. Look at what is in it, and delete it by hand when nothing "
           "there is needed.")
GIT_NEEDED = (2, 38)  # `git merge-tree --write-tree`
GIT_LIMIT = 600  # seconds for one git command
# Git takes these before it looks at the folder it is started in. They are set inside a git hook, and mean another place.
_NOT_OURS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
_BUSY = re.compile(r"(?:\.lock'?|could not lock config file .*): File exists")  # another git is at work there
_LOCK = re.compile(r"(?:create '(.+)\.lock'|could not lock config file (.+)): File exists")  # the file that it has there: this, .lock
_LOCK_OF_A_COPY = re.compile(r"[\\/]worktrees[\\/][^\\/]+-T-[0-9]{4,}[\\/][^\\/]+\.lock")
_PAUSES = (0.05, 0.1, 0.2, 0.4, 0.8, 1.6)  # seconds
# Of the lines of git that the messages here give, hooks/shell_guard.py refuses these to every agent, and more to the builder.
NO_AGENT = ("add", "commit", "stash", "reset", "merge", "rebase", "cherry-pick", "revert")
NO_BUILDER = NO_AGENT + ("switch", "branch", "worktree", "checkout", "rm")
_GIT_LINE = re.compile(r"""(?m)(?:^|  |: |\()git (?:-C (?:"[^"\n]*"|'(?:[^'\n]|'')*'|\S+) )?([a-z-]+)\b(?! failed| did not)""")
_HELD = re.compile(r"Permission denied|Access is denied|used by another process|unable to unlink", re.I)
_MARKS = re.compile(r"^(?:<{7}|>{7})(?: |$)", re.M)  # what git puts around a place that both sides changed
_EVIDENCE = re.compile(r"^##[ \t]+Evidence[ \t]*$.*?(?=^##[ \t]|\Z)", re.S | re.M | re.I)  # as records.section_text reads it
_NO_TEXT = re.compile("[\0\udc80-\udcff]")  # in what `git` below gave: bytes that no UTF-8 text has
_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
# What every build, every start and every editor makes anew. No other file that .gitignore names is passed over without a word.
_GENERATED = re.compile(r"(?:SimTests/(?:bin|obj)|\.godot|\.studio|\.vs|\.vscode|\.idea)/|(?:.+/)?__pycache__/|.+\.pyc$")
_MAKING = "studio-making-"  # so begins the name of a file that is there while a copy is made, beside what all copies share
_BEGUN = "studio-forward.json"  # what `forward` is doing in a folder, for whoever finds it cut off there

Said = collections.namedtuple("Said", "code out err")  # what a git command gave
Place = collections.namedtuple("Place", "game slug shown top prefix common branch role why")  # see find_place
Copy = collections.namedtuple("Copy", "ticket folder game branch")
Change = collections.namedtuple("Change", "letter path mode id")  # A new, D gone, M or T changed; the new mode, the new id
Commit = collections.namedtuple("Commit", "id parents ticket says subject")  # ticket, says: its last lines, or ""
Way = collections.namedtuple("Way", "own base")  # see way_of


class Stop(Exception):
    """The command ends here. The message says why, and what to do next."""


class Blocked(Stop):
    """A control says no. The first line of the message goes into the event log too."""

    def __init__(self, control, message, **data):
        super().__init__(message)
        self.control, self.data = control, data


# --------------------------------------------------------------------------- names and words
def slug_of(game):
    """The game's slug for worktree and branch names, else the folder name. Never raises."""
    return fc.game_slug(game) or game.name


def worktree_path(game, ticket):
    return (game / ".." / ".worktrees" / ("%s-%s" % (slug_of(game), ticket))).resolve()


def asking():
    """(role, why): whom this command runs for, and why the builder's rules hold for somebody who is not the builder, or "".

    They hold for an agent that is none of the studio's, for these commands work on a ticket's copy (factory_common.asker).
    And they hold for everybody where the studio's guards do not run: nobody can tell an agent from the person there.
    """
    role, unguarded = fc.current_role(), fc.guards_seen()
    if unguarded and role != "builder":
        return "builder", " Nobody can tell here whether an agent asks or the person, so the builder's rules hold: %s." % (
            unguarded.rstrip("."))
    if role == "system":
        return "builder", " An agent that is none of the studio's is held to the builder's rules here."
    return role, fc.role_note()


def printable(text):
    """The text with each character that UTF-8 cannot hold as its escape. A file name on Linux may be any bytes."""
    return str(text).encode("utf-8", "backslashreplace").decode("utf-8")


def seen_from_studio(path):
    """A path as it is seen from the studio's folder, where every command is started. One that lies elsewhere is whole."""
    try:
        return Path(path).relative_to(fc.studio_root()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def as_typed(path):
    """A path as a command takes it. Between double quotes bash and PowerShell put something else for $ and `, and bash also
    for !."""
    text = seen_from_studio(path)
    if text[:1] in ("-", ":"):  # an option for every command, and a pattern for git
        text = "./" + text
    if re.fullmatch(r"[A-Za-z0-9_./:-]+", text):
        return text
    if not re.search(r"[$`!\"]", text):
        return '"%s"' % text
    return "'%s'" % text.replace("'", "''") if os.name == "nt" else shlex.quote(text)


def command(place, name, tid, more=""):
    return "python tools/worktree.py %s --project-dir %s %s%s" % (name, place.shown, tid, more)


def in_game(place, path):
    """A path of the repository as seen from the game's folder. One that lies outside the game is whole."""
    return path[len(place.prefix):] if path.startswith(place.prefix) else path


def some(names):
    """The first names of a list, one in each line, and how many more there are."""
    names = [printable(name) for name in names]
    return "\n".join(["  " + name for name in names[:SHOWN]]
                     + (["  and %d more" % (len(names) - SHOWN)] if len(names) > SHOWN else []))


def counted(n, noun):
    return "%d %s%s" % (n, noun, "" if n == 1 else "s")


def typed(paths):
    return " ".join(as_typed(path) for path in paths)


def not_yours(text):
    """What a message has to end with when an agent reads it, and it holds a line of git that hooks/shell_guard.py refuses to that
    agent. Else ""."""
    role = asking()[0]
    if role == "human" or fc.guards_seen():
        return ""
    refused = [word for word in dict.fromkeys(_GIT_LINE.findall(text)) if word in (NO_BUILDER if role == "builder" else NO_AGENT)]
    return "\n(A hook refuses %s to you. Put the whole line into your answer: the conversation with the person runs it.)" % (
        " and ".join("git " + word for word in refused)) if refused else ""


# --------------------------------------------------------------------------- git
def git(folder, *words, given="", index=None, nobody=False, fine=(0,)):
    """Run git in a folder and return what it Said. given: what it reads; index: another file than the folder's own index;
    nobody: what it commits is on no branch, so it needs no name, and works where git knows none.

    Raises Stop with git's own words when it ends with a code that is not in `fine` (None: any is fine). Another git that is
    at work in the same repository holds a lock file for a moment: then this one waits and asks again. One that was killed
    has left it there, and in the copy of a ticket it is taken away (`_let_go`).
    """
    program = shutil.which("git")
    if program is None:
        raise Stop("git was not found. Install it, and open a new console so that it is on the PATH.")
    env = {k: v for k, v in os.environ.items() if k.upper() not in _NOT_OURS}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LANGUAGE="en")
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    if nobody:
        env.update({"GIT_%s_%s" % (who, what): "worktree.py" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")})
    # No fsmonitor: git would leave a program running that keeps the copy open. The last two: a merge comes out the same
    # whatever this computer's settings are, with the marks that `update` tells of, and a new file stays where it was put.
    cmd = [program, "--literal-pathspecs", "-c", "core.quotePath=false", "-c", "core.longPaths=true",
           "-c", "core.fsmonitor=false", "-c", "merge.conflictStyle=merge", "-c", "merge.directoryRenames=false",
           "-C", str(folder)] + [str(word) for word in words]
    for pause in _PAUSES + (None,):
        try:
            ran = subprocess.run(cmd, input=given.encode("utf-8", "surrogateescape"), capture_output=True, env=env,
                                 timeout=GIT_LIMIT)
        except subprocess.TimeoutExpired:
            raise Stop("git %s did not end within %d minutes, so it was stopped." % (words[0], GIT_LIMIT // 60))
        except OSError as e:
            raise Stop("git could not be started: %s" % e)
        said = Said(ran.returncode, ran.stdout.decode("utf-8", "surrogateescape"),
                    ran.stderr.decode("utf-8", "replace").strip())
        busy = said.code != 0 and _BUSY.search(said.err)
        if not busy and (fine is None or said.code in fine):
            return said
        if not busy or pause is None:
            break
        time.sleep(pause)
    lock = _LOCK.search(said.err)
    lock = Path(folder) / ((lock[1] or lock[2]) + ".lock") if lock else None
    if lock and _LOCK_OF_A_COPY.search(str(lock)) and _let_go(lock):
        return git(folder, *words, given=given, index=index, nobody=nobody, fine=fine)
    if fine is None:
        return said
    if lock:
        raise Stop(told_locked(folder, lock))
    raise Stop("git %s failed in %s:\n%s%s" % (
        words[0], folder, said.err or said.out.strip() or "exit code %s" % said.code,
        "\nAnother program may have the file open, such as Godot or an editor. Close it and run this again."
        if _HELD.search(said.err) else ""))


def told_locked(folder, lock):
    return ("git can do nothing in %s as long as this file is there:\n  %s\nAnother git is at work there, or one was killed "
            "and has left it. Run this again in a minute. When the file is still there and nobody uses git, delete it."
            % (folder, lock.as_posix()))


def _let_go(lock):
    """Delete a lock file that a killed git has left. Returns whether it is gone.

    A git that is still at work has the file open. Windows then deletes it for nobody. Linux does, so there every program is
    looked at first. Where nobody can tell, the file stays.
    """
    try:
        if os.name != "nt":
            held, seen = os.path.realpath(str(lock)), glob.glob("/proc/[0-9]*/fd/*")
            if not seen:
                return False
            for link in seen:
                with contextlib.suppress(OSError):
                    if os.readlink(link) == held:
                        return False
        lock.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def commit_of(folder, name):
    """The full id of the commit that a name stands for, or None."""
    said = git(folder, "rev-parse", "-q", "--verify", name + "^{commit}", fine=(0, 1, 128))
    return said.out.strip() if said.code == 0 else None


def tree_of(folder, name):
    return git(folder, "rev-parse", "--verify", name + "^{tree}").out.strip()


def branch_of(folder):
    """The branch that a folder is on, or "". With a tag of the same name git's short form would not be the name alone."""
    return git(folder, "symbolic-ref", "-q", "HEAD", fine=(0, 1)).out.strip().replace("refs/heads/", "", 1)


def holds(folder, newer, older):
    """True when all that is in the commit `older` has come into the commit `newer`."""
    return git(folder, "merge-base", "--is-ancestor", older, newer, fine=(0, 1)).code == 0


def between(folder, old, new):
    """[Change] of every file that differs between two commits or trees. A file that was moved is one gone and one new."""
    said = git(folder, "diff-tree", "-r", "--raw", "-z", "--no-renames", "--ignore-submodules=none", old, new)
    words, found = said.out.split("\0"), []
    for facts, path in zip(words[::2], words[1::2]):  # ":100644 100644 <old id> <new id> M", then the path
        _, mode, _, new_id, letter = facts.split(" ")
        found.append(Change(letter[:1], path, mode, new_id))
    return found


def changes(folder, *where):
    """{path: two letters} of what is not committed in a folder, or in these places of it, as `git status` says it. A new
    file has "??"."""
    where = [place for place in where if place]
    said = git(folder, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--ignore-submodules=none",
               *(["--"] + where if where else []))
    return {entry[3:]: entry[:2] for entry in said.out.split("\0") if entry}


def files_of(folder, commit, where=""):
    """Every file of a commit, or of one folder of it."""
    said = git(folder, "ls-tree", "-r", "-z", "--name-only", "--full-tree", commit, *(["--", where] if where else []))
    return [path for path in said.out.split("\0") if path]


def text_in(folder, tree, path):
    """The text of a file in a commit or a tree, or None when it is not there."""
    said = git(folder, "cat-file", "blob", "%s:%s" % (tree, path), fine=(0, 128))
    return said.out.replace("\r\n", "\n") if said.code == 0 else None


@functools.lru_cache(maxsize=None)
def git_home(folder):
    """Where git keeps what belongs to this folder alone."""
    return Path(git(folder, "rev-parse", "--absolute-git-dir").out.rstrip("\r\n"))


def under_way(folder):
    """What was begun with git in a folder and has not ended: "merge", "rebase" and so on, else None."""
    home = git_home(folder)
    for name, word in (("MERGE_HEAD", "merge"), ("rebase-merge", "rebase"), ("rebase-apply", "rebase"),
                       ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert")):
        if (home / name).exists():
            return word
    return None


def _same(a, b):
    try:
        return os.path.samefile(str(a), str(b))
    except OSError:
        return False


def _deleted(folder):
    """Delete a folder with all that is in it, as far as that is possible. Returns whether it is gone."""
    whole = str(folder)
    if os.name == "nt" and re.match(r"[A-Za-z]:", whole):
        whole = "\\\\?\\" + whole  # so Windows finds a file however long its path is
    for pause in (0.2, 0.8, 0):  # a program may have a file open for a moment only, such as one that looks for viruses
        shutil.rmtree(whole, ignore_errors=True)
        if not folder.exists():
            return True
        for path, _, names in os.walk(whole):  # Windows deletes no file that is marked as read-only
            for file in [os.path.join(path, name) for name in names]:
                with contextlib.suppress(OSError):
                    if not os.path.islink(file):  # what a link leads to is somebody else's
                        os.chmod(file, stat.S_IWRITE | stat.S_IREAD)
        time.sleep(pause)
    return False


# --------------------------------------------------------------------------- the game and its copies
def find_place(project_dir):
    """Where a game lies and who asks, as a Place. Raises Stop when the folder is a copy or no game, or when nothing could
    land there.

    game: its folder; shown: the same as it is written in a command; top: the main folder; prefix: the game's folder as seen
    from there, "games/pong/", or "" for a repository of its own; common: where git keeps what all copies share; branch: the
    main branch; role and why: see `asking`.
    """
    game = Path(project_dir).resolve()
    tid = fc.copy_of(str(game))[1]
    if tid:
        own = fc.own_game(game)
        raise Stop("%s is the copy of %s. Give the game's own folder%s." % (game, tid, ": " + as_typed(own) if own else ""))
    if not (game / "game.json").is_file():
        raise Stop("%s is no game: it has no game.json." % game)
    slug = slug_of(game)
    if not studio_events.SLUG_RE.match(slug) or ".." in slug or slug.endswith((".", ".lock")):  # git has no such branch
        raise Stop("game.json gives the game the slug %r. A copy and its branch carry that name, so it has to be a short "
                   "one such as pong (C7)." % slug)
    said = git(game, "--version").out.strip()
    if tuple(int(n) for n in re.findall(r"\d+", said)[:2]) < GIT_NEEDED:
        raise Stop("this git is too old (%s). Version %d.%d or later is needed." % ((said,) + GIT_NEEDED))
    said = git(game, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", "--show-prefix",
               fine=(0, 128))
    if said.code:
        raise Stop("%s is in no git repository that can be used, so its tickets can have no copies. git says: %s"
                   % (game, said.err))
    top, common, prefix = said.out.split("\n")[:3]
    if commit_of(game, "HEAD") is None:
        raise Stop("nothing is committed in %s yet, and a copy is made from the last commit. Commit the game first: "
                   "git add -A, then git commit." % top)
    branch = branch_of(game)
    if not branch:
        raise Stop(_on_no_branch(game, top))
    if re.fullmatch(r"ticket/.+-T-[0-9]+", branch):
        raise Stop("%s is on %s, which is the branch of a ticket. What lands there is not in the game. Go back first:  "
                   "git -C %s switch -" % (top, branch, as_typed(top)))
    return Place(game, slug, as_typed(game), Path(top), prefix, Path(common), branch, *asking())


def _on_no_branch(game, top):
    """What to say when the main folder is on no branch: why nothing can be done, and the way back."""
    begun, at = under_way(game), as_typed(top)
    if begun:
        return ("%s is on no branch, for a git %s has not ended, so there is nothing a ticket could land on. End it, or take it "
                "back:  git -C %s %s --abort" % (top, begun, at, begun))
    names = [name for name in git(game, "for-each-ref", "--format=%(refname)", "refs/heads/").out.split()
             if not re.fullmatch(r"refs/heads/ticket/.+-T-[0-9]+", name)]
    before = git(game, "rev-parse", "-q", "--symbolic-full-name", "@{-1}", fine=None).out.strip()  # where it was last
    name = before if before in names else names[0] if len(names) == 1 else ""
    text = "%s is on no branch (git calls that a detached HEAD), so there is nothing a ticket could land on. %s" % (top, (
        "Go back to the branch:  git -C %s switch %s" % (at, as_typed(name[len("refs/heads/"):])) if name else
        "Go to the branch first. These are there:\n%s\ngit -C %s switch, and the name behind it"
        % (some(name[len("refs/heads/"):] for name in names), at)))
    made = git(game, "log", "--format=%h \"%s\"", "HEAD", "--not", "--branches").out.splitlines()
    if made:
        text += ("\nThese commits were made there, and they are on no branch:\n%s\nTo keep them, before you go:  git -C %s branch "
                 "kept-%s" % (some(made), at, made[0].split()[0]))
    return text


def copy_for(place, tid):
    folder = worktree_path(place.game, tid)
    return Copy(tid, folder, folder / place.prefix if place.prefix else folder, "ticket/%s-%s" % (place.slug, tid))


def ticket_file(place, tid):
    """The path of a ticket in the repository."""
    return "%stickets/%s.md" % (place.prefix, tid)


def read_ticket(place, tid):
    """(fields, text) of a ticket, as the game's own folder has it."""
    path = place.game / "tickets" / (tid + ".md")
    try:
        return records.split_front_matter(records.read_text(path))
    except FileNotFoundError:
        raise Stop("there is no ticket %s: %s is missing." % (tid, path))
    except OSError as e:
        raise Stop("%s cannot be read: %s" % (tid, e))


def stage_of(place, tid):
    return read_ticket(place, tid)[0].get("stage", "backlog").strip().lower()


def with_stage(text, stage):
    """A ticket's text with this stage. A text without front matter has no stage, and stays as it is."""
    return records.set_front_matter(text, "stage", stage) or text


def log_in(place):
    """The path of the event log in the repository of a game, or "" for a repository of its own: there the log is the studio's."""
    try:
        return Path(fc.events_path()).resolve().relative_to(place.top.resolve()).as_posix()
    except ValueError:
        return ""


def is_ticket(place, path):
    return re.fullmatch(re.escape(place.prefix) + r"tickets/T-[0-9]+\.md", path) is not None


def worktrees(place):
    """{folder: {word: what stands behind it}} of every worktree that git knows here, also of one whose folder is gone."""
    said = git(place.top, "worktree", "list", "--porcelain", "-z").out
    found = [dict(line.partition(" ")[::2] for line in entry.split("\0") if line) for entry in said.split("\0\0")]
    return {Path(facts["worktree"]).resolve(): facts for facts in found if facts}


def known_folders(place):
    """{folder: branch} of the same."""
    return {folder: facts.get("branch", "").replace("refs/heads/", "", 1) for folder, facts in worktrees(place).items()}


def _leads_to(file):
    """The path that git has written into the file .git of a copy, or into the file gitdir of the folder it keeps for that copy.
    It is a whole one, or since git 2.48 also one as seen from there. None when there is no such file."""
    try:
        return file.parent / file.read_text(encoding="utf-8", errors="surrogateescape").strip().replace("gitdir: ", "", 1)
    except OSError:
        return None


def found_again(place, folder):
    """Tell git where a copy is, when the studio's folder was moved, or is itself a copy of another one with all that was in it.

    A copy and its repository know each other by their whole paths, and git does not look any further. `git worktree repair` is
    of no use here: in a studio that was copied it takes the copies away from the other one.
    """
    link, homes = folder / ".git", place.common / "worktrees"
    if link.is_file():
        home = homes / (_leads_to(link) or link).name
    elif folder.is_dir() and not link.exists():  # somebody deleted the file
        home = next((home for home in homes.glob("*") if os.path.abspath(str(_leads_to(home / "gitdir"))) == str(link)), homes)
    else:
        return
    there = _leads_to(home / "gitdir")
    if there is None or _same(there, link) and _same(_leads_to(link) or link, home):
        return
    if not _same(there, link) and _same(_leads_to(there) or there, home):  # it was moved with git, and is in use there
        return
    records.write_atomic(link, ("gitdir: %s\n" % home.as_posix()).encode("utf-8", "surrogateescape"), own_temp=True)
    records.write_atomic(home / "gitdir", (link.as_posix() + "\n").encode("utf-8", "surrogateescape"), own_temp=True)


def half_made(place, copy):
    """True when the making of a copy was cut off or has not ended yet, so that nobody can have worked in it."""
    return copy.folder.is_dir() and ((place.common / (_MAKING + copy.folder.name)).exists()
                                     or [path.name for path in copy.folder.iterdir()] == [".git"])


def index_again(place, copy):
    """Where git has lost its list of the files in a copy, or cannot read it, it gets a new one. Then all that differs from the
    last commit counts as not saved, and no file has changed."""
    said = git(copy.folder, "ls-files", "-z", fine=(0, 128))
    if said.out:
        return
    if said.code:
        if "index" not in said.err:
            raise Stop("git cannot say what is in %s: %s" % (copy.folder, said.err))
        (git_home(copy.folder) / "index").unlink(missing_ok=True)
    git(copy.folder, "read-tree", "HEAD")
    if place.prefix:
        git(copy.folder, "sparse-checkout", "reapply")


def open_copy(place, tid):
    """The copy of a ticket, there and in order. Else Stop, with what is wrong."""
    copy = copy_for(place, tid)
    if not copy.folder.is_dir():
        left = commit_of(place.top, "refs/heads/" + copy.branch)
        raise Stop("%s has no copy.%s Make one: %s" % (tid, " Its branch %s is still there, and create goes on from it."
                                                       % copy.branch if left else "", command(place, "create", tid)))
    if half_made(place, copy):
        raise Stop("the copy of %s is not whole. It is being made at this moment, or its making was cut off. This makes it whole: "
                   " %s" % (tid, command(place, "create", tid)))
    said = git(copy.folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", fine=(0, 128)).out
    top, common = (said.split("\n") + ["", ""])[:2]
    if not _same(top, copy.folder) or not _same(common, place.common):  # git would answer for the studio around it
        raise Stop("%s is no copy that git knows. Look at what is in it. When nothing there is needed, delete the folder "
                   "and run create again." % copy.folder)
    mend(place, copy.folder, copy)
    index_again(place, copy)
    begun = under_way(copy.folder)
    if begun and begun != "merge":
        raise Stop("a git %s was begun in the copy of %s and has not ended. End it, or take it back: git -C %s %s --abort"
                   % (begun, tid, as_typed(copy.folder), begun))
    branch = branch_of(copy.folder)
    if branch != copy.branch:
        raise Stop(_off_its_branch(place, copy, branch))
    return copy


def made_elsewhere(place, copy):
    """[Commit] that are where a copy stands and neither on the ticket's branch nor in the main branch: it has left its branch."""
    known = [name for name in ("refs/heads/" + copy.branch, "refs/heads/" + place.branch) if commit_of(place.top, name)]
    return commits_in(place, commit_of(copy.folder, "HEAD"), *["^" + name for name in known])


def _off_its_branch(place, copy, branch):
    """What to say when a copy is on another branch than its ticket's: what was made there, and the way back."""
    at, text = as_typed(copy.folder), "the copy of %s is on %s and not on its own." % (
        copy.ticket, "the branch " + branch if branch else "no branch")
    if commit_of(place.top, "refs/heads/" + copy.branch) is None:
        return "%s Its own is gone. This makes it again, with all that is in the copy:  git -C %s switch -c %s" % (
            text, at, copy.branch)
    back, made = "git -C %s switch %s" % (at, copy.branch), made_elsewhere(place, copy)
    if not made:
        return "%s Go back there:  %s" % (text, back)
    text += " These commits were made there, and the ticket's branch does not have them:\n%s\n" % named(made)
    if holds(place.top, commit_of(copy.folder, "HEAD"), "refs/heads/" + copy.branch):
        return "%sTo go back with them:  git -C %s switch -C %s\nTo go back without them:  %s" % (text, at, copy.branch, back)
    return "%sThe ticket's branch has gone on without them. Go back there:  %s\nTo bring them along, after that:  git -C %s " \
           "cherry-pick %s" % (text, back, at, " ".join(commit.id[:12] for commit in made))


def unsaved(place, copy):
    """{path: two letters} of what is in the copy and not saved.

    When somebody put a file into the copy outside the game's folder and took it away again, git goes on missing the file
    that the repository has at that place. Then it is told once more that this copy never held it.
    """
    found = changes(copy.folder)
    if place.prefix and any(state[1] == "D" and not path.startswith(place.prefix) for path, state in found.items()):
        git(copy.folder, "sparse-checkout", "reapply")
        found = changes(copy.folder)
    return found


def left_out(place, copy):
    """What lies in the game in a copy and is never saved, because .gitignore names it: files, and whole folders with a / at the
    end. What every build makes anew does not count."""
    said = git(copy.folder, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--ignored=matching")
    found = [entry[3:] for entry in said.out.split("\0") if entry.startswith("!! " + place.prefix)]
    return [path for path in found if not _GENERATED.match(in_game(place, path))]


def settled_copy(place, tid, so):
    """The copy of a ticket with everything saved. `so` says what cannot be done otherwise."""
    copy = open_copy(place, tid)
    how = command(place, "save", tid, ' -m "..."')
    if under_way(copy.folder):
        no_foreign_merge(place, copy, so)
        raise Stop("%s was brought into the copy of %s and that is not saved yet, so %s. Solve what is marked in the files, "
                   "then:  %s\nOr take it back:  %s"
                   % (place.branch, tid, so, how, command(place, "update", tid, " --put-back")))
    left = unsaved(place, copy)
    if left:
        raise Stop("not everything in the copy of %s is saved, so %s:\n%s\nWhoever wrote it saves it: %s"
                   % (tid, so, some(in_game(place, path) for path in left), how))
    return copy


def foreign(place, copy):
    """[Commit] that a merge which was begun in a copy brings in, and that the main branch has not and never had."""
    heads = (git_home(copy.folder) / "MERGE_HEAD").read_text(encoding="ascii", errors="replace").split()
    main = main_tip(place)
    return commits_in(place, *heads, "^" + main, *["^" + state for state in once_main(place, copy.ticket, main)])


def no_foreign_merge(place, copy, so):
    other = foreign(place, copy)
    if other:
        raise Blocked("C12", "C12 worktree isolation (P4): somebody began to bring something else than %s into the copy of %s, so %s:"
                      "\n%s\nEach ticket lands by itself, with a yes of its own. When that work is needed here, it lands first, and "
                      "then `update` brings it. Take this back:  %s" % (
                          place.branch, copy.ticket, so, named(other), command(place, "update", copy.ticket, " --put-back")))


@contextlib.contextmanager
def one_at_a_time(place, name, wait, otherwise):
    """Only one command of this kind is at work in the repository. While another one is, Stop with `otherwise`."""
    try:
        with records.locked(place.common / name, wait):
            yield
    except records.Busy as e:
        raise Stop("%s (%s)" % (otherwise, e))


# --------------------------------------------------------------------------- who may change what
def _but_its_evidence(text):
    return _EVIDENCE.sub("", with_stage(text, "-")).rstrip()


def _judge(place, copy, role, old, new, change):
    """(control, reason) when this role may not make this change, else None."""
    if change.mode == "120000":
        return "C12", "is a link to another place, and nobody can say what the game would find there on another computer."
    if change.mode == "160000":
        return "C12", "is a git repository of its own, so the game would lack its files. Delete the .git folder in it."
    if not change.path.startswith(place.prefix):
        return "C12", ("lies outside the game's folder, and a ticket changes nothing there. The game is in %s"
                       % as_typed(copy.game))
    file = copy.folder / change.path
    said = protect_tests.decide(str(file), role, str(copy.folder))
    if said and said[0] == "C24":
        # tools/godot_run.py lets Godot write its files, and tools/checks.py --godot judges them. Their folder still counts.
        said = protect_tests.decide(str(file.with_name("x")), role, str(copy.folder))
        if said and said[0] == "C24":
            return "C24", ("Godot makes the folder .godot anew on every computer, so it is never saved. .gitignore has to "
                           "name it.")
        if file.suffix.lower() in BESIDE:
            return None
    if said:
        return said
    inside = in_game(place, change.path)
    if role == "builder" and inside.lower().startswith("tickets/"):
        then, now = [text_in(copy.folder, tree, change.path) for tree in (old, new)]
        mine = inside == "tickets/%s.md" % copy.ticket and None not in (then, now)
        if mine and _but_its_evidence(then) == _but_its_evidence(now):
            return None
        return "C3", ("C3 spec change control (P1): a ticket says what is wanted, so role 'builder' may write in the "
                      "section Evidence of its own ticket and nowhere else in tickets/. (A line that begins with ## starts "
                      "another section.) If the ticket is wrong, stop and escalate to tech-lead or the human.")
    return None


def judge(place, copy, role, old, new):
    """[(control, Change, reason)] of what this role may not have changed between two commits or trees."""
    found = []
    for change in between(copy.folder, old, new):
        said = _judge(place, copy, role, old, new, change)
        if said:
            found.append((said[0], change, said[1]))
    return found


def told_off(place, found):
    """What `judge` found in words: the files, one in each line, and below them each rule once."""
    word = {"A": "new", "D": "gone"}
    lines, rules = [], {}
    for control, change, reason in found:
        lines.append("%-4s %-8s %s" % (control, word.get(change.letter, "changed"), in_game(place, change.path)))
        rules.setdefault(control, "%s %s" % (printable(in_game(place, change.path)), reason) if control == "C12" else reason)
    return "\n".join([some(lines)] + list(rules.values()))


# --------------------------------------------------------------------------- what the event log says
def kept_events(place):
    """The events of this game, in the order of time. What stands there from before the game was made belongs to an older
    game of that name."""
    files = []
    for path in (fc.events_path(), fc.trace_path()):
        with contextlib.suppress(OSError):
            files.append((path, os.stat(path).st_mtime_ns, os.stat(path).st_size))
    return _events_in(place.slug, tuple(files))


@functools.lru_cache(maxsize=1)
def _events_in(slug, files):
    """The same, as long as nobody has written into these files: one command asks for them again and again."""
    try:
        events = [e for e in studio_events.read_log(tool_calls=False)[0] if e.get("project") == slug]
    except OSError as e:
        raise Stop("the event log cannot be read: %s" % e)
    return events[max((at for at, e in enumerate(events) if e.get("type") == "project.created"), default=0):]


def data_of(event):
    data = event.get("data")
    return data if isinstance(data, dict) else {}


def note(place, tid, kind, summary, **data):
    """Write one line about a ticket into the event log. fc.not_written says whether the event that this returns is there."""
    for key, value in data.items():
        if isinstance(value, (list, str)):
            data[key] = [printable(v) for v in value] if isinstance(value, list) else printable(value)
    return fc.emit(kind, "%s: %s" % (tid, printable(summary)), project=place.slug, actor=place.role, ticket=tid,
                   control="C12", data=data)


def saves(place):
    """{commit: the event that `save` wrote for it}."""
    return {str(data_of(e).get("commit")): e for e in kept_events(place) if e.get("type") == "ticket.saved"}


# --------------------------------------------------------------------------- the commits of a ticket
def made_from(place, tid):
    """The commits of the main branch that a ticket's copy was made from, as far as they are here."""
    found = dict.fromkeys(str(data_of(e).get("commit")) for e in kept_events(place) if e.get("type") == "ticket.copied"
                          and e.get("ticket") == tid and e.get("actor") not in ("builder", "system"))
    return [commit for commit in found if _ID.fullmatch(commit) and commit_of(place.top, commit) == commit]


def commits_in(place, *given):
    """[Commit] of all that these commits hold, oldest first. What a commit holds that is given with a ^ is left out."""
    said = git(place.top, "log", "--no-show-signature", "--reverse", "--topo-order", "--stdin",
               "--format=%H%x1f%P%x1f%(trailers:key=Studio-Ticket,valueonly,separator=%x2C)%x1f"
               "%(trailers:key=Studio-Role,valueonly,separator=%x2C)%x1f%s%x1e", given="".join(one + "\n" for one in given))
    found = []
    for entry in said.out.split("\x1e"):
        parts = entry.strip("\r\n").split("\x1f", 4)
        if len(parts) == 5:
            found.append(Commit(parts[0], parts[1].split(), parts[2].strip(), parts[3].strip().lower(), parts[4]))
    return found


def ticket_of(commit, saved):
    """The ticket that a commit was made for, as the event log has it, else as its last lines say; "" when neither knows."""
    return str(saved[commit.id].get("ticket")) if commit.id in saved else commit.ticket


def once_main(place, tid, main):
    """The commits at which the main branch was once and that are not in it any more, as `main` has it.

    "Squash and merge" on GitHub, `git pull --rebase`, `git commit --amend` and `git reset` write a main branch anew. What it
    held before is not the ticket's work, although the copy may hold it. Two places know such commits: the event log has those
    that a copy was made from, and git has a list of where each branch was, for some weeks. One that holds something which was
    saved for this very ticket does not count: there somebody had brought the ticket in, and has taken it out again.
    """
    said = git(place.top, "log", "-g", "--format=%H", "refs/heads/" + place.branch, fine=None)
    names = list(dict.fromkeys(made_from(place, tid) + said.out.split()))
    saved, gone, with_it = saves(place), commits_in(place, *names, "^" + main) if names else [], set()
    for commit in gone:  # a commit comes behind those that it holds
        if ticket_of(commit, saved) == tid or with_it.intersection(commit.parents):
            with_it.add(commit.id)
    gone = {commit.id for commit in gone} - with_it
    return [name for name in names if name in gone]


@functools.lru_cache(maxsize=None)  # the ids of commits say all: what they hold does not change
def way_of(place, tid, tip, main):
    """What a ticket's branch holds, as a Way: own, the [Commit] that are the ticket's, oldest first; and base, the state of
    the main branch that they go on from, or None.

    The copy was made from one state of the main branch, and each merge brought a later one in. The last of them is the base,
    whether `main` still holds it or not (`once_main`). Everything in `tip` that is neither in `main` nor in one of these
    states is the ticket's own, also what somebody has merged by hand: it is judged, and it has to have a yes.
    """
    known = ["^" + name for name in [main] + once_main(place, tid, main)]
    saved, loose = saves(place), {commit.id: commit for commit in commits_in(place, tip, *known)}

    def holds_own(at):
        """Whether something that was saved for this ticket is in a commit."""
        left, seen = [at], set()
        while left:
            one = left.pop()
            if one in loose and one not in seen:
                seen.add(one)
                left += loose[one].parents
        return any(ticket_of(loose[one], saved) == tid for one in seen)

    def states(at):
        """The states of the main branch that a commit goes on from, the one that counts first."""
        found, by_hand = [], []
        while at in loose:
            commit = loose[at]
            for other in commit.parents[:0:-1]:
                # Git's list has forgotten it, but this tool brings nothing else in than the main branch.
                ours = len(commit.parents) == 2 and ticket_of(commit, saved) == tid and not holds_own(other)
                if other not in loose or ours:
                    found.append(other)
                elif not found:
                    by_hand += states(other)[:1]
            at = commit.parents[0] if commit.parents else None
        found += [at] if at else []
        for other in by_hand:  # what was merged by hand may go on from a later state
            if not found or holds(place.top, other, found[0]):
                found.insert(0, other)
        return found

    base = states(tip)
    return Way(commits_in(place, tip, "^" + main, *["^" + state for state in base]), base[0] if base else None)


def brought_in(place, tid, ours, main):
    """The commit that git gets when the main branch, `main`, comes into a ticket's branch, `ours`: most often `main` itself.

    Git compares both with the newest commit that both hold. When the main branch was written anew since it came into the copy,
    that is an old one: git would stop wherever the main branch has gone on since, and what was taken out of it would come back
    with the ticket. So git is told that the main branch follows the state that the ticket goes on from. Then all that changed
    between the two is the main branch's doing, also what is gone.
    """
    base = way_of(place, tid, ours, main).base
    if base is None or git(place.top, "merge-base", "--all", ours, main, fine=(0, 1)).out.split() == [base]:
        return main
    return git(place.top, "commit-tree", main + "^{tree}", "-p", base, "-m", "as if it followed", nobody=True).out.strip()


@functools.lru_cache(maxsize=None)
def merged(place, tid, ours, theirs, by_hand=False):
    """(tree, [files]) of bringing the main branch into a ticket's, or by_hand something else. The files are those in which both
    changed the same lines: in the tree they hold both versions, with git's marks around them. No branch and no file is
    touched."""
    said = git(place.top, "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", ours,
               theirs if by_hand else brought_in(place, tid, ours, theirs), fine=(0, 1))
    names = said.out.split("\0")
    if not _ID.fullmatch(names[0]):  # it ends with 1 for a conflict, and for a name that is no commit too
        raise Stop("git could not bring %s and %s together: %s" % (ours[:7], theirs[:7], said.err or "it does not say why"))
    files = list(dict.fromkeys(name for name in names[1:] if name))
    return names[0], (files or ["(git does not say which)"]) if said.code else []


def named(commits):
    return some('%s "%s"' % (commit.id[:7], commit.subject[:70]) for commit in commits)


def is_plain_merge(place, tid, commit, own):
    """True for a merge that brought the main branch in and in which nobody decided anything: git makes the same again."""
    if len(commit.parents) != 2 or commit.parents[1] in {one.id for one in own}:
        return False
    tree, both = merged(place, tid, *commit.parents)
    return not both and tree == tree_of(place.top, commit.id)


def role_for(commit, saved):
    """The role that a commit counts for. The one in its last line counts only when the event log knows that `save` made it for
    that role. Any other commit counts as the builder's: whoever commits by hand can write any line into it."""
    known = commit.id in saved and saved[commit.id].get("actor") == commit.says and commit.says in fc.ACTORS
    return commit.says if known else "builder"


def nothing_at_all(place):
    """The id of a tree without a file."""
    return git(place.top, "hash-object", "-t", "tree", "--stdin").out.strip()


def begun_from(place, tid, commit, own):
    """The commit or tree with which a commit of a ticket is compared. For a merge that is what git itself makes of the two
    sides: what it holds beyond that is its author's."""
    if len(commit.parents) == 2:
        return merged(place, tid, *commit.parents, by_hand=commit.parents[1] in {one.id for one in own})[0]
    if commit.parents:  # of a merge of three or more, all that the others brought counts
        return commit.parents[0]
    return nothing_at_all(place)


def wrong_commits(place, copy, own):
    """[(Commit, the role it counts for, what `judge` found)] of the commits that hold what their author may not change."""
    saved, found = saves(place), []
    for commit in own:
        role = role_for(commit, saved)
        wrong = judge(place, copy, role, begun_from(place, copy.ticket, commit, own), commit.id)
        if wrong:
            found.append((commit, role, wrong))
    return found


def changed_by(place, commits):
    """{commit: {path: the id that it has there}} of what each of these commits changed, a merge also against its second parent."""
    said = git(place.top, "diff-tree", "--stdin", "-r", "-m", "--root", "--raw", "-z", "--no-renames", "--ignore-submodules=none",
               given="".join(commit + "\n" for commit in commits))
    found, words = {}, iter(said.out.split("\0"))
    for word in words:
        if word.startswith(":"):  # ":100644 100644 <old id> <new id> M", then the path
            files[next(words)] = word.split(" ")[3]
        elif word:
            files = found.setdefault(word, {})
    return found


def not_in_main(place, state, main, later=()):
    """[Commit] that `state` holds and the main branch, `main`, does not, and that did something which it never had.

    "Squash and merge" leaves none of the commits there and all that they did: each file was in the main branch once just as it is in
    `state`, or in one of `later`, the commits that went on from it. What changed after that is the main branch's own doing. The
    event log and the tickets do not count, for every ticket on its way changes them.
    """
    if holds(place.top, main, state):
        return []
    begin = git(place.top, "merge-base", main, state, fine=(0, 1)).out.strip()
    line, had = git(place.top, "rev-list", main, *(["^" + begin] if begin else [])).out.split(), set()
    for files in changed_by(place, line).values():
        had.update(files.items())

    def lacks(at):
        return {change.path for change in between(place.top, begin or nothing_at_all(place), at) if (change.path, change.id) not in had
                and not is_ticket(place, change.path) and change.path != log_in(place)}
    missing = lacks(state)
    if not missing or not all(lacks(at) for at in later):
        return []
    said = git(place.top, "merge-tree", "--write-tree", "--no-messages", "--allow-unrelated-histories", main, state, fine=(0, 1))
    if said.code == 0 and said.out.strip() == tree_of(place.top, main):
        return []
    gone = commits_in(place, state, "^" + main)
    did = changed_by(place, [commit.id for commit in gone])
    return [commit for commit in gone if missing.intersection(did.get(commit.id, ()))]


def told_taken_out(place, tid, base, main):
    """Say which commits the copy goes on from and the main branch does not have, for nothing of them comes in with the ticket."""
    if base is None or holds(place.top, main, base):
        return
    states, went_on = once_main(place, tid, main), {base}
    for commit in commits_in(place, base, *states, "^" + main):
        if went_on.intersection(commit.parents):
            went_on.add(commit.id)
    said = git(place.top, "for-each-ref", "--contains=" + base, "--format=%(refname) %(objectname)", "refs/heads", "refs/remotes")
    later = [state for state in states if state in went_on][:SHOWN]
    later += [line.split(" ")[1] for line in said.out.splitlines() if not line.startswith("refs/heads/ticket/")][:SHOWN]
    gone = not_in_main(place, base, main, [state for state in dict.fromkeys(later) if state != base])
    if gone:
        print("NOTE %s does not have these commits, or not any more, and the copy goes on from them:\n%s\nWhat they changed does "
              "not come into the game with this ticket: %s counts as it is now. Whoever wants it brings it into %s first (git "
              "merge), for once the ticket has landed git takes these commits for merged."
              % (place.branch, named(gone), place.branch, place.branch))


def all_allowed(place, copy, way, otherwise):
    """Raise Blocked, beginning with `otherwise`, when a commit on the ticket's branch belongs to another ticket, or holds what
    its author may not change."""
    folder, saved = as_typed(copy.folder), saves(place)
    unsaved_again = "git -C %s reset --soft %s" % (folder, (way.base or copy.branch)[:12])
    others = [commit for commit in way.own if ticket_of(commit, saved) not in ("", copy.ticket)]
    if others:
        raise Blocked("C12", (
            "C12 worktree isolation (P4): %s: on its branch is work of another ticket that %s does not have.\n%s\nEach ticket "
            "lands by itself, with a yes of its own. When this one needs that work, let the other one land first, and then:  %s\n"
            "When it does not, this makes everything that was saved here unsaved changes again, and loses nothing:  %s\nThen what "
            "belongs to the other ticket is taken out, and whoever wrote the rest saves it.") % (
                otherwise, place.branch, some('%s "%s"  (%s)' % (commit.id[:7], commit.subject[:60], printable(ticket_of(commit, saved)))
                                              for commit in others),
                command(place, "update", copy.ticket), unsaved_again), commits=[commit.id for commit in others][:SHOWN])
    found = wrong_commits(place, copy, way.own)
    if not found:
        return
    lines = []
    for commit, role, _ in found:
        whose = "it is by " + role
        if role == "builder" and commit.says != role:
            whose = "it counts as the builder's, for no save of this tool made it" if not commit.says else \
                "it says that it is by %s, but the event log knows no such save, so it counts as the builder's" % commit.says
        lines.append('%s "%s": %s' % (commit.id[:7], commit.subject[:60], whose))
    wrong = [item for _, _, items in found for item in items]
    raise Blocked(wrong[0][0], (
        "%s: on its branch files were changed by somebody who may not change them.\n%s\n%s\nqa decides what is right. This "
        "makes all of the ticket's commits unsaved changes again, and loses nothing:  %s\nThen qa looks through them (git -C %s "
        "diff --cached), puts right what is wrong, and saves them in its own name:  %s") % (
            otherwise, some(lines), told_off(place, wrong), unsaved_again, folder,
            command(place, "save", copy.ticket, ' -m "..."')),
        commits=[commit.id for commit, _, _ in found][:SHOWN],
        files=[in_game(place, change.path) for _, change, _ in wrong][:SHOWN])


def _in_words(state):
    """What `git status` says of a file in two letters, in one word."""
    return "new" if state == "??" or "A" in state else "gone" if "D" in state else "changed"


def _changed_outside(place):
    """What of STUDIO_OWN and GAME_OWN was changed and not committed: [(changed, new or gone; the file)], {repository: the
    folders in it}, and git's words when the studio lies in no repository, for then nobody can tell."""
    found, where, unseen = [], {}, ""
    for folder, names in ((fc.studio_root(), STUDIO_OWN), (place.game, GAME_OWN)):
        said = git(folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--show-prefix", fine=(0, 128))
        if said.code:
            unseen = said.err
            continue
        top, prefix = said.out.split("\n")[:2]
        for path, state in changes(folder, *names).items():
            inside = path[len(prefix):]
            if not inside.startswith(NOT_KEPT):
                found.append("%-8s %s" % (_in_words(state), seen_from_studio(Path(top) / path)))
                where.setdefault(top, set()).add(prefix + inside.split("/")[0])
    return found, where, unseen


def to_look_at(place, found, where):
    """What to do about files that somebody has changed and nobody has committed: how to look at them, and who decides. where:
    {repository: the folders and files in it}."""
    look, back, new = [], [], [line.startswith("new") for line in found]
    for top, names in where.items():
        at = "" if _same(top, fc.studio_root()) else "-C %s " % as_typed(top)
        look += [] if all(new) else ["To look at it:  git %sdiff HEAD -- %s" % (at, typed(sorted(names)))]
        back.append("When it is not, this takes it back and keeps it aside:  git %sstash push -u -- %s" % (at, typed(sorted(names))))
    if any(new):
        look.append("To look at a new file, open it: git diff shows nothing of it.")
    if any(line.endswith("/") for line in found):
        look.append("A folder with a / at the end is a git repository of its own, of which git keeps no file. Delete the folder .git "
                    "in it first.")
    return "%s\n%s" % ("\n".join(look), "The person decides. When the change is right, commit it (git add, git commit).\n%s\nThen "
                       "run this again." % "\n".join(back) if place.role == "human" else "Leave it as it is, and name it in your "
                       "answer: the person decides whether it is committed or taken back.")


def nothing_outside(place, otherwise, first=True):
    """Raise Blocked, beginning with `otherwise`, when something outside the copies was changed that judges a ticket or goes
    into the game, and nobody has committed it. No hook sees what a program does that a builder writes and starts."""
    found, where, unseen = _changed_outside(place)
    if unseen and first:
        print("NOTE nobody can see whether the studio's own files were changed. git says: %s" % unseen)
    if found:  # it is like that for a moment while another ticket lands
        time.sleep(1)
        found, where, _ = _changed_outside(place)
    if not found:
        return
    raise Blocked("C3", "C3 spec change control (P3, P2): %s, for something outside its copy was changed and is not "
                  "committed. No hook sees what a program does that a builder starts, so somebody has to look at it first.\n"
                  "%s\n%s" % (otherwise, some(found), to_look_at(place, found, where)),
                  files=[line.split(None, 1)[1] for line in found][:SHOWN])


def told_papers(place, tid):
    """Say which other files of the game were changed and are not committed, such as its spec. That stops no ticket, but nobody
    can say whether the person has changed them or a program."""
    found = ["%-8s %s" % (_in_words(state), path) for path, state in not_committed(place).items()
             if state != "??" and "A" not in state and path != ticket_file(place, tid)
             and in_game(place, path).split("/")[0] not in GAME_OWN]
    if found:
        print("NOTE these files of the game were changed and are not committed. They stay as they are, and nothing of that comes "
              "in with %s. When nobody knows who has changed them, tell the person before anybody commits them.\n%s"
              % (tid, some(found)))


def _wanted(text):
    """What a ticket asks for: its text without its stage and its Evidence, and without the ticks before its criteria."""
    return re.sub(r"(?m)^([ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+)\[[xX]\]", r"\1[ ]", _but_its_evidence(text or ""))


def wanted_as_committed(place, tid, otherwise):
    """Raise Blocked, beginning with `otherwise`, when the ticket asks for something else in the game's own folder than in the
    last commit. In its copy it was built and looked at as it was committed, and the end of a landing would commit the other."""
    path = ticket_file(place, tid)
    try:
        now = records.read_text(place.top / path, errors="strict")
    except (OSError, UnicodeDecodeError) as e:
        raise Stop("%s: %s cannot be read: %s" % (otherwise, path, e))
    if _wanted(text_in(place.top, "HEAD", path)) == _wanted(now):
        return
    at = "" if _same(place.top, fc.studio_root()) else "-C %s " % as_typed(place.top)
    raise Blocked("C3", "C3 spec change control (P1, P3): %s, for the ticket itself was changed in the game's own folder and that is "
                  "not committed. Its copy, by which it was built and looked at, does not say the same.\nTo look at it:  git %sdiff "
                  "HEAD -- %s\n%s" % (
                      otherwise, at, as_typed(path), "The person decides. When the change is right, commit it, and bring it into "
                      "the copy:  %s\nqa looks again after that. When it is not right, write the old words again, and leave the line "
                      "stage: as it is." % command(place, "update", tid) if place.role == "human" else
                      "Leave it as it is, and name it in your answer: the person decides."), files=[in_game(place, path)])


def wanted_as_seen(place, tid, base, main):
    """True when the ticket asks for the same in the main branch as in the state of it that the copy has."""
    return base is None or _wanted(text_in(place.top, base, ticket_file(place, tid))) == _wanted(
        text_in(place.top, main, ticket_file(place, tid)))


# --------------------------------------------------------------------------- the yes
def times_sent_back(events, tid):
    """How often a ticket was sent back to be built (once more), or begun."""
    return sum(e.get("ticket") == tid and (e.get("type") == "ticket.created" or e.get("type") == "ticket.moved"
                                           and data_of(e).get("to") not in MAY_LAND + ("done",)) for e in events)


def said_yes(place, tid):
    """The events with which qa, the reviewer or the person said yes to a ticket, the newest first.

    To send a ticket back takes every yes back. The times in the log do not say for certain which of the two came later, for
    more than one computer may have written it. So a yes holds how often the ticket had been sent back by then, and it
    counts as long as that has not happened again.
    """
    events = kept_events(place)
    back = times_sent_back(events, tid)
    return [e for e in reversed(events) if e.get("type") == "ticket.verified" and e.get("ticket") == tid
            and e.get("actor") in JUDGES and data_of(e).get("sent_back") == back
            and _ID.fullmatch(str(data_of(e).get("commit")))]


def approved(place, copy, main, tip):
    """The yes to what the branch holds: nothing has come to it since but the main branch, and the ticket still asks for the
    same. Else Stop."""
    tid, lacks, own = copy.ticket, [], way_of(place, copy.ticket, tip, main).own
    for yes in said_yes(place, tid):
        commit = data_of(yes)["commit"]
        whose = "the yes of %s was for %s" % (yes["actor"], commit[:7])
        if not _is_in(place, tip, commit):
            lacks.append("%s, and that is not on the branch any more." % whose)
            continue
        after = {one.id for one in commits_in(place, tip, "^" + commit)}
        since = [one for one in own if one.id in after and not is_plain_merge(place, tid, one, own)]
        if since:
            lacks.append("%s, and this was saved after it.\n%s" % (whose, named(since)))
        elif not wanted_as_seen(place, tid, way_of(place, tid, commit, main).base, main):
            lacks.append("%s, and since then the ticket itself was changed in %s. Bring that into the copy first:  %s"
                         % (whose, place.branch, command(place, "update", tid)))
        else:
            return yes
    raise Stop("%s has not landed: %s\nqa looks at what is saved now, and says yes with:  %s" % (
        tid, (lacks + ["nobody has said yes to it, or it was sent back since then."])[0], command(place, "verify", tid)))


def _is_test(place, copy, path):
    """True for what grades a ticket (C5), and for what Godot writes beside such a file."""
    file = copy.folder / path
    return any((protect_tests.decide(str(one), "builder", str(copy.folder)) or "")[:1] == ("C5",) for one in (file, file.with_name("x")))


def gone_again(place, copy, tip, main):
    """[(what happened, the commit that has it, [files])] of what somebody else than the builder had put into the copy, and the
    ticket has it no more although nobody who may decide that has decided it.

    Two ways lead there: the branch went back behind a save, as with `git reset`, or --put-back made files what they were before
    anybody had saved them. A yes that was said after that has taken it in, and so has a later save of the same file by
    somebody who may change it.
    """
    def of_somebody_else(event):
        return event.get("type") == "ticket.saved" and event.get("actor") in fc.ACTORS and event["actor"] not in ("builder", "system")

    def files_in(commit):
        return {change.path: change for change in between(place.top, commit + "^1", commit)}

    events, found = [e for e in kept_events(place) if e.get("ticket") == copy.ticket], []
    begin = max((at for at, e in enumerate(events) if e.get("type") == "ticket.landed"), default=-1)
    for at, event in enumerate(events):
        data, aside = data_of(event), data_of(event).get("commits")
        if at <= begin:
            continue
        if of_somebody_else(event):
            commit = str(data.get("commit"))
            what = '%s saved these files (%s "%s"), and that is not on the branch any more' % (
                event["actor"], commit[:7], str(data.get("message"))[:60])
        elif event.get("type") == "note" and isinstance(aside, list) and len(aside) == 1 and "path" not in data:
            commit = str(aside[0])
            what = "--put-back of %s made these files what they were, and nobody had saved them before" % event.get("actor")
        else:
            continue
        if _is_in(place, tip, commit) or _is_in(place, main, commit):
            continue
        later = events[at + 1:]
        if any(e.get("type") == "ticket.verified" and e.get("actor") in JUDGES and _here(place, data_of(e).get("commit"))
               and not _is_in(place, data_of(e)["commit"], commit) for e in later):
            continue
        if _here(place, commit):
            files = {change.path for _, change, _ in judge(place, copy, "builder", commit + "^1", commit)}
            for state in (tip, main):  # what the main branch has just so comes from there
                files &= {change.path for change in between(place.top, commit, state)}
        else:  # git throws away what is on no branch, after some weeks
            names = data.get("files") if isinstance(data.get("files"), list) else []
            files = {path for path in (place.prefix + str(name) for name in names) if _is_test(place, copy, path)}
        for e in later:
            if files and of_somebody_else(e) and _is_in(place, tip, str(data_of(e).get("commit"))):
                files -= set(files_in(data_of(e)["commit"]))
        if files:
            found.append((what, commit, sorted(files)))
    return found


def taken_from_main(place, copy, own, tip):
    """[(Commit, the state of the main branch that it brought in, [files])] of merges after which a file was again as the ticket
    had it, although only the main branch had changed it. That takes the main branch's work back, and looks like any merge."""
    found, ids = [], {commit.id for commit in own}
    for commit in own:
        if len(commit.parents) != 2 or commit.parents[1] in ids:
            continue
        ours, theirs = commit.parents
        tree, both = merged(place, copy.ticket, ours, theirs)
        other = {change.path for change in between(place.top, tree, commit.id)} - set(both)
        mine = {change.path for change in between(place.top, ours, commit.id)}
        later = {change.path for change in between(place.top, commit.id, tip)}
        files = sorted(other - mine - later)
        if files:
            found.append((commit, theirs, files))
    return found


def saved_by_itself(place, copy, way, tip, role):
    """The files of the game that are no tests, and that the one who says yes has saved last itself."""
    saved, last, path = saves(place), {}, ticket_file(place, copy.ticket)
    for commit in way.own:
        for change in between(place.top, begun_from(place, copy.ticket, commit, way.own), commit.id):
            if not change.path.endswith(BESIDE):
                last[change.path] = role_for(commit, saved)
    still = {change.path for change in between(place.top, way.base, tip)} if way.base else set(last)
    if way.base and _wanted(text_in(place.top, way.base, path)) == _wanted(text_in(place.top, tip, path)):
        still.discard(path)
    return sorted(one for one, who in last.items() if who == role and one in still and not _is_test(place, copy, one))


def signed(place, copy, commits, own):
    """Commits of a ticket, one in each line, with who answers for each and the files in it, tests first."""
    saved, lines = saves(place), []
    for commit in commits:
        files = [in_game(place, change.path) for change in
                 between(place.top, begun_from(place, copy.ticket, commit, own), commit.id)]
        files.sort(key=lambda path: not path.startswith(("tests/", "SimTests/", "Assets/Tests/")))
        who = "it brings %s in" % place.branch if len(commit.parents) == 2 and not files else "%s: %s%s" % (
            role_for(commit, saved), ", ".join(files[:3]) or "nothing", " and %d more" % (len(files) - 3) if len(files) > 3 else "")
        lines.append('%s "%s"  (%s)' % (commit.id[:7], commit.subject[:70], who))
    return some(lines)


def came_since(place, copy, way):
    """([Commit], [Commit]) that whoever says yes now may not have seen: what somebody else has saved since the ticket came into
    the stage that it is in, and what no `save` has made, of which nobody can say when it came."""
    events, saved = [e for e in kept_events(place) if e.get("ticket") == copy.ticket], saves(place)
    moved = max((at for at, e in enumerate(events) if e.get("type") == "ticket.moved"), default=-1)
    late = {data_of(e).get("commit") for e in events[moved + 1:] if e.get("type") == "ticket.saved" and e.get("actor") != place.role}
    return [commit for commit in way.own if commit.id in late], [
        commit for commit in way.own if commit.id not in saved and not is_plain_merge(place, copy.ticket, commit, way.own)]


def to_look_at_first(place, copy, way, tip, main):
    """[text] of what a yes would take in without a word: each says what it is, and how it is put right."""
    at, found = as_typed(copy.folder), []
    late, unknown = came_since(place, copy, way)
    if late:
        found.append("this was saved after %s had come into its stage, so whoever has begun to look before that has not seen it:\n%s"
                     % (copy.ticket, signed(place, copy, late, way.own)))
    if unknown:
        found.append("no `save` has made this, so nobody can say who made it, and when:\n%s" % signed(place, copy, unknown, way.own))

    def back(commit, files):
        if not _here(place, commit):
            return "\nGit does not have them any more."
        there = [path for path in files if _in_commit(copy.folder, commit, path)]
        return "\nTo have that back:  git -C %s checkout %s -- %s" % (at, commit[:12], typed(there)) if there else "\nThere they were deleted."
    for what, commit, files in gone_again(place, copy, tip, main):
        found.append("%s:\n%s%s" % (what, some(in_game(place, path) for path in files), back(commit, files)))
    for commit, theirs, files in taken_from_main(place, copy, way.own, tip):
        found.append('%s "%s" brought %s in, and these files are again what they were before %s changed them:\n%s%s' % (
            commit.id[:7], commit.subject[:60], place.branch, place.branch, some(in_game(place, path) for path in files),
            back(theirs, files)))
    itself = saved_by_itself(place, copy, way, tip, place.role) if place.role != "human" else []
    if itself:
        found.append("%s saved these files itself, and they are no tests:\n%s\nWhoever builds does not grade. If you have written "
                     "them, the reviewer or the person says yes, and not you." % (place.role, some(in_game(place, one) for one in itself)))
    return found


# --------------------------------------------------------------------------- create
def _only_its_stage(place, path):
    """True for a ticket in the main folder that differs from the last commit in its stage and in nothing else."""
    if not is_ticket(place, path):
        return False
    try:
        now = records.read_text(place.top / path, errors="strict")
    except (OSError, UnicodeDecodeError):
        return False
    then = text_in(place.top, "HEAD", path)
    return then is not None and with_stage(then, "-") == with_stage(now, "-")


def not_committed(place):
    """{path: two letters} of the files of the game that a copy would lack, or have as they were. What every ticket changes on its
    way in the main folder does not count: the stage line of a ticket, and the event log."""
    logs = [os.path.normcase(str(Path(path).resolve())) for path in (fc.events_path(), fc.trace_path())]
    return {path: state for path, state in changes(place.top, place.prefix).items()
            if os.path.normcase(str((place.top / path).resolve())) not in logs and not _only_its_stage(place, path)}


def _no_repository_inside(place, tid, left, head):
    """Raise Stop when a folder of the game is a git repository of its own, as an add-on is that was fetched with `git clone`:
    git would commit no file of it but only its name, and every copy and every check would lack them."""
    said = git(place.top, "ls-tree", "-r", "-z", "--full-tree", head, *(["--", place.prefix] if place.prefix else []))
    kept = [entry.split("\t", 1)[1] for entry in said.out.split("\0") if entry.startswith("160000 ")]
    new = [path for path in left if path.endswith("/")]
    if not kept and not new:
        return
    at, lines = as_typed(place.top), []
    for path in dict.fromkeys(kept + [path.rstrip("/") for path in new]):
        lines.append("Delete the folder %s\nThen:%s  git -C %s add -- %s" % (
            seen_from_studio(place.top / path / ".git"),
            "  git -C %s rm -q --cached -- %s\nand:" % (at, as_typed(path)) if path in kept else "", at, as_typed(path)))
    raise Stop("%s gets no copy: these folders of the game are git repositories of their own, so git keeps none of their files, and "
               "every copy and every check would lack them.\n%s\n%s\nAt the end:  git -C %s commit -m \"...\"" % (
                   tid, some(dict.fromkeys(kept + new)), "\n".join(lines), at))


def create(place, tid):
    refused = fc.guards_seen()
    if refused:
        raise Blocked("C12", "%s gets no copy: %s." % (tid, refused.rstrip(".")))
    stage = stage_of(place, tid)
    if stage not in MAY_HAVE_A_COPY:
        landed = any(e.get("type") == "ticket.landed" and e.get("ticket") == tid and _is_in(
            place, main_tip(place), data_of(e).get("commit")) for e in kept_events(place))
        raise Blocked("C1", "%s gets no copy: it is in stage %s. %s:  python tools/ticket.py move --project-dir %s %s ready" % (
            tid, stage, "A ticket gets one when it is ready" if stage != "done" else "Its work is in the game. When there is more to "
            "do for it" if landed else "But the event log has no line about its landing. When its work is not in the game",
            place.shown, tid))
    copy = copy_for(place, tid)
    with one_at_a_time(place, "studio-copies", 60, "%s got no copy: another command is making or removing one." % tid):
        if half_made(place, copy):
            _half_away(place, copy)
        if copy.folder.is_dir() and any(copy.folder.iterdir()):
            open_copy(place, tid)  # says what is wrong when it is not in order
            raise Stop("%s has its copy already: %s" % (tid, as_typed(copy.game)))
        left, head = not_committed(place), commit_of(place.top, "HEAD")
        _no_repository_inside(place, tid, left, head)
        if left:
            files = ["%-8s %s" % (_in_words(state), path) for path, state in left.items()]
            names = {path if is_ticket(place, path) else place.prefix + in_game(place, path).split("/")[0] for path in left}
            raise Stop("%s gets no copy: a copy is made from the last commit, and that does not have these files as they are now.\n%s"
                       "\nNobody commits what they do not know, for no hook sees what a program does that a builder starts.\n%s"
                       % (tid, some(files), to_look_at(place, files, {str(place.top): names})))
        paths = files_of(place.top, head, place.prefix)
        lacks = [path for path in (place.prefix + "game.json", ticket_file(place, tid)) if path not in paths]
        if lacks:
            raise Stop("%s gets no copy: the last commit does not hold these files, because .gitignore names them.\n%s"
                       % (tid, some(lacks)))
        _sweep(copy)
        for folder, facts in worktrees(place).items():
            if facts.get("branch") != "refs/heads/" + copy.branch or folder == copy.folder:
                continue
            if folder.exists() or "locked" in facts:
                raise Stop("%s gets no copy: its branch %s is in use in %s." % (tid, copy.branch, folder))
            git(place.top, "worktree", "remove", "--force", folder)  # it was there before the studio's folder was moved
        if copy.folder in known_folders(place):  # what was in it was deleted by hand
            held = _take_away(place, copy)
            if held:
                raise Stop("%s gets no copy. %s" % (tid, held))
        old = commit_of(place.top, "refs/heads/" + copy.branch)
        way = way_of(place, tid, old, head) if old else Way([], None)
        _make(place, copy, head, old, bool(way.own))
    event = note(place, tid, "ticket.copied", "its copy is made", commit=way.base if way.own and way.base else head,
                 branch=copy.branch, onto=place.branch, path=seen_from_studio(copy.game))
    ticket_tool._say_when_unlogged(event, "The copy of " + tid, "made")
    if way.own:
        print("%s has a copy again. Its branch was still there with work that has not landed, and it goes on from that:\n%s"
              % (tid, named(way.own)))
    else:
        print("%s has a copy of the game now, made from %s at %s." % (tid, place.branch, head[:7]))
    print("The game in the copy:  %s" % as_typed(copy.game))
    longest = max(len(str(copy.folder)) + 1 + len(path) for path in paths)
    if LONG_PATHS and longest > LONGEST:
        print("WARNING: a path in it has %d characters. Many programs on Windows, Godot too, open no file with more than "
              "about 260. Move the studio to a folder with a shorter path, such as C:/grove." % longest)
    if stage == "ready":
        print("Next:  python tools/ticket.py move --project-dir %s %s building" % (place.shown, tid))
    print("What is written in the copy is saved with:  %s" % command(place, "save", tid, ' -m "what changed"'))
    return 0


def _half_away(place, copy):
    """Take away what is left of a copy whose making was cut off. Nobody has worked in it, but look all the same: what differs
    from the last commit is kept."""
    if any(path.name != ".git" for path in copy.folder.iterdir()):
        with contextlib.suppress(Stop):  # git may not know the folder yet
            index_again(place, copy)
            if any(state != " D" for state in unsaved(place, copy).values()):
                aside = kept_aside(place, copy, "%s: what was in its copy when that was made anew" % copy.ticket)
                print("NOTE the making of the copy of %s was cut off once, and files in it are not as the last commit has them. They are "
                      "kept for some weeks:  git -C %s show %s" % (copy.ticket, as_typed(place.top), aside[:12]))
    held = _drop(place, copy)
    if held:
        raise Stop("the making of a copy of %s was cut off once, and what is left of it cannot be taken away: %s\nThen run this "
                   "again." % (copy.ticket, held))
    (place.common / (_MAKING + copy.folder.name)).unlink(missing_ok=True)


def _make(place, copy, head, old, go_on):
    """Make the copy, on its old branch as it is (go_on) or on one that begins at `head`. When it fails nothing is left.

    A part of a repository has .gitattributes of the whole beside it. Without it git would not know here how the event log is
    merged, and a ticket that changed one script could stop at the log. As long as the making has not ended a file says so, for
    a computer that goes off leaves a half behind which looks like a copy with work in it.
    """
    how = [copy.folder, copy.branch] if go_on else ["-B", copy.branch, copy.folder, head]
    making = place.common / (_MAKING + copy.folder.name)
    making.write_bytes(b"")
    try:
        if place.prefix:
            git(place.top, "worktree", "add", "--no-checkout", *how)
            pattern = re.sub(r"([\\*?\[\]])", r"\\\1", "/" + place.prefix)
            git(copy.folder, "sparse-checkout", "set", "--no-cone", "--stdin", given="/.gitattributes\n%s\n" % pattern)
            git(copy.folder, "checkout", "-q")
        else:
            git(place.top, "worktree", "add", *how)
        git(place.top, "branch", "-q", "--set-upstream-to=refs/heads/" + place.branch, copy.branch)  # what it lands on
        if not (copy.game / "game.json").is_file():
            raise Stop("%s got no copy: git made one, and the game was not in it." % copy.ticket)
    except BaseException:
        with contextlib.suppress(Stop):
            _drop(place, copy)
        if old is None:
            git(place.top, "branch", "-q", "-D", copy.branch, fine=None)
        if not copy.folder.exists():
            making.unlink(missing_ok=True)
        raise
    making.unlink(missing_ok=True)


# --------------------------------------------------------------------------- save
def commit_text(messages, tid, role):
    """The message of a commit: what was given, and as its last lines the ticket and the role."""
    text = printable("\n\n".join(m.replace("\r\n", "\n").replace("\r", "\n").strip() for m in messages)).strip()
    if not text:
        raise Stop("nothing was saved: say in a few words what changed, with -m.")
    if re.search(r"^[ \t]*Studio-(?:Role|Ticket)[ \t]*:", text, re.M | re.I):
        raise Stop("nothing was saved: this tool writes the lines Studio-Role and Studio-Ticket itself. Leave them out of "
                   "-m.")
    paragraphs = re.split(r"\n[ \t]*\n", text)
    # Last lines such as "Co-Authored-By: ..." and the two of this tool are one block: of two, git reads the last alone.
    block = len(paragraphs) > 1 and all(re.match(r"[A-Za-z0-9-]+: ?\S", line) for line in paragraphs[-1].split("\n"))
    return "%s%sStudio-Ticket: %s\nStudio-Role: %s\n" % (text, "\n" if block else "\n\n", tid, role)


def _stage_lines_back(place, copy, base):
    """Make the stage line of every ticket in the copy again what it is in `base`. Returns the tickets where it was not."""
    found = []
    for path in unsaved(place, copy):
        then = text_in(copy.folder, base, path) if is_ticket(place, path) else None
        if then is None:
            continue
        file = copy.folder / path
        try:
            now = records.read_text(file, errors="strict")
        except (OSError, UnicodeDecodeError):  # gone, or no text: `judge` has the say
            continue
        was, is_now = [records.split_front_matter(text)[0].get("stage") for text in (then, now)]
        if was is not None and is_now is not None and was != is_now:
            records.write_atomic(file, with_stage(now, was).encode("utf-8"), own_temp=True)
            found.append(file.stem)
    return found


def _all_taken(copy, index=None, more=()):
    """Take everything in the copy into git's index, or into another file of that kind, and also `more` that .gitignore names.
    Returns the tree of it."""
    try:
        git(copy.folder, "add", "-A", "--sparse", index=index)
        if more:
            git(copy.folder, "add", "-f", "--sparse", "--", *more, index=index)
    except Stop as e:
        inner = re.search(r"'([^'\n]+?)/?' does not have a commit checked out", str(e))
        if inner:
            raise Blocked("C12", "nothing of %s was taken in: %s is a git repository of its own, so the game would lack its files. Delete "
                          "the folder %s/.git" % (copy.ticket, inner[1], as_typed(copy.folder / inner[1])))
        raise
    return git(copy.folder, "write-tree", index=index).out.strip()


def _keep_aside(copy, tree, why):
    """Keep a state of the copy in a commit that is on no branch. Git throws such a commit away after some weeks."""
    return git(copy.folder, "commit-tree", tree, "-p", "HEAD", "-F", "-", given=why + "\n", nobody=True).out.strip()


def kept_aside(place, copy, why, more=()):
    """Keep all that is in a copy in such a commit, and also `more` that .gitignore names. The copy stays as it is, and so does
    git's own index: a lock file there is not in the way. Raises Stop when not all of it can be kept."""
    index = git_home(copy.folder) / "studio-aside"
    try:
        shutil.copyfile(str(index.with_name("index")), str(index))
        tree = _all_taken(copy, index, more)
        inner = [change.path for change in between(copy.folder, "HEAD", tree) if change.mode == "160000"]
        if inner:
            raise Stop("git would keep no file of a folder that is a git repository of its own. Take it out of the copy, or delete the "
                       "folder .git in it:\n%s" % some(inner))
        return _keep_aside(copy, tree, why)
    except OSError as e:
        raise Stop("git's list of its files cannot be copied: %s" % e)
    finally:
        for left in (index, index.with_name("studio-aside.lock")):
            with contextlib.suppress(OSError):
                left.unlink()


def _put_back(place, copy, base, refused):
    """Make each of these files again what it is in `base`. The new ones go first: a folder may stand where a file was."""
    new = [change.path for _, change, _ in refused if change.letter == "A"]
    old = [change.path for _, change, _ in refused if change.letter != "A"]
    listed = ("--pathspec-from-file=-", "--pathspec-file-nul")
    if new:
        git(copy.folder, "rm", "-q", "-f", "--cached", "--sparse", *listed, given="".join(path + "\0" for path in new))
        for path in new:
            (copy.folder / path).unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                os.removedirs(str((copy.folder / path).parent))  # as long as they are empty
    if old:
        git(copy.folder, "checkout", "-q", "--ignore-skip-worktree-bits", *listed, base, given="".join(path + "\0" for path in old))
    if place.prefix:
        git(copy.folder, "sparse-checkout", "reapply", fine=None)  # files outside the game go out of the copy again


def _told_put_back(place, copy, aside, found, how):
    """Write into the event log that something was made what it was which the builder may not change. Perhaps qa had written it
    and not saved it yet: before anybody says yes, `gone_again` finds this."""
    files = [in_game(place, change.path) for control, change, _ in found if control in ("C3", "C5")]
    if files:
        event = note(place, copy.ticket, "note", "%s made %s what %s before, and nobody had saved that: %s" % (
            how, counted(len(files), "file"), "it was" if len(files) == 1 else "they were", ", ".join(files[:SHOWN])), commits=[aside])
        ticket_tool._say_when_unlogged(event, "Something in the copy of " + copy.ticket, "put back")


def solver(place, copy, tree, path):
    """Who may make one text of a file in which both sides changed the same lines: the builder, else qa, else the person."""
    both = Change("M", path, "100644", "")
    return next((role for role in ("builder", "qa") if not _judge(place, copy, role, "HEAD", tree, both)), "the person")


def _way_out(refused, role, solvers):
    """What somebody can do whose files were refused. solvers: who may solve those of them that both sides changed."""
    if solvers:
        who = "the person" if "the person" in solvers else "qa"
        return ("The ticket and the main branch changed the same lines in one of them, and only %s may solve that. Stop and "
                "say so: %s solves what is marked, and saves all of it." % (who, who))
    more = "If they changed by accident, the same command with --put-back makes them what they were and saves the rest."
    if role == "builder" and {control for control, _, _ in refused} & {"C3", "C5"}:
        return "If qa wrote them, qa saves them first. %s If a test or the spec is wrong, stop and say so." % more
    return more


def save(place, tid, messages, back=False):
    role = place.role
    text = commit_text(messages, tid, role)
    with one_at_a_time(place, "studio-saving", 60, "%s was not saved: another command is saving at this moment." % tid):
        copy, stage = open_copy(place, tid), stage_of(place, tid)
        if role == "builder" and stage in MAY_LAND:  # else a yes would take in what nobody has looked at
            raise Blocked("C12", "C12 worktree isolation (P4, P2): %s was not saved. It is in stage %s, and whoever looks at it there has "
                          "to find what was handed over. To go on building, take it back first:  python tools/ticket.py move "
                          "--project-dir %s %s building\nThen save. After that it is reviewed and looked at once more."
                          % (tid, stage, place.shown, tid))
        head, merge = commit_of(copy.folder, "HEAD"), commit_of(copy.folder, "MERGE_HEAD")
        if merge:
            no_foreign_merge(place, copy, "nothing was saved")
        base, both = merged(place, tid, head, merge) if merge else (head, [])
        for name in _stage_lines_back(place, copy, base):
            print("The stage of a ticket is kept in the game's own folder, so the stage line of %s in the copy was put "
                  "back." % name)
        tree = _all_taken(copy)
        refused = judge(place, copy, role, base, tree)
        if refused and back and not any(change.path in both or change.mode == "160000" for _, change, _ in refused):
            aside = _keep_aside(copy, tree, "%s: all that was in the copy before some of it was put back" % tid)
            print("Everything as it was until now is kept for some weeks:  git -C %s show %s" % (as_typed(copy.folder), aside[:12]))
            _put_back(place, copy, base, refused)
            print("Put back, because role '%s' may not change them:\n%s" % (
                role, some(in_game(place, change.path) for _, change, _ in refused)))
            _told_put_back(place, copy, aside, refused, "save --put-back")
            tree = _all_taken(copy)
            refused = judge(place, copy, role, base, tree)
        if refused:
            if not merge:  # with one, git would forget that it was begun
                git(copy.folder, "reset", "-q")
            raise Blocked(refused[0][0], "%s was not saved: role '%s' may not change %s.\n%s\n%s" % (
                tid, role, "this file" if len(refused) == 1 else "these files", told_off(place, refused),
                _way_out(refused, role, {solver(place, copy, tree, change.path) for _, change, _ in refused
                                         if change.path in both})),
                files=[in_game(place, change.path) for _, change, _ in refused][:SHOWN])
        broken = [change.path for change in between(copy.folder, base, tree) if is_ticket(place, change.path)
                  and _NO_TEXT.search(text_in(copy.folder, tree, change.path) or "")]
        if broken:  # after the landing no tool could move it to done
            raise Stop("%s was not saved: this ticket is not UTF-8 text any more, and the studio could not read it.\n%s\nIn "
                       "PowerShell > and >> write such a file. Take out what was added, and write it in another way."
                       % (tid, some(in_game(place, path) for path in broken)))
        marked = [path for path in both if _MARKS.search(text_in(copy.folder, tree, path) or "")]
        if marked:
            raise Stop("%s was not saved: in these files the marks <<<<<<< and >>>>>>> still stand around places that both "
                       "sides changed.\n%s\nMake one text of the two, take the marks out, and save again."
                       % (tid, some(in_game(place, path) for path in marked)))
        if not merge and tree == tree_of(copy.folder, head):
            print("There is nothing to save: the copy of %s is as it was saved last (%s)." % (tid, head[:7]))
            told_left_out(place, copy)
            return 0
        git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=text)
        commit = commit_of(copy.folder, "HEAD")
    changed = between(copy.folder, base, commit)
    files, subject = [in_game(place, change.path) for change in changed], text.split("\n")[0]
    lost = fc.not_written(note(
        place, tid, "ticket.saved", "%s saved %s: %s" % (role, counted(len(files), "file"), subject), commit=commit,
        role=role, files=files[:2 * SHOWN], count=len(files), message=subject))
    print("Saved for %s as %s, %s" % (role, commit[:7], counted(len(files), "file") + ":\n" + some(files) if files else
                                      "%s as it is now and nothing else." % place.branch))
    answers = [change for _, change, _ in judge(place, copy, "builder", base, commit)] if role != "builder" else []
    if answers:  # what is again as the main branch has it needs nobody to answer for it
        old = {change.path for change in between(copy.folder, way_of(place, tid, commit, main_tip(place)).base or base, commit)}
        answers = [change for change in answers if change.path in old]
    if answers:  # what a builder's program left in the copy would come in under another name
        which = some(in_game(place, change.path) for change in answers)
        print("The builder may not change %s, so %s answers for them now%s\nIf you did not write one of them, somebody left "
              "it there. Make it what it was, and save again. A new one you delete."
              % (("these files", role, ".") if len(answers) == len(files) else ("some of these files", role, ":\n" + which)))
        was = [change.path for change in answers if change.letter != "A" and change.path not in both]
        if was:
            print("Any other, by its name:  git -C %s checkout %s -- %s" % (as_typed(copy.folder), base[:12], typed(was[:SHOWN])))
    if lost:
        print("WARNING: the event log has no line about this save: %s.%s" % (lost, "" if role == "builder" else " So the "
              "landing will take this commit for the builder's; when it stops at it, it says what to do."))
    told_left_out(place, copy)
    return 0


def told_left_out(place, copy):
    """Say which files of the game are never saved, because .gitignore names them."""
    ignored = left_out(place, copy)
    if ignored:
        print("Left out, because .gitignore names them, so the game will not have them:\n%s\nWhen the game needs one of them, it has to "
              "lie in a folder with another name, or .gitignore has to change." % some(in_game(place, path) for path in ignored))


# --------------------------------------------------------------------------- the main branch comes into the copy
def main_tip(place):
    return commit_of(place.top, "refs/heads/" + place.branch)


def lands_here(place, copy):
    """Raise Stop when the main folder has gone to another branch than the one the copy was made from."""
    said = git(place.top, "for-each-ref", "--format=%(upstream)", "refs/heads/" + copy.branch)
    onto, now, top = said.out.strip().replace("refs/heads/", "", 1), place.branch, as_typed(place.top)
    if not onto or onto == now:
        return
    text, more = "the copy of %s was made from the branch %s, and %s is on %s now. " % (copy.ticket, onto, place.top, now), []
    if commit_of(place.top, "refs/heads/" + onto):
        text += "Go back there:  git -C %s switch %s\nOr let" % (top, as_typed(onto))
        more = not_in_main(place, commit_of(place.top, "refs/heads/" + onto), main_tip(place))
    else:
        text += "Let"
    text += " the ticket land on %s:  git -C %s branch --set-upstream-to=%s %s" % (now, top, as_typed(now), copy.branch)
    if more:
        text += ("\nThese commits are in %s and not in %s, and they do not come in with the ticket:\n%s\nWhen %s shall have them, "
                 "bring them there before the ticket lands:  git -C %s merge %s" % (
                     onto, now, named(more), now, top, as_typed(onto)))
    raise Stop(text)


def _by_godot(copy, path):
    """True for a file that nobody may write by hand, so that nobody could take git's marks out of it (C24)."""
    return protect_tests.decide(str(copy.folder / path), "human", str(copy.folder)) is not None


def _in_commit(folder, commit, path):
    return git(folder, "cat-file", "-e", "%s:%s" % (commit, path), fine=(0, 128)).code == 0


def to_solve(place, copy, main, tree, both):
    """[(file, who solves it, what there is to know)] of the files in which both sides changed the same lines."""
    found = []
    for path in both:
        sides = (("the ticket", "HEAD"), (place.branch, main))
        gone, more = [side for side, commit in sides if not _in_commit(copy.folder, commit, path)], ""
        if _by_godot(copy, path):
            more = ("Godot writes it. The version of %s is taken; make the ticket's change again with tools/godot_run.py"
                    % place.branch)
        elif len(gone) == 2:
            more = "each side gave it a new name, and both files are there now: keep one of them"
        elif gone:
            more = "%s does not have it, and it was changed on the other side: keep it or delete it" % gone[0]
        elif not _MARKS.search(text_in(copy.folder, tree, path) or ""):
            more = "it is no text, so nothing is marked. The ticket's version is there; say which of the two it shall be"
        found.append((in_game(place, path), solver(place, copy, tree, path), more))
    return found


def told_solvers(found):
    return some("%s  (%s%s)" % (path, who, ": " + more if more else "") for path, who, more in found)


def bring_in(place, copy, main, tip):
    """Merge the commit `main` into the ticket's branch, whose newest commit is `tip`, and into the copy. Returns the newest
    commit of the branch. When both sides changed the same lines it raises Stop, and nothing has changed.
    """
    if way_of(place, copy.ticket, tip, main).base == main:
        return tip
    tree, both = merged(place, copy.ticket, tip, main)
    if both:
        raise Stop("%s has not landed, and nothing was changed: the ticket and %s changed the same lines. Who solves it "
                   "stands behind each file.\n%s\nNext:  %s\nThat brings %s into the copy and marks these places in the "
                   "files. When they are solved and saved, qa looks again."
                   % (copy.ticket, place.branch, told_solvers(to_solve(place, copy, main, tree, both)),
                      command(place, "update", copy.ticket), place.branch))
    sign = git(copy.folder, "config", "--type=bool", "--get", "commit.gpgsign", fine=(0, 1)).out.strip() == "true"
    commit = git(copy.folder, "commit-tree", *(["-S"] if sign else []), tree, "-p", tip, "-p", main, "-F", "-",
                 given="Bring %s into %s\n\nStudio-Ticket: %s\n" % (place.branch, copy.branch, copy.ticket)).out.strip()
    forward(place, copy.folder, tip, commit, "%s could not be brought into the copy of %s" % (place.branch, copy.ticket))
    return commit


def _all_back(copy, why):
    """Make everything in a copy what it was when it was saved last. Returns the commit that keeps it as it was until now."""
    # Into git's index first: git takes nothing back once a file that was brought in has changed after that.
    aside = _keep_aside(copy, _all_taken(copy), why)
    print("Everything as it was until now is kept for some weeks:  git -C %s show %s" % (as_typed(copy.folder), aside[:12]))
    git(copy.folder, "reset", "-q", "--merge")
    return aside


def update(place, tid, back=False):
    if back:
        copy = open_copy(place, tid)
        if not under_way(copy.folder):
            raise Stop("nothing was brought into the copy of %s that is not saved, so there is nothing to take back." % tid)
        with one_at_a_time(place, "studio-saving", 60, "%s was left as it is: another command is saving." % tid):
            head, merge = commit_of(copy.folder, "HEAD"), commit_of(copy.folder, "MERGE_HEAD")
            came, both = merged(place, tid, head, merge, by_hand=bool(foreign(place, copy)))
            aside = _all_back(copy, "%s: all that was in the copy with %s" % (tid, place.branch))
        print("The copy of %s is again as it was saved last (%s)." % (tid, head[:7]))
        _told_put_back(place, copy, aside, [found for found in judge(place, copy, "builder", came, aside)
                                            if found[1].path not in both], "update --put-back")
        return 0
    copy = settled_copy(place, tid, "%s cannot be brought in" % place.branch)
    lands_here(place, copy)
    tip, main = commit_of(copy.folder, "HEAD"), main_tip(place)
    base = way_of(place, tid, tip, main).base
    if base == main:
        print("The copy of %s has everything that is in %s (%s)." % (tid, place.branch, main[:7]))
        return 0
    told_taken_out(place, tid, base, main)
    tree, both = merged(place, tid, tip, main)
    if not both:
        print("%s (%s) is in the copy of %s now, as %s. There was nothing to solve. See whether both work together:  python "
              "tools/checks.py %s --godot"
              % (place.branch, main[:7], tid, bring_in(place, copy, main, tip)[:7], as_typed(copy.game)))
        return 0
    found, theirs, home = to_solve(place, copy, main, tree, both), brought_in(place, tid, tip, main), git_home(copy.folder)
    with one_at_a_time(place, "studio-forward", 60, "%s was not brought in: another command is writing files." % place.branch):
        records.write_atomic(home / _BEGUN, json.dumps({"new": "", "main": main}).encode("ascii"), own_temp=True)
        said = git(copy.folder, "merge", "-q", "--no-ff", "--no-commit", theirs, fine=(0, 1))
        if under_way(copy.folder) == "merge":  # what will be saved comes from the main branch itself
            (home / "MERGE_HEAD").write_text(main + "\n", encoding="ascii", newline="\n")
        (home / _BEGUN).unlink()
    if under_way(copy.folder) != "merge":
        raise Stop("git could not bring %s into the copy of %s: %s" % (place.branch, tid, said.err or said.out.strip()))
    for path in both:
        if _by_godot(copy, path):
            there = _in_commit(copy.folder, main, path)
            git(copy.folder, *(["checkout", "-q", main, "--", path] if there else ["rm", "-q", "-f", "--", path]))
    print("%s (%s) is in the copy of %s now, and not saved yet. The ticket and %s changed the same lines. Who solves it "
          "stands behind each file.\n%s" % (place.branch, main[:7], tid, place.branch, told_solvers(found)))
    print("In the files the ticket's version stands between <<<<<<< and =======, that of %s between ======= and >>>>>>>. "
          "Make one text of the two so that both work, take the marks out, and run the checks. Then:  %s"
          % (place.branch, command(place, "save", tid, ' -m "..."')))
    last, stage = max((who for _, who, _ in found), key=("builder", "qa", "the person").index), stage_of(place, tid)
    if last != "builder":
        print("%s saves, after everything is solved: nobody else may save each of these files." % last)
    elif stage in MAY_LAND:
        print("It is in stage %s, and there the builder saves nothing. It takes it back first:  python tools/ticket.py move "
              "--project-dir %s %s building" % (stage, place.shown, tid))
    print("To take all of this back:  %s" % command(place, "update", tid, " --put-back"))
    return 0


# --------------------------------------------------------------------------- verify
def verify(place, tid, looked_at=None):
    """Record a yes to what is saved. looked_at: the commit up to which the one who says it has looked, also at what
    `to_look_at_first` found there."""
    role = place.role
    if role not in JUDGES:
        raise Blocked("C5", "C5 test protection (P2): role '%s' cannot say yes to %s. Whoever builds does not grade: qa, "
                      "the reviewer or the person says it." % (role, tid))
    with one_at_a_time(place, "studio-saving", 60, "the yes to %s was not recorded: another command is saving." % tid):
        stage, move = stage_of(place, tid), "python tools/ticket.py move --project-dir %s %s qa" % (place.shown, tid)
        if stage not in MAY_LAND:
            raise Stop("%s is in stage %s, so there is nothing to say yes to yet. First:  %s" % (tid, stage, move))
        if role == "qa" and stage != "qa":  # a builder may take it back while qa looks, save, and hand it over once more
            raise Stop("%s is in stage %s. qa looks at a ticket in stage qa, where the builder saves nothing. First:  %s\nThen "
                       "look at what is saved now, for something may have come since you looked." % (tid, stage, move))
        copy = settled_copy(place, tid, "nobody could tell what the yes is for")
        main, tip = main_tip(place), commit_of(copy.folder, "HEAD")
        way, otherwise = way_of(place, tid, tip, main), "%s cannot have a yes" % tid
        if not way.own:
            raise Stop("in the copy of %s nothing is saved that %s does not have, so there is nothing to say yes to."
                       % (tid, place.branch))
        if looked_at and commit_of(place.top, looked_at) != tip:
            raise Stop("the yes to %s was not recorded: its copy is at %s, and not at %s. Look at what is saved there now." % (
                tid, tip[:12], looked_at))
        nothing_outside(place, otherwise)
        wanted_as_committed(place, tid, otherwise)
        if not wanted_as_seen(place, tid, way.base, main):
            raise Stop("%s, for the ticket itself was changed in %s, and its copy does not have that yet. Bring it in, and look "
                       "again:  %s" % (otherwise, place.branch, command(place, "update", tid)))
        all_allowed(place, copy, way, otherwise)
        told_taken_out(place, tid, way.base, main)
        told_papers(place, tid)
        told_left_out(place, copy)
        first = to_look_at_first(place, copy, way, tip, main)
        if first and not looked_at:
            raise Stop("the yes to %s was not recorded. Look at this first, for a yes takes it in:\n%s\nWhen something of that is "
                       "wrong, put it right and save it. When you have looked and all of it is right, this records your yes:  %s" % (
                           tid, "\n".join(first), command(place, "verify", tid, " --commit " + tip[:12])))
        text = "%s says yes to %s%s" % (role, tip[:7], "".join(
            ", also to this: " + one.split("\n")[0].rstrip(":") for one in first))
        lost = fc.not_written(note(place, tid, "ticket.verified", text, commit=tip, role=role,
                                   sent_back=times_sent_back(kept_events(place), tid)))
    if lost:
        raise Stop("the yes was not recorded: %s." % lost)
    print("The yes of %s to %s is recorded, for %s and for nothing that is saved later:\n%s"
          % (role, tid, tip[:7], signed(place, copy, way.own, way.own)))
    print("Next:  %s" % command(place, "land", tid))
    return 0


# --------------------------------------------------------------------------- land
def land(place, tid, without_godot=False):
    """Bring a ticket into the game, one ticket at a time.

    1. The ticket is in review or qa, and everything in its copy is saved.
    2. Each commit of the ticket is its own and holds only what its author may change (`all_allowed`), nothing outside its copy
       was changed that nobody has committed (`nothing_outside`), and the ticket itself says what it said when it was looked at
       (`wanted_as_committed`). That is looked at once more after 6.
    3. qa, the reviewer or the person said yes to it, and nothing was saved since (`approved`) or got lost (`gone_again`).
    4. The main branch comes into the copy. When both changed the same lines the landing ends here.
    5. The checks pass on exactly that commit (`check`).
    6. The main branch has not moved meanwhile. When it has, again from 4.
    7. The main branch and the main folder go to that commit, when nothing is in the way there.
    8. The ticket moves to done, that and the event log are committed, and the copy and its branch go (`finish`).
    """
    if place.role == "builder":
        raise Blocked("C12", "C12 worktree isolation (P4, P2): the builder does not land its own work. %s lands after qa's "
                      "yes. Move it to review and end your work." % tid)
    otherwise = "%s has not landed" % tid
    with one_at_a_time(place, "studio-landing", None, "%s: another ticket is landing at this moment." % otherwise):
        copy, main = copy_for(place, tid), main_tip(place)
        tip = commit_of(place.top, "refs/heads/" + copy.branch)
        inside = [yes for yes in said_yes(place, tid) if _is_in(place, main, data_of(yes)["commit"])]
        if inside and (tip is None or _is_in(place, main, tip)):  # cut off before, or merged by hand
            return finish(place, copy, tip or data_of(inside[0])["commit"], inside[0], None, None)
        stage, lacks = stage_of(place, tid), ticket_tool.c1_problems(read_ticket(place, tid)[1])
        if stage not in MAY_LAND:
            raise Stop("%s: it is in stage %s. A ticket lands from review or qa, after a yes." % (otherwise, stage))
        if lacks:  # it could not go to done
            raise Blocked("C1", "C1 ticket contract (P1): %s, for nothing stands in these sections of the ticket: %s. Write "
                          "them first." % (otherwise, ", ".join(lacks)))
        copy = settled_copy(place, tid, "it cannot land")
        begun = under_way(place.top)
        if begun:
            raise Stop("%s: a git %s was begun in %s and has not ended. End it first." % (otherwise, begun, place.top))
        lands_here(place, copy)
        tip = commit_of(copy.folder, "HEAD")
        way = way_of(place, tid, tip, main)
        if not way.own:
            raise Stop("%s, and nothing was checked: nothing is saved in its copy that %s does not have, and nobody has said yes "
                       "to it. When its work is missing, it was never saved here: the ticket goes back to stage building. When "
                       "somebody has brought the work into the game by hand, the person decides. First see whether all is well "
                       "there:  python tools/checks.py %s --godot\nOnly when that ends with RESULT: PASS and the game does what "
                       "the ticket asks for:  python tools/ticket.py move --project-dir %s %s done" % (
                           otherwise, place.branch, place.shown, place.shown, tid))
        nothing_outside(place, otherwise)
        wanted_as_committed(place, tid, otherwise)
        all_allowed(place, copy, way, otherwise)
        yes = approved(place, copy, main, tip)
        lost = gone_again(place, copy, tip, main)
        if lost:
            raise Stop("%s: something got lost that a yes would have to know of.\n%s\nqa looks at that, and says yes again:  %s" % (
                otherwise, "\n".join("%s:\n%s" % (what, some(in_game(place, path) for path in files)) for what, _, files in lost),
                command(place, "verify", tid)))
        told_taken_out(place, tid, way.base, main)
        told_papers(place, tid)
        godot = _with_godot(tid, without_godot)
        for _ in range(ROUNDS):
            tip = bring_in(place, copy, main, tip)
            nothing_in_the_way(place, copy, main, tip)
            print("Checking %s together with %s (%s), %s." % (tid, place.branch, main[:7], "also in Godot" if godot else
                                                             "but not in Godot"), flush=True)
            checks = check(place, copy, tip, godot)
            now = main_tip(place)
            if now == main:
                break
            print("%s has moved while the checks ran, so once more." % place.branch, flush=True)
            main = now
        else:
            raise Stop("%s: %s has moved %d times while the checks ran. Nothing in the game was changed. "
                       "Run this again when nobody else is committing." % (otherwise, place.branch, ROUNDS))
        if commit_of(copy.folder, "HEAD") != tip or unsaved(place, copy):
            raise Stop("%s: somebody wrote in its copy while the checks ran. Nothing in the game was changed." % otherwise)
        if find_place(place.game).branch != place.branch:
            raise Stop("%s: %s went to another branch while the checks ran." % (otherwise, place.top))
        nothing_outside(place, otherwise, first=False)  # the checks have run what the builder wrote
        wanted_as_committed(place, tid, otherwise)
        yes = approved(place, copy, main, tip)  # somebody may have sent the ticket back meanwhile
        nothing_in_the_way(place, copy, main, tip)
        _into_the_game(place, copy, main, tip)
        return finish(place, copy, tip, yes, checks, godot)


@functools.lru_cache(maxsize=None)
def _has(folder, commit):
    return commit_of(folder, commit) == commit


def _here(place, commit):
    """Whether this is the whole id of a commit that git has."""
    return bool(_ID.fullmatch(str(commit))) and _has(place.top, commit)


def _is_in(place, newer, older):
    return _here(place, newer) and _here(place, older) and holds(place.top, newer, older)


def _with_godot(tid, without):
    """Whether the checks start the game in Godot. Raises Stop when that is not possible and nobody said to do without."""
    import godot_run  # here: the dashboard loads this file for the paths alone
    try:
        there = godot_run.binary() is not None
    except godot_run.Problem as e:
        raise Stop("%s has not landed: %s" % (tid, e))
    if there and without:
        raise Stop("%s has not landed: GODOT_BIN is set, so the game is started in Godot before it lands. Leave "
                   "--without-godot out." % tid)
    if not there and not without:
        raise Stop("%s has not landed: GODOT_BIN is not set, so the game was not started in Godot, and nobody knows whether "
                   "it still starts. Set GODOT_BIN to Godot's .NET build and run this again. To land without that, say so: "
                   "--without-godot" % tid)
    return there


def nothing_in_the_way(place, copy, main, commit):
    """Raise Stop when git could not write the landing into the main folder, or would write over something there that is not
    committed. That is better known before the checks than after them, for they take minutes."""
    otherwise = "%s has not landed, and nothing in the game was changed" % copy.ticket
    home = git_home(place.top)
    locks = home / "index.lock", home / "HEAD.lock", place.common / "refs" / "heads" / (place.branch + ".lock")
    for pause in _PAUSES:
        there = [lock for lock in locks if lock.exists()]
        if not there:
            break
        time.sleep(pause)
    else:
        raise Stop("%s: %s" % (otherwise, told_locked(place.top, there[0])))
    split = [entry.split("\t", 1)[1] for entry in git(place.top, "ls-files", "-u", "-z").out.split("\0") if entry]
    if split:
        raise Stop("%s: in %s git has two versions of these files, as after `git stash pop`, and nobody has said yet which one it "
                   "shall be. git stops at that.\n%s\nMake one text of the two in each, take the marks <<<<<<< and >>>>>>> out, and "
                   "then:  git -C %s add -- %s" % (otherwise, place.top, some(dict.fromkeys(split)), as_typed(place.top),
                                                   typed(dict.fromkeys(split))))
    now = changes(place.top, place.prefix)
    known, found = {path.casefold() for path in files_of(place.top, main, place.prefix)}, {}
    for change in between(place.top, main, commit):
        if change.path in now:
            if change.path == ticket_file(place, copy.ticket) and _only_its_stage(place, change.path):
                continue
            same = change.letter != "D" and _id_of(place.top, change.path) == change.id
            found[change.path] = "  (just what the ticket brings, so it can be thrown away)" if same else ""
        elif change.letter == "A":  # git would write over such a file without a word, or stop at it
            above = change.path.split("/")
            for path in ["/".join(above[:n]) for n in range(1, len(above) + 1)]:
                there = place.top / path
                if there.is_dir() and not there.is_symlink():
                    if path == change.path and any(there.iterdir()):
                        found[path] = "  (a folder, and the ticket brings a file of that name)"
                elif os.path.lexists(str(there)) and path.casefold() not in known:
                    found[path] = "" if path in now else "  (.gitignore names it)"
    if found:
        raise Stop("%s: these files in %s are not committed, and the ticket brings its own to the same place.\n%s\nCommit them, or "
                   "put them away, and run this again." % (
                       otherwise, place.top, some(path + more for path, more in found.items())))


def _id_of(folder, path):
    """The id that git gives to a file as it is now, or "" when it cannot be read."""
    return git(folder, "hash-object", "--", path, fine=(0, 128)).out.strip()


def _stages_then(place, copy, game):
    """Give every ticket in these files of the game the stage that it has after the landing. A stage is changed in the game's
    own folder and mostly not committed, and the checks of requests, experiments and the map go by it (C25, C27, C28)."""
    for file in game.glob("tickets/*.md"):
        if records.is_ticket_id(file.stem):
            with contextlib.suppress(Stop):  # somebody has deleted it there
                now = "done" if file.stem == copy.ticket else read_ticket(place, file.stem)[0].get("stage")
                text = records.read_text(file, errors="surrogateescape")
                if now and now != records.split_front_matter(text)[0].get("stage"):
                    file.write_bytes(with_stage(text, now).encode("utf-8", "surrogateescape"))


def check(place, copy, commit, godot):
    """Run the checks on the game exactly as a commit has it: {control: what was found}. Raises Stop when not all pass.

    The copy may hold more than was saved, such as a file that .gitignore names. So the commit's files are written once more,
    into a folder of the copy that git passes over and where no agent may write (C16). Only the tickets' stages are those
    that they have after the landing (`_stages_then`).
    """
    home = copy.folder / ".studio"
    folder, index = home / "landing", home / "landing.index"
    (home / "landing.index.lock").unlink(missing_ok=True)  # a git that was killed leaves it, and git would wait for it
    if not _deleted(folder):
        raise Stop("%s has not landed: %s is left from a landing that was cut off, and a program has it open. Close that "
                   "program and run this again." % (copy.ticket, folder))
    folder.mkdir(parents=True)
    (home / ".gitignore").write_text("*\n", encoding="utf-8")
    try:
        git(copy.folder, "read-tree", commit, index=index)
        git(copy.folder, "checkout-index", "-f", "-z", "--stdin", "--prefix=.studio/landing/", index=index,
            given="".join(path + "\0" for path in files_of(copy.folder, commit, place.prefix)))
        _stages_then(place, copy, folder / place.prefix)
        ran = subprocess.run([sys.executable, str(CHECKS), str(folder / place.prefix)] + (["--godot"] if godot else []),
                             cwd=str(fc.studio_root()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    finally:
        _deleted(folder)
        with contextlib.suppress(OSError):
            index.unlink()
    text = ran.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()
    print(text, flush=True)
    if ran.returncode != 0 or text.split("\n")[-1] != "RESULT: PASS":
        raise Stop("%s has not landed, and nothing in the game was changed: not all checks pass on what the game would be "
                   "then, the ticket together with %s as it is now. The copy holds just that, so the fault shows there "
                   "too:  python tools/checks.py %s%s\nThe builder goes on from there, or qa when the fault is in a test. "
                   "Then qa looks at it again."
                   % (copy.ticket, place.branch, as_typed(copy.game), " --godot" if godot else ""))
    return {m[1]: m[2].strip() for m in re.finditer(r"^(C\d+)\s.*?\sPASS\s+(.*)$", text, re.M)}


def _held_open(folder, changed):
    """The files that another program has open, so that git could not replace them. Only Windows knows that."""
    found = []
    for change in changed if os.name == "nt" else ():
        file = str(folder / change.path)
        try:  # a file that is open cannot be given a name, not even its own
            if change.letter != "A":
                records._past_a_meeting(lambda: os.rename(file, file))
        except FileNotFoundError:
            pass
        except OSError:
            found.append(change.path)
    return found


def forward(place, folder, old, new, otherwise, ticket=""):
    """Take a folder and the branch it is on from the commit `old` to a later one, `new`.

    ticket: one that is in another stage there than it was committed with. Git stops at such a file when `new` has another
    version of it, so it is what was committed for that moment, and gets its stage back after it.

    When git cannot do it everything is put back as it was, and it raises Stop, beginning with `otherwise`. As long as git is at
    work, the file _BEGUN says at what: when this is cut off, `mend` finds it.
    """
    changed = between(folder, old, new)
    held = _held_open(folder, changed)
    if held:
        raise Stop("%s, and nothing was changed: another program has these files open.\n%s\nClose it (Godot, an editor), "
                   "and run this again." % (otherwise, some(held)))
    text = (folder / ticket).read_bytes().decode("utf-8", "surrogateescape") if ticket else ""
    begun, said, left = {"old": old, "new": new, "ticket": ticket, "text": text}, Said(0, "", ""), []
    with one_at_a_time(place, "studio-forward", 60, "%s, and nothing was changed: another command is writing files." % otherwise):
        records.write_atomic(git_home(folder) / _BEGUN, json.dumps(begun).encode("ascii"), own_temp=True)
        try:
            if ticket:
                git(folder, "checkout", "-q", "HEAD", "--", ticket)
            said = git(folder, "merge", "--ff-only", "--no-autostash", "-q", new, fine=None)
        finally:  # also after Ctrl+C
            left = _settle(folder, begun)
    if commit_of(folder, "HEAD") != new:
        raise Stop("%s: git could not write the files in %s. %s\ngit says: %s" % (
            otherwise, folder, _told_left(left) if left else "What it had written was put back as it was.", said.err or "nothing"))


def _told_left(left):
    return ("These could not be put back as they were:\n%s\nThe disk may be full, or a program has them open, such as Godot or an "
            "editor. Put that right, and run this again: it puts them back first." % some(left))


def _settle(folder, begun):
    """End what `forward` has begun in a folder. When git got to the end, the files are those of the new commit; when it did not,
    they become again what they were. The ticket has its stage in both cases. Returns the files that are not as they should be.
    """
    new, path, text = begun["new"], begun["ticket"], begun["text"].encode("utf-8", "surrogateescape")
    file, done = folder / path, holds(folder, "HEAD", new)
    touched = path and not (file.is_file() and file.read_bytes() == text)
    changed = [change for change in between(folder, begun["old"], new) if touched or change.path != path]
    left = [] if done else _taken_back(folder, changed)
    if touched and path not in changes(folder, path):  # else somebody has written in it since then
        if done:
            stage = records.split_front_matter(text.decode("utf-8", "surrogateescape"))[0].get("stage", "backlog")
            text = with_stage(records.read_text(file, errors="surrogateescape"), stage).encode("utf-8", "surrogateescape")
        records.write_atomic(file, text, own_temp=True)
    if not any(change.path in left and _by_git(folder, change) for change in changed):
        (git_home(folder) / _BEGUN).unlink(missing_ok=True)
    return left


def _by_git(folder, change):
    """Whether a file that is not as it was is git's doing, which broke off while it brought in this change: the file is gone, or
    it is what the new commit has, or a beginning of that. None of these files had a change of its own before."""
    file = folder / change.path
    if not os.path.lexists(str(file)):
        return True
    if change.letter == "D" or not file.is_file():
        return False
    if _id_of(folder, change.path) == change.id:
        return True
    whole = git(folder, "cat-file", "--filters", "--path=" + change.path, change.id).out
    return whole.encode("utf-8", "surrogateescape").startswith(file.read_bytes())


def _taken_back(folder, changed):
    """After git broke off: make these files again what they are in the last commit. Returns those that are not. What is not
    git's doing (`_by_git`) is the work of somebody else, and stays."""
    listed = ("--pathspec-from-file=-", "--pathspec-file-nul")
    for _ in range(2):  # a program may have let go of a file meanwhile
        now = changes(folder)
        found = [change for change in changed if change.path in now]
        mine = [change for change in found if _by_git(folder, change)]
        for change in mine:  # before anything is written, for the disk may be full; and a folder may stand where a file was
            with contextlib.suppress(OSError):
                (folder / change.path).unlink()
                if change.letter == "A":
                    os.removedirs(str((folder / change.path).parent))  # as long as they are empty
        old = [change.path for change in mine if change.letter != "A"]
        if found:
            git(folder, "reset", "-q", *listed, "HEAD", given="".join(change.path + "\0" for change in found), fine=None)
        if old:
            git(folder, "checkout", "-q", *listed, given="".join(path + "\0" for path in old), fine=None)
    now = changes(folder)
    return [change.path for change in changed if change.path in now]


def mend(place, folder, copy=None):
    """Put a folder in order in which `forward` or `update` was cut off, because a console was closed or a computer went off. Then
    some of the files are new and some are old, and nobody has changed them."""
    file, lock = git_home(folder) / _BEGUN, git_home(folder) / "index.lock"
    if not file.exists():
        return
    with one_at_a_time(place, "studio-forward", 60, "another command is writing files in %s at this moment." % folder):
        try:
            begun = json.loads(file.read_text(encoding="ascii"))
        except FileNotFoundError:  # it was at work until now, and has ended
            return
        except ValueError:  # the computer went off before the disk had all of it
            file.unlink()
            return
        for _ in range(60):  # git may be at work still when only the program was ended that had started it
            time.sleep(1)
            if not lock.exists() or _let_go(lock):
                break
        else:
            raise Stop(told_locked(folder, lock))
        if begun["new"]:
            left = _settle(folder, begun)
            if file.exists():
                raise Stop("a landing was cut off while git wrote files in %s. %s" % (folder, _told_left(left)))
            print("NOTE a landing was cut off while git wrote files in %s. They are in order again: all of them %s." % (
                folder, "are there now" if holds(folder, "HEAD", begun["new"]) else "are what they were before"))
        elif under_way(folder) == "merge":  # git had got to its end
            file.with_name("MERGE_HEAD").write_text(begun["main"] + "\n", encoding="ascii", newline="\n")
        else:
            print("NOTE %s was not brought into the copy of %s, for that was cut off. The copy is again what it was before."
                  % (place.branch, copy.ticket))
            _all_back(copy, "%s: all that was in the copy when `update` was cut off" % copy.ticket)
        file.unlink(missing_ok=True)


def _into_the_game(place, copy, main, commit):
    """The main branch and the main folder go to the commit that was checked."""
    path = ticket_file(place, copy.ticket)
    both = path in changes(place.top, path) and path in [change.path for change in between(place.top, main, commit)]
    forward(place, place.top, main, commit, "%s has not landed" % copy.ticket, path if both else "")


def finish(place, copy, commit, yes, checks, godot):
    """The work is in the main branch. What is left: the stage, the event, a commit of both, and the copy goes.

    Each step is done only when it was not done before. So a landing that was cut off is ended by running it again.
    checks is None when the work was in the main branch already.
    """
    tid, again = copy.ticket, "It is in the game (%s). Put that right and run this again: it does what is left." % commit[:7]
    news, main = stage_of(place, tid) != "done", main_tip(place)
    landed = any(e.get("type") == "ticket.landed" and data_of(e).get("verified") == data_of(yes)["commit"]
                 and _is_in(place, main, data_of(e).get("commit")) for e in kept_events(place))
    if news or not landed:  # what is not committed in the ticket would be committed with its new stage
        wanted_as_committed(place, tid, "the landing of %s is not finished" % tid)
    if news and ticket_tool.move_ticket(place.game, tid, "done"):
        raise Stop("%s could not be moved to done. %s" % (tid, again))
    if not landed:
        news = True
        lost = fc.not_written(note(
            place, tid, "ticket.landed", "it is in the game now (%s)" % commit[:7], commit=commit, onto=place.branch,
            verified=data_of(yes)["commit"], by=yes["actor"], checks=checks, godot=godot))
        if lost:
            raise Stop("the event log has no line about the landing of %s: %s. %s" % (tid, lost, again))
    problem = _commit_the_end(place, tid, news)
    if problem:
        raise Stop("the stage of %s and the event log could not be committed. %s\n%s" % (tid, again, problem))
    there = copy.folder.exists() or commit_of(place.top, "refs/heads/" + copy.branch)
    left = _take_away(place, copy) if there else ""
    if not news and not there:
        print("%s has landed already." % tid)
        return 0
    print("%s has landed. %s has said yes to it, and %s is at %s now."
          % (tid, yes["actor"], place.branch, main_tip(place)[:7]))
    if checks is None:
        print("Its work was in %s already when this command began, so nothing was checked by it." % place.branch)
    elif not godot:
        print("It was not started in Godot.")
    print(left or "Its copy and its branch are gone.")
    return 0


def _commit_the_end(place, tid, news):
    """Commit the ticket and the event log, and nothing else that lies in the main folder. When that fails it returns git's
    words, else None."""
    now, path = changes(place.top), ticket_file(place, tid)
    if not news and not (path in now and _only_its_stage(place, path)):
        return None
    paths = [one for one in (path, log_in(place)) if one in now]
    title = read_ticket(place, tid)[0].get("title", "")
    try:
        if paths:
            git(place.top, "add", "--sparse", "--", *paths)
            git(place.top, "commit", "-q", "--cleanup=whitespace", "-F", "-", "--", *paths,
                given="%s is done: %s\n\nStudio-Ticket: %s\nStudio-Role: %s\n" % (tid, title, tid, place.role))
    except Stop as e:
        return str(e)
    return None


# --------------------------------------------------------------------------- remove and list
def _sweep(copy):
    """Delete what `_drop` has given another name, also what is left of that from the last time. Returns what stays."""
    return [folder for folder in copy.folder.parent.glob(GONE + "*") if not _deleted(folder)]


def _drop(place, copy):
    """Take away the folder of a copy, and what git knows of it. Returns "", or why all of it is still there as it was.

    Windows deletes no file that a program has open. git would find that out halfway, and leave a part of a copy that it does
    not know any more. So the folder gets another name first: that is possible with all of it or not at all.
    """
    facts, half = worktrees(place).get(copy.folder, {}), half_made(place, copy)
    if "locked" in facts:
        if not half and facts["locked"] != "initializing":  # so git itself says as long as it makes one
            return "somebody told git to keep it, with git worktree lock%s. When that is over:  git -C %s worktree unlock %s" % (
                ' ("%s")' % printable(facts["locked"]) if facts["locked"] else "", as_typed(place.top), as_typed(copy.folder))
        git(place.top, "worktree", "unlock", copy.folder)
    if copy.folder.exists():
        gone = copy.folder.with_name("%s%04x" % (GONE, time.time_ns() // 10 ** 6 % 0x10000))  # hardly longer than its name
        try:
            records._past_a_meeting(lambda: os.rename(str(copy.folder), str(gone)))
        except OSError as e:
            return ("a program has a file of it open or is in its folder, such as Godot, an editor or a console (%s). "
                    "Close that." % (e.strerror or e))
    git(place.top, "worktree", "remove", "--force", copy.folder, fine=None)  # it may not know the folder
    left = _sweep(copy)
    if left:
        print("NOTE not all of it could be deleted, for a program may have a file open. The rest goes with the next copy "
              "that is made or taken away: %s" % as_typed(left[0]))
    return ""


def _take_away(place, copy, force=False):
    """Remove the copy, and its branch when all of it has landed. Returns "", or why the copy is still there; then nothing in
    it has changed. Without force it is left alone when something in it is not saved."""
    with contextlib.suppress(OSError):
        if copy.folder in [Path.cwd()] + list(Path.cwd().parents):  # Windows keeps a folder that a program is in
            os.chdir(str(fc.studio_root()))
    again = command(place, "remove", copy.ticket, " --force" if force else "")
    if copy.folder in known_folders(place):
        if not force and copy.folder.is_dir() and any(copy.folder.iterdir()):
            try:
                left = unsaved(place, open_copy(place, copy.ticket))
                if left:
                    return ("Its copy was left alone, for something in it is not saved. When nobody needs that:  %s --force"
                            % again)
                ignored = left_out(place, copy)
                if ignored:
                    aside = kept_aside(place, copy, "%s: what .gitignore names in its copy" % copy.ticket, ignored)
                    print("These files were never saved, because .gitignore names them, so the game does not have them. They go with "
                          "the copy, and are kept for some weeks:  git -C %s show %s\n%s" % (
                              as_typed(place.top), aside[:12], some(in_game(place, path) for path in ignored)))
            except Stop as e:
                return "Its copy was left alone: %s" % e
        held = _drop(place, copy)
        if held:
            return "%s: %s\nThen:  %s" % ("Its copy is still there, and nothing in it has changed" if copy.folder.exists() else
                                          "Its folder is gone, but git goes on keeping its place", held, again)
    elif copy.folder.exists():
        return UNKNOWN % copy.folder
    else:
        _sweep(copy)
    tip, in_use = commit_of(place.top, "refs/heads/" + copy.branch), copy.branch in known_folders(place).values()
    if tip and not in_use and not way_of(place, copy.ticket, tip, main_tip(place)).own:
        git(place.top, "branch", "-q", "-D", copy.branch)
    return ""


def remove(place, tid, force=False):
    if place.role == "builder":
        raise Blocked("C12", "C12 worktree isolation (P4): the builder does not take away the copy of %s that it works in. "
                      "When the work cannot go on, save what is good, move the ticket to blocked and say why." % tid)
    copy, busy = copy_for(place, tid), "the copy of %s is still there: another command is making or removing one." % tid
    with one_at_a_time(place, "studio-copies", 60, busy):
        _sweep(copy)
        known, tip = copy.folder in known_folders(place), commit_of(place.top, "refs/heads/" + copy.branch)
        own = way_of(place, tid, tip, main_tip(place)).own if tip else []
        if not known and copy.folder.exists():
            raise Stop(UNKNOWN % copy.folder)
        if not known and tip is None:
            raise Stop("%s has no copy." % tid)
        half, left, ignored, elsewhere = half_made(place, copy), [], [], []
        if known and copy.folder.is_dir() and not half:
            mend(place, copy.folder, copy)
            index_again(place, copy)
            left, ignored = list(unsaved(place, copy)), left_out(place, copy)
            elsewhere = made_elsewhere(place, copy) if branch_of(copy.folder) != copy.branch else []
        why = [title + ":\n" + what for title, what in (
            ("Not saved", some(in_game(place, path) for path in left)),
            ("Never saved, because .gitignore names them", some(in_game(place, path) for path in ignored)),
            ("Made in the copy, but not on the branch of the ticket", named(elsewhere)),
            ("Not landed", named(own))) if what]
        if why and not force:
            raise Stop("the copy of %s was left alone.\n%s\nTo take it away all the same:  %s"
                       % (tid, "\n".join(why), command(place, "remove", tid, " --force")))
        if left or ignored:
            try:
                aside = kept_aside(place, copy, "%s: what was not saved when its copy was taken away" % tid, ignored)
            except Stop as e:
                raise Stop("the copy of %s was left alone, for what is not saved in it could not be kept: %s\nPut that right and run "
                           "this again. When nothing in it is needed, delete its folder first:  %s" % (tid, e, copy.folder))
        if half:
            _half_away(place, copy)
        held = _take_away(place, copy, force)
        if held:
            raise Stop("%s: %s" % (tid, held))
    event = note(place, tid, "note", "its copy is taken away", path=seen_from_studio(copy.game), branch=copy.branch,
                 commits=[commit.id for commit in own][:SHOWN])
    ticket_tool._say_when_unlogged(event, "The copy of " + tid, "taken away")
    print("The copy of %s is taken away." % tid if known else "%s has no copy any more." % tid)
    if left or ignored:
        print("What was not saved is kept for some weeks:  git -C %s show %s" % (as_typed(place.top), aside[:12]))
    if elsewhere:
        print("These commits were made in it and are on no branch. They are kept for some weeks too, and git show with the id shows "
              "them:\n%s" % named(elsewhere))
    if own:
        print("What has not landed is still on the branch %s, and create goes on from it:\n%s\nTo throw it away for good:  "
              "git -C %s branch -D %s" % (copy.branch, named(own), as_typed(place.top), copy.branch))
    return 0


def list_copies(place):
    known, name = known_folders(place), re.compile(re.escape(place.slug) + "-(T-[0-9]+)")
    names = [folder.name for folder in known if folder.parent == worktree_path(place.game, "").parent]
    names += git(place.top, "for-each-ref", "--format=%(refname:lstrip=3)", "refs/heads/ticket/").out.split()
    found = {m[1] for m in map(name.fullmatch, names) if m}
    if not found:
        print("No ticket of %s has a copy." % place.slug)
    for tid in sorted(found, key=lambda tid: int(tid[2:])):
        copy = copy_for(place, tid)
        try:
            stage = stage_of(place, tid)
        except Stop:
            stage = "no ticket"
        tip, main, ahead, behind = commit_of(place.top, "refs/heads/" + copy.branch), main_tip(place), "?", "?"
        if tip:
            way = way_of(place, tid, tip, main)
            ahead = len(way.own)
            behind = git(place.top, "rev-list", "--count", main, *(["^" + way.base] if way.base else [])).out.strip()
        state, where = "no copy", "the branch " + copy.branch
        if copy.folder in known:
            state, where = _state(place, copy), as_typed(copy.game)
        print("%s  %-9s  %-20s  %s ahead, %s behind  %s" % (tid, stage, state, ahead, behind, where))
    return 0


def _state(place, copy):
    if not copy.folder.is_dir():
        return "its folder is gone"
    try:
        open_copy(place, copy.ticket)
    except Stop:
        return "not in order"  # `save` says what is wrong
    left = unsaved(place, copy)
    return "a merge is not saved" if under_way(copy.folder) else "%d not saved" % len(left) if left else "saved"


def main(argv=None):
    ap = argparse.ArgumentParser(description="A copy of the game for each ticket, and its way back (C12).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("create", "save", "update", "verify", "land", "list", "remove"):
        s = sub.add_parser(name)
        s.add_argument("--project-dir", required=True, help="the game's own folder, never a copy")
        if name != "list":
            s.add_argument("ticket")
        if name == "save":
            s.add_argument("-m", "--message", action="append", required=True, help="what changed; may be given again")
            s.add_argument("--put-back", action="store_true", help="take back what this role may not change, save the rest")
        if name == "update":
            s.add_argument("--put-back", action="store_true", help="take back what was brought in and is not saved")
        if name == "verify":
            s.add_argument("--commit", help="the commit that was looked at, also at what verify has named there")
        if name == "land":
            s.add_argument("--without-godot", action="store_true", help="GODOT_BIN is not set, and it lands all the same")
        if name == "remove":
            s.add_argument("--force", action="store_true", help="also when something is not saved or has not landed")
    a = ap.parse_args(argv)
    for known in (_events_in, git_home, way_of, merged, _has):  # from an earlier command in this program, when there was one
        known.cache_clear()
    tid = getattr(a, "ticket", None)
    try:
        if tid is not None and not records.is_ticket_id(tid):
            raise Stop("%r is not a ticket id. Use the form T-0001." % (tid,))
        place = find_place(a.project_dir)
        mine = os.environ.get("STUDIO_TICKET")
        if place.role in ONE_TICKET and None not in (tid, mine) and records.is_ticket_id(mine) and mine != tid:
            raise Blocked("C12", "C12 worktree isolation (P4): this %s is at work on %s, so it leaves %s alone."
                          % (place.role, mine, tid))
        copies = [copy_for(place, tid).folder] if tid else worktree_path(place.game, "").parent.glob(place.slug + "-T-*")
        for folder in copies:
            found_again(place, folder)
        mend(place, place.top)
        if a.cmd == "save":
            return save(place, tid, a.message, a.put_back)
        if a.cmd == "update":
            return update(place, tid, a.put_back)
        if a.cmd == "verify":
            return verify(place, tid, a.commit)
        if a.cmd == "land":
            return land(place, tid, a.without_godot)
        if a.cmd == "remove":
            return remove(place, tid, a.force)
        return list_copies(place) if a.cmd == "list" else create(place, tid)
    except Blocked as e:
        sys.stdout.flush()
        fc.emit("control.blocked", str(e).split("\n")[0], project=place.slug, actor=place.role, ticket=tid,
                control=e.control, status="blocked", data=dict(e.data, command="worktree.py " + a.cmd))
        sys.stderr.write("BLOCKED [%s] %s%s%s\n" % (e.control, e, not_yours(str(e)), "" if a.cmd == "create" else place.why))
    except (Stop, OSError) as e:  # OSError: a full disk, a file that stays closed. To run the command again does no harm
        sys.stdout.flush()
        sys.stderr.write("STOP %s%s\n" % (e, not_yours(str(e))))
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("STOP it was ended with Ctrl+C. The same command goes on where this one was.")
