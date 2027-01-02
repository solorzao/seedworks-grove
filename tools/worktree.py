"""One ticket, one copy of the game, one way back.

Controls: C12 (worktree isolation). On the way back C3, C5, C16 and C24 once more, for what has really changed, and the
checks of tools/checks.py (C7 to C9) for exactly what lands. C1 (no copy for a ticket that was never ready, no landing for
one that has lost what C1 asks for).
Principles: P2 (who builds does not grade), P3 (enforce, don't ask), P4 (small reversible steps), P5 (evidence).

  python tools/worktree.py create --project-dir <game> T-0001 [--from-main] [--after T-0002]
  python tools/worktree.py save   --project-dir <game> T-0001 -m "what changed" [--put-back]
  python tools/worktree.py update --project-dir <game> T-0001 [--put-back]
  python tools/worktree.py verify --project-dir <game> T-0001 [--star close] [--small "1. ... 2. ..." --unkept 3,5]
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
        Where the event log knows of work that no branch here has, it was saved on another computer: then nothing is made, and
        the line that brings it is given. --from-main does without that work, also when the copy is there, and only the person
        says so. --after makes the copy from another ticket's newest save in place of the main branch, as soon as the tests of that one
        are saved, so that the next tests can be written meanwhile. It lands after that one and never with it. Three tickets at most
        stand in such a line (LINE).
save    commits everything in the copy, for whoever asks (factory_common.current_role). Each file that changed is judged
        first, by hooks/protect_tests.py and for that role, however it was written: what a builder's own program wrote went
        past the hooks and ends here. In tickets/ the builder may fill in the Evidence of its own ticket and nothing else. In
        the stages review and qa the builder saves nothing: there somebody looks at what it has handed over. The commit ends
        with the lines Studio-Ticket and Studio-Role. --put-back takes back what this role may not change, and saves the rest.
        What .gitignore names is never saved, and is named.
        While the builder and qa are both at work in a copy (`beside`, by the trace of the agents), each save holds the files of its own role
        alone: what the builder may write is the builder's, all else of the game is qa's, and what Godot writes beside a script or a picture
        goes with that one. The ticket, where both write their Evidence, goes whole with whoever saves first. What is the other one's stays
        as it lies there, is not even opened, and is named. So qa mends a test that the builder has called wrong (WRONG) while the builder goes on.
        The builder hears there what qa has saved since its last save, and what anybody has said against the ticket since (`came_meanwhile`).
        Before qa saves tests of the rules, a look goes through them (tools/tests_first.py): what no builder could make right is refused, and what they
        ask of the builder is printed.
points  prints what was said against a ticket when it was looked at last, by whom, and what has changed in it since: whoever mends it has all of it
        there, and whoever looks again reads these points and what has changed, and not everything once more. It only reads.
update  brings the main branch into the copy. Into one that was begun with --after it brings first what the ticket before it has saved, from
        the moment that this one is handed over until it lands, for only then the code can be written. While that one is still being built
        it brings the save in which its builder has said that the rules are green (GREEN). Its tests were written before
        they could be run. So as long as no builder has saved for it, `update` runs those of the rules, and says which pass already
        (`told_red`). Where both changed the same lines, the places are marked in the files, and
        whoever solves them saves. land does the same by itself as long as there is nothing to solve. --put-back takes back
        what was brought in and is not saved. In the lists of tests (LISTS below) whole tests that one side has added stay
        beside what the other one has added or changed at the same place, and so do whole moments in what is said in the game, and how the
        recorded games end that each has added. Then there is nothing to solve there.
        A review holds for the commit that was read, and the reviewer writes that into the log. So for a ticket that is handed over it
        says what has come into the game since, and which of it the ticket has changed too: these files nobody has read as they are now.
verify  records the yes of qa, the reviewer or the person, for what is saved at that moment (event ticket.verified), when all
        checks pass on it, with Godot when it is here. Meanwhile other tickets go on. What is saved later has no yes, and to
        send the ticket back takes the yes back. qa says it in stage qa only. Whoever has saved a file that is no test does
        not say yes to it, the person apart. And what qa or the person has saved for the ticket, such as a test, has to be on
        its branch still. --star is what qa says of a game with a north star (tools/star.py): close, or what is different, in one sentence.
        At the first look everything that somebody finds is mended. From the second one on only what has to be right before somebody plays (MUST)
        sends a ticket back (`wrong_verdict`): a round takes an hour or two, and the person waits for it. What is small goes with the yes, word for
        word, in --small, and --unkept names the promises that are not wholly kept for it.
land    brings the ticket into the game, one ticket at a time; see `land` below. The builder may not (C12). What the checks of the yes
        have passed on is not built, played and started in Godot a second time (`passed_before`). The small things that were said since the second
        look become a piece of their own, which is built next, and the ticket says what it lacks (tools/ticket.py `leave_over`).
list    shows each copy: the ticket's stage, whether all is saved, how far it is ahead of the main branch and behind it.
        Under one that was begun with --after it says so, as long as the main branch does not have all that it was begun on.
remove  takes the copy away. Refused while it holds something that is not saved or has not landed. With --force, or when the
        person has given the ticket up, the branch stays when it has commits of its own, and what was not saved is kept for some
        weeks in a commit without a name. While a program has a file of the copy open, all of it stays, and the same command does it later.

The first sketch of a game (a ticket of the kind `sketch`, tools/sketch.py) gets a copy as every ticket does. `create` lays
templates/sketch/ over the game in it, takes away what AWAY.txt names there, and saves that as the studio's own (role system). It never
lands: `update`, `verify` and `land` say so, and no other ticket begins on it. `remove` takes the copy of one that is done, and its branch stays.
On another computer `carry.py fetch` makes the copy.

All that a ticket's branch has and the main branch has not lands with the ticket. So `verify` and `land` work out what would
land, and what ought to: in every file that is not the builder's, such as a test, what the main branch has, together with what
anybody but the builder has changed in a save of its own (C5). When the two differ they stop, however that came about: by
hand, in a merge, or because git took one file for another. They stop as well at work of another ticket, at a commit that
does not say which one it is for, and at what a copy still holds of a main branch that was written anew ("Squash and merge",
git commit --amend). They name each commit and the way out (C12).

A program that a builder writes and starts reaches past the hooks, and further than the ticket's copy: to what judges the
ticket. So `verify` and `land` stop (C3) when the studio's own files (STUDIO_OWN below), or tests/, SimTests/ and Assets/ in
the game's own folder, hold a change that is not committed, and when the ticket itself asks for something else there than in
the last commit. When it is only what `experiment.py apply` has written, they give the two lines that commit it.

A ticket's stage is kept in the game's own folder and nowhere else, and so is whether the person has given it up (tools/ticket.py
move). So `save` puts the stage line of a ticket in the copy back as it was, the checks of a landing see every ticket as it is
there, and a ticket in which only that has changed counts as unchanged.

Every refusal ends with exit code 1 and says what to do next. Whatever stops a landing, the main branch and the main folder
are then as they were before. After a closed console or a computer that went off the next command sees to that (`mend`).
"""
import argparse
import collections
import contextlib
import errno
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import goes_on  # noqa: E402
import mixture  # noqa: E402
import records  # noqa: E402
import studio_events  # noqa: E402
import ticket as ticket_tool  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import protect_tests  # noqa: E402

CHECKS = Path(__file__).resolve().parent / "checks.py"
MAY_HAVE_A_COPY = ("ready", "building", "review", "qa")  # C1 was checked on the way to ready
MAY_LAND = ("review", "qa")
JUDGES = ("qa", "reviewer", "human")  # whose yes counts
LINE = 3  # pieces of a game that go on at the same time, those in a line among them: there one is judged, one is built, and one gets its tests
ANSWERS_FOR = re.compile(r"(?im)^[ \t]*looked at:(.*)$")  # the words with which qa answers for a test that none of its own calls has written
RIGHT = "the test is right"  # and what qa says then, or to a look at its tests that finds fault with one (`_looked_through`)
MUST = ("the game does not start or it hangs, a check is red, the great moment does not come, somebody cannot get on in it, or it is not what the person has decided")
GREEN = "the rules are green"  # what a builder calls the save from which others may go on before it hands over
WRONG = "a test is wrong"  # and the one with which it says so of a test: qa looks at it while the builder goes on with the rest
BOTH = {"builder": "qa", "qa": "builder"}  # who can be at work in a copy at the same moment, each with files of its own
ONE_TICKET = ("builder", "qa", "reviewer")  # an agent in such a role keeps one ticket for as long as it lives
TWICE = ("C7", "C8", "C9")  # what a landing leaves out when it has passed on the same files at the yes
READ_BY_THEM = ("tools", "catalog", "studio.json")  # of the studio's own files
LAND_WAIT = 180  # seconds for another ticket that is landing. Most take one to three minutes
SAYS_AFTER = 10  # so long nobody is told what is waited for
CHECKS_WAIT = 120  # seconds for another command that runs the checks of the same ticket. Its own checks need the rest of an agent's ten minutes
REMOVE_WAIT = 60  # and so many when the copy is to be taken away
ROUNDS = 3  # how often a landing begins again because the main branch has moved
BESIDE = (".uid", ".import")  # what Godot writes beside a script and beside a picture, whoever made that
# What judges a ticket and what every agent and every new game begins with; and of a game what it is tested by and made of.
STUDIO_OWN = ("hooks", "tools", "catalog", "templates", "dashboard", "tests", ".claude", "CLAUDE.md", "studio.json")
GAME_OWN = ("tests", "SimTests", "Assets")
DRAFTS = "docs/drafts/"  # how the game may look (tools/drafts.py): nothing waits for these pictures
STORY = "docs/story.txt"  # the person changes it with a click at any time (tools/story.py), and a copy never does: no piece of work waits for the commit
# In .claude, and never committed: what this person allowed for good, and a whole studio that Claude Code made to work in.
NOT_KEPT = (".claude/settings.local.json", ".claude/worktrees/")
HASHES, TALK = "tests/expected.json", "Assets/Talk.txt"
OF_THE_RULES = r"SimTests/\w*Tests\.cs"  # the tests of the game's own: all of them, or those of one place or part, as in SimTests/ForestTests.cs
LISTS = re.compile(r"(?:Assets/Tests/\w+Test\.cs|%s|%s|%s)" % (OF_THE_RULES, re.escape(HASHES), re.escape(TALK)))  # things that stand side by side: what two tickets add at one place can both stay
APPLIED = ("Assets/tuning.json", "tests/expected.json", "tests/tapes/sample.json")  # what `experiment.py apply` writes of these
LONG_PATHS = os.name == "nt"  # there many programs open no file whose path is longer than about 260 characters
LONGEST = 240
BUILT = "SimTests/obj/Debug/net10.0/SimTests.GeneratedMSBuildEditorConfig.editorconfig"  # what .NET writes below a game has no longer path than this
SHOWN = 10  # files named in a message
LAID = "What a sketch begins with"
GIVEN = "What every new game has"  # tools/older.py
GROWN = "The game as its sketch was"  # tools/grow.py
NOT_GROWN = "Its sketch could not be laid in"
LATER = "The numbers that the person has found in the sketch since then"  # tools/grow.py
LETTERS = "The letters of the chosen picture"  # tools/letters.py
LOOKED = ".studio/looked.txt"  # what was said while the game was looked at after a landing
DRESS = "The style of the game, and its letters"  # tools/drafts.py
GONE = ".gone-"  # so begins the name of a folder that was a copy and is to be deleted. No game's slug begins with a dot
GIT_NEEDED = (2, 38)  # `git merge-tree --write-tree`
GIT_LIMIT = 600  # seconds for one git command
# Git takes these before it looks at the folder it is started in. They are set inside a git hook, and mean another place.
_NOT_OURS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
_LOCK = re.compile(r"(?:create '(.+)\.lock'|could not lock config file (.+)): File exists")  # another git has this, .lock
# Two gits write the same object in one moment, or another program reads the new file: Windows refuses that, and nothing has changed yet
_MET = re.compile(r"unable to write (?:loose object )?file|insufficient permission for adding an object", re.I)
_PAUSES = (0.05, 0.1, 0.2, 0.4, 0.8, 1.6)  # seconds
_HELD = re.compile(r"Permission denied|Access is denied|used by another process|unable to unlink", re.I)
_MARKS = re.compile(r"^(?:<{7,8}|>{7,8}) |^(?:<{7}|>{7})$", re.M)  # what git puts around a place that both sides changed. 8: each renamed the file too
# Such a place with what stood there before, in the middle (diff3)
_PLACE = re.compile(r"^<{7} [^\n]*\n(.*?)^\|{7}[^\n]*\n(.*?)^={7}\r?\n(.*?)^>{7} [^\n]*\n", re.S | re.M)
# What a list of tests calls by a name: an entry, as Test("the name", whatever is declared, and what it is using
_NAMES = re.compile(r"""^[ \t]*(?:T(?:est)?\([ \t]*("(?:[^"\\\n]|\\.)*")|"""
                    r"""(?:(?:public|private|protected|internal|static)[ \t]+)+[^=(;{\n]*?(\w+)[ \t]*(?:[=(;{\r\n]|$)|"""
                    r"""using[ \t]+([\w.]+)[ \t]*;)""", re.M)
_MOMENTS = re.compile(r"^## .*$", re.M)  # and what Talk.txt calls by one: a heading, and below it what is said
_EVIDENCE = re.compile(r"^##[ \t]+Evidence[ \t]*$.*?(?=^##[ \t]|\Z)", re.S | re.M | re.I)  # as records.section_text reads it
_NO_TEXT = re.compile("[\0\udc80-\udcff]")  # in what `git` below gave: bytes that no UTF-8 text has
_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
# What every build, every start, every editor and a look into the folder make anew. No other file that .gitignore names is passed over without a word.
_GENERATED = re.compile(r"(?:SimTests/(?:bin|obj)|\.godot|\.studio|\.vs|\.vscode|\.idea)/|(?:.+/)?__pycache__/|.+\.pyc$|"
                        r"(?:.+/)?(?:\.DS_Store|Thumbs\.db|desktop\.ini)$")
# What none of TWICE reads but by its name. Anything else in these folders, such as a .cs or a picture, could go into the game
_NOT_READ = re.compile(r"(?:tickets|docs|requests|experiments)/.+\.(?:md|json)|game-map\.json")
_BEGUN = "studio-forward.json"  # what `forward` is doing in a folder, for whoever finds it cut off there
_SAID = "studio-to-solve"  # the commit that was brought into a copy and is not saved there yet, and what was said about it

Said = collections.namedtuple("Said", "code out err")  # what a git command gave
Place = collections.namedtuple("Place", "game slug shown top prefix common branch role why")  # see find_place
Copy = collections.namedtuple("Copy", "ticket folder game branch")
Change = collections.namedtuple("Change", "letter path mode id")  # A new, D gone, M or T changed; the new mode, the new id
Commit = collections.namedtuple("Commit", "id parents ticket says subject")  # ticket, says: its last lines, or ""
State = collections.namedtuple("State", "files right main since")  # of a commit, see _judged


class Stop(Exception):
    """The command ends here. The message says why, and what to do next."""


class Apart(Stop):
    """Two states that cannot be brought together, whatever somebody decides."""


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
        return "builder", ticket_tool.UNGUARDED % unguarded.rstrip(".")
    if role == "system":
        return "builder", " An agent that is none of the studio's is held to the builder's rules here."
    return role, fc.role_note()


def seen_from_studio(path):
    """A path as it is seen from the studio's folder, where every command is started. One that lies elsewhere is whole."""
    try:
        return Path(path).relative_to(fc.studio_root()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def as_typed(path):
    """A path as a command takes it that is typed in the studio's folder."""
    return fc.typed(path, fc.studio_root())


def typed(paths):
    return " ".join(as_typed(path) for path in paths)


def command(place, name, tid, more=""):
    return "python tools/worktree.py %s --project-dir %s %s%s" % (name, place.shown, tid, more)


def in_game(place, path):
    """A path of the repository as seen from the game's folder. One that lies outside the game is whole."""
    return path[len(place.prefix):] if path.startswith(place.prefix) else path


def some(names):
    """The first names of a list, one in each line, and how many more there are."""
    names = list(names)
    return "\n".join(["  " + name for name in names[:SHOWN]]
                     + (["  and %d more" % (len(names) - SHOWN)] if len(names) > SHOWN else []))


# --------------------------------------------------------------------------- git
def _ran(cmd, given, env):
    """subprocess.run with GIT_LIMIT, which holds on Windows too. There what git has started, such as the window that asks for the login,
    keeps the pipes open when git alone is ended, and subprocess.run waits for the end of the pipes."""
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as at_work:
        try:
            out, err = at_work.communicate(given, timeout=GIT_LIMIT)
        except BaseException:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(at_work.pid)], capture_output=True)
            at_work.kill()
            raise
    return subprocess.CompletedProcess(cmd, at_work.returncode, out, err)


def git(folder, *words, given="", index=None, fine=(0,), hooks=False, marks="merge"):
    """Run git in a folder and return what it Said. given: what it reads; index: another file than the folder's own index. hooks: whether git
    starts the programs that somebody has set up for that, such as git-lfs for a push. One could change what was judged before. marks: git's
    style for a place that both sides changed.

    Raises Stop with git's own words when it ends with a code that is not in `fine` (None: any is fine). Another git that is
    at work in the same repository holds a lock file or an object for a moment: then this one waits and asks again.
    """
    program = shutil.which("git")
    if program is None:
        raise Stop("git was not found. Install it, and open a new console so that it is on the PATH.")
    env = {k: v for k, v in os.environ.items() if k.upper() not in _NOT_OURS}
    # The last two: every commit is read as it was made, with the parents that it has. A file that cannot be there says nothing.
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LANGUAGE="en", GIT_NO_REPLACE_OBJECTS="1",
               GIT_GRAFT_FILE=os.path.join(os.devnull, "none"))
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    # No fsmonitor: git would leave a program running that keeps the copy open. The rest: a merge comes out the same whatever
    # this computer's settings are, with the marks that `update` tells of, a new file stays where it was put, and words stay words.
    cmd = [program, "--literal-pathspecs", "-c", "core.quotePath=false", "-c", "core.longPaths=true",
           "-c", "core.fsmonitor=false", "-c", "merge.conflictStyle=" + marks, "-c", "merge.directoryRenames=false", "-c", "merge.renames=true",
           "-c", "merge.renameLimit=0", "-c", "diff.renameLimit=0", "-c", "merge.renormalize=false", "-c", "merge.default=text",
           "-c", "i18n.commitEncoding=UTF-8", "-c", "i18n.logOutputEncoding=UTF-8", "-C", str(folder)] + [str(word) for word in words]
    if not hooks:
        cmd[1:1] = ["-c", "core.hooksPath=" + os.devnull]
    if words[0] == "merge-tree":  # what .gitattributes says about it counts as it is committed, and not as it lies there (git 2.41 and newer)
        env.update(GIT_ATTR_SOURCE="HEAD", GIT_ATTR_NOSYSTEM="1")
        cmd[1:1] = ["-c", "core.attributesFile="]
    for pause in _PAUSES + (None,):
        try:
            ran = _ran(cmd, given.encode("utf-8", "surrogateescape"), env)
        except subprocess.TimeoutExpired:
            raise Stop("git %s did not end within %d minutes, so it was stopped." % (words[0], GIT_LIMIT // 60))
        except OSError as e:
            raise Stop("git could not be started: %s" % e)
        said = Said(ran.returncode, ran.stdout.decode("utf-8", "surrogateescape"),
                    ran.stderr.decode("utf-8", "replace").strip())
        lock = _LOCK.search(said.err) if said.code else None  # another git is at work there
        met = bool(said.code and _MET.search(said.err))
        if not lock and not met and (fine is None or said.code in fine):
            return said
        if not lock and not met or pause is None:
            break
        time.sleep(pause)
    if fine is None:
        return said
    if lock:
        raise Stop(told_locked(folder, Path(folder) / ((lock[1] or lock[2]) + ".lock")))
    raise Stop("git %s failed in %s:\n%s%s" % (
        words[0], folder, said.err or said.out.strip() or "exit code %s" % said.code,
        "\nAnother program may have the file open, such as Godot or an editor. Close it and run this again."
        if _HELD.search(said.err) else ""))


def told_locked(folder, lock):
    return ("git can do nothing in %s as long as this file is there:\n  %s\nAnother git is at work there, or one was killed "
            "and has left it. Run this again in a minute. When the file is still there and nobody uses git, delete it."
            % (folder, lock.as_posix()))


def no_lock(folder, otherwise):
    """Raise Stop, beginning with `otherwise`, when a git is at work in a folder, or was killed there and has left its lock file."""
    lock = git_home(folder) / "index.lock"
    for pause in _PAUSES + (0,):
        if not lock.exists():
            return
        time.sleep(pause)
    raise Stop("%s: %s" % (otherwise, told_locked(folder, lock)))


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


@functools.lru_cache(256)
def files_at(folder, commit):
    """{path: (mode, id)} of every file of a commit or a tree, by its id. Whoever wants to change that takes a copy. A file that stands there twice,
    which git itself never does, is as _undecided has one."""
    files = [_file_in(line) for line in git(folder, "ls-tree", "-r", "-z", "--full-tree", commit).out.split("\0")[:-1]]
    found = dict(files)
    if len(found) < len(files):
        names = collections.Counter(path for path, _ in files)
        found.update({path: _nobody_has_decided(*[one for name, one in files if name == path]) for path in names if names[path] > 1})
    return found


@functools.lru_cache(None)  # most files are the same in all commits, and stand in memory once
def _file_in(line):
    """(path, (mode, id)) of a line of `git ls-tree`."""
    facts, path = line.split("\t", 1)
    return path, tuple(facts.split(" ")[::2])


def text_in(folder, tree, path):
    """The text of a file in a commit or a tree, or None when it is not there."""
    said = git(folder, "cat-file", "blob", "%s:%s" % (tree, path), fine=(0, 128))
    return said.out.replace("\r\n", "\n") if said.code == 0 else None


def git_home(folder):
    """Where git keeps what belongs to this folder alone."""
    return Path(git(folder, "rev-parse", "--absolute-git-dir").out.rstrip("\r\n"))


def coming_in(folder):
    """The commit that a merge brings into a folder that has begun there and not ended, or None. A branch or a tag can have the name of git's file."""
    return commit_of(folder, "MERGE_HEAD") if (git_home(folder) / "MERGE_HEAD").exists() else None


def nothing_passed_over(folder, where):
    """Take back the flags of git's that make it pass over what has changed in a file, from all files in this place of a folder."""
    said = git(folder, "ls-files", "-v", "-z", *(["--", where] if where else [])).out.split("\0")
    for flag, marked in (("--no-assume-unchanged", str.islower), ("--no-skip-worktree", "Ss".__contains__)):
        names = "".join(line[2:] + "\0" for line in said if line and marked(line[0]))
        if names:
            git(folder, "update-index", flag, "-z", "--stdin", given=names)


def under_way(folder):
    """What was begun with git in a folder and has not ended: "merge", "rebase" and so on, else None."""
    home = git_home(folder)
    for name, word in (("MERGE_HEAD", "merge"), ("rebase-merge", "rebase"), ("rebase-apply/applying", "am"), ("rebase-apply", "rebase"),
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


def _patiently(action):
    """Run action(); while Windows refuses it, again after as long as `_deleted` waits: a program may look for viruses in what git has just written."""
    for pause in (0.2, 0.8):
        try:
            return action()
        except PermissionError:
            time.sleep(pause)
    return action()


# --------------------------------------------------------------------------- the game and its copies
def repository(folder):
    """(top, common, prefix, branch) of the repository that a folder lies in, as in `find_place`. Raises Stop when nothing can be brought
    into the branch that it is on."""
    said = git(folder, "--version").out.strip()
    if tuple(int(n) for n in re.findall(r"\d+", said)[:2]) < GIT_NEEDED:
        raise Stop("this git is too old (%s). Version %d.%d or later is needed." % ((said,) + GIT_NEEDED))
    said = git(folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", "--show-prefix",
               fine=(0, 128))
    if said.code:
        raise Stop("%s is in no git repository that can be used, so its tickets can have no copies. git says: %s"
                   % (folder, said.err))
    top, common, prefix = said.out.split("\n")[:3]
    if commit_of(folder, "HEAD") is None:
        raise Stop("nothing is committed in %s yet, and a copy is made from the last commit. Commit the game first: "
                   "git add -A, then git commit." % top)
    branch, begun = branch_of(folder), under_way(folder)
    if not branch or re.fullmatch(r"ticket/.+-T-[0-9]+", branch):
        raise Stop("%s is on %s. What lands there is not in the game. %s  git -C %s %s" % (
            top, branch + ", which is the branch of a ticket" if branch else "no branch (git calls that a detached HEAD)",
            "A git %s has not ended there. End it, or take it back:" % begun if begun else "Go back to the branch:", as_typed(top),
            begun + " --abort" if begun else "switch -"))
    return Path(top), Path(common), prefix, branch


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
    top, common, prefix, branch = repository(game)
    return Place(game, slug, as_typed(game), top, prefix, common, branch, *asking())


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
    except OSError as e:
        if e.errno not in (errno.ENOENT, errno.EINVAL):  # EINVAL: a name out of a commit can hold a sign that no file on Windows may have
            raise
        raise Stop("there is no ticket %s: %s is missing." % (tid, path))


def stage_of(place, tid):
    return read_ticket(place, tid)[0].get("stage", "backlog").strip().lower()


def with_stage(text, stage, given_up=""):
    """A ticket's text with this stage, and with this word on whether it was given up when there is one. A text without front matter
    has neither, and stays as it is."""
    text = records.set_front_matter(text, "stage", stage) or text
    return given_up and records.set_front_matter(text, "given_up", given_up) or text


def log_in(place):
    """The path of the event log in the repository of a game, or "" for a repository of its own: there the log is the studio's."""
    try:
        return Path(fc.events_path()).resolve().relative_to(place.top.resolve()).as_posix()
    except ValueError:
        return ""


def is_ticket(place, path):
    return re.fullmatch(re.escape(place.prefix) + r"tickets/T-[0-9]+\.md", path) is not None


def known_folders(place):
    """The folder of every worktree that git knows here, also of one whose folder is gone."""
    said = git(place.top, "worktree", "list", "--porcelain", "-z").out
    return {Path(line[len("worktree "):]).resolve() for line in said.split("\0") if line.startswith("worktree ")}


def being_made(place, copy):
    """The path of a file that is there from the beginning of the making of a copy to its end, beside what all copies share."""
    return place.common / ("studio-making-" + copy.folder.name)


def open_copy(place, tid):
    """The copy of a ticket, there and in order. Else Stop, with what is wrong."""
    copy = copy_for(place, tid)
    if not copy.folder.is_dir():
        left = commit_of(place.top, "refs/heads/" + copy.branch)
        raise Stop("%s has no copy.%s Make one: %s" % (tid, " Its branch %s is still there, and create goes on from it."
                                                       % copy.branch if left else "", command(place, "create", tid)))
    if being_made(place, copy).exists():
        raise Stop("the copy of %s is not whole. It is being made at this moment, or its making was cut off. This makes it whole: "
                   " %s" % (tid, command(place, "create", tid)))
    known_to_git(place, copy)
    mend(place, copy.folder)
    nothing_passed_over(copy.folder, place.prefix)
    begun, branch, at = under_way(copy.folder), branch_of(copy.folder), as_typed(copy.folder)
    if begun and begun != "merge":
        raise Stop("a git %s was begun in the copy of %s and has not ended. End it, or take it back: git -C %s %s --abort"
                   % (begun, tid, at, begun))
    if branch != copy.branch:
        is_on = "the copy of %s is on %s and not on its own" % (tid, "the branch " + branch if branch else "no branch")
        if not commit_of(place.top, "refs/heads/" + copy.branch):
            raise Stop("%s, and that is gone. This makes it anew from what the copy is on now:  git -C %s switch -c %s" % (is_on, at, copy.branch))
        raise Stop("%s. This shows what was committed there:  git -C %s log --oneline %s..HEAD\nThen go back:  git -C %s switch %s" % (
            is_on, at, copy.branch, at, copy.branch))
    return copy


def known_to_git(place, copy):
    """Raise Stop when git does not take this folder for a copy: then it would answer for the studio around it."""
    said = git(copy.folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", fine=(0, 128)).out
    top, common = (said.split("\n") + ["", ""])[:2]
    if not _same(top, copy.folder) or not _same(common, place.common):
        raise Stop("%s is no copy that git knows. When the studio's folder was moved (and not copied), this makes git find it again:  "
                   "git -C %s worktree repair %s\nWhen that does not help, look at what is in it, and delete it by hand when nothing "
                   "there is needed."
                   % (copy.folder, as_typed(place.top), fc.typed(copy.folder, place.top)))


def left_out(place, copy):
    """What lies in a copy and is never saved, because .gitignore names it: files, and whole folders with a / at the end. What every
    build makes anew does not count."""
    said = git(copy.folder, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--ignored=matching")
    found = [entry[3:] for entry in said.out.split("\0") if entry.startswith("!! ")]
    return [path for path in found if not _GENERATED.match(in_game(place, path))]


def _coming_in(place, copy):
    """(the commit that is brought into a copy and not saved there yet, whether the main branch has it, what a command of the studio has said about
    it). The first is None when there is none, and the last when it was begun with git alone."""
    commit, file = coming_in(copy.folder), git_home(copy.folder) / _SAID
    then, _, said = (records.read_text(file, errors="surrogateescape") if commit and file.exists() else "").partition("\n")
    return commit, not commit or holds(place.top, main_tip(place), commit), said if commit and then == commit else None


def _by_no_command(place, tid):
    return ("somebody has begun with git to bring something in here that %s does not have, and no command of the studio has done that. This keeps "
            "all that is in the copy, says where, and takes it back:  %s" % (place.branch, command(place, "update", tid, " --put-back")))


def settled_copy(place, tid, so):
    """The copy of a ticket with everything saved. `so` says what cannot be done otherwise."""
    copy = open_copy(place, tid)
    how = command(place, "save", tid, ' -m "..."')
    if under_way(copy.folder):
        commit, from_main, said = _coming_in(place, copy)
        if not from_main and said is None and place.role != "human":
            raise Stop("nothing can be done with %s now, so %s: %s" % (tid, so, _by_no_command(place, tid)))
        raise Stop("%s was brought into the copy of %s and that is not saved yet, so %s. %s" % (
            place.branch if from_main else "What was made on another computer", tid, so, "This was said about it:\n" + said
            if said is not None else "Solve what is marked in the files, then:  %s\nOr take it back:  %s" % (
                how, command(place, "update", tid, " --put-back"))))
    left = changes(copy.folder)
    if left:
        raise Stop("not everything in the copy of %s is saved, so %s:\n%s\nWhoever wrote it saves it: %s"
                   % (tid, so, some(in_game(place, path) for path in left), how))
    return copy


@contextlib.contextmanager
def one_at_a_time(place, name, wait, otherwise, waits=None):
    """Only one command of this kind is at work in the repository. While another one is, Stop with `otherwise`. waits: says what is waited
    for, for a wait that is longer than SAYS_AFTER. The turn is the system's own lock: that of a command that was killed is free at once."""
    def no_lock(e):
        return str(e).startswith("cannot lock")  # records.locked: the file could not be opened at all, so nobody holds it
    with contextlib.ExitStack() as stack:
        try:
            try:
                stack.enter_context(records.locked(place.common / name, min(wait, SAYS_AFTER) if waits else wait))
            except records.Busy as e:
                if not waits or wait <= SAYS_AFTER or no_lock(e):
                    raise
                print("%s This waits for it, %d seconds at most." % (waits(), wait), flush=True)
                stack.enter_context(records.locked(place.common / name, wait - SAYS_AFTER))
        except records.Busy as e:
            what, others, _ = otherwise.partition(": ")
            raise Stop("%s (%s)" % ("%sthe lock cannot be opened, and waiting does not help: something else lies in its place, or nobody may write "
                                    "there." % (what + others if others else "") if no_lock(e) else otherwise, e))
        yield


# --------------------------------------------------------------------------- who may change what
def _but_its_evidence(text):
    return _EVIDENCE.sub("", with_stage(text, "-")).rstrip()


def _by_name(place, path, role):
    """(control, reason) when this role may not write a file of that name, else None. What only Godot writes goes with its folder:
    tools/godot_run.py lets Godot write it, and tools/checks.py --godot finds a broken one. The guard is asked about the main folder, for it goes
    by the game.json above a file, and in a copy that can be missing, or lie somewhere else too."""
    file = place.top / path
    said = protect_tests.decide(str(file), role, str(place.top))
    if said and said[0] == "C24":
        said = protect_tests.decide(str(file.with_name("x")), role, str(place.top))
        if said and said[0] == "C24":
            return "C24", "Godot makes the folder .godot anew on every computer, so it is never saved. .gitignore has to name it."
        if file.suffix.lower() in BESIDE:
            return None
    return said


def _judge(place, copy, role, old, new, change):
    """(control, reason) when this role may not make this change, else None."""
    if change.mode == "120000":
        return "C12", "is a link to another place, and nobody can say what the game would find there on another computer."
    if change.mode == "160000":
        return "C12", "is a git repository of its own, so the game would lack its files. Delete the .git folder in it."
    if not change.path.startswith(place.prefix):
        return "C12", ("lies outside the game's folder, and a ticket changes nothing there. The game is in %s"
                       % as_typed(copy.game))
    said = _by_name(place, change.path, role)
    if said:
        return said
    inside = in_game(place, change.path)
    if not inside.startswith((*ticket_tool.LOOKS, "tickets/")) and is_look(place, copy.ticket):  # also for qa: it has no tests that could be new
        return "C3", ("C3 spec change control (P1): %s changes only how something looks, so nothing outside of %s changes with it. When it needs more "
                      "than that, it is no new version of a model: say so in your answer." % (copy.ticket, " and ".join(one.rstrip("/") for one in ticket_tool.LOOKS)))
    if role == "builder" and inside.lower().startswith("tickets/"):
        then, now = [text_in(copy.folder, tree, change.path) for tree in (old, new)]
        mine = inside == "tickets/%s.md" % copy.ticket and None not in (then, now)
        if mine and _but_its_evidence(then) == _but_its_evidence(now) and not _MARKS.search(_but_its_evidence(now)):
            return None
        return "C3", ("C3 spec change control (P1): a ticket says what is wanted, so role 'builder' may write in the "
                      "section Evidence of its own ticket and nowhere else in tickets/. (A line that begins with ## starts "
                      "another section.) If the ticket is wrong, stop and escalate to tech-lead or the human.")
    return None


def answered_for(folder, old, new, both):
    """[Change] of what an author answers for between two commits or trees. both: the files in which two sides had changed the same lines.
    Whoever leaves one of these as git has made it decides about it too, and no marks may show that, as in a picture."""
    changed = between(folder, old, new)
    left = set(both).difference(change.path for change in changed)
    return changed + [Change("M", path, "100644", "") for path in sorted(left) if text_in(folder, new, path) is not None]


def judge(place, copy, role, old, new, both=()):
    """[(control, Change, reason)] of what this role may not have changed between two commits or trees (answered_for)."""
    return _refused(place, copy, role, old, new, answered_for(copy.folder, old, new, both))


def _refused(place, copy, role, old, new, changed):
    """What `judge` gives, of these changes alone."""
    said = [(change, _judge(place, copy, role, old, new, change)) for change in changed]
    return [(one[0], change, one[1]) for change, one in said if one]


def told_off(place, found):
    """What `judge` found in words: the files, one in each line, and below them each rule once."""
    word = {"A": "new", "D": "gone"}
    lines, rules = [], {}
    for control, change, reason in found:
        lines.append("%-4s %-8s %s" % (control, word.get(change.letter, "changed"), in_game(place, change.path)))
        rules.setdefault(control, "%s %s" % (in_game(place, change.path), reason) if control == "C12" else reason)
    return "\n".join([some(lines)] + list(rules.values()))


# --------------------------------------------------------------------------- what the event log says
def kept_events(place):
    """The events of this game, in the order of time. What stands there from before the game was made belongs to an older
    game of that name."""
    events = [e for e in studio_events.read_log(tool_calls=False)[0] if e.get("project") == place.slug]
    return events[max((at for at, e in enumerate(events) if e.get("type") == "project.created"), default=0):]


def data_of(event):
    data = event.get("data")
    return data if isinstance(data, dict) else {}


def note(place, tid, kind, summary, **data):
    """Write one line about a ticket into the event log. fc.not_written says whether the event that this returns is there."""
    return fc.emit(kind, "%s: %s" % (tid, summary), project=place.slug, actor=place.role, ticket=tid, control="C12", data=data)


def saves(place):
    """{commit: the event that `save` wrote for it}."""
    return {str(data_of(e).get("commit")): e for e in kept_events(place) if e.get("type") == "ticket.saved"}


# --------------------------------------------------------------------------- the commits of a ticket
def own_commits(place, tip, *seen):
    """[Commit] of what `tip` holds and none of `seen` does, oldest first."""
    said = git(place.top, "log", "--no-show-signature", "--reverse", "--topo-order",
               "--format=%H%x00%P%x00%(trailers:key=Studio-Ticket,valueonly,separator=%x2C)%x00"
               "%(trailers:key=Studio-Role,valueonly,separator=%x2C)%x00%s%x00", tip, "--not", *seen)
    words = said.out.split("\0")  # the one sign that no commit's text can hold: with any other a commit could hide itself
    return [Commit(one.strip("\r\n"), parents.split(), tid.strip(), role.strip().lower(), subject)
            for one, parents, tid, role, subject in zip(*[iter(words)] * 5)]


def begun_at(place, tip, main):
    """The state of the main branch that a commit of a ticket goes on from: the newest that is in both."""
    return (git(place.top, "merge-base", main, tip, fine=(0, 1)).out.split() or [main])[0]


def merged(place, ours, theirs, at=None, of_a_ticket=True):
    """(tree, {file: {side: its version}}) of bringing two commits together. The files are those in which both changed the same lines: in the
    tree they hold both versions, with git's marks around them, and the names given here behind the marks. The side "2" is `ours` and "3" is
    `theirs`, a version is what `git update-index --cacheinfo` takes, and a side that is not there deleted the file or has it with another
    name. No branch and no file is touched. at: the folder that `ours` is a name in, else the main one. It is brought together there, by what
    .gitattributes says in the main branch. of_a_ticket: whether one side is, so that it matters whose a file is (_three)."""
    if not of_a_ticket:
        tree, files = _by_git(place.top, ours, theirs)
        return tree, _sides_alone(files)
    ids = [name if _ID.fullmatch(name) else commit_of(at or place.top, name) for name in (ours, theirs)]
    if None in ids:
        raise Stop("git could not bring %s and %s together: one of them is no commit here." % (ours[:7], theirs[:7]))
    tree, files = _merged(place, *ids, ours, theirs)
    return tree, _sides_alone(files)


def _sides_alone(files):
    return {path: {side: version for side, version in sides.items() if side in "123"} for path, sides in files.items()}


@functools.lru_cache(256)  # a ticket is looked at in several ways, and each asks for the same merges
def _merged(place, one, other, ours, theirs):
    """What `merged` gives, of two commits by their ids, with the names that they are called by."""
    state = functools.partial(files_at, place.top)
    now, files = _three(place, _begun(place, (one,), other, state), state(one), state(other), (ours, theirs), marks=True)
    twice = sorted(_folders(now).intersection(now))
    if twice:
        raise Apart("this is a file in the one version and a folder in the other. Whoever has written it for the ticket gives it another name in the "
                    "copy, and saves. Then run this again.\n%s" % some(in_game(place, path) for path in twice))
    return _written(place.top, one, state(one), now), files


def _together(place, ours, theirs, state):
    """{path: (mode, id)} of bringing two commits together, with what nobody has decided (_undecided). state: gives what a commit holds."""
    return _undecided(place, _begun(place, (ours,), theirs, state), state(ours), state(theirs), (ours, theirs))


def _begun(place, ours, theirs, state):
    """What both sides began with. When each side had taken in what the other had, such as the same main version after the last save that both
    know, they have more than one newest commit in common, and those come together first. ours: one commit, or several that have come together."""
    first, *more = _newest_in_both(place.top, ours, theirs) or [None]
    if not first:
        raise Apart("git could not bring %s and %s together: it knows no commit here that both go on from." % (ours[0][:7], theirs[:7]))
    begun = state(first)
    for number, other in enumerate(more):
        begun = _undecided(place, _begun(place, (first, *more[:number]), other, state), begun, state(other))
    return begun


@functools.lru_cache(1024)
def _newest_in_both(folder, ours, theirs):
    """The newest commits that are in a commit and in any of others, all by their ids. Mostly it is one."""
    return tuple(git(folder, "merge-base", "--all", theirs, *ours, fine=(0, 1)).out.split())


def _undecided(place, begun, ours, theirs, names=()):
    """What `_three` makes of two sides, but a file in which both have changed the same is there as ("", the versions that stand against each other).
    That is a version like any other: the file stays like this until somebody has decided, and then it is as they have it."""
    now, files = _three(place, begun, ours, theirs, names)

    def version(path, side):  # as git shows it, for that is what somebody decides about
        given = files[path].get("shown as " + side, files[path].get(side))
        return given and tuple(given.split(",")[:2])
    return {**now, **{path: _nobody_has_decided(version(path, "2"), version(path, "3"))
                      for path, sides in files.items() if set(sides) != {"1"}}}  # with "1" alone it is gone: each side has given it another name


def _nobody_has_decided(*versions):
    return "", " ".join(sorted(_versions(*versions)))


def _versions(*versions):
    """The ids of versions of a file, also of each that stands against another in one of them (_undecided). None is a file that is not there."""
    return {one for version in versions for one in (version or ("", "gone"))[1].split()}


def _three(place, begun, ours, theirs, names=(), marks=False):
    """({path: (mode, id)}, files) of bringing two sides together that began with the same, with the files as `merged` gives them. marks: whether
    somebody reads the names behind git's marks. It takes two programs for each file to put them there.

    git brings together what both sides have changed, but the files of each kind by themselves (_kind). For it takes a file that is gone and one
    that is new and looks like it for the same one, moved, and carries over to there what the other side has changed. So a change of the
    builder's would come into a test, or what main has changed in a test into a file of the builder's instead. A file that is undecided on one
    of the sides (_undecided) is not given to git, and when it was undecided in the beginning, git gets the two sides alone. Outside the game a
    ticket changes nothing, so there nobody has to decide: `theirs` counts, and that is the main branch when it comes in."""
    paths = [path for path in {**begun, **ours, **theirs} if not begun.get(path) == ours.get(path) == theirs.get(path)]
    known = {path for path in paths if all(side.get(path) is None or side[path][0] for side in (ours, theirs))}
    now, files, both = dict(begun), {}, set()
    for path in paths:
        was, here, there = begun.get(path), ours.get(path), theirs.get(path)
        now[path] = there if here == was else here
        nobody_knows = was is not None and not was[0]
        if was in (here, there) or here == there and (here or nobody_knows):  # one side has changed it, or both have it like this
            continue
        if path not in known or nobody_knows and not (here and there):
            now[path] = here or there
            files[path] = {number: "%s,%s,%s" % (*one, path) for number, one in (("2", here), ("3", there)) if one}
        else:
            both.add(path)
    now = {path: one for path, one in now.items() if one}
    for path in _folders(now).intersection(now):  # a folder in the one and a file in the other
        both.update(one for one in paths if one == path or one.startswith(path + "/"))
    for path in [path for path in both if _kind(place, path) == "nobody's"]:
        both.remove(path)
        now.pop(path, None)
        now.update({path: theirs[path]} if theirs.get(path) else {})
    if all(side.get(path) for path in both for side in (ours, theirs)):  # then no other name matters, and git needs only these
        known = both
    for which in {_kind(place, path) for path in both}:
        alone = sorted(path for path in known if _kind(place, path) == which and path not in files)
        ids, made, found = _by_themselves(place.top, *(tuple((path, side[path]) for path in alone if side.get(path) and side[path][0])
                                                       for side in (begun, ours, theirs)), _lists(place, alone))
        now = {path: one for path, one in now.items() if path not in alone}
        found = dict(found)
        now.update(_named(place.top, dict(made), found, dict(zip(ids, names)), now, marks))
        files.update(found)
    return now, files


@functools.lru_cache(256)
def _by_themselves(folder, begun, ours, theirs, lists=()):
    """(the ids of two commits, {path: (mode, id)}, files) of git bringing together these files alone, each side ((path, (mode, id)), ...). The
    commits are made for it, and hold nothing else. lists: the files in which what one side has added stays beside what the other wrote (_both_stay)."""
    ids = []
    for side in (begun, ours, theirs):
        tree = _with(folder, None, [Change("", path, *one) for path, one in side])
        ids.append(git(folder, "-c", "user.name=x", "-c", "user.email=x", "commit-tree", tree, *(["-p", ids[0]] if ids else []), "-m", "x").out.strip())
    tree, found = _by_git(folder, *ids[1:])
    for sides in found.values():
        for side in [side for side in sides if side not in "123"]:  # git's marks can be in it, with these ids, and they are others each time
            mode, blob, path = sides[side].split(",", 2)
            sides[side] = ",".join((*_with_names(folder, (mode, blob), {ids[1]: "ours", ids[2]: "theirs"}), path))
    made, clashed, sides = files_at(folder, tree), [path for path in lists if path in found], [dict(side) for side in (begun, ours, theirs)]
    if clashed:
        shown = git(folder, "merge-tree", "--write-tree", "--no-messages", *ids[1:], fine=(0, 1), marks="diff3").out.split("\n")[0]
    for path in clashed:
        if set(found[path]) == {"1", "2", "3"} and all(path in side for side in sides) and len({side[path][0] for side in sides}) == 1:  # no other name or mode
            marked, *texts = [git(folder, "cat-file", "blob", one).out for one in (shown + ":" + path, *[side[path][1] for side in sides])]
            both = _both_hashes(*texts) if path.endswith("/" + HASHES) or path == HASHES else _both_stay(marked, *texts[1:])
            if both is not None:
                made = {**made, path: (made[path][0], git(folder, "hash-object", "-w", "--stdin", given=both).out.strip())}
                del found[path]
    return ids[1:], made, found


def _lists(place, paths):
    """Those of them in which things stand side by side."""
    return tuple(path for path in paths if path.startswith(place.prefix) and LISTS.fullmatch(path[len(place.prefix):]))


def _both_hashes(begun, ours, theirs):
    """tests/expected.json with what both sides have added, or None when they say something else of the same recorded game: two places of a
    game that are built at the same time each bring a recorded game of their own, and git sees two changes of the last line."""
    try:
        begun, ours, theirs = sides = [json.loads(one) for one in (begun, ours, theirs)]
    except ValueError:
        return None
    if not all(isinstance(one, dict) for one in sides):
        return None
    both = {}
    for name in sorted({*ours, *theirs}.union(begun)):
        was, here, there = (one.get(name) for one in sides)
        if here != there and was not in (here, there):
            return None
        now = there if here == was else here
        both.update({} if now is None else {name: now})
    return json.dumps(both, indent=2, ensure_ascii=False) + "\n"


def _both_stay(shown, ours, theirs):
    """The text of a file with what both sides have written at the same place, the one after the other, or None when somebody has to decide:
    at one place that cannot be (_side_by_side), or both have added the same name. shown: the file with git's marks (diff3)."""
    kept = [_side_by_side(*place) for place in _PLACE.findall(shown)]
    if not kept or None in kept:
        return None
    text = _PLACE.sub(lambda _, left=iter(kept): next(left), shown)
    names, *before = [collections.Counter(_NAMES.findall(one) + _MOMENTS.findall(one)) for one in (text, ours, theirs)]
    twice = any(count > max(one[name] for one in before) for name, count in names.items())
    return None if _MARKS.search(text) or twice else text


def _side_by_side(ours, before, theirs):
    """What stays at one place, or None: both sides have added whole things there (_stands_alone), or one has, beside what the other has changed
    or taken away. Which side is which does not matter: every merge is made again later, and also from the other side."""
    first, second = sorted((ours, theirs))
    if not before:
        return first + second if _stands_alone(first) and _stands_alone(second) else None
    for one, other in ((first, second), (second, first)):
        if one.endswith(before) and _stands_alone(one[:-len(before)]):
            return one[:-len(before)] + other
        if one.startswith(before) and _stands_alone(one[len(before):]):
            return other + one[len(before):]
    return None


def _stands_alone(block):
    """Whether these lines are whole entries or declarations, each with a name (_NAMES). Lines inside a test do not stand side by side: of two
    that set the same thing only the second would count. And a comment at the end belongs to what comes behind it."""
    lines = [line for line in block.splitlines() if line.strip()]
    if lines and _MOMENTS.match(lines[0]):
        return not _MOMENTS.match(lines[-1]) and block.endswith("\n")
    code = [line for line in lines if not line.lstrip().startswith("//") and line.strip(" \t{}();,")]
    outer = min((len(line) - len(line.lstrip()) for line in code), default=0)
    return bool(code) and not lines[-1].lstrip().startswith("//") and all(_NAMES.match(line) for line in code if not line[:outer + 1].isspace())


def both_stayed(place, ours, theirs):
    """A line about the files in which both sides have written something at the same place and `merged` has kept both, else ""."""
    kept = sorted(set(_lists(place, merged(place, ours, theirs, of_a_ticket=False)[1])).difference(merged(place, ours, theirs)[1]))
    return kept and "Both had written something at the same place in %s. Both stay, one after the other." % " and ".join(
        in_game(place, path) for path in kept) or ""


def _called(text, names):
    """The text with the names of the sides where git has written the ids of commits that were made for this alone. names: {id: name}"""
    for one, name in names.items():
        text = text.replace(one, name)
    return text


def _with_names(folder, version, names):
    """A version of a file, (mode, id), with these names behind git's marks."""
    text = "" if version[0] == "160000" else git(folder, "cat-file", "blob", version[1]).out  # that one is a repository
    called = _called(text, names)
    return version if called == text else (version[0], git(folder, "hash-object", "-w", "--stdin", given=called).out.strip())


def _named(folder, made, found, names, others, marks):
    """The files `made` with the names of the sides: behind git's marks (marks), and in the name of a file that git has put beside a folder. In
    `found`, the files as `merged` gives them, too."""
    for path in list(found) if names else ():
        if marks and path in made:
            made[path] = _with_names(folder, made[path], names)
        name = _called(path, {one: name.replace("/", "_") for one, name in names.items()})  # as git calls it
        while name != path and (name in made or name in others):
            name += "_"
        if name != path:
            found[name] = {number: version.replace(path, name) for number, version in found.pop(path).items()}
            made.update({name: made.pop(path)} if path in made else {})
    return made


def _folders(paths):
    """Every folder in which one of these files lies, also further up."""
    found = set()
    for path in paths:
        while "/" in path:
            path = path.rpartition("/")[0]
            if path in found:
                break
            found.add(path)
    return found


@functools.lru_cache(None)  # it takes a while to say, and an asset pack has thousands of files
def _kind(place, path):
    """Whose a file is: "nobody's" when it lies outside the game, for a ticket changes nothing there, else "the builder's" or "guarded", such as
    a test, the spec or a ticket."""
    if not path.startswith(place.prefix):
        return "nobody's"
    said = _by_name(place, path, "builder")
    if in_game(place, path).lower().startswith("tickets/") or said and said[0] != "C12":  # C12: only because this is the main folder
        return "guarded"
    return "the builder's"


def _by_git(folder, ours, theirs):
    """What `merged` gives, as git makes it of two commits."""
    said = git(folder, "merge-tree", "--write-tree", "--no-messages", "-z", ours, theirs, fine=(0, 1))
    tree, *entries = said.out.split("\0")
    if not _ID.fullmatch(tree):  # it ends with 1 for a conflict, and for a name that is no commit too
        raise Stop("git could not bring %s and %s together: %s" % (ours[:7], theirs[:7], said.err or "it does not say why"))
    base, files = _beginning(folder, ours, theirs), {}
    here, there = [{change.path: change for change in between(folder, base, side)} for side in (ours, theirs)] if base else ({}, {})
    for facts, path in (entry.split("\t", 1) for entry in entries if "\t" in entry):
        mode, blob, side = facts.split(" ")
        own, sides = {"2": here, "3": there}.get(side, {}).get(path), files.setdefault(path, {})
        sides[side] = "%s,%s,%s" % ((own.mode, own.id, path) if own and own.letter != "D" else (mode, blob, path))
        if blob != sides[side].split(",")[1]:  # when a side has given a file this name, git shows what it has made of that one and of the other side's
            sides["shown as " + side] = "%s,%s,%s" % (mode, blob, path)
    tree = _none_for_another(folder, base, ours, theirs, here, there, tree, files)
    return tree, files or ({"(git does not say which)": {}} if said.code else {})


def _beginning(folder, ours, theirs):
    """The commit that git takes as the beginning of both sides, or None. When each side had taken in what the other had, such as the same main
    version after the last save that both know, they have more than one newest commit in common, and git first brings those together."""
    base, *more = git(folder, "merge-base", "--all", ours, theirs, fine=(0, 1)).out.split() or [None]
    for other in more:
        tree = git(folder, "merge-tree", "--write-tree", "--no-messages", base, other, fine=(0, 1)).out.split("\n")[0]
        base = git(folder, "-c", "user.name=x", "-c", "user.email=x", "commit-tree", tree, "-p", base, "-p", other, "-m", "x").out.strip()
    return base


def _none_for_another(folder, base, ours, theirs, here, there, tree, files):
    """The tree of `merged` with the files that git leaves out of it without a word. When both sides gave a file the same new name, and one of
    them made another file under the old name, git takes the two for one. here, there: {file: Change} of each side since the commit `base`.
    Where a folder of that name stands, the file comes beside it, and into `files`, for somebody has to decide."""
    lost = []
    alike = {path for path, change in here.items() if change.letter == "A" and there.get(path) == change}
    for side, other, name, number in ((ours, there, theirs, "3"), (theirs, here, ours, "2")) if alike else ():
        moves = git(folder, "diff-tree", "-r", "-M", "-z", "--name-status", "--diff-filter=R", base, side).out.split("\0")
        for old, new in zip(moves[1::3], moves[2::3]):
            if new in alike and old in other and other[old].letter == "M":
                back = other[old]
                if any(path != old for path in files_of(folder, tree, old)):
                    back = back._replace(path="%s~%s" % (old, name.replace("/", "_")))  # as git calls it
                    files[back.path] = {number: "%s,%s,%s" % (back.mode, back.id, back.path)}
                lost += [back, other[new]]
    return _with(folder, tree, lost)


def _written(folder, commit, old, new):
    """The tree with the files `new`, made from a commit that has the files `old`, or from nothing."""
    gone = ("0", "0" * len(commit or ""))
    versions = [Change("", path, *new.get(path, gone)) for path in {**old, **new} if old.get(path) != new.get(path)]
    return _with(folder, commit, versions) if versions or not commit else tree_of(folder, commit)


def _with(folder, tree, versions):
    """The same tree with these versions of files, each a Change. tree: None for one with no file."""
    if tree and not versions:
        return tree
    index = Path(tempfile.gettempdir()) / ("studio-merged-" + uuid.uuid4().hex)  # another ticket may be looked at in this moment
    try:
        if tree:
            git(folder, "read-tree", tree, index=index)
        git(folder, "update-index", "-z", "--add", "--replace", "--index-info", index=index,
            given="".join("%s %s\t%s\0" % (change.mode, change.id, change.path) for change in versions))
        return git(folder, "write-tree", index=index).out.strip()
    finally:
        index.unlink(missing_ok=True)


def named(commits):
    return some('%s "%s"' % (commit.id[:7], commit.subject[:70]) for commit in commits)


def is_plain_merge(place, commit, main):
    """True for a merge that brought the main branch in and in which nobody decided anything: git makes the same again."""
    if len(commit.parents) != 2 or not holds(place.top, main, commit.parents[1]):
        return False
    tree, both = merged(place, *commit.parents)
    return not both and tree == tree_of(place.top, commit.id)


def role_for(commit, saved):
    """The role that a commit counts for: the one for which `save` made it, as the event log has it, and for any other commit the builder: whoever
    commits by hand can write any line into it."""
    known = saved[commit.id].get("actor") if commit.id in saved else None
    return known if known in fc.ACTORS else "builder"


def ticket_for(commit, saved):
    """The ticket that a commit is work for: as the event log has it, else as its last lines say, else ""."""
    return str(saved[commit.id].get("ticket")) if commit.id in saved else commit.ticket


def before(place, commit, main):
    """(the commit or tree with which a commit of a ticket is compared, the files that its author had to decide about). For a merge that is what
    git itself makes of the two sides: what it holds beyond that is its author's."""
    if len(commit.parents) == 2:
        return merged(place, *commit.parents)
    return commit.parents[0] if commit.parents else main, {}


def _came_along(place, own, saved):
    """The ids of those of a ticket's commits that say what its branch holds. That is all of them, but for what a save of one of JUDGES left out
    altogether, as `carry.py settle ... here` does."""
    ids, found, todo = {one.id: one for one in own}, set(), [one.id for one in own[-1:]]
    while todo:
        commit = ids.get(todo.pop())
        if not commit or commit.id in found:
            continue
        found.add(commit.id)
        sides = commit.parents
        if len(sides) == 2 and role_for(commit, saved) in JUDGES:
            files = tree_of(place.top, commit.id)
            sides = next(([side] for side in sides if tree_of(place.top, side) == files), sides)
        todo += sides
    return found


def _judged(place, copy, own, main, saved):
    """What gives the State of a commit. In that `files` are as the commit has them, {path: (mode, id)}. In `right` they are as they would be if
    nobody had changed what it may not, and in `main` as if nobody had changed anything for the ticket, so that only versions of the main branch
    came together in it. In these two a file is as _undecided makes it when both sides of a merge had changed it, and nobody who may has decided
    about it since. `since`: {file: the Commit since which it is not right}.

    What a commit changed, beyond what git makes of its sides, counts when its author may change that and has seen all that ought to be there
    (_decided). Else nobody has decided. Every merge is made once more, of what counts. So it does not matter how a change came in: by hand, in a
    merge, in one behind another, or because git took one file for another."""
    known = {}

    def state(commit):
        if commit not in known:  # of the main branch, where all is right
            files = files_at(place.top, commit)
            known[commit] = State(files, files, files, {})
        return known[commit]
    for commit in own:
        sides = [state(side) for side in commit.parents]  # one or two: any other all_allowed names
        found, ought, of_main = sides[0][:3] if len(sides) == 1 else [
            _together(place, *commit.parents, lambda side: state(side)[which]) for which in range(3)]
        if len(sides) == 2:
            ought = _on_top_of_main(place, sides, commit.parents, ought, of_main)
        files, right, (old, both) = files_at(place.top, commit.id), dict(ought), before(place, commit, main)
        role, other = role_for(commit, saved), ticket_for(commit, saved) not in ("", copy.ticket)  # what is another ticket's, all_allowed names
        for change in answered_for(place.top, old, commit.id, both):
            path, now = change.path, files.get(change.path)
            if other or not _judge(place, copy, role, old, commit.id, change):
                right[path] = now if _decided(ought.get(path), found.get(path), now) else _nobody_has_decided(ought.get(path), now)
        wrong = [path for path in {**files, **right} if files.get(path) != right.get(path)]
        since = {path: next((side.since[path] for side in sides if path in side.since), commit) for path in wrong}
        known[commit.id] = State(files, right, of_main, since)
    return state


def _decided(ought, found, now):
    """Whether the author of a commit has seen what ought to be in a file: in what git gave, or in what has become of it. When git gave something
    else too, only one of the versions that ought to be there will do. For git marks the places that both sides have changed, and no others."""
    ought, found, now = _versions(ought), _versions(found), _versions(now)
    return ought <= found | now and (found <= ought or now <= ought)


def _on_top_of_main(place, sides, names, ought, of_main):
    """What ought to be in a merge. sides: the State of each, `ought`: what git makes of what is right in them, `of_main`: the state of the main
    branch that they hold together. git can take a new file for one that main has moved, and passes over what main has changed in that one. So when
    one side alone has changes for the ticket, they go on top of that state, as at a landing. Else what neither has changed is as in that state."""
    changed = [number for number, side in enumerate(sides) if side.right != side.main]
    if len(changed) < 2:
        one = changed[0] if changed else 0
        return _undecided(place, sides[one].main, sides[one].right, of_main, (names[one], names[1 - one]))
    return {**ought, **{path: of_main.get(path) for path, version in ought.items() if version in [side.right.get(path) for side in sides] and all(
        side.right.get(path) == side.main.get(path) for side in sides)}}


def not_allowed(place, copy, own, main, saved):
    """([(control, Change, reason)], {file: Commit}): what a ticket would bring into the game that is not the builder's, though nobody who may
    has decided that, and the commits since which it is so. Such a file ought to land as the main branch has it. When qa, the reviewer or the
    person has changed it for the ticket, it ought to land as they have saved it, together with what the main branch has changed."""
    state, tip = _judged(place, copy, own, main, saved), own[-1].id
    it, now = state(tip), state(main).files
    ought, lands = _undecided(place, it.main, it.right, now, (tip, main)), _together(place, tip, main, lambda one: state(one).files)
    differ = sorted(path for path in {**ought, **lands} if ought.get(path) != lands.get(path))
    if not differ:
        return [], {}
    old, new = [{path: one if one[0] else side[path] for path, one in files.items() if one[0] or path in side}  # what is undecided, as one side has it
                for files, side in ((ought, now), (lands, it.files))]
    changed = [Change("A" if path not in ought else "M" if path in lands else "D", path, *new.get(path, ("000000", "0" * len(main)))) for path in differ]
    return _refused(place, copy, "builder", *[_written(place.top, main, now, files) for files in (old, new)], changed), it.since


def _nobody_can_say(place, commit, main):
    """Why nobody can say what a commit of a ticket has changed, else ""."""
    if len(commit.parents) > 2:
        return "it brings %d states together at once, and nobody can say what it left out" % len(commit.parents)
    if not commit.parents:
        return "git does not know here what came before it. This may bring that:  %s" % carrying(place, "fetch")
    if any(not mode for mode, _ in files_at(place.top, commit.id).values()):
        return "a file stands in it twice, and nobody can say which of the two the game would have"
    try:
        before(place, commit, main)
    except Apart:
        return "it brings two states together that cannot come together, and nobody can say what it left out"
    return ""


def _brought_back(own, saved):
    """{the id of a merge by hand: the save that it brings back} of each that brings in what one of JUDGES has left out, and knew of it (`lost` in the
    event log), when it saved something else. Only `carry.py settle` takes such a one in again, and `save` ends that."""
    holds_, lacks, found = {}, {}, {}
    for commit in own:
        sides, lost = commit.parents, data_of(saved[commit.id]).get("lost") if role_for(commit, saved) in JUDGES else None
        holds_[commit.id] = {commit.id}.union(*(holds_.get(side, ()) for side in sides))
        lacks[commit.id] = set(map(str, lost if isinstance(lost, list) else ())).union(*(lacks.get(side, ()) for side in sides))
        for one, other in (sides, sides[::-1]) if len(sides) == 2 and commit.id not in saved else ():
            back = [save for save in holds_.get(other, set()) - holds_.get(one, set()) if save[:12] in lacks.get(one, ())]
            if back:
                found[commit.id] = back[0]
    return found


def all_allowed(place, copy, own, main, otherwise):
    """Raise Blocked, beginning with `otherwise`, when a ticket's branch holds a change that nobody has made who may, or a commit that is not
    known to be this ticket's: work of another one, or what was in the main branch before that was written anew."""
    saved, lines, ids, waits = saves(place), [], [], False
    came, odd = _came_along(place, own, saved), {one.id: _nobody_can_say(place, one, main) for one in own}
    wrong, since = ([], {}) if any(odd.values()) else not_allowed(place, copy, own, main, saved)
    odd.update({one: "it brings %s back, and since then something else was saved in the place of that" % save[:7]
                for one, save in _brought_back(own, saved).items()})
    landed = _landed(place)
    unknown = any(change.path not in since for _, change, _ in wrong)
    carried = [commit for path, commit in since.items() if unknown and _kind(place, path) != "the builder's"]  # git took it into a file from another one
    for commit in own:
        role, tid = role_for(commit, saved), ticket_for(commit, saved)
        controls = {control for control, change, _ in wrong if since.get(change.path) == commit}
        found = commit in carried or controls
        if tid not in ("", copy.ticket):
            whose = "work of %s, %s" % (tid, "and that one has landed without it" if tid in landed else
                                               "and that one was given up" if _never_lands(place, tid) else "and %s does not have it" % place.branch)
            waits = waits or tid not in landed and not _never_lands(place, tid)
        elif odd[commit.id]:
            whose = odd[commit.id]
        elif not found and (tid or commit.id not in came or is_plain_merge(place, commit, main)):
            continue
        elif commit.says == role or commit.id in saved:
            whose = "it is by " + role + (", but something that ought to be there was not there to see" if (
                role in JUDGES and controls and "C12" not in controls) else "")
        elif commit.says:
            whose = "it says that it is by %s, but the event log knows no such save, so it counts as the builder's" % commit.says
        else:
            whose = "it counts as the builder's, for no save of this tool made it"
        lines.append('%s "%s": %s' % (commit.id[:7], commit.subject[:60], whose))
        ids.append(commit.id)
    if unknown and not carried:
        lines.append("states of %s that were brought in one after the other so that git would take back what it has now" % place.branch)
    if not lines:
        return no_other_text(place, own[-1].id, [ticket_file(place, copy.ticket)], otherwise)
    folder = as_typed(copy.folder)
    raise Blocked(wrong[0][0] if wrong else "C12", (
        "%s: on its branch %s.\n%s%s\n%sthis makes all of the ticket's commits unsaved changes again, and loses nothing. The conversation with "
        "the person runs it, for a hook refuses it to every agent:  git -C %s reset --soft %s\nThen qa looks through them (git -C %s diff "
        "--cached), puts right what is wrong, takes out what is not this ticket's, and saves the rest in its own name:  %s") % (
            otherwise, "files were changed by somebody who may not change them" if wrong else "is work that is not known to be its own",
            some(lines), "\n" + told_off(place, wrong) if wrong else "",
            "Work of another ticket lands with that one first, and then:  %s\nFor all else, and when %s was written anew since, " % (
                command(place, "update", copy.ticket), place.branch) if waits else "The way out, also when %s was written anew since: " % place.branch,
            folder, begun_at(place, own[-1].id, main), folder, command(place, "save", copy.ticket, ' -m "..."')),
        commits=ids[:SHOWN], files=[in_game(place, change.path) for _, change, _ in wrong][:SHOWN])


def _in_words(state):
    """What `git status` says of a file in two letters, in one word."""
    return "new" if state == "??" or "A" in state else "gone" if "D" in state else "changed"


def _changed_outside(place):
    """[(new, gone or changed; the repository; the file in it; the folder of the studio or of the game that it is in)] of what of
    STUDIO_OWN and GAME_OWN was changed and not committed."""
    found = []
    for folder, names in ((fc.studio_root(), STUDIO_OWN), (place.game, GAME_OWN)):
        said = git(folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--show-prefix", fine=(0, 128))
        if said.code:
            print("NOTE nobody can see whether the studio's own files were changed. git says: %s" % said.err)
            continue
        top, prefix = said.out.split("\n")[:2]
        found += [(_in_words(state), Path(top), path, prefix + path[len(prefix):].split("/")[0])
                  for path, state in changes(folder, *names).items() if not path[len(prefix):].startswith(NOT_KEPT)]
    return found


def to_look_at(place, found):
    """What to do about files that somebody has changed and nobody has committed: how to look at them, and who decides. found: as
    `_changed_outside` gives it."""
    where, look, back = {}, [], []
    for _, top, _, part in found:
        where.setdefault(top, set()).add(part)
    for top, parts in where.items():
        at = "" if _same(top, fc.studio_root()) else "-C %s " % as_typed(top)
        if any(one[1] == top and one[0] != "new" for one in found):
            look.append("To look at it:  git %sdiff HEAD -- %s" % (at, typed(sorted(parts))))
        back.append("When it is not, this takes it back and keeps it aside:  git %sstash push -u -- %s" % (at, typed(sorted(parts))))
    if any(word == "new" for word, *_ in found):
        look.append("To look at a new file, open it: git diff shows nothing of it.")
    return "%s\n%s" % ("\n".join(look), "The person decides. When the change is right, commit it (git add, git commit).\n%s\nThen "
                       "run this again." % "\n".join(back) if place.role == "human" else "Leave it as it is, and name it in your "
                       "answer: the person decides whether it is committed or taken back.")


def _applied_pick(place, found):
    """The two lines that commit what `experiment.py apply` has written into the game, when a record says that it did and nothing else
    was changed; else ""."""
    picks, now, files = [], changes(place.top, place.prefix), [path for _, _, path, _ in found]
    if not {in_game(place, path) for path in files} <= set(APPLIED):
        return ""
    for path in now:
        if re.fullmatch(r"experiments/E-[0-9]+\.json", in_game(place, path)):
            record = records.read_json(place.top / path)[0]
            applied = record.get("applied") if isinstance(record, dict) else None
            if isinstance(applied, dict) and records.is_ticket_id(applied.get("ticket")):
                picks.append((applied["ticket"], Path(path).stem))
                files += [path, ticket_file(place, applied["ticket"])]
    if not picks:
        return ""
    files = [path for path in files if path in now] + [path for path in [log_in(place)] if path in changes(place.top, path)]
    at = "" if _same(place.top, fc.studio_root()) else "-C %s " % as_typed(place.top)
    return '  git %sadd %s\n  git %scommit -m "%s: %s, the pick of %s"' % (
        at, " ".join(fc.typed(place.top / path, place.top) for path in dict.fromkeys(files)), at, place.slug, *picks[-1])


def nothing_outside(place, tid, otherwise):
    """Raise Blocked, beginning with `otherwise`, when something outside the copies was changed that judges a ticket or goes
    into the game, or when the ticket itself asks for something else there, and nobody has committed it."""
    found = _changed_outside(place)
    if found:  # it is like that for a moment while another ticket lands
        time.sleep(1)
        found = _changed_outside(place)
    pick = _applied_pick(place, found) if found else ""
    if pick:
        raise Stop("%s: the pick of an experiment is in the game now and not committed yet. These two lines commit it; the "
                   "conversation with the person runs them, and then this again:\n%s" % (otherwise, pick))
    if found:
        files = [seen_from_studio(top / path) for _, top, path, _ in found]
        raise Blocked("C3", "C3 spec change control (P3, P2): %s, for something outside its copy was changed and is not "
                      "committed. No hook sees what a program does that a builder starts, so somebody has to look at it first.\n"
                      "%s\n%s" % (otherwise, some("%-8s %s" % (one[0], file) for one, file in zip(found, files)), to_look_at(place, found)),
                      files=files[:SHOWN])
    path = ticket_file(place, tid)
    if _wanted(text_in(place.top, "HEAD", path)) != _wanted(records.read_text(place.top / path, errors="surrogateescape")):
        at = "" if _same(place.top, fc.studio_root()) else "-C %s " % as_typed(place.top)
        raise Blocked("C3", "C3 spec change control (P1, P3): %s, for the ticket itself was changed in the game's own folder and that is "
                      "not committed. Its copy, by which it was built and looked at, does not say the same.\nTo look at it:  git %sdiff "
                      "HEAD -- %s\n%s" % (
                          otherwise, at, as_typed(path), "The person decides. When the change is right, commit it, and bring it into "
                          "the copy:  %s\nqa looks again after that. When it is not right, write the old words again, and leave the line "
                          "stage: as it is." % command(place, "update", tid) if place.role == "human" else
                          "Leave it as it is, and name it in your answer: the person decides."), files=[in_game(place, path)])


def _wanted(text):
    """What a ticket asks for: its text without what a move writes and without its Evidence, and without the ticks before its criteria."""
    return re.sub(r"(?m)^([ \t]*(?:[-*+]|[0-9]+[.)])[ \t]+)\[[xX]\]", r"\1[ ]", _but_its_evidence(with_stage(text or "", "-", "-")))


def asks_the_same(place, tid, commit, main):
    """True when the ticket asks for the same in the main branch as in the state of it that a commit goes on from."""
    path = ticket_file(place, tid)
    return _wanted(text_in(place.top, begun_at(place, commit, main), path)) == _wanted(text_in(place.top, main, path))


# --------------------------------------------------------------------------- the yes
def said_yes(place, tid):
    """The events with which qa, the reviewer or the person said yes to a ticket, the newest first. To send the ticket back to be
    built takes every yes back."""
    found = []
    for event in kept_events(place):
        kind, data = event.get("type"), data_of(event)
        if event.get("ticket") != tid:
            continue
        if kind == "ticket.created" or kind == "ticket.moved" and data.get("to") not in MAY_LAND + ("done",):
            found = []
        elif kind == "ticket.verified" and event.get("actor") in JUDGES and _ID.fullmatch(str(data.get("commit"))):
            found.insert(0, event)
    return found


def approved(place, copy, main, tip):
    """The newest yes, when it is for what lands: the same lands as if nothing had been saved since then, for only the main branch has come in, and
    the ticket still asks for the same. Else Stop."""
    tid, lacks = copy.ticket, "nobody has said yes to it, or it was sent back since then."
    yes = (said_yes(place, tid) + [None])[0]
    if yes:
        commit = data_of(yes)["commit"]
        whose, there = "the yes of %s was for %s" % (yes["actor"], commit[:7]), _is_in(place, tip, commit)
        since = own_commits(place, tip, main, commit) if there else []
        if since:
            then, now = [_together(place, one, main, functools.partial(files_at, place.top)) for one in (commit, tip)]
            since = [] if then == now else [one for one in since if not is_plain_merge(place, one, main)] or since
        if there and not since and asks_the_same(place, tid, commit, main):
            return yes
        lacks = ("%s, and that is not on the branch any more." % whose if not there else
                 "%s, and this was saved after it.\n%s" % (whose, named(since)) if since else
                 "%s, and since then the ticket itself was changed in %s. Bring that into the copy first:  %s"
                 % (whose, place.branch, command(place, "update", tid)))
    raise Stop("%s has not landed: %s\nqa looks at what is saved now, and says yes with:  %s" % (tid, lacks, command(place, "verify", tid)))


def lost_saves(place, copy, main, tip, saved):
    """{id: a line about it} for each save of somebody else than the builder that is not on the ticket's branch any more, such as qa's tests
    after a `git reset`, and for the last one of all, whoever made it. The line is "" when what it held is still there, as after a `git reset
    --soft` and another save. What one of JUDGES has saved since then has taken it in; the event says which ones that was. saved: what `saves`
    gives, and more that the log does not have yet."""
    found, told, came = [], set(), _came_along(place, own_commits(place, tip, main), saved)
    last = saved_elsewhere(place, copy, tip)
    taken = data_of(last).get("commit") if last and not _anew(place, [tip], last) else None
    for event in reversed([e for e in kept_events(place) if e.get("ticket") == copy.ticket and e.get("type") in ("ticket.saved", "ticket.landed")]):
        data, actor = data_of(event), event.get("actor")
        commit, lost = str(data.get("commit")), data.get("lost")
        there = event["type"] == "ticket.saved" and (commit in came or _is_in(place, main, commit))
        if event["type"] == "ticket.landed" or there and actor in JUDGES and not isinstance(lost, list):  # written before there was that word
            break
        if there and actor in JUDGES:
            told.update(map(str, lost))
        elif not there and (actor not in ("builder", "system") or commit == taken):
            found.append((commit, '%s "%s"  (%s)' % (commit, str(data.get("message"))[:60], actor)))
    return {commit[:12]: "" if _all_there(place, tip, commit, main) else line for commit, line in found if commit[:12] not in told}


def _all_there(place, tip, commit, main):
    """Whether each file that a commit has changed is as that one has it."""
    if not commit_of(place.top, commit):  # git has it no more, or only on another computer
        return False
    one = own_commits(place, commit, main)[-1]
    old, both = before(place, one, main)
    now, was = files_at(place.top, tip), files_at(place.top, one.id)
    return all(now.get(change.path) == was.get(change.path) for change in answered_for(place.top, old, one.id, both))


def nothing_lost(place, copy, main, tip, otherwise):
    lost = [line for line in lost_saves(place, copy, main, tip, saves(place)).values() if line]
    if lost:
        raise Stop("%s: this was saved for it, and is not on its branch any more.\n%s\nqa looks at it: git show, with the id. To have a file "
                   "of it back:  git -C %s checkout, the id, -- and the file. When it is gone for a good reason, qa writes that into the "
                   "Evidence of the ticket. Then qa saves, and says yes to that." % (otherwise, some(lost), as_typed(copy.folder)))


def saved_by_itself(place, copy, own, main, tip):
    """The files of the game that are no tests, and that the one who says yes has saved last itself."""
    saved, last, path, base = saves(place), {}, ticket_file(place, copy.ticket), begun_at(place, tip, main)
    for commit in own:
        old, both = before(place, commit, main)
        for change in answered_for(place.top, old, commit.id, both):
            if not change.path.endswith(BESIDE):
                last[change.path] = role_for(commit, saved)
    still = {change.path for change in between(place.top, base, tip)}
    if _wanted(text_in(place.top, base, path)) == _wanted(text_in(place.top, tip, path)):
        still.discard(path)
    return sorted(one for one, who in last.items() if who == place.role and one in still
                  and (protect_tests.decide(str(place.top / one), "builder", str(place.top)) or "?")[0] != "C5")


# --------------------------------------------------------------------------- create
def _only_its_stage(place, path):
    """True for a ticket in the main folder that differs from the last commit only in what a move writes: its stage, and given_up."""
    if not is_ticket(place, path):
        return False
    try:
        now = records.read_text(place.top / path, errors="strict")
    except (OSError, UnicodeDecodeError):
        return False
    then = text_in(place.top, "HEAD", path)
    return then is not None and with_stage(then, "-", "-") == with_stage(now, "-", "-")


def not_committed(place):
    """{path: two letters} of the files of the game that a copy would lack, or have as they were. What `ticket.py move` writes into a
    ticket on its way in the main folder does not count, and neither do the pictures that the designer draws meanwhile and the line of the story."""
    return {path: state for path, state in changes(place.top, place.prefix).items()
            if not _only_its_stage(place, path) and not in_game(place, path).startswith((DRAFTS, STORY))}


def last_kept(place, copy):
    """The last event that says what became of a ticket's work, or None: a save, a landing, or that it was given up, which `remove` and
    `create --from-main` note with the name of its branch. A copy that went on from such work has taken it up again."""
    found = []
    for e in kept_events(place):
        kind, of_it = e.get("type"), data_of(e).get("branch") == copy.branch
        if e.get("ticket") == copy.ticket and (kind in ("ticket.saved", "ticket.landed") or kind == "note" and of_it):
            found.append(e)
        elif e.get("ticket") == copy.ticket and kind == "ticket.copied" and of_it and data_of(e).get("goes_on", _went_on(place, copy, found)):
            found = [one for one in found if one["type"] != "note"]
    return found[-1] if found else None


def _went_on(place, copy, found):
    """`goes_on` of a copy that was made with a studio of before 2026-12-27, which did not write it down: whether its branch, here or on
    GitHub, still holds the work that a `remove` before it left there. found: the events before it."""
    left = data_of(found[-1]) if found and found[-1]["type"] == "note" else {}
    tip = left.get("path") and (commit_of(place.top, "refs/heads/" + copy.branch) or commit_of(place.top, "refs/remotes/origin/" + copy.branch))
    return bool(tip) and any(_is_in(place, tip, commit) for commit in left.get("commits") or [])


def saved_elsewhere(place, copy, head):
    """The event of the last save for a ticket, when the commit `head` does not hold it. None when the ticket has landed since then or
    was given up."""
    last = last_kept(place, copy)
    return last if last and last["type"] == "ticket.saved" and not _is_in(place, head, data_of(last).get("commit")) else None


def never_here(place, copy, tip):
    """The same, but None too when the copy has held that save once, or what git has made of it. Then somebody has taken it back in here, and
    nothing is missing."""
    saved = saved_elsewhere(place, copy, tip)
    had = git(place.top, "log", "-g", "--format=%H", "refs/heads/" + copy.branch, "--", fine=None).out.split() if saved else []
    states = list(dict.fromkeys([tip, *had]))
    here = saved and (any(_is_in(place, state, data_of(saved).get("commit")) for state in states) or _anew(place, states, saved))
    return None if here else saved


def _anew(place, states, saved):
    """Whether one of these states holds a save as git has written it anew, with `git commit --amend` or `git rebase`: a commit with the line of
    that role, and not older, that no save made. On another computer nothing but that is there."""
    known = saves(place)
    said = git(place.top, "log", "--no-show-signature", "--since=%sZ" % str(saved.get("ts"))[:19], "--stdin",
               "--format=%H %(trailers:key=Studio-Role,valueonly,separator=%x2C)", given="\n".join([*states, "^" + main_tip(place)]))
    return any(one not in known and role == saved.get("actor") for one, _, role in (line.partition(" ") for line in said.out.splitlines()))


def carrying(place, what):
    """The command that brings work here from GitHub, or takes it there."""
    return "python tools/carry.py %s%s" % (what, "" if place.prefix else " --project-dir " + place.shown)


def told_behind(place, saved):
    return ('The last save for this ticket is not in its copy: "%s", by %s. It was made on another computer. When it was sent from there '
            "(%s), the conversation with the person brings it, before anything else is saved here:  %s%s" % (
                data_of(saved).get("message", ""), saved.get("actor"), carrying(place, "push"), carrying(place, "fetch"),
                "" if _here(place, saved) else "\nWhen nothing comes, only the person can say that this work is gone, or not wanted any more. "
                "Then:  " + command(place, "create", saved["ticket"], " --from-main")))


def _here(place, saved):
    """Whether git has the commit of this save, on whatever branch."""
    return _is_in(place, data_of(saved).get("commit"), data_of(saved).get("commit"))


def _given_up(place, copy, saved):
    note(place, copy.ticket, "note", "its work on another computer is given up", branch=copy.branch, commits=[data_of(saved).get("commit")])


def not_behind(place, copy, tip, otherwise, soon=None):
    """Raise Stop, beginning with `otherwise`, when the last save of the ticket never came into its copy. Then the work went on somewhere else.
    soon: for whom `gone_apart` can say that it goes on all the same."""
    saved = never_here(place, copy, tip)
    if saved and (soon is None or not gone_apart(place, tip, saved, soon)):
        raise Stop("%s. %s" % (otherwise, told_behind(place, saved)))


def gone_apart(place, tip, saved, soon):
    """Whether the conversation with the person asks, and something is saved here that a save made elsewhere does not hold: then that has come
    here with `carry.py fetch`, and `carry.py settle`, which puts the two together, needs everything saved. No agent goes on here before.
    soon: also when there will be, for something that nobody has saved can be in the way of what comes."""
    return place.role == "human" and _here(place, saved) and (soon or not holds(place.top, data_of(saved)["commit"], tip))


def _landed(place):
    """The tickets that have landed. One with a copy since then is at work once more."""
    last = {event.get("ticket"): event["type"] for event in kept_events(place) if event.get("type") in ("ticket.copied", "ticket.landed")}
    return {tid for tid, kind in last.items() if kind == "ticket.landed"}


def begun_after(events):
    """{ticket: (the one that its copy was begun on with `create --after`, whether that one has landed since)}, by the events of one game."""
    found = {}
    for event in events:
        tid, data = event.get("ticket"), data_of(event)
        if event.get("type") == "ticket.copied" and not data.get("goes_on"):
            found[tid] = data.get("after"), False
        elif event.get("type") == "ticket.landed":
            found = {one: (after, landed or after == tid) for one, (after, landed) in found.items()}
    return {one: of for one, of in found.items() if records.is_ticket_id(of[0])}


def rules_green(events):
    """{ticket: the newest commit that its builder has called GREEN since the ticket was moved last}, by the events of one game."""
    found = {}
    for event in events:
        tid, data = event.get("ticket"), data_of(event)
        if event.get("type") == "ticket.moved":  # after a no the rules may be about to change
            found.pop(tid, None)
        elif event.get("type") == "ticket.saved" and event.get("actor") == "builder" and data.get("message") == "%s: %s" % (tid, GREEN):
            found[tid] = str(data.get("commit"))
    return found


def said_wrong(events):
    """{ticket: the save with which its builder has called a test WRONG}, by the events of one game, as long as qa has saved nothing since, which is
    the answer whatever it says, and the ticket was not handed over: then its tests pass."""
    found = {}
    for event in events:
        tid, kind, data = event.get("ticket"), event.get("type"), data_of(event)
        if kind == "ticket.copied" and not data.get("goes_on") or kind == "ticket.moved" and data.get("to") not in ("building", "blocked") or (
                kind, event.get("actor")) == ("ticket.saved", "qa"):
            found.pop(tid, None)
        elif (kind, event.get("actor")) == ("ticket.saved", "builder") and WRONG in str(data.get("message")).lower():
            found[tid] = event
    return found


def is_no(event):
    """Has the reviewer or qa said no to a ticket with this line of the log? "approve, but too weak" is a yes: that is about a test."""
    said, who = str(event.get("summary")).lower(), event.get("actor")
    return event.get("type") == "note" and (who == "reviewer" and said.startswith("review verdict") and not said.startswith("review verdict: approve")
                                            or who == "qa" and said.startswith("qa verdict: no"))


def said_no(events):
    """{ticket: [each no to it]} by the events of one game, since it was handed over last. The first one is enough to begin with the mending, and who
    is still looking then can say another."""
    found = {}
    for event in events:
        tid, kind, data = event.get("ticket"), event.get("type"), data_of(event)
        if kind in ("ticket.copied", "ticket.landed") and not data.get("goes_on") or kind == "ticket.moved" and data.get("to") == "review":
            found.pop(tid, None)
        elif is_no(event):
            found.setdefault(tid, []).append(event)
    return found


def points_in(words):
    """Each point of a text such as "1. the loaf is too large 2. the glass is dull", word for word. Without numbers it is one, and "none" is none."""
    words, found, n = records.one_line(str(words or "")), [], 2
    if words.lower().strip(" .") in ("", "none", "nothing"):
        return []
    if not re.match(r"1[.)]\s", words):
        return [words]
    words = words[2:].strip()
    while True:
        cut = re.search(r"[\s;,]%d[.)]\s" % n, words)
        found.append((words[:cut.start()] if cut else words).strip(" ;,"))
        if not cut:
            return [one for one in found if one]
        words, n = words[cut.end():].strip(), n + 1


def _holding(events, tid):
    """(event, why) for each event of one game: why also a small point sends this ticket back from then on, or "". A ticket leaves one piece over at a time, and such a piece none."""
    of, waits = "", {}
    for event in events:
        kind, data, one = event.get("type"), data_of(event), event.get("ticket")
        if kind == "ticket.created" and data.get("left_of"):
            of = data["left_of"] if one == tid else of
            waits.update({one: True} if data["left_of"] == tid else {})
        elif kind == "ticket.moved" and one in waits:
            waits[one] = data.get("to") != "done" and not data.get("given_up")
        still = next((one for one in waits if waits[one]), "")
        yield event, "it is itself what was left over in %s" % of if of else "%s still waits, with what was left over in it before" % still if still else ""


def all_hold(events, tid):
    """The same for a look that begins now."""
    return next((why for _, why in collections.deque(_holding(events, tid), 1)), "")


def looks(events, tid):
    """(event, later) for each line of the log about a ticket. later: was it handed over again after a no, and did small points wait at that moment?"""
    again = said = False
    for event, why in _holding(events, tid):
        if event.get("ticket") != tid:
            continue
        kind, data = event.get("type"), data_of(event)
        if kind in ("ticket.copied", "ticket.landed") and not data.get("goes_on"):
            again = said = False
        elif kind == "ticket.moved" and data.get("to") == "review":
            again, said = again or said, False
        yield event, again and not why
        said = said or is_no(event)


def left_over(events, tid):
    """([each small point that waits for a piece of its own], [each promise that is not wholly kept for one]) of a ticket that has not landed yet."""
    small, unkept = [], []
    for event, later in looks(events, tid):
        data = data_of(event)
        if event.get("type") in ("ticket.copied", "ticket.landed") and not data.get("goes_on"):
            small, unkept = [], []
        elif later and event.get("type") in ("note", "ticket.verified") and event.get("actor") in JUDGES:
            small += [one for one in points_in(data.get("small")) if one not in small]
            unkept += [one for one in data.get("unkept") or () if one not in unkept] if isinstance(data.get("unkept"), list) else []
    return small, unkept


def _how_to_leave(tid, role, promises, command_):
    """How a point is said from the second look on, for whoever has to say it anew."""
    return ("From the second look on only this sends a piece back: %s. Anything else waits for a piece of its own, \"What was left over\", which is built next, and the person plays this "
            "one meanwhile. So say for each point which it is:\n"
            "  findings  what has to be right before somebody plays, and nothing else\n"
            "  small     the rest, or none: 1. what one sees or hears in the game, in words for the person (and in brackets where it lies) 2. the next\n"
            "  unkept    the numbers of the promises here that are not wholly kept for a small one, or none\n%s"
            "Nothing for findings? Then it holds nothing back:\n  %s\n"
            "Write no test for a small one, for its own piece gets that, and take out one that is red for it alone." % (
                MUST, "".join("              %d. %s\n" % (n, textwrap.shorten(one, 110, placeholder=" ...")) for n, one in enumerate(promises, 1)), command_ if role == "qa" else
                'the same line with --summary "review verdict: approve" and without findings'))


def _small(tid, words, unkept, promises, how):
    """(the small points, the words of the promises that `unkept` names by their numbers). Raises Stop when the person could not read one, or a number fits no promise."""
    import question  # here: it imports this file
    small, named = points_in(words), points_in(unkept)
    for one in small:
        plain = ticket_tool.for_the_page(one)
        wrong = question.innards(plain) or next(iter(re.findall(r"\b[TREQW]-[0-9a-f]{4,6}\b", plain)), "")
        if wrong or not plain:
            raise Stop("the person reads this on their page, and %s is nothing to them: %s\nSay first what one sees or hears in the game, and where it lies behind it, in brackets." % (
                wrong or "a place in the code", one))
    if small and unkept is None:
        raise Stop("nobody has said which promises are not wholly kept for that.\n" + how)
    numbers = [int(n) for n in re.findall(r"[0-9]+", " ".join(named))]
    if named and not numbers or any(not 0 < n <= len(promises) for n in numbers) or numbers and not small:
        raise Stop("unkept takes the numbers of its promises that a small point is about, such as 3,5, or none, and not %r.\n%s" % (unkept, how))
    if promises and len(set(numbers)) == len(promises):
        raise Stop("none of its promises would be kept then, and that is not small: send it back with findings")
    return small, [promises[n - 1] for n in dict.fromkeys(numbers)]


def _handed_over_since(home, tid, role):
    """Why a no of qa's would be about what was there before, or None. Who looks for qa moves the ticket to qa first. So one in review was mended and handed over
    while a look at the older save went on, and its no would send a piece back in which that may be right by now."""
    if role != "qa" or ticket_tool.stage_now(home, tid) != "review":
        return None
    return ("%s was handed over again since you looked at it, and your no would count for what is there now. See whether your point still holds there:\n"
            "  python tools/worktree.py points --project-dir %s %s\n"
            "It does: begin to look at this one (python tools/ticket.py move --project-dir %s %s qa), and then say it again. It does not: end your work, and say so "
            "in your answer, for somebody looks at all of it with fresh eyes." % ((tid,) + (as_typed(home), tid) * 2))


def wrong_verdict(slug, tid, role, summary, data):
    """Why this verdict on a ticket is not written down, with how it is said, or None. What is small holds up nobody from the second look on, and that is not left to a page of
    words. In data["unkept"] the numbers become the words of the promises, for these may have other numbers later."""
    event = {"type": "note", "actor": role, "summary": summary, "data": data}
    no, yes = is_no(event), role == "reviewer" and summary.lower().startswith("review verdict: approve")
    if not records.is_ticket_id(tid) or not (no or yes):
        return None
    events = [one for one in studio_events.read_log(tool_calls=False)[0] if one.get("project") == slug]
    events = events[max((at for at, one in enumerate(events) if one.get("type") == "project.created"), default=0):]
    small = points_in(data.get("small"))
    import question
    with contextlib.suppress(question.Refused, OSError):
        late = _handed_over_since(question._home(slug), tid, role)
        if late:
            return late
    if not _is_later(events, tid):
        return None if no or not small else (
            "what you call small would be lost: %s, so all that is found is mended. Then your verdict is \"review verdict: changes requested\", with them in findings" % (
                all_hold(events, tid) or "this is the first look at it"))
    game, promises = "<game>", []
    with contextlib.suppress(question.Refused, OSError):
        home = question._home(slug)
        game, promises = as_typed(home), ticket_tool.promises_of(records.read_text(Path(home) / "tickets" / (tid + ".md")))
    how = _how_to_leave(tid, role, promises, 'python tools/worktree.py verify --project-dir %s %s --small "%s" --unkept <their numbers, or none>' % (
        game, tid, records.one_line(str(data.get("small") or "...")).replace('"', "'")))
    must = points_in(data.get("findings"))
    if no and ("small" not in data or not must):
        return "%s was mended once already.\n%s" % (tid, how)
    try:
        unkept = _small(tid, data.get("small"), data.get("unkept"), promises, how)[1]
    except Stop as e:
        return str(e)
    if "unkept" in data:
        data["unkept"] = unkept
    return None


def not_sent_back(project_dir, tid):
    """Why whoever looks cannot send a ticket back yet, or None: from the second look on somebody has to have said what must be right before somebody plays."""
    try:
        place = find_place(project_dir)
        events, late = kept_events(place), _handed_over_since(place.game, tid, place.role)
    except (Stop, OSError):
        return None  # the move itself says what is wrong
    return late if late else None if tid in said_no(events) or not _is_later(events, tid) else (
        "it was mended once already, and nobody has said since what has to be right in it before somebody plays (%s). Is there such a point, say it first:\n"
        "  python tools/studio_events.py emit --type note --actor %s --project %s --ticket %s --summary \"%s\" --set \"findings=...\" --set \"small=...\" --set \"unkept=...\"\n"
        "Is all of it small, it holds nothing back, and goes with your yes:\n  %s" % (
            MUST, place.role, place.slug, tid, "QA verdict: no" if place.role == "qa" else "review verdict: changes requested",
            command(place, "verify", tid, ' --small "1. ... 2. ..." --unkept <the numbers of its promises that are not wholly kept for that, or none>')))


def _is_later(events, tid):
    """Is a look that begins now a later one, at which small points may wait?"""
    return not all_hold(events, tid) and any(later for _, later in collections.deque(looks(events, tid), 1))


def copied(game_dir):
    """(the game, the ticket) whose copy this folder is, or lies in. None for a game's own folder."""
    found = re.search(r"[\\/]\.worktrees[\\/]([^\\/]+)-(T-[0-9]+)[\\/]", str(Path(game_dir).resolve()) + "/")
    return found.groups() if found else None


def refused(game_dir):
    """Has somebody said no to what is in this copy of a ticket, and is it not handed over again? Then nobody has to look at the rest of it, and what
    takes long ends (tools/pulse.py)."""
    slug, tid = copied(game_dir) or ("", "")
    return bool(tid) and tid in said_no([event for event in studio_events.read_log(tool_calls=False)[0] if event.get("project") == slug])


def waits_for(place, tid):
    """The tickets that have to land before this one, the one that it was begun on first."""
    begun, found = begun_after(kept_events(place)), []
    while True:
        after, landed = begun.get(tid, ("", True))
        if landed or after in found or _never_lands(place, after):
            return found
        with contextlib.suppress(Stop):  # there is no such ticket any more
            if stage_of(place, after) == "done":
                return found
        found.append(after)
        tid = after


def has_tests(place, copy, tip, main):
    """Whether qa has saved something for a ticket that has not landed."""
    saved = saves(place)
    return any(commit.id in saved and ticket_for(commit, saved) == copy.ticket and role_for(commit, saved) == "qa"
               for commit in own_commits(place, tip, main))


def _never_lands(place, tid):
    """Whether the person has given a ticket up."""
    with contextlib.suppress(Stop):  # there is no such ticket any more
        return ticket_tool.given_up(read_ticket(place, tid)[0])
    return False


def is_sketch(place, tid):
    with contextlib.suppress(Stop):  # there is no such ticket
        return read_ticket(place, tid)[0].get("kind") == ticket_tool.SKETCH_KIND
    return False


def is_look(place, tid):
    """Whether a ticket makes new versions of a model (tools/versions.py)."""
    with contextlib.suppress(Stop):  # there is no such ticket
        return read_ticket(place, tid)[0].get("kind") == ticket_tool.LOOK_KIND
    return False


def taken_by_them(place, tid, otherwise):
    """Else Blocked: a ticket that makes new versions of a model goes on only when the person has taken one of them (C19)."""
    if is_look(place, tid):
        import versions  # here: it needs this file
        if not any(one["ticket"] == tid and one["taken"] for one in versions.of(place.slug).values()):
            raise Blocked("C19", "C19 human gates (P6): %s, for the person has taken no version yet, and which one goes into the game is theirs alone. Keep what "
                          "is there with `python tools/models.py keep`, show it to them with `python tools/models.py ask`, and wait for their click." % otherwise)


def no_sketch(place, *tids):
    """Raise Stop when one of these tickets is the sketch of a game."""
    for tid in tids:
        if tid and is_sketch(place, tid):
            raise Stop("%s is a sketch of the game. It is there to be played and never lands, so nothing is brought into it, nobody says yes to it, "
                       "and no other ticket begins on it.%s" % (tid, "" if stage_of(place, tid) == "done" else
                           " When somebody has looked at it:  python tools/ticket.py move --project-dir %s %s done" % (place.shown, tid)))


def _give_talk(game, given):
    """What a game that began before there was talk, or before there were styles, lacks for them: the reader of Assets/Talk.txt, and the lines that put that
    and Assets/STYLE.txt into the program."""
    reader, project = "Assets/Sim/Talk.cs", game / "Game.csproj"
    if not (game / reader).exists():
        for name in (reader, reader + ".uid"):
            shutil.copy2(given / name, game / name)
    text, its = project.read_bytes().decode("utf-8", "surrogateescape"), (given / "Game.csproj").read_text(encoding="utf-8")
    lines = [re.search(r"[^\n]*%s[^\n]*\n" % name, its)[0] for name in ("Text/Talk", "Text/STYLE") if name not in text]
    if lines:
        before, last, behind = text.rpartition("</Project>")
        new = ("  <ItemGroup>\n%s  </ItemGroup>\n\n" % "".join(lines)).replace("\n", "\r\n" if "\r\n" in text else "\n")
        project.write_bytes((before + new + last + behind).encode("utf-8", "surrogateescape"))


def lay_sketch(copy):
    """Make the game in a new copy the one that a sketch begins with, and save that. Returns the commit. What templates/sketch/AWAY.txt names
    goes first, with what Godot has written beside it. All that the template has in Assets/Game comes as it is now, also over what the game
    has there: the sketch stands on it, and the game may have begun with an older one. Only this copy has it, which never lands."""
    import letters  # here, for only a sketch needs them
    import new_game
    kit, away = fc.studio_root() / "templates" / "sketch", []
    try:
        if not (kit / "Assets").is_dir():
            raise OSError("%s is not there" % (kit / "Assets"))
        for line in filter(None, map(str.strip, records.read_text(kit / "AWAY.txt").splitlines())):
            path = copy.game / line
            if "\\" in line or ":" in line or line.startswith("/") or ".." in line.split("/") or copy.game.resolve() not in path.resolve().parents:
                raise OSError("AWAY.txt names %r, which is no path in the game" % line)
            away += [path, *(path.with_name(path.name + more) for more in BESIDE)]
        for path in away:
            if path.is_dir() and not path.is_symlink():
                if not _deleted(path):
                    raise OSError("%s could not be taken away" % path)
            else:
                _patiently(lambda: path.unlink(missing_ok=True))
        given, gone = kit.parent / "godot-game", set(away)
        for path in sorted((given / "Assets/Game").rglob("*")):
            its = copy.game / path.relative_to(given)
            if path.is_file() and its not in gone:
                its.parent.mkdir(parents=True, exist_ok=True)
                _patiently(lambda: shutil.copy2(path, its))
        shutil.copytree(kit / "Assets", copy.game / "Assets", dirs_exist_ok=True, copy_function=lambda a, b: _patiently(lambda: shutil.copy2(a, b)))
        if (copy.game / new_game.godot_run.PROJECT).is_file():
            new_game.give_art(copy.game, given)
            _give_talk(copy.game, given)
            letters.give_line(copy.game)
    except (OSError, shutil.Error, SystemExit) as e:
        raise Stop("%s got no copy: what a sketch begins with could not be laid over it. %s" % (copy.ticket, e))
    _all_taken(copy)
    git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=commit_text([LAID], copy.ticket, "system"))
    return commit_of(copy.folder, "HEAD")


def lay_what_all_have(place, copy):
    """Put into a new copy what every new game has (tools/older.py), say in its ticket what is left to do, and save that. Returns the commit."""
    import older
    import photos
    asked = not older.is_pong(copy.game)
    try:
        told, worn = older.lay(copy.game), photos.for_ticket(copy.game, as_typed(copy.game))
        if not letters_of(place, copy) and not any(told.values()) and not worn:
            return None
        whose = lambda name: "qa" if _by_name(place, place.prefix + name, "builder") else "builder"  # noqa: E731
        file = copy.game / "tickets" / (copy.ticket + ".md")
        text = ticket_tool.fill_section(records.read_text(file), "Evidence", [*older.for_ticket(told, asked, whose, commit_of(copy.folder, "HEAD")), *worn])
        records.write_atomic(file, text.encode("utf-8"))
    except OSError as e:
        raise Stop("%s got no copy: what every new game has could not be laid into it. %s" % (copy.ticket, e))
    _all_taken(copy)
    git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=commit_text([GIVEN], copy.ticket, "system"))
    return commit_of(copy.folder, "HEAD")


def lay_grown(place, sketch, copy):
    """Put into a new copy the game as its sketch was (tools/grow.py), say so in its ticket, and save that. Returns (the commit, what it says). It is
    a help and no condition: when something in it goes wrong, the copy is there without it, and the ticket says what is missing and where it lies."""
    import grow
    import sketch as sketch_tool
    name, its, file = grow.called(place.slug), copy_for(place, sketch["ticket"]), copy.game / "tickets" / (copy.ticket + ".md")
    try:
        tip, deep = commit_of(its.folder, "HEAD"), place.prefix + "Assets"
        begun = git(its.folder, "log", "--format=%H", "-1", "--fixed-strings", "--grep=" + LAID, tip).out.strip()
        if not begun:
            raise OSError("nobody can say what its builder has made")
        given = {in_game(place, path): (its.folder / path).read_bytes() for path in files_of(its.folder, tip, deep) if (its.folder / path).is_file()}
        changed = {in_game(place, change.path) for change in between(its.folder, begun, tip)}
        found = sketch_tool.numbers(its.game)
        came, own, left, other = grow.lay(copy.game, name, given, changed, lambda path: (git(
            its.folder, "show", "%s:%s" % (begun, place.prefix + path), fine=None).out or "").encode("utf-8", "surrogateescape"), found)
        numbers = b"new Numbers(" in (copy.game / ("Assets/Sim/%sGame.cs" % name)).read_bytes()
        try:
            wrong = grow.record(copy.game)
        except Exception as e:  # noqa: BLE001  (what it has laid in is there all the same)
            wrong = ["it could not be tried: %s" % _why(e)]
        what, lines = GROWN, grow.for_ticket(name, sketch["ticket"], came, own, wrong, numbers, found, left, other)
    except Exception as e:  # noqa: BLE001  (whatever it is, the first piece of the game can be begun)
        git(copy.folder, "reset", "-q", "--hard")
        git(copy.folder, "clean", "-q", "-f", "-d", "-x")
        what, lines = NOT_GROWN, grow.not_laid(sketch["ticket"], seen_from_studio(its.game), _why(e))
    records.write_atomic(file, ticket_tool.fill_section(records.read_text(file), "Evidence", lines).encode("utf-8"))
    _all_taken(copy)
    git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=commit_text([what], copy.ticket, "system"))
    return commit_of(copy.folder, "HEAD"), what


def _why(e):
    return records.one_line("%s: %s" % (type(e).__name__, e))[:300]


def lay_later(place, copy):
    """Put the numbers into a copy that the person has found in the sketch since it was made (grow.later), and save that. Returns what to say."""
    import grow
    path, found = grow.later(place.game, copy.ticket, copy.game)
    if not found:
        return ""
    said = "The person has found these numbers in the sketch since then, and they stand in the rules now: %s." % grow.each_number(found)
    records.write_atomic(path, grow.begun_with(path.read_bytes(), found)[0])
    wrong = [line for line in grow.record(copy.game) if not line.startswith(("red: ", "and "))]  # what is red is for the tests to follow
    file = copy.game / "tickets" / (copy.ticket + ".md")
    records.write_atomic(file, ticket_tool.fill_section(records.read_text(file), "Evidence", [said, *("- Then %s" % line for line in wrong)]).encode("utf-8"))
    _all_taken(copy)
    git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=commit_text([LATER], copy.ticket, "system"))
    fc.emit("ticket.saved", "%s: %s" % (copy.ticket, LATER), project=place.slug, ticket=copy.ticket, control="C12", data={
        "commit": commit_of(copy.folder, "HEAD"), "role": "system", "files": [], "count": 2, "message": LATER})
    return said


def lay_style(place, copy):
    """Dress the copy of a sketch in the style that the person has taken, or else in the one that the studio suggests (drafts.dress), and save these files
    alone, for its builder may be at work on all others. Returns the commit, when there is one."""
    import drafts
    import letters
    import photos
    import styles
    try:
        drafts.dress(place.game, copy.game)
    except OSError as e:
        raise Stop("%s could not be drawn in the style of the game: %s" % (copy.ticket, e))
    paths = [place.prefix + path for path in (styles.STYLE, letters.FONT, letters.LICENCE, letters.ORIGINS) if (copy.game / path).is_file()]
    if (copy.game / photos.IN_A_GAME).is_dir():
        paths += [place.prefix + path.relative_to(copy.game).as_posix() for path in photos.files_in(copy.game) if path.is_file()]
    if not paths or not git(copy.folder, "status", "--porcelain", "--", *paths).out.strip():
        return None
    git(copy.folder, "add", "--sparse", "--", *paths)
    git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", "--", *paths, given=commit_text([DRESS], copy.ticket, "system"))
    return commit_of(copy.folder, "HEAD")


def dress(game_dir):
    """Dress every sketch of a game that is there or is being made as `lay_style` does: at the person's click, and when the builder asks for the picture.
    Returns what is new, as sentences. Where git is in the way the sketch is dressed all the same, and its builder saves it with the rest."""
    import drafts
    import sketch
    told = []
    for its in (sketch.making(game_dir), sketch.of(game_dir)):
        copy = its and sketch.copy_of(game_dir, its["ticket"])
        if copy:
            told += drafts.dress(game_dir, copy)
            with contextlib.suppress(Stop):
                place = find_place(game_dir)
                lay_style(place, copy_for(place, its["ticket"]))
    return told


def letters_of(place, copy):
    """Put the letters of the picture and the style that the person has chosen into a copy (tools/letters.py). Returns whether that was anything new."""
    import drafts
    import letters
    import styles
    name = drafts.font_of(drafts.chosen(place.game), styles.chosen(place.game))
    return bool(name) and letters.lay(copy.game, name)


def lay_letters(place, copy):
    """The same for the copy of any piece of the game, and save that. Returns the commit, when there is one."""
    try:
        if not letters_of(place, copy):
            return None
    except OSError as e:
        raise Stop("%s got no copy: the letters of the chosen picture could not be laid into it. %s" % (copy.ticket, e))
    _all_taken(copy)
    git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=commit_text([LETTERS], copy.ticket, "system"))
    return commit_of(copy.folder, "HEAD")


def _handed_over(place, tid, after, head):
    """The newest save of the ticket `after`, for the copy of `tid` to begin at. Else Stop: its tests have to be there, for the next ones go on
    from them. What its builder has not saved yet stays out."""
    stage, otherwise = stage_of(place, after), "%s gets no copy from %s" % (tid, after)
    if stage not in ("building", *MAY_LAND):
        raise Stop("%s: that one is in stage %s, so nothing of it can be gone on from. %s" % (
            otherwise, stage, "It is in the game, so this will do:  " + command(place, "create", tid) if stage == "done" else
            "When %s makes sense without it, this will do:  %s" % (tid, command(place, "create", tid)) if stage == "blocked" else
            "Wait until its tests are saved."))
    line = [after, *waits_for(place, after)]
    if len(line) >= LINE:
        raise Stop("%s: %s stand in one line already, and it ends there. When %s has landed, this will do." % (otherwise, ", ".join(line[::-1]), line[-1]))
    copy = open_copy(place, after) if stage == "building" else settled_copy(place, after, otherwise)
    first = commit_of(copy.folder, "HEAD")
    if stage == "building" and not has_tests(place, copy, first, head):
        raise Stop("%s: that one is in stage building, and qa has saved no tests for it yet. Wait for them, or until it is handed over." % otherwise)
    if merged_or_stop(place, first, head, otherwise)[1]:
        raise Stop("%s: that one and %s changed the same lines, and that is solved there first:  %s" % (
            otherwise, place.branch, command(place, "update", after)))
    return first


def _room_for(place, tid, stage, after):
    """Stop when as many pieces of the game are in work already as go on at once: each has agents and a Godot of its own, on somebody's computer."""
    import older
    if stage in ("building", *MAY_LAND) or read_ticket(place, tid)[0].get("kind") in older.NO_PIECE:
        return
    begun = []
    for path in sorted((place.game / "tickets").glob("T-*.md")):
        its = read_ticket(place, path.stem)[0] if path.stem != tid and re.fullmatch("T-[0-9]+", path.stem) else {}
        if its.get("kind") not in older.NO_PIECE and (its.get("stage") in ("building", *MAY_LAND) or its.get("stage") == "ready" and copy_for(place, path.stem).folder.is_dir()):
            begun.append(path.stem)
    if len(begun) >= LINE:
        raise Stop("%s gets no copy yet: %s are in work, and no more than three pieces go on at the same time, for each has agents and a Godot of its own on "
                   "this computer. When one of them has landed, this will do:  %s" % (
                       tid, ", ".join(begun), command(place, "create", tid, " --after " + after if after else "")))


def create(place, tid, from_main=False, after=None):
    refused = fc.guards_seen()
    if refused:
        raise Blocked("C12", "%s gets no copy: %s." % (tid, refused.rstrip(".")))
    stage = stage_of(place, tid)
    if stage not in MAY_HAVE_A_COPY:
        raise Blocked("C1", "%s gets no copy: it is in stage %s. %s:  python tools/ticket.py move --project-dir %s %s ready" % (
            tid, stage, "A ticket gets one when it is ready" if stage != "done" else "When there is more to do for it", place.shown, tid))
    copy = copy_for(place, tid)
    with one_at_a_time(place, "studio-copies", 60, "%s got no copy: another command is making or removing one." % tid):
        cut = _never_whole(place, copy)
        other = _of_an_older_sketch(place, copy)
        if copy.folder.is_dir() and any(copy.folder.iterdir()):
            open_copy(place, tid)  # says what is wrong when it is not in order
            there, tip = "%s has its copy already: %s" % (tid, as_typed(copy.game)), commit_of(copy.folder, "HEAD")
            saved = never_here(place, copy, tip) if from_main and place.role == "human" else None
            if saved and not _here(place, saved):  # else it can come, and carry.py settle can leave it out
                _given_up(place, copy, saved)
                print("%s\nIt goes on as it is, without what was saved on another computer." % there)
                return 0
            not_behind(place, copy, tip, there)
            raise Stop(there)
        left, head = not_committed(place), commit_of(place.top, "HEAD")
        said = git(place.top, "ls-tree", "-r", "-z", "--full-tree", head, *(["--", place.prefix] if place.prefix else []))
        paths = {entry.split("\t", 1)[1]: entry.split(" ")[0] for entry in said.out.split("\0") if entry}
        inner = [path.rstrip("/") for path in list(left) + list(paths) if path.endswith("/") or paths.get(path) == "160000"]
        if inner:
            raise Stop("%s gets no copy: these folders of the game are git repositories of their own, so git keeps none of their files, and "
                       "every copy and every check would lack them.\n%s\nIn each of them the folder .git has to go, and then what is left "
                       "has to be committed. The conversation with the person does that." % (tid, some(dict.fromkeys(inner))))
        if left:
            found = [(_in_words(state), place.top, path, path if is_ticket(place, path) else
                      place.prefix + in_game(place, path).split("/")[0]) for path, state in left.items()]
            raise Stop("%s gets no copy: a copy is made from the last commit, and that does not have these files as they are now.\n%s"
                       "\nNobody commits what they do not know, for no hook sees what a program does that a builder starts.\n%s"
                       % (tid, some("%-8s %s" % (word, path) for word, _, path, _ in found), to_look_at(place, found)))
        _drop(place, copy)  # what git still knows of a copy whose folder somebody has deleted
        old = commit_of(place.top, "refs/heads/" + copy.branch)
        if (place.common / "shallow").is_file() and (old or saved_elsewhere(place, copy, head)):  # as in the cloud
            raise Stop("%s gets no copy yet: work on it was saved before, and git has only the newest part of the history here, so it cannot "
                       "tell that work from what is in %s already. This brings the rest:  %s" % (tid, place.branch, carrying(place, "fetch")))
        own = own_commits(place, old, head) if old and not other else []
        if cut and all(one.says == "system" for one in own):
            own = []  # only the studio has laid something in, and nobody knows whether that was all of it
        saved = None if own or other else saved_elsewhere(place, copy, head)
        if saved and not (from_main and place.role == "human"):
            last = str(data_of(saved).get("commit"))
            here = _ID.fullmatch(last) and commit_of(place.top, last) and not commit_of(place.top, "refs/remotes/origin/" + copy.branch)
            way = ("git still has it. This gives it its branch back, and then create goes on from it:  git -C %s branch %s%s %s\n" % (
                as_typed(place.top), "-f " if old else "", copy.branch, last) if here else "This brings it here, and then create goes on from it:  %s\n"
                "When it does not come, it has to be sent from that computer first (%s). " % (carrying(place, "fetch"), carrying(place, "push")))
            raise Stop('%s gets no copy: work on it was saved%s, and no branch here has it. The last save is of %s UTC, by %s: "%s" (%s)\n%sOnly '
                       "the person can say that this work is gone, or not wanted any more. Then:  %s" % (
                           tid, "" if here else " on another computer", str(saved.get("ts"))[:16].replace("T", " "), saved.get("actor"),
                           data_of(saved).get("message", ""), last[:7], way, command(place, "create", tid, " --from-main")))
        import grow  # here, as the next one: they need the requests, and those need this module
        import older
        fields = read_ticket(place, tid)[0]
        given, grown = older.comes_with(place.game, fields), grow.comes_from(place.game, fields)
        if given and after:
            raise Stop("%s gets no copy from %s: what every new game has is laid into the whole game. Wait until %s has landed, and then:  %s" % (
                tid, after, after, command(place, "create", tid)))
        start = _handed_over(place, tid, after, head) if after and not own else head
        _room_for(place, tid, stage, after)
        on = {"after": after} if after and not own else {}
        lay = [(lay_sketch, LAID), (functools.partial(lay_style, place), DRESS)] if is_sketch(place, tid) else [(functools.partial(lay_what_all_have, place), GIVEN)] * bool(given) + [
            (functools.partial(lay_grown, place, grown), GROWN)] * bool(grown) + [
            (functools.partial(lay_letters, place), LETTERS)] * (fields.get("kind") not in older.NO_PIECE)
        laid = _make(place, copy, start, old, bool(own), lay)
    if saved:
        _given_up(place, copy, saved)
    event = note(place, tid, "ticket.copied", "its copy is made", commit=begun_at(place, old, head) if own else start,
                 branch=copy.branch, onto=place.branch, path=seen_from_studio(copy.game), goes_on=bool(own), **on)
    ticket_tool._say_when_unlogged(event, "The copy of " + tid, "made")
    since = start
    for commit, what in laid:
        fc.emit("ticket.saved", "%s: %s" % (tid, what), project=place.slug, ticket=tid, control="C12", data={
            "commit": commit, "role": "system", "files": [], "count": len(between(copy.folder, since, commit)), "message": what})
        since = commit
    if own:
        print("%s has a copy again. Its branch was still there with work that has not landed, and it goes on from that:\n%s"
              % (tid, named(own)))
    elif start != head:
        bring_in(place, copy, head, start)  # its own ticket may be newer there
        print("%s has a copy of the game now, made from %s at %s, which has not landed. It lands after that one. Its tests can be written now. When "
              "%s is handed over, and before the code is written:  %s" % (tid, after, start[:7], after, command(place, "update", tid)))
    else:
        print("%s has a copy of the game now, made from %s at %s." % (tid, place.branch, head[:7]))
    if GIVEN in dict(map(reversed, laid)):
        print("What every new game has is laid into it and saved. Its ticket says there, under Evidence, what is left to do and for whom.")
    if NOT_GROWN in dict(map(reversed, laid)):
        print("WARNING: the copy is there, and the sketch %s is not laid into it. Its ticket says under Evidence why, and where the sketch lies."
              % grown["ticket"])
    elif grown and laid:
        print("The game as its sketch %s was is laid into it and saved, under its own names. Its ticket says there, under Evidence, what is where%s" % (
            grown["ticket"], "." if not any("At the beginning" in line for line in records.read_text(copy.game / "tickets" / (tid + ".md")).splitlines()) else
            ", and what was not as it should be."))
    print("The game in the copy:  %s" % as_typed(copy.game))
    longest = max(len(str(copy.folder / path)) for path in (*paths, place.prefix + BUILT))
    if LONG_PATHS and longest > LONGEST:
        print("WARNING: a path in it can get %d characters, for .NET writes there too. Many programs on Windows, Godot too, open no file with more than "
              "about 260. Move the studio to a folder with a shorter path, such as C:/grove." % longest)
    if stage == "ready":
        print("Next:  python tools/ticket.py move --project-dir %s %s building" % (place.shown, tid))
    print("What is written in the copy is saved with:  %s" % command(place, "save", tid, ' -m "what changed"'))
    return 0


def _never_whole(place, copy):
    """Take away a copy whose making was cut off, and say whether there was one. It looks like a whole one, so somebody may have worked in it: that
    is kept aside."""
    if not being_made(place, copy).exists():
        return False
    if copy.folder.is_dir() and any(copy.folder.iterdir()):
        known_to_git(place, copy)
        written = [path for path, state in changes(copy.folder).items() if "D" not in state] + left_out(place, copy)
        kept = _some_aside(copy.folder, written, "%s: written in a copy that was never whole" % copy.ticket)
        if kept:
            print("NOTE the making of this copy was cut off, so it is made anew. " + told_aside(place, "What was written in it", kept))
    _drop(place, copy)
    return True


def _of_an_older_sketch(place, copy):
    """Take away the copy of a ticket that nobody builds yet, when its game grew out of a sketch and there is a newer one: that is another game.
    What was written in it, its tests, is kept aside. Says whether that was so."""
    import grow
    another = grow.from_another(place.game, copy.ticket, copy.game) if stage_of(place, copy.ticket) == "ready" else None
    if another:
        open_copy(place, copy.ticket)
        kept = kept_aside(place, copy, "It grew out of %s, which is not the newest sketch" % another[0], left_out(place, copy))
        print("NOTE the copy of %s grew out of the sketch %s, and %s is newer, so it is made anew. %s" % (
            copy.ticket, *another, told_aside(place, "What was written in it, its tests too,", kept)))
        _drop(place, copy)
    return bool(another)


def _make(place, copy, head, old, go_on, lay=()):
    """Make the copy, on its old branch as it is (go_on) or on one that begins at `head`. When it fails nothing is left. lay: [(what puts into
    a new one what it begins with (lay_sketch, lay_what_all_have, lay_grown, lay_letters) and saves that, if there is anything, its name)].
    Returns [(this commit, its name)].

    A part of a repository has .gitattributes of the whole beside it, for it says how the event log is merged. As long as the
    making has not ended a file says so (`being_made`): a computer that goes off leaves a half behind that looks like a copy.
    """
    how = [copy.folder, copy.branch] if go_on else ["-B", copy.branch, copy.folder, head]
    being_made(place, copy).write_bytes(b"")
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
        laid = [commit if isinstance(commit, tuple) else (commit, what) for put, what in lay for commit in [not go_on and put(copy)] if commit]
    except BaseException:
        with contextlib.suppress(Stop):
            _drop(place, copy)
            if old is None:
                git(place.top, "branch", "-q", "-D", copy.branch, fine=None)
        raise
    being_made(place, copy).unlink()
    return laid


def copy_of_sketch(place, tid):
    """Make the copy of a sketch that was made on another computer, on its branch as that came. Returns it, or None when it is there already.
    The log does not hear of it: nobody has gone on with the sketch, and where its copy was taken away it stays gone."""
    copy = copy_for(place, tid)
    with one_at_a_time(place, "studio-copies", 60, "%s got no copy: another command is making or removing one." % tid):
        _never_whole(place, copy)
        if copy.folder.is_dir() and any(copy.folder.iterdir()):
            return None
        _drop(place, copy)
        _make(place, copy, None, commit_of(place.top, "refs/heads/" + copy.branch), True)
    return copy


# --------------------------------------------------------------------------- save
def commit_text(messages, tid, role):
    """The message of a commit: what was given, and as its last lines the ticket and the role."""
    text = "\n\n".join(m.replace("\r\n", "\n").replace("\r", "\n").strip() for m in messages)
    text = text.encode("utf-8", "backslashreplace").decode("utf-8").strip()  # a command line may hold half a character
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
    for path, state in changes(copy.folder).items():  # one that is gone may still be found, through a link that stands there now
        then = text_in(copy.folder, base, path) if is_ticket(place, path) and "D" not in state else None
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
    git(copy.folder, "add", "-A", "--sparse", index=index)
    if more:
        git(copy.folder, "add", "-f", "--sparse", "--pathspec-from-file=-", "--pathspec-file-nul", index=index, given="\0".join(more))
    return git(copy.folder, "write-tree", index=index).out.strip()


def kept_aside(place, copy, what, more=()):
    """Keep all that is in a copy, and also `more` that .gitignore names, in a commit that is on no branch (_commit_aside), and say how to
    see it. The copy stays as it is, and so does git's own index. Returns the commit."""
    index = git_home(copy.folder) / "studio-aside"
    shutil.copy2(str(index.with_name("index")), str(index))  # with its time: git overlooks an edit from the second of a save in a newer index
    try:
        commit = _commit_aside(copy.folder, _all_taken(copy, index, more), "%s: %s" % (copy.ticket, what))
    finally:
        index.unlink()
    print(told_aside(place, what, commit))
    return commit


def told_aside(place, what, commit):
    return "%s is kept for some weeks:  git -C %s show %s" % (what, as_typed(place.top), commit[:12])


def _commit_aside(folder, tree, what):
    """The id of a commit of this tree after HEAD that is on no branch. git throws such a one away after some weeks."""
    inner = [change.path for change in between(folder, "HEAD", tree) if change.mode == "160000"]
    if inner:
        raise Stop("git would keep no file of a folder that is a git repository of its own. Take it out of the copy, or delete the "
                   "folder .git in it:\n%s" % some(inner))
    return git(folder, "-c", "user.name=x", "-c", "user.email=x", "commit-tree", tree, "-p", "HEAD", "-F", "-", given=what + "\n").out.strip()


def _some_aside(folder, paths, what):
    """Keep these files as they stand in a folder in such a commit, with all others as HEAD has them. Returns its id, or None when HEAD has
    these as they are too."""
    index = git_home(folder) / "studio-aside"
    there = [path for path in paths if os.path.lexists(str(Path(folder) / path))]
    try:
        git(folder, "read-tree", "HEAD", index=index)
        if there:  # without a name `git add -A` would take everything
            git(folder, "add", "-A", "-f", "--sparse", "--pathspec-from-file=-", "--pathspec-file-nul", index=index, given="\0".join(there))
        tree = git(folder, "write-tree", index=index).out.strip()
    finally:
        index.unlink(missing_ok=True)
    return None if tree == tree_of(folder, "HEAD") else _commit_aside(folder, tree, what)


def _put_back(place, copy, base, refused):
    """Make each of these files again what it is in `base`. The new ones go first: a folder may stand where a file was."""
    new = [change.path for _, change, _ in refused if change.letter == "A"]
    old = [change.path for _, change, _ in refused if change.letter != "A"]
    listed = ("--pathspec-from-file=-", "--pathspec-file-nul")
    if new:
        git(copy.folder, "rm", "-q", "-f", "--sparse", *listed, given="".join(path + "\0" for path in new))
    if old:
        git(copy.folder, "checkout", "-q", "--ignore-skip-worktree-bits", *listed, base, given="".join(path + "\0" for path in old))
    if place.prefix:
        git(copy.folder, "sparse-checkout", "reapply", fine=None)  # files outside the game go out of the copy again


def solver(place, copy, tree, path):
    """Who may make one text of a file in which both sides changed the same lines: the builder, else qa, else the person."""
    both = Change("M", path, "100644", "")
    return next((role for role in ("builder", "qa") if not _judge(place, copy, role, "HEAD", tree, both)), "the person")


def _way_out(refused, role, solvers):
    """What somebody can do whose files were refused. solvers: who may solve those of them that both sides changed."""
    if solvers:
        who = "the person" if "the person" in solvers else "qa"
        return ("The ticket and the main branch changed the same lines in one of them, and only %s may solve that. Stop and "
                "say so: %s solves it, and saves all of it." % (who, who))
    more = "If they changed by accident, the same command with --put-back makes them what they were and saves the rest."
    if role == "builder" and {control for control, _, _ in refused} & {"C3", "C5"}:
        return "If qa wrote them, qa saves them first. %s If a test or the spec is wrong, stop and say so." % more
    return more


_FOR_THE_BUILDERS = " So it counts as the builder's. When verify stops at it, that says what to do."


def no_other_text(place, tree, tickets, otherwise):
    """Raise Stop, beginning with `otherwise`, when one of these tickets is no text in a commit or a tree. After the landing no tool could move it."""
    broken = [path for path in tickets if _NO_TEXT.search(text_in(place.top, tree, path) or "")]
    if broken:
        raise Stop("%s: this ticket is not UTF-8 text any more, and the studio could not read it.\n%s\nIn PowerShell > and >> write such a file. "
                   "Take out what was added, and write it in another way." % (otherwise, some(in_game(place, path) for path in broken)))


def beside(place, tid):
    """Who is at work in the copy of a ticket at the same moment as the one who asks: "qa" beside the builder and "builder" beside qa, else "". By the
    trace that the hooks write (tools/studio_view.py `at_work`): nobody has to say it, and where no hook runs it is nobody."""
    other = BOTH.get(place.role)
    try:
        import studio_view  # here: it reads the whole log, and needs this file
        there = studio_view.at_work() if other else ()
    except Exception:  # noqa: BLE001  (then a save is what it always was: all that is there, or refused)
        there = ()
    return other if any((one["role"], one["project"], one["ticket"]) == (other, place.slug, tid) for one in there) else ""


def _whose(place, path):
    """Who of the two saves a file: qa all that the builder may not write, and what Godot writes beside a script or a picture goes with that."""
    name, kind = os.path.splitext(path)
    return "qa" if _kind(place, name if kind.lower() in BESIDE else path) == "guarded" else "builder"


def _by_qa(copy):
    """(path) -> whether a call of qa's has written a file of the copy, and whether the file is as it was then: a program that the builder started can
    have changed it since. One that is gone qa has taken away itself."""
    import running
    import studio_view
    wrote = studio_view.written(copy.folder.name, "qa")

    def said(path):
        when, file = wrote(path), copy.folder / path
        if not when or not os.path.lexists(str(file)):
            return bool(when), bool(when)
        return True, time.time() - os.lstat(str(file)).st_mtime > running.age(when) - 2  # some disks count in steps of 2 seconds
    return said


def _shared_out(place, copy, paths):
    """([those of these files that go into a save of this role], [those that the other one saves, who is at work in the copy too], [the tests that qa
    may not have changed]). A test is qa's when a call of its own has written it. Any other the builder's own program has changed, and then the
    builder's save is refused as ever (C5). qa's takes none of them in before qa has looked at it."""
    both, mine, others, strange, by_qa = ticket_file(place, copy.ticket), [], [], [], _by_qa(copy)
    for path in paths:
        if path == both or _whose(place, path) == "builder" or path.endswith(BESIDE):  # what Godot writes beside a test says nothing
            ours = path == both or _whose(place, path) == place.role
        else:
            wrote, as_then = by_qa(path)
            ours = place.role == "qa" or not wrote
            if place.role == "qa" and not as_then:
                strange.append(path)
        (mine if ours else others).append(path)
    return mine, others, strange


def _taken(copy, mine):
    """Take these files alone into git's index, as they lie in the copy, and no half of one that somebody else is just writing. Returns the tree."""
    git(copy.folder, "reset", "-q")  # what a command that was cut off has left in the index is not in this save
    if mine:  # without a name `git add -A` would take everything
        git(copy.folder, "add", "-A", "--sparse", "--pathspec-from-file=-", "--pathspec-file-nul", given="\0".join(mine))
    return git(copy.folder, "write-tree").out.strip()


def came_meanwhile(place, tid):
    """([what qa has saved in a copy since the builder saved there last], [what was said against the ticket since]), a line for each."""
    saved, said, begun = [], [], False
    for event, later in looks(kept_events(place), tid):
        data = data_of(event)
        if not begun and event.get("actor") != "builder":
            continue
        if (event.get("type"), event.get("actor")) == ("ticket.saved", "builder"):
            saved, said, begun = [], [], True
        elif (event.get("type"), event.get("actor")) == ("ticket.saved", "qa"):
            saved.append('%s "%s": %s' % (str(data.get("commit"))[:7], str(data.get("message"))[:80], ", ".join(map(str, data.get("files") or ()))[:200]))
        elif is_no(event):
            said.append(_words_of(event, later))
    return saved, said


def _words_of(event, later=False):
    """Who has said no, and the words: those that the builder is to go by, else the line itself. What is small is mended after the first look, and waits after a later one."""
    found, small = str(data_of(event).get("findings") or ""), "" if later else " ".join(points_in(data_of(event).get("small")))
    return "%s: %s" % (_the(event.get("actor")), records.one_line(" ".join(filter(None, [found, small])) or str(event.get("summary"))))


def not_heard(project_dir, tid):
    """Why a builder cannot hand a ticket over yet, or None: since it has saved there last, qa has saved a test or somebody has found something, so
    nobody has run the checks on that. Else the ticket comes back for it, and that takes a whole round more."""
    try:
        saved, said = came_meanwhile(find_place(project_dir), tid)
    except (Stop, OSError):
        return None  # the move itself says what is wrong
    return "since you saved last, this has come:\n%s\n%s, save, and hand it over then." % (
        some([*("saved by qa: " + one for one in saved), *said]), "Mend what it asks for, run the checks once more, put their output into the Evidence" if saved else
        "Mend it, run the checks once more and put their output into the Evidence. Is it mended already, say there by what") if saved or said else None


def _read_up_to(place, tid, tip):
    """The newest commit of a ticket that a reviewer's verdict names and that its branch holds, or None when no reviewer has given one yet."""
    read = None
    for event in kept_events(place):
        if event.get("ticket") == tid and event.get("actor") == "reviewer" and str(event.get("summary")).startswith("review verdict"):
            one = str(data_of(event).get("commit"))
            one = commit_of(place.top, one) if re.fullmatch("[0-9a-f]{7,64}", one) else None
            read = one if one and tip and holds(place.top, tip, one) and (not read or holds(place.top, one, read)) else read
    return read


def points(place, tid):
    """What was said against a ticket when it was looked at last, and what has changed in it since: for whoever mends it, and for whoever looks again. A
    reviewer begins where one has given a verdict last: qa's no can come before there is any, and then nobody has read what was handed over."""
    looked, newest, handed, said, older, still, events = "", "", "", [], [], "", kept_events(place)
    for event, later in looks(events, tid):
        data = data_of(event)
        if event.get("type") == "ticket.copied" and not data.get("goes_on"):
            looked, newest, handed, said, older, still = "", "", "", [], [], ""
        elif event.get("type") == "ticket.saved":
            newest = str(data.get("commit"))
        elif event.get("type") == "ticket.moved" and data.get("to") == "review":
            handed = newest
        elif is_no(event):
            if looked != handed:  # what the other one has said before that it has not looked at again yet
                looked, said, older, still = handed, [], [one for one in older + said if not one.startswith(_the(event.get("actor")) + ": ")], ""
            said.append(_words_of(event, later))
            still = str(data.get("open") or "") if event.get("actor") == "qa" else still
        elif event.get("type") == "ticket.verified" or event.get("actor") == "reviewer" and str(event.get("summary")).startswith("review verdict"):
            older = [one for one in older if not one.startswith(_the(event.get("actor")) + ": ")]
    copy, main = copy_for(place, tid), main_tip(place)
    tip = commit_of(place.top, "refs/heads/" + copy.branch)
    if not said:
        print("Nobody has said no to %s since its copy was made, so whoever looks at it reads all of it." % tid)
        return 0
    print("%s was sent back%s. What was said against it, word for word:\n%s" % (tid, ", as it was saved in %s" % looked[:7] if looked else "", "\n".join(
        "%d. %s" % (n, one) for n, one in enumerate(said, 1))))
    if older and place.role != "builder":  # whoever builds has mended it, or it would not have been handed over again
        print("This was said before that, and who said it has not looked since whether it is mended:\n%s" % some(older))
    small, _ = left_over(events, tid)
    if small:
        print("These are noted, and come in a piece of their own when this one is in the game. Mend none of them here, and say none of them again:\n%s" % some(small))
    print("What qa had not looked at yet, so it does now: %s" % records.one_line(still) if still else
          "qa has not said how far it had come. Who looks for qa now looks at everything that its own no does not name." if not any(one.startswith("qa: ") for one in said) else
          "qa had looked at all the rest.")
    there, read = commit_of(place.top, looked) if re.fullmatch("[0-9a-f]{7,64}", looked) else None, _read_up_to(place, tid, tip)
    if place.role != "builder" and (not read or read != there):
        print("A reviewer has read it as it was saved in %s, so a reviewer looks at all that has changed since then." % read[:7] if read else
              "No verdict of a reviewer names a save of it yet, so a reviewer reads all of it.")
    if place.role == "reviewer":
        if not read:
            return 0
        there = read
    if not tip or not there or not holds(place.top, tip, there):
        print("What has changed since, nobody can say: read all of it.")
        return 0
    saved = saves(place)
    its = [one for one in own_commits(place, tip, main, there) if len(one.parents) < 2 and ticket_for(one, saved) == tid]
    paths = {change.path: role_for(one, saved) for one in its for change in between(place.top, one.parents[0], one.id)}
    if not paths:
        print("Nothing has changed since.")
        return 0
    print("Changed since, up to %s:\n%s" % (tip[:7], some("%s (%s)" % (in_game(place, path), _the(paths[path])) for path in sorted(paths))))
    print("To see it:  git %sdiff %s %s -- %s" % ("" if _same(place.top, fc.studio_root()) else "-C %s " % as_typed(place.top), there[:7], tip[:7], shlex.join(sorted(paths))))
    return 0


def _looked_through(place, tid, text):
    """What the tests of the rules that qa saves now ask of the builder, in words, or "". Raises Stop when something is wrong in them that no builder can mend: before
    there is a builder nobody can run them, so that came out an hour later. Once the ticket is handed over `verify` runs them all."""
    copy = copy_for(place, tid)
    if place.role != "qa" or not (copy.game / "SimTests" / "SimTests.csproj").is_file() or stage_of(place, tid) not in ("ready", "building") or (
            git_home(copy.folder) / "MERGE_HEAD").exists():
        return ""
    if not any(in_game(place, path).startswith("SimTests/") and path.endswith(".cs") for path in changes(copy.folder)):
        return ""
    import tests_first
    try:
        asks, wrong = tests_first.look(copy.game, godot=False, certain=True)
    except (tests_first.Problem, OSError, ValueError) as e:
        print("NOTE nobody has looked through the tests: %s" % records.one_line(str(e)))
        return ""
    if wrong and RIGHT not in text.lower():
        raise Stop("%s was not saved: this is wrong in its tests, and no builder can mend it:\n%s\nMend it, and save again. Only when it is right all the same, "
                   "say so in the message, with the words \"%s\"." % (tid, some(wrong), RIGHT))
    if wrong:
        print("NOTE you say that this is right all the same:\n%s" % some(wrong))
    return tests_first.in_words(asks)


def save(place, tid, messages, back=False):
    role = place.role
    text = commit_text(messages, tid, role)
    asks = _looked_through(place, tid, text)  # before the others have to wait for this one
    with one_at_a_time(place, "studio-saving", 60, "%s was not saved: another command is saving at this moment." % tid):
        copy, stage = open_copy(place, tid), stage_of(place, tid)
        if role == "builder" and stage in MAY_LAND:  # else a yes would take in what nobody has looked at
            raise Blocked("C12", "C12 worktree isolation (P4, P2): %s was not saved. It is in stage %s, and whoever looks at it there has "
                          "to find what was handed over. To go on building, take it back first:  python tools/ticket.py move "
                          "--project-dir %s %s building\nThen save. After that it is reviewed and looked at once more."
                          % (tid, stage, place.shown, tid))
        head, (merge, from_main, said) = commit_of(copy.folder, "HEAD"), _coming_in(place, copy)
        if merge and len((git_home(copy.folder) / "MERGE_HEAD").read_text(encoding="ascii").split()) > 1:
            raise Stop("%s was not saved: somebody has begun with git to bring more than two states together at once in its copy, and nobody could "
                       "say what that leaves out. This keeps all that is in the copy, says where, and takes it back:  %s" % (
                           tid, command(place, "update", tid, " --put-back")))
        by_hand = merge and said is None
        if by_hand and not from_main and role != "human":  # what comes with it would be there, and nobody has told that role
            raise Stop("%s was not saved: %s" % (tid, _by_no_command(place, tid)))
        if not merge:  # else it ends what was begun, and that may be what was made on another computer
            not_behind(place, copy, head, "%s was not saved" % tid, soon=True)
        base, both = merged(place, head, merge) if merge else (head, {})
        for name in _stage_lines_back(place, copy, base):
            print("The stage of a ticket is kept in the game's own folder, so the stage line of %s in the copy was put "
                  "back." % name)
        other, others, strange = beside(place, tid), [], []

        def taken():
            """The tree of what this save holds: all that is there, or beside somebody else what is of this role."""
            if not other or merge:
                return _all_taken(copy)
            mine, others[:], strange[:] = _shared_out(place, copy, changes(copy.folder))
            tree, its = _taken(copy, mine), ticket_file(place, tid)
            if its in mine and _judge(place, copy, role, base, tree, Change("M", its, "100644", "")):  # qa has changed more in it than the Evidence
                mine.remove(its)
                others.append(its)
                tree = _taken(copy, mine)
            return tree
        tree = taken()
        if other and merge:  # what comes in is saved as a whole
            new = [change.path for change in between(copy.folder, base, tree) if change.path not in both]
            _, waits, strange[:] = _shared_out(place, copy, new)
            if waits:
                raise Stop("%s was not saved: what was brought into its copy is saved as a whole, and %s is at work there too and has not saved these "
                           "yet:\n%s\nNothing was changed. Save again as soon as that one has ended." % (
                               tid, _the(other), some(in_game(place, path) for path in waits)))
        answers = " ".join(ANSWERS_FOR.findall(text))
        strange = [path for path in strange if in_game(place, path) not in re.split(r"[\s,;]+", answers)]
        if strange:  # a program of the builder's can have made them weaker, and then that would stand there as qa's own work
            where = as_typed(copy.folder)
            if not merge:  # with one, git would forget that it was begun
                git(copy.folder, "reset", "-q")
            raise Blocked("C5", "C5 test protection (P2): %s was not saved. The builder is at work in this copy too, and these tests have changed since a call of yours wrote "
                          "them last, or none ever did:\n%s\nSee what has changed (a new one you open):  git -C %s diff %s -- %s\nWhat is not yours you put back:  git -C %s checkout %s -- its name, "
                          "and a new one you delete. Is one right as it lies there, say so by its name, in a line of the message of its own:  -m \"looked at: %s\"" % (
                              tid, some(in_game(place, path) for path in strange), where, base[:12], typed(strange[:SHOWN]), where, base[:12],
                              " ".join(in_game(place, path) for path in strange[:SHOWN])), files=[in_game(place, path) for path in strange][:SHOWN])
        refused = judge(place, copy, role, base, tree, both)
        if refused and back and not any(change.path in both or change.mode == "160000" for _, change, _ in refused):
            before, ignored, theirs = tree, left_out(place, copy), {change.path for _, change, _ in refused}
            kept_aside(place, copy, "Everything as it was until now", ignored)
            _put_back(place, copy, base, refused)
            print("Put back, because role '%s' may not change them:\n%s" % (
                role, some(in_game(place, change.path) for _, change, _ in refused)))
            tree = taken()
            went = {change.path for change in between(copy.folder, before, tree)}.union(
                path for path in ignored if not os.path.lexists(str(copy.folder / path))) - theirs
            if went:
                print("These are out of the copy now, for they stood where one of them belongs, and are kept with the rest:\n%s" % some(
                    in_game(place, path) for path in sorted(went)))
            refused = judge(place, copy, role, base, tree, both)
        if refused:
            if not merge:  # with one, git would forget that it was begun
                git(copy.folder, "reset", "-q")
            raise Blocked(refused[0][0], "%s was not saved: role '%s' may not change %s.\n%s\n%s" % (
                tid, role, "this file" if len(refused) == 1 else "these files", told_off(place, refused),
                _way_out(refused, role, {solver(place, copy, tree, change.path) for _, change, _ in refused
                                         if change.path in both})),
                files=[in_game(place, change.path) for _, change, _ in refused][:SHOWN])
        no_other_text(place, tree, [change.path for change in between(copy.folder, base, tree) if is_ticket(place, change.path)],
                      "%s was not saved" % tid)
        more = [change.path for change in between(copy.folder, base, tree)] if merge else []  # carry.py settle can leave marks in these too
        marked = [path for path in dict.fromkeys([*both, *more]) if _MARKS.search(text_in(copy.folder, tree, path) or "")]
        if marked:
            raise Stop("%s was not saved: in these files the marks <<<<<<< and >>>>>>> still stand around places that both "
                       "sides changed.\n%s\nMake one text of the two, take the marks out, and save again."
                       % (tid, some(in_game(place, path) for path in marked)))
        if not merge and tree == tree_of(copy.folder, head):
            print("There is nothing %sto save: the copy of %s is as it was saved last (%s)%s." % (
                "of yours " if others else "", tid, head[:7], ", but for what is not yours" if others else ""))
            told_others(place, other, others)
            main = main_tip(place)
            last = [one for one in own_commits(place, head, main)[-1:] if role != "builder" and one.id not in saves(place)]
            if last and not is_plain_merge(place, last[0], main):  # save was cut off after its commit. Anybody can write a commit that says so
                print("WARNING: the event log has no line about that save." + _FOR_THE_BUILDERS)
            told_left_out(place, copy)
            return 0
        alone = "this computer", "the other computer"
        if from_main or tree != tree_of(copy.folder, head):  # else carry.py settle has taken the one as a whole
            alone = alone[::-1] if not from_main and tree == merged(place, merge, begun_at(place, head, main_tip(place)))[0] else ()
        git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=text, hooks=True)  # the person's own may look at new work
        commit = commit_of(copy.folder, "HEAD")
        sides = [head, merge] if merge else [head]  # git may leave out one that the other one holds
        if git(copy.folder, "rev-parse", commit + "^@").out.split() not in (
                sides, [one for one in sides if not any(one != other and holds(place.top, other, one) for other in sides)]):
            raise Stop("%s was saved as %s, but another program has done something with git in its copy at that moment, so nobody can say what "
                       "was changed.%s" % (tid, commit[:7], _FOR_THE_BUILDERS))
        by_hook = [in_game(place, change.path) for change in between(copy.folder, tree, commit)]
        if by_hook:
            print("NOTE a hook of git has changed these files while they were saved, and nobody has looked at that:\n%s" % some(by_hook))
        told = {}
        if role in JUDGES:
            told["lost"] = []
            try:
                lost = lost_saves(place, copy, main_tip(place), commit, {**saves(place), commit: {"actor": role}})
                told["lost"], lost = list(lost), [line for line in lost.values() if line]
                if lost:
                    print("NOTE %s: this was saved for it before, and what is saved now does not have it:\n%s\nWhen it is gone for a good "
                          "reason, the Evidence of the ticket has to say so. When that was not meant, look at it with git show and the id, "
                          "bring a file of it back with  git -C %s checkout, the id, -- and the file, and save once more."
                          % (tid, some(lost), as_typed(copy.folder)))
            except Stop as e:  # it is saved, and nothing may keep that out of the event log
                print("WARNING: nobody has looked whether an older save is missing in this one: %s" % e)
    meanwhile, against = came_meanwhile(place, tid) if role == "builder" else ([], [])
    there = {path for one in [commit, *sides] for path in files_at(copy.folder, one)}  # what lay beside a folder had yet another name in `base`
    files = [in_game(place, change.path) for change in answered_for(copy.folder, base, commit, both) if change.path in there]
    subject = text.split("\n")[0]
    many = "%d file%s" % (len(files), "" if len(files) == 1 else "s")
    lost = fc.not_written(note(
        place, tid, "ticket.saved", "%s saved %s: %s" % (role, many, subject), commit=commit,
        role=role, files=files[:2 * SHOWN], count=len(files), message=subject, **told, **({"beside": other} if others else {})))
    print("Saved for %s as %s, %s" % (
        role, commit[:7], "what was made on %s alone. These files are not as %s had them, or not there:\n%s" % (*alone, some(files))
        if alone and files else many + ":\n" + some(files) if files else "%s and nothing else." % (
            "%s as it is now" % place.branch if from_main else "what was made on both computers")))
    answers = [change for _, change, _ in judge(place, copy, "builder", base, commit, both) if change.path in there] if (
        role != "builder" and not alone) else []
    if answers:  # what a builder's program left in the copy would come in under another name
        which = some(in_game(place, change.path) for change in answers)
        print("The builder may not change %s, so %s answers for them now%s\nIf you did not write one of them, somebody left "
              "it there. Make it what it was, and save again. A new one you delete."
              % (("these files", role, ".") if len(answers) == len(files) else ("some of these files", role, ":\n" + which)))
        was = [change.path for change in answers if change.letter != "A" and change.path not in both]
        if was:
            print("Any other, by its name:  git -C %s checkout %s -- %s" % (as_typed(copy.folder), base, typed(was[:SHOWN])))
    if by_hand and both:
        print("NOTE somebody had begun with git to bring %s in here. Both sides had changed the same lines in these files, and what is saved now "
              "decides about that:\n%s" % (place.branch if from_main else "another state", some(in_game(place, path) for path in both)))
    if lost:
        print("WARNING: the event log has no line about this save: %s.%s" % (lost, "" if role == "builder" else _FOR_THE_BUILDERS))
    told_others(place, other, others)
    if meanwhile:
        print("NOTE qa has saved here since you saved last, so run the tests once more. What it says stands in the Evidence of the ticket:\n%s" % some(meanwhile))
    if against:
        print("NOTE this was said against the ticket since you saved last. What of it you have not mended yet comes next:\n%s" % some(against))
    if asks:
        print("The tests ask this of the builder:\n" + asks)
    told_left_out(place, copy)
    return 0


def _the(role):
    return "the builder" if role == "builder" else role


def told_others(place, other, others):
    """Say what stays in the copy, for somebody else who is at work there saves it."""
    if others:
        print("Not in this save, and left as they are, for %s is at work in this copy too and saves them:\n%s" % (
            _the(other), some(in_game(place, path) for path in others)))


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
    if onto and onto != now:
        raise Stop("the copy of %s was made from the branch %s, and %s is on %s now. Go back there:  git -C %s switch %s\nOr let the "
                   "ticket land on %s:  git -C %s branch --set-upstream-to=%s %s" % (
                       copy.ticket, onto, place.top, now, top, as_typed(onto), now, top, as_typed(now), copy.branch))


def _by_godot(copy, path):
    """True for a file that nobody may write by hand, so that nobody could take git's marks out of it (C24)."""
    return protect_tests.decide(str(copy.folder / path), "human", str(copy.folder)) is not None


def to_solve(place, copy, tree, both, ours, theirs):
    """[(file, who solves it, what there is to know)] of the files in which both sides changed the same lines. ours, theirs: what each side
    is called, and its commit."""
    found = []
    for path in both:
        gone, more = [side for side, number in ((ours, "2"), (theirs, "3")) if number not in both[path]], ""
        name = path.rpartition("~")[0]
        if set(both[path]) == {"1"}:
            continue  # each has given it another name, and both of those are named too
        if gone and name and any(one != name for one in files_of(copy.folder, tree, name)):
            more = "%s has a folder where it was, so git has called it that. Give it or the folder another name" % gone[0][0]
        elif gone and marks_in(copy, tree, path):
            more = "%s calls it something else, so it stands here twice: make one text of the two, and delete the other file" % gone[0][0]
        elif gone:
            to = _moved_to(copy.folder, begun_at(place, ours[1], theirs[1]), gone[0][1], path)
            more = "%s, and it was changed on the other side: %s%s" % (
                "%s does not have it, but %s, which is like it" % (gone[0][0], in_game(place, to)) if to else
                "%s does not have it, or with another name" % gone[0][0],
                "keep it, or delete it when that change is made there too" if to else "keep it or delete it",
                "" if not _by_godot(copy, path) else ", with tools/godot_run.py sync when its script or picture is gone"
                if path.endswith(BESIDE) else ", with a script that tools/godot_run.py edit runs")
        elif _by_godot(copy, path):
            more = "Godot writes it. The version of %s is taken; make the change of %s again with tools/godot_run.py" % (theirs[0], ours[0])
        elif not marks_in(copy, tree, path):
            more = "it is no text, so nothing is marked. The version of %s is there; say which of the two it shall be" % ours[0]
        found.append((in_game(place, path), solver(place, copy, tree, path), more))
    return found


def _moved_to(folder, old, new, path):
    """The new file of a commit that git takes for this one of an older commit, moved, else ""."""
    words = git(folder, "diff-tree", "-r", "-M", "--diff-filter=R", "--name-status", "-z", old, new).out.split("\0")
    return next((to for was, to in zip(words[1::3], words[2::3]) if was == path), "")


def marks_in(copy, tree, path):
    """Whether git's marks stand in this file after a merge. In what only Godot writes none are left (left_to_godot)."""
    return not _by_godot(copy, path) and bool(_MARKS.search(text_in(copy.folder, tree, path) or ""))


def told_solvers(found):
    """A line for each. All of those are named in which no marks show that there is something to solve."""
    marked = ["%s  (%s)" % (path, who) for path, who, more in found if not more]
    return "\n".join(["  %s  (%s: %s)" % one for one in found if one[2]] + ([some(marked)] if marked else []))


def left_to_godot(copy, both):
    """Of the files with git's marks in them, make those that only Godot writes what they are on the second side, or on the first when that
    alone has them. One that each side calls otherwise is not there under its old name."""
    for path in both:
        if _by_godot(copy, path):
            version = both[path].get("3") or both[path].get("2")
            git(copy.folder, "rm", "-q", "-f", "--ignore-unmatch", "--", path)
            if version:
                git(copy.folder, "update-index", "--add", "--cacheinfo", version)
                git(copy.folder, "checkout-index", "-q", "-f", "--", path)


def told_marks(place, copy, tree, both, ours, theirs, *savers):
    """Who takes git's marks out of which files, and how, as text. savers: who else has to be the one that saves."""
    found = to_solve(place, copy, tree, both, ours, theirs)
    lines = ["%s and %s changed the same lines. Who solves it stands behind each file." % (ours[0][0].upper() + ours[0][1:], theirs[0]),
             told_solvers(found)]
    if any(marks_in(copy, tree, path) for path in both):
        lines.append("In the files the version of %s stands between <<<<<<< and =======, that of %s between ======= and >>>>>>>. Make one text "
                     "of the two so that both work, and take the marks out." % (ours[0], theirs[0]))
    lines.append("When all of it is solved, run the checks. Then:  %s" % command(place, "save", copy.ticket, ' -m "..."'))
    last = max([who for _, who, _ in found] + list(savers), key=("builder", "qa", "the person").index)
    stage = stage_of(place, copy.ticket)
    if last != "builder":
        lines.append("%s saves, after everything is solved: nobody else may save each of these files." % last if not savers else
                     "%s saves, after everything is solved: with that also goes what the builder may not take out." % last)
    elif stage in MAY_LAND:
        lines.append("In stage %s a builder saves nothing. When the builder solves it, this comes first:  python tools/ticket.py move --project-dir "
                     "%s %s building" % (stage, place.shown, copy.ticket))
    return "\n".join(lines + ["To take all of this back:  %s" % command(place, "update", copy.ticket, " --put-back")])


def room_for(place, copy, old, new, otherwise):
    """Raise Stop, beginning with `otherwise`, when git would write what comes into a copy over something that no commit has, such as a file
    that .gitignore names: that it does without a word."""
    found = in_a_new_place(copy.folder, old, between(copy.folder, old, new), changes(copy.folder))
    if found:
        raise Stop("%s, for a new file comes where one stands that no save holds:\n%s\nPut it somewhere else, and run this again." % (
            otherwise, some(in_game(place, path) + more for path, more in found.items())))


def merged_or_stop(place, ours, theirs, otherwise, at=None):
    """What `merged` gives. When the two cannot come together, Stop begins with `otherwise`."""
    try:
        return merged(place, ours, theirs, at)
    except Apart as e:
        raise Stop("%s: %s" % (otherwise, e)) from e


def bring_in(place, copy, main, tip, otherwise="", after="qa looks again.", name=""):
    """Merge the commit `main` into the ticket's branch, whose newest commit is `tip`, and into the copy. name: what it is called when it is not
    the main branch. Returns the newest commit of the branch. When both sides changed the same lines it raises Stop, and nothing has changed.
    otherwise, after: what it says then of what has not happened, and of what comes next."""
    if holds(place.top, tip, main):
        return tip
    otherwise = otherwise or copy.ticket + " has not landed, and nothing was changed"
    tree, both = merged_or_stop(place, tip, main, otherwise)
    if both:
        raise Stop("%s: the ticket and %s changed the same lines. Who solves it "
                   "stands behind each file.\n%s\nNext:  %s\nThat brings %s into the copy and marks these places in the "
                   "files. When they are solved and saved, %s"
                   % (otherwise, place.branch, told_solvers(to_solve(place, copy, tree, both, ("the ticket", tip), (place.branch, main))),
                      command(place, "update", copy.ticket), place.branch, after))
    room_for(place, copy, tip, tree, otherwise)
    stayed = both_stayed(place, tip, main)
    commit = git(copy.folder, "commit-tree", tree, "-p", tip, "-p", main, "-F", "-", given="Bring %s into %s\n\n%sStudio-Ticket: %s\n" % (
        name or place.branch, copy.branch, stayed and stayed + "\n\n", copy.ticket)).out.strip()
    forward(place, copy.folder, tip, commit, "%s could not be brought into the copy of %s" % (name or place.branch, copy.ticket))
    if stayed:
        print(stayed, flush=True)
    return commit


def bring_unsaved(place, copy, here, there, tree, both, said, otherwise):
    """Bring the commit `there` into a copy that is at `here`, for the next save to take in: `tree` is what comes into the files, and `both`
    those with git's marks in them (`merged`). `said` is said about it then, and again until it is saved."""
    room_for(place, copy, here, tree, otherwise)
    not_held(copy.folder, here, tree, otherwise)
    with one_at_a_time(place, "studio-saving", 60, "%s: another command is saving at this moment." % otherwise), \
            one_at_a_time(place, "studio-forward", 60, "%s: another command is writing files." % otherwise), \
            begun_there(copy.folder, old=here, new=there, tree=tree, merge=True):
        git(copy.folder, "update-index", "-q", "--refresh", fine=None)
        git(copy.folder, "read-tree", "-m", "-u", "HEAD", tree)
        left_to_godot(copy, both)
        records.write_atomic(git_home(copy.folder) / _SAID, (there + "\n" + said).encode("utf-8", "surrogateescape"))
        records.write_atomic(git_home(copy.folder) / "MERGE_HEAD", (there + "\n").encode("ascii"))
    print(said)


def bring_before(place, copy, tip, main, otherwise):
    """Bring what the ticket that this one was begun on has saved into the copy, when that is handed over. Returns (whether the code can be written
    now: nothing is missing that its tests stand on, what is to be said about the one before)."""
    tid, after = copy.ticket, begun_after(kept_events(place)).get(copy.ticket, ("",))[0]
    gone = [one for one in _begun_on(place, copy, tip, main) if _never_lands(place, one)] if after else []
    if after and after not in waits_for(place, tid):  # it has landed, or never will
        if gone:
            all_allowed(place, copy, own_commits(place, tip, main), main, "%s cannot go on as it is, for %s was given up" % (tid, gone[0]))
        return True, ""
    if not after:
        return False, ""
    if gone:
        return False, "%s was given up, and its work is in %s and here too. %s waits until %s has landed without it. Then run this again." % (
            gone[0], after, tid, after)
    before, stage, built = copy_for(place, after), stage_of(place, after), stage_of(place, tid) in MAY_LAND
    there = commit_of(place.top, "refs/heads/" + before.branch)
    green = rules_green(kept_events(place)).get(after, "") if stage == "building" and there else ""
    green = green if _ID.fullmatch(green) and commit_of(place.top, green) and holds(place.top, there, green) else ""
    looked = "%s can be reviewed and looked at now. Its yes (verify) waits until %s has landed and this line has brought %s in." % (tid, after, place.branch)
    if stage not in MAY_LAND and not green or not there:
        return False, "%s was begun on %s, which is in stage %s, so nothing of that one was brought in. %s" % (
            tid, after, stage, "%s waits for it. When it goes on, or was given up, run this again." % tid if stage == "blocked" else looked if built else
            "When it is handed over, and before the builder of %s begins, run this again." % tid)
    if not holds(place.top, tip, green or there):
        not_behind(place, before, there, "%s. What is here of %s is not the newest" % (otherwise, after))
        there = green or there
        if merged_or_stop(place, there, main, otherwise)[1]:
            raise Stop("%s: %s, which it was begun on, and %s changed the same lines, and that is solved there first:  %s" % (
                otherwise, after, place.branch, command(place, "update", after)))
        tree, both = merged_or_stop(place, tip, there, otherwise)
        if both:
            raise Stop("%s: it and %s, which it was begun on, changed the same lines.\n%s\nSo %s waits until %s has landed. Then this will do, and it "
                       "marks these places.%s" % (otherwise, after, some(in_game(place, path) for path in both), tid, after,
                                                  " It can be reviewed and looked at as it is." if built else ""))
        now = bring_in(place, copy, there, tip, otherwise, name=after)
        print("%s (%s), which has not landed, is in the copy of %s now, as %s. There was nothing to solve." % (after, there[:7], tid, now[:7]))
    return True, looked if built else "%s has called its rules green there and is still at work. When %s is handed over, this line brings the rest." % (
        after, tid) if green else "When %s is handed over, it is reviewed and looked at at once. Only its yes (verify) waits for the landing of %s." % (tid, after)


def to_read_again(place, copy, tip, main):
    """What has come into the game of a ticket since a reviewer has read it, and which files of it nobody has read as they are now: those that the
    ticket has changed too. The rest was read with the ticket that brought it. Whether both still go together is for the checks and for qa's look:
    no list of files can say that. "" before it is handed over, and when nothing came."""
    tid, saved = copy.ticket, saves(place)
    if stage_of(place, tid) not in MAY_LAND:
        return ""
    read = _read_up_to(place, tid, tip)
    if not read or any(
            commit.id in saved and role_for(commit, saved) == "builder" and ticket_for(commit, saved) == tid for commit in own_commits(place, tip, main, read)):
        return "The log has no review of %s as it is now, so a reviewer reads all of it." % tid
    came = [change.path for change in between(place.top, read, tip) if re.match(r"Assets/(?!Tests/)|[^/]+\.(godot|csproj)$", in_game(place, change.path))
            and not change.path.endswith(BESIDE)]
    if not came:
        return ""
    waits = [commit_of(place.top, "refs/heads/" + copy_for(place, one).branch) for one in waits_for(place, tid)[:1]]
    both = set(came).intersection(*({change.path for change in between(place.top, one, tip)} for one in (main, *filter(None, waits))))
    said = "This has come into the game of %s since it was reviewed (%s), and qa looks at what it does there:\n%s\n" % (
        tid, read[:7], some(in_game(place, path) for path in came))
    if not both:
        return said + "The ticket has changed none of it itself, so the review still counts."
    where = "" if _same(place.top, fc.studio_root()) else "-C %s " % as_typed(place.top)
    return said + "The ticket has changed some of it too, and nobody has read that as it is now. A reviewer reads it again:  git %sdiff %s %s -- %s" % (
        where, read[:7], tip[:7], shlex.join(path for path in came if path in both))


def tests_run(game):
    """(whether the tests of the rules build, what was said then: the errors, or a line for each test). None without .NET."""
    import checks  # here: only a ticket whose tests were written ahead needs it
    runner = checks.Runner(game)
    if runner.dotnet is None:
        return None
    try:
        built, said = runner.build()
        return (True, runner.simtests().stdout) if built else (False, said)
    except subprocess.TimeoutExpired as e:
        return True, "stopped after %d seconds" % e.timeout


def not_begun(place, copy, tip, main):
    """Whether qa has saved tests for a ticket, and no builder has saved for it since."""
    saved = saves(place)
    return has_tests(place, copy, tip, main) and not any(commit.id in saved and ticket_for(commit, saved) == copy.ticket and role_for(
        commit, saved) == "builder" for commit in own_commits(place, tip, main))


def told_red(place, copy, tip, main):
    """What became of the new tests of a ticket, which were written before they could be run. One that passes before the code is written proves
    nothing (C5)."""
    tid, saved = copy.ticket, saves(place)
    waits = [commit_of(place.top, "refs/heads/" + copy_for(place, one).branch) for one in waits_for(place, tid)]
    others = [main, *filter(None, waits[:1])]
    entry = r'T(?:est)?\(\s*"((?:[^"\\\n]|\\.)*)"\s*,'  # one whose name is put together cannot be told by it
    before, now = ["\n".join(text_in(place.top, one, path) or "" for one in commits for path in sorted(files_at(place.top, one))
                             if path.startswith(place.prefix) and re.fullmatch(OF_THE_RULES, path[len(place.prefix):])) for commits in (others, [tip])]
    old, names = [{re.sub(r"\\(.)", r"\1", name) for name in re.findall(r"(?m)^[ \t]*" + entry, text)} for text in (before, now)]
    new = sorted(names - old)
    odd = [one[0].strip(" \t,") for one in re.finditer(r"(?m)^[ \t]*(?!%s)T(?:est)?\(.*" % entry, now) if one[0] not in before]
    files = {str(path) for commit in own_commits(place, tip, main) if commit.id in saved and ticket_for(commit, saved) == tid
             for path in data_of(saved[commit.id]).get("files") or ()}
    rest = [path for path in sorted(files) if re.match(r"(?:Assets/Tests|SimTests|tests)/(?!\w*Tests\.cs$)", path) and not path.endswith(BESIDE)]
    unseen = "Nobody has looked at this: %sany test that it has changed under its old name." % "".join("%s, and " % one for one in rest + odd)
    qa = "a qa agent looks at them, before the builder begins."
    ran = tests_run(copy.game) if new or any(path.startswith("SimTests/") for path in files) else (True, "")
    if ran is None:
        return "Nobody has seen the new tests of %s fail, for there is no .NET here." % tid
    built, said = ran
    if not built:
        return ("The rules do not build with the tests of %s yet: %s\nThat is right when these names are exactly what the ticket has to add, and then its "
                "builder can begin. Else %s None of its tests has run, so one that the game passes already does not show.\n%s" % (tid, said, qa, unseen))
    ended = {name: (word, why) for word, name, why in re.findall(r"(?m)^  (PASS|FAIL)  (.*?)[ \t\r]*$(?:\r?\n {8}(?=\S)(.*))?", said)}
    passed, red = [name for name in new if ended.get(name, ("",))[0] == "PASS"], [name for name in new if ended.get(name, ("",))[0] == "FAIL"]
    lost = [name for name in new if name not in ended]
    general = text_in(place.top, tip, place.prefix + "SimTests/EveryGame.cs") or ""  # its recorded games may differ until qa has judged the one before
    others_red = [name for name, (word, _) in ended.items() if word == "FAIL" and name not in new and '"%s"' % name not in general]
    lines = [] if new else ["No new test of the rules can be told by its name in the copy of %s." % tid]
    if red:
        lines.append("These new tests of %s fail, as they have to before its code is there. Is each for the right reason?\n%s" % (
            tid, some("%s: %s" % (name, ended[name][1].strip()) for name in red)))
    if others_red:
        lines.append("These fail too, and their names are not new ones of %s. Did it change them, or is something broken?\n%s" % (
            tid, some("%s: %s" % (name, ended[name][1].strip()) for name in others_red)))
    if passed:
        lines.append("These pass already, so they prove nothing. First %s\n%s" % (qa, some(passed)))
    if lost:
        lines.append("These did not run (%s). First %s\n%s" % (said.strip()[-200:] or "nothing was printed", qa, some(lost)))
    return "\n".join(lines + [unseen])


def update(place, tid, back=False):
    if back:
        copy = open_copy(place, tid)
        if not under_way(copy.folder):
            raise Stop("nothing was brought into the copy of %s that is not saved, so there is nothing to take back." % tid)
        with one_at_a_time(place, "studio-saving", 60, "%s was left as it is: another command is saving." % tid):
            there = coming_in(copy.folder)
            came = {change.path for change in between(copy.folder, "HEAD", there)} if there else ()
            new = [path for path, state in changes(copy.folder).items() if state == "??" or state[0] == "A" and path not in came]  # A: a save was refused
            kept = kept_aside(place, copy, "Everything as it was until now", left_out(place, copy))
            _all_taken(copy)  # git takes nothing back once a file that was brought in has changed after that
            git(copy.folder, "reset", "-q", "--merge")
            named = git(copy.folder, "--no-literal-pathspecs", "check-ignore", "-z", "--stdin", given="\0".join(new), fine=(0, 1)).out if new else ""
            if named:  # what came in did not, and so these went along
                git(copy.folder, "restore", "--worktree", "--source=" + kept, "--pathspec-from-file=-", "--pathspec-file-nul", given=named, fine=None)
        print("The copy of %s is again as it was saved last (%s)." % (tid, commit_of(copy.folder, "HEAD")[:7]))
        return 0
    copy = settled_copy(place, tid, "%s cannot be brought in" % place.branch)
    lands_here(place, copy)
    later = lay_later(place, copy) if stage_of(place, tid) == "ready" else ""
    if later:
        print(later)
    tip, main, otherwise = commit_of(copy.folder, "HEAD"), main_tip(place), "%s was not brought into the copy of %s" % (place.branch, tid)
    not_behind(place, copy, tip, otherwise, soon=False)
    can, said = bring_before(place, copy, tip, main, otherwise)
    tip = commit_of(copy.folder, "HEAD")
    tree, both = (None, {}) if holds(place.top, tip, main) else merged_or_stop(place, "HEAD", main, otherwise, copy.folder)
    unbuilt = not_begun(place, copy, tip, main)
    if not both:
        if tree is None:
            print("The copy of %s has everything that is in %s (%s)." % (tid, place.branch, main[:7]))
        else:
            tip = bring_in(place, copy, main, tip, otherwise)
            print("%s (%s) is in the copy of %s now, as %s. There was nothing to solve.%s" % (
                place.branch, main[:7], tid, tip[:7], "" if unbuilt else " See whether both work together:  python tools/checks.py %s --godot" % (
                    as_typed(copy.game))))
        for one in (said, told_red(place, copy, tip, main) if can and unbuilt else "", to_read_again(place, copy, tip, main)):
            if one:
                print(one, flush=True)
        return 0
    stayed = both_stayed(place, tip, main)
    marks = told_marks(place, copy, tree, both, ("the ticket", tip), (place.branch, main))
    if can and unbuilt:
        marks += "\nWhen it is saved, once more, for that runs the tests of %s, which nobody has seen fail yet:  %s" % (tid, command(place, "update", tid))
    bring_unsaved(place, copy, tip, main, tree, both, "%s (%s) is in the copy of %s now, and not saved yet.\n%s%s" % (
        place.branch, main[:7], tid, stayed and stayed + "\n", marks), otherwise)
    return 0


# --------------------------------------------------------------------------- verify
def _beside_its_star(place, copy, tip, said, godot, otherwise):
    """What QA has seen of the game beside the picture that the person has chosen: for the event, {} when there is nothing to say."""
    import star
    since = git(copy.folder, "log", "-1", "--format=%ct", tip, "--", *(place.prefix + one for one in ("Assets/Game", "Assets/Art"))).out
    text, lacks = star.held(copy.game, said, int(since or 0)) if godot else (None, "")
    if lacks and (place.role == "qa" or said):
        raise Stop("%s: %s." % (otherwise, lacks))
    return {} if text is None else {"star": text}


def verify(place, tid, star=None, small=None, unkept=None):
    """Record the yes of whoever asks to what is saved at this moment, when the checks pass on it. They take minutes, and other tickets are
    saved meanwhile. So all that could have changed since is looked at once more behind them. small, unkept: what waits for a piece of its own (`left_over`)."""
    role, otherwise = place.role, "%s cannot have a yes" % tid
    if role not in JUDGES:
        raise Blocked("C5", "C5 test protection (P2): role '%s' cannot say yes to %s. Whoever builds does not grade: qa, "
                      "the reviewer or the person says it." % (role, tid))
    with checks_of(place, tid, otherwise):
        with _saving(place, tid):
            back = _sent_back(place, tid)  # first: it can be sent back at any moment from here on
            copy, tip, _ = _to_say_yes_to(place, tid, otherwise)
            waits = _with_the_yes(place, tid, small, unkept, otherwise)
        godot, by = _godot_is_here(otherwise), checked_with(copy)  # what changes from here on is not what the yes went by
        beside = _beside_its_star(place, copy, tip, star, godot, otherwise)
        print("Checking %s as it is saved (%s), %s." % (tid, tip[:7], _where(godot)), flush=True)
        checks = check(place, copy, tip, godot, otherwise, ": not all checks pass on what is saved (%s). When the fault is in a test or in "
                       "the hash of a recorded game, qa mends it, saves, and says yes to that. Else the ticket goes back to the builder, with "
                       "these lines:  python tools/ticket.py move --project-dir %s %s building" % (tip[:7], place.shown, tid), None,
                       lambda: _sent_back(place, tid) != back)
        with _saving(place, tid):
            copy, now, own = _to_say_yes_to(place, tid, otherwise)
            if _sent_back(place, tid) != back:  # and handed over again since: that takes a yes back, also this one
                raise Stop("%s: it was sent back while the checks ran. Look at why, and run this again." % otherwise)
            if now != tip:
                raise Stop("%s: something was saved in its copy while the checks ran (%s). Look at that, and run this again." % (otherwise, now[:7]))
            told_left_out(place, copy)
            lost = fc.not_written(note(place, tid, "ticket.verified", "%s says yes to %s" % (role, tip[:7]), commit=tip, role=role,
                                       checks=checks, godot=godot, checked_with=by, **beside, **waits))
    if lost:
        raise Stop("the yes was not recorded: %s." % lost)
    print("The yes of %s to %s is recorded, for %s and for nothing that is saved later:\n%s" % (role, tid, tip[:7], named(own)))
    if not godot:
        print("The game was not started in Godot, for there is none on this computer.")
    print("Next:  %s" % command(place, "land", tid))
    return 0


def _with_the_yes(place, tid, small, unkept, otherwise):
    """What a yes says of the small things that it leaves over, for the log."""
    if small is None and unkept is None:
        return {}
    events, promises = kept_events(place), ticket_tool.promises_of(records.read_text(place.game / "tickets" / (tid + ".md")))
    if points_in(small) and not _is_later(events, tid):
        raise Stop("%s: %s, so all that is found is mended, also what is small. Say no with these points." % (otherwise, all_hold(events, tid) or "this is the first look at it"))
    try:
        points_, kept_not = _small(tid, small, unkept, promises, _how_to_leave(tid, "qa", promises, command(place, "verify", tid, ' --small "..." --unkept <their numbers, or none>')))
    except Stop as e:
        raise Stop("%s: %s" % (otherwise, e))
    return {"small": records.one_line(small), "unkept": kept_not} if points_ else {}


def _sent_back(place, tid):
    """How often the ticket was sent back to be built, by the log."""
    return sum(event.get("ticket") == tid and event.get("type") == "ticket.moved" and data_of(event).get("to") not in MAY_LAND
               for event in kept_events(place))


def _saving(place, tid):
    return one_at_a_time(place, "studio-saving", 60, "the yes to %s was not recorded: another command is saving." % tid)


def checks_of(place, tid, otherwise, wait=None):
    """Only one command at a time runs the checks of this ticket, for they lie in its copy, and a landing or `remove` takes that away."""
    return one_at_a_time(place, "studio-checks-" + copy_for(place, tid).folder.name, wait or CHECKS_WAIT,
                         "%s: another command is checking this ticket at this moment. That takes some minutes, so wait two and then run "
                         "this again." % otherwise, lambda: "Another command is checking %s at this moment." % tid)


@contextlib.contextmanager
def _turn_to_land(place, tid, otherwise):
    """One ticket lands at a time, and its name stands beside the lock for those who wait."""
    name = place.common / "studio-landing"

    def waits():
        with contextlib.suppress(OSError, ValueError):
            return "Another ticket is landing at this moment: %s." % records.one_line(records.read_text(name))
        return "Another ticket is landing at this moment."
    with one_at_a_time(place, name.name, LAND_WAIT, "%s: another ticket is landing at this moment, and that takes longer than this can wait. "
                       "Nothing of this one is lost. Go on with something else, and run this again then. One that was cut off holds nobody "
                       "up." % otherwise, waits):
        with contextlib.suppress(OSError):  # it is only for the message
            name.write_text("%s, since %s" % (tid, time.strftime("%H:%M")), encoding="utf-8")
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                name.unlink()


def _to_say_yes_to(place, tid, otherwise):
    """(the copy, its newest commit, the ticket's own commits) when whoever asks may say yes to it. Else Stop."""
    role, stage, move = place.role, stage_of(place, tid), "python tools/ticket.py move --project-dir %s %s qa" % (place.shown, tid)
    if stage not in MAY_LAND:
        raise Stop("%s is in stage %s, so there is nothing to say yes to yet. First:  %s" % (tid, stage, move))
    if role == "qa" and stage != "qa":  # a builder may take it back while qa looks, save, and hand it over once more
        raise Stop("%s is in stage %s. qa looks at a ticket in stage qa, where the builder saves nothing. First:  %s\nThen "
                   "look at what is saved now, for something may have come since you looked." % (tid, stage, move))
    copy = settled_copy(place, tid, "nobody could tell what the yes is for")
    main, tip = main_tip(place), commit_of(copy.folder, "HEAD")
    own = own_commits(place, tip, main)
    if not own:
        raise Stop("in the copy of %s nothing is saved that %s does not have, so there is nothing to say yes to."
                   % (tid, place.branch))
    nothing_outside(place, tid, otherwise)
    after, landed = begun_after(kept_events(place)).get(tid, ("", False))
    came = [str(data_of(e).get("commit")) for e in kept_events(place) if landed and e.get("type") == "ticket.landed" and e.get("ticket") == after]
    there = commit_of(place.top, came[-1]) if came else None
    if there and holds(place.top, main, there) and not holds(place.top, tip, there):  # it may have landed while qa looked at an older one in this copy
        raise Stop("%s, for %s, which it was begun on, has landed since, and its copy does not have that yet. Bring it in, and look "
                   "again:  %s" % (otherwise, after, command(place, "update", tid)))
    if not asks_the_same(place, tid, tip, main):
        raise Stop("%s, for the ticket itself was changed in %s, and its copy does not have that yet. Bring it in, and look "
                   "again:  %s" % (otherwise, place.branch, command(place, "update", tid)))
    all_allowed(place, copy, own, main, otherwise)
    taken_by_them(place, tid, otherwise)
    not_behind(place, copy, tip, otherwise)
    nothing_lost(place, copy, main, tip, otherwise)
    itself = saved_by_itself(place, copy, own, main, tip) if role != "human" else []
    if itself:
        raise Blocked("C5", "C5 test protection (P2): %s of %s, for %s has saved these files itself, and they are no tests.\n%s\nWhoever "
                      "builds does not grade: %s or the person looks at them and says yes, with the same command." % (
                          otherwise, role, role, some(in_game(place, one) for one in itself),
                          "the reviewer" if role == "qa" else "qa"), files=[in_game(place, one) for one in itself][:SHOWN])
    return copy, tip, own


# --------------------------------------------------------------------------- land
def read_together(place, copy, main, tip, yes, otherwise):
    """Stop when something has come into the game since the yes that touches the same as the ticket (tools/mixture.py), and no reviewer has read
    that together. main, tip: what is brought together, the main branch and the ticket's branch that holds it. A yes to `tip` itself will do too."""
    tid, read, said = copy.ticket, data_of(yes)["commit"], {}
    for event in kept_events(place):
        one = str(data_of(event).get("commit"))
        if event.get("ticket") == tid and event.get("actor") == "reviewer" and str(event.get("summary")).startswith("review verdict"):
            one = commit_of(place.top, one) if re.fullmatch("[0-9a-f]{7,64}", one) else None
            said[one] = str(event["summary"]).startswith("review verdict: approve")  # the last word about it counts
    for one, good in said.items():
        read = one if one and good and holds(place.top, tip, one) and holds(place.top, one, read) else read
    since = git(place.top, "merge-base", read, main).out.strip()
    if since == main:
        return

    def side(there):
        return {in_game(place, one.path): tuple(text_in(place.top, at, one.path) or "" for at in (since, there)) for one in between(place.top, since, there)
                if one.path.startswith(place.prefix) and mixture.GAME.match(in_game(place, one.path))}
    came = side(main)
    both, calls = mixture.unread(side(read), came) if came else ([], {})
    if not both and not calls:
        return
    helpers = ["%s: %s, which %s calls" % (path, name, " and ".join(by)) for (path, name), by in calls.items()]
    paths = dict.fromkeys(place.prefix + path for path in (*both, *(path for path, _ in calls), *(one for by in calls.values() for one in by)))
    where = "" if _same(place.top, fc.studio_root()) else "-C %s " % as_typed(place.top)
    raise Stop("%s, and nothing is red: since it was looked at, something has come into the game that touches the same, and nobody has read both "
               "together.\n%sA reviewer agent reads only that, in %s (what has come, and the ticket's own beside it):  git %sdiff %s %s -- %s\nand  "
               "git %sdiff %s %s -- the same files\nIt gives its verdict as always, with commit=%s. When it approves, this lands it:  %s" % (
                   otherwise, "".join("%s\n%s\n" % (head, some(found)) for head, found in (
                       ("Changed by both:", both), ("Changed by one, and called by the other:", helpers)) if found),
                   tip[:7], where, read[:7], tip[:7], shlex.join(paths), where, main[:7], tip[:7], tip[:7], command(place, "land", tid)))


def land(place, tid, without_godot=False):
    """Bring a ticket into the game, one ticket at a time.

    1. The ticket is in review or qa, and everything in its copy is saved.
    2. The commits of the ticket are its own, and nothing would land that nobody has changed who may (`all_allowed`). Nothing outside
       its copy was changed that nobody has committed, the ticket itself included (`nothing_outside`).
    3. qa, the reviewer or the person said yes to it, and nothing was saved since (`approved`), also not on another computer
       (`not_behind`), or got lost (`nothing_lost`).
    4. The main branch comes into the copy, when both have not changed the same lines. When what has come since the yes touches the same as the
       ticket, a reviewer reads that first (`read_together`). Then the checks pass on exactly that commit
       (`check`). C7, C8 and C9 do not run again on what they have passed on at the yes (`passed_before`). When the main branch has moved
       meanwhile, once more.
    5. The main branch and the main folder go to that commit, when nothing is in the way there and 2 and 3 are still so.
    6. The ticket moves to done, that and the event log are committed, the copy's picture becomes the game's own (`keep_look`), or a new one of the
       game is begun when that does not show all of it (`look_anew`), and the copy and its branch go (`finish`).
    """
    if place.role == "builder":
        raise Blocked("C12", "C12 worktree isolation (P4, P2): the builder does not land its own work. %s lands after qa's "
                      "yes. Move it to review and end your work." % tid)
    # Who asks is settled here. The checks may last longer than the mark of the guards counts, and the move to done would be refused.
    for name in ("CLAUDECODE", *fc.OTHER_AGENTS):  # Claude Code can run in the window of another agent
        os.environ.pop(name, None)
    otherwise = "%s has not landed" % tid
    with checks_of(place, tid, otherwise), _turn_to_land(place, tid, otherwise):
        copy, main = copy_for(place, tid), main_tip(place)
        tip = commit_of(place.top, "refs/heads/" + copy.branch)
        inside = [yes for yes in said_yes(place, tid) if _is_in(place, main, data_of(yes)["commit"])]
        if inside and (tip is None or holds(place.top, main, tip)):  # cut off before, or merged by hand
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
        own = own_commits(place, tip, main)
        if not own:
            raise Stop("%s, and nothing was checked: nothing is saved in its copy that %s does not have, and nobody has said yes "
                       "to it. When its work is missing, it was never saved here: the ticket goes back to stage building. When "
                       "somebody has brought the work into the game by hand, the person decides. First see whether all is well "
                       "there:  python tools/checks.py %s --godot\nOnly when that ends with RESULT: PASS and the game does what "
                       "the ticket asks for:  python tools/ticket.py move --project-dir %s %s done" % (
                           otherwise, place.branch, place.shown, place.shown, tid))
        nothing_outside(place, tid, otherwise)
        all_allowed(place, copy, own, main, otherwise)
        taken_by_them(place, tid, otherwise)
        not_behind(place, copy, tip, otherwise)
        nothing_lost(place, copy, main, tip, otherwise)
        yes = approved(place, copy, main, tip)
        godot = _with_godot(tid, without_godot)
        for _ in range(ROUNDS):
            tip = bring_in(place, copy, main, tip)
            settled_copy(place, tid, "it cannot land")  # .gitignore may name less now
            read_together(place, copy, main, tip, yes, otherwise)
            nothing_in_the_way(place, copy, main, tip)
            before = passed_before(place, copy, tip, yes)
            print("The game would be, file for file, what the checks of the yes passed on at %s. So it is not built, played and started in "
                  "Godot once more, and only the other checks run now." % _when(yes) if before else
                  "Checking %s together with %s (%s), %s." % (tid, place.branch, main[:7], _where(godot)), flush=True)
            checks = check(place, copy, tip, godot and not before, otherwise, ", and nothing in the game was changed: not all checks pass on what "
                           "the game would be then, the ticket together with %s as it is now. The copy holds just that, so the fault shows there "
                           "too:  python tools/checks.py %s%s\nThe builder goes on from there, or qa when the fault is in a test. "
                           "Then qa looks at it again." % (place.branch, as_typed(copy.game), " --godot" if godot else ""), before)
            now = main_tip(place)
            if now == main:
                break
            print("%s has moved while the checks ran, so once more." % place.branch, flush=True)
            main = now
        else:
            raise Stop("%s: %s has moved %d times while the checks ran. Nothing in the game was changed. "
                       "Run this again when nobody else is committing." % (otherwise, place.branch, ROUNDS))
        left = changes(copy.folder)
        if commit_of(copy.folder, "HEAD") != tip or left:
            raise Stop("%s: somebody wrote in its copy while the checks ran. Nothing in the game was changed.\n%s" % (
                otherwise, some(in_game(place, path) for path in left)))
        if find_place(place.game).branch != place.branch:
            raise Stop("%s: %s went to another branch while the checks ran." % (otherwise, place.top))
        nothing_outside(place, tid, otherwise)  # the checks have run what the builder wrote
        yes = approved(place, copy, main, tip)  # somebody may have sent the ticket back meanwhile
        nothing_in_the_way(place, copy, main, tip)
        path = ticket_file(place, tid)
        both = path in changes(place.top, path) and path in [change.path for change in between(place.top, main, tip)]
        forward(place, place.top, main, tip, otherwise, path if both else "")
        return finish(place, copy, tip, yes, checks, godot)


def _is_in(place, newer, older):
    """Whether a commit holds another one, of which the event log may know an id that git has not or not any more."""
    return bool(_ID.fullmatch(str(older))) and commit_of(place.top, older) == older and holds(place.top, newer, older)


def _godot_is_here(otherwise):
    import godot_run  # here: the dashboard loads this file for the paths alone
    try:
        return godot_run.binary() is not None
    except godot_run.Problem as e:
        raise Stop("%s: %s" % (otherwise, e))


def _where(godot):
    return "also in Godot" if godot else "but not in Godot"


def _when(event):
    return "%s UTC" % str(event.get("ts"))[:16].replace("T", " ")


def _with_godot(tid, without):
    """Whether the checks start the game in Godot. Raises Stop when that is not possible and nobody said to do without."""
    import godot_run
    there = _godot_is_here("%s has not landed" % tid)
    if there and without:
        raise Stop("%s has not landed: Godot is here, so the game is started in it before it lands. Leave --without-godot out." % tid)
    if not there and not without:
        raise Stop("%s has not landed: %s. So the game was not started in it, and nobody knows whether it still starts. To land "
                   "without that, say so: --without-godot" % (tid, godot_run.NO_GODOT))
    return there


def in_a_new_place(folder, old, came, now, where=""):
    """{path: what to say behind it} of what stands in a folder where one of the changes `came`, made since the commit `old`, brings a new
    file. now: what is not committed there. git would write over a file that .gitignore names without a word."""
    known, found = {path.casefold() for path in files_of(folder, old, where)}, {}
    for change in came:
        above = change.path.split("/") if change.letter == "A" else []
        for path in ["/".join(above[:n]) for n in range(1, len(above) + 1)]:
            there = Path(folder) / path
            if not os.path.lexists(str(there)) or path.casefold() in known or path != change.path and there.is_dir():
                continue
            within = [one.relative_to(folder).as_posix() for one in there.rglob("*") if one.is_symlink() or not one.is_dir()] if there.is_dir() else [path]
            if any(one in now or one.casefold() not in known for one in within):  # a folder that is as it was committed git takes away
                found[path] = "" if any(one == path or one.startswith(path + "/") for one in now) else "  (.gitignore names it)"
    return found


def nothing_in_the_way(place, copy, main, commit):
    """Raise Stop when git could not write the landing into the main folder, or would write over something there that is not committed."""
    otherwise = "%s has not landed, and nothing in the game was changed" % copy.ticket
    no_lock(place.top, otherwise)
    now, came = changes(place.top, place.prefix), between(place.top, main, commit)
    found = {change.path: "" for change in came if change.path in now
             and (change.path != ticket_file(place, copy.ticket) or not _only_its_stage(place, change.path))}
    found.update(in_a_new_place(place.top, main, came, now, place.prefix))
    if found:
        raise Stop("%s: these files in %s are not committed, and the ticket brings its own to the same place.\n%s\nCommit them, or "
                   "put them away, and run this again." % (
                       otherwise, place.top, some(path + more for path, more in found.items())))


def checked_with(copy):
    """A fingerprint of what C7, C8 and C9 go by beside the game: the studio's own files, and the Godot and the .NET of this computer. Another
    Godot is another file, so nobody has to start it for this. Which .NET it is a global.json above the copy can say."""
    import godot_run
    root, dotnet, godot, found = fc.studio_root(), shutil.which("dotnet"), fc.godot_bin(), hashlib.sha256()
    for top in [root / name for name in READ_BY_THEM]:
        for path in sorted(top.rglob("*")) if top.is_dir() else [top]:
            if path.is_file() and "__pycache__" not in path.parts:
                found.update(("%s %d\n" % (path.relative_to(root).as_posix(), path.stat().st_size)).encode("utf-8", "surrogateescape"))
                found.update(path.read_bytes())
    for program in filter(None, (godot, dotnet)):
        its = os.stat(program)
        found.update(("%s %d %d\n" % (os.path.realpath(program), its.st_size, its.st_mtime_ns)).encode("utf-8", "surrogateescape"))
    if dotnet:
        found.update(godot_run.run([dotnet, "--version"], copy.game, 60).out.encode("utf-8", "surrogateescape"))
    return found.hexdigest()


def passed_before(place, copy, commit, yes):
    """{control: what it found at the yes} of C7, C8 and C9, when all that they read is in this commit what it was then; else {}, and they run."""
    import checks
    data = data_of(yes)
    found = data.get("checks") if data.get("godot") is True else None
    if not isinstance(found, dict) or not all(isinstance(found.get(one), str) for one in TWICE) or data.get("checked_with") != checked_with(copy):
        return {}
    for change in between(place.top, data["commit"], commit):
        if change.path.startswith(place.prefix):
            if not _NOT_READ.fullmatch(in_game(place, change.path)):
                return {}
        # Right in a folder above the game: there git takes .gitattributes, for the line ends, and dotnet NuGet.config and global.json
        elif place.prefix.startswith(change.path[:change.path.rfind("/") + 1]) and not change.path.endswith(".md"):
            return {}
    if checks.names_not_for_windows(copy.game):  # C7 looks at the name of each file, in docs/ too
        return {}
    return {one: "%s (at the yes of %s, %s, on the same files)" % (found[one], yes["actor"], _when(yes)) for one in TWICE}


def _stages_then(place, copy, game, behind):
    """Give every ticket in these files of the game the stage that it has after the landing, and the word on whether it was given up, for
    the checks of requests, experiments and the map go by both (C25, C27, C28). behind: these files lack something that the main branch has.
    Then its map and its experiments may be older than the stages, and they are read as in a copy (request_schema.read_tickets)."""
    for file in game.glob("tickets/*.md"):
        if records.is_ticket_id(file.stem):
            with contextlib.suppress(Stop):  # somebody has deleted it there
                text = records.read_text(file, errors="surrogateescape")
                here, there = records.split_front_matter(text)[0], read_ticket(place, file.stem)[0]
                if behind and file.stem != copy.ticket and (here.get("stage") == "done" or here.get("given_up") == "yes" or here.get("experiment_ref")):
                    continue
                now = "done" if file.stem == copy.ticket else there.get("stage")
                given_up = there.get("given_up", "")
                if now and (now, given_up) != (here.get("stage"), here.get("given_up", "")):
                    file.write_bytes(with_stage(text, now, given_up).encode("utf-8", "surrogateescape"))


def check(place, copy, commit, godot, otherwise, red, before=None, gone=None):
    """Run the checks on the game exactly as a commit has it: {control: what was found}. Raises Stop when not all pass: `otherwise`, and then
    `red`. before: what `passed_before` gives. These do not run, and what they found then stands in the answer. gone: says whether somebody has sent
    the ticket back since. Then they end at once, for nobody waits for them any more.

    The copy may hold more than was saved, such as a file that .gitignore names. So the commit's files are written once more,
    into a folder of the copy that git passes over and where no agent may write (C16).
    The checks end with this program, also when it is killed (godot_run.run).
    """
    import godot_run
    home = copy.folder / ".studio"
    folder, index = home / "landing", home / "landing.index"
    if not _deleted(folder):
        raise Stop("%s: %s is left from checks that were cut off, and a program has it open. Close that "
                   "program and run this again." % (otherwise, folder))
    folder.mkdir(parents=True)
    (home / ".gitignore").write_text("*\n", encoding="utf-8")
    try:
        git(copy.folder, "read-tree", commit, index=index)
        git(copy.folder, "checkout-index", "-f", "-z", "--stdin", "--prefix=.studio/landing/", index=index,
            given="".join(path + "\0" for path in files_of(copy.folder, commit, place.prefix)))
        _stages_then(place, copy, folder / place.prefix, not holds(place.top, commit, main_tip(place)))
        rest = ["--controls", "C25,C27,C28"] if before else []
        with godot_run.ended_when(gone) as stop:
            ran = godot_run.run([sys.executable, CHECKS, folder / place.prefix, "--from-nothing"] + rest + (["--godot"] if godot else []),
                                fc.studio_root(), None, also={"PYTHONIOENCODING": "utf-8"}, stop=stop)
    finally:
        _deleted(folder)
        with contextlib.suppress(OSError):
            index.unlink()
    text = (ran.err + ran.out).strip()
    print(text, flush=True)
    if stop and stop.is_set():
        raise Stop("%s: it was sent back while the checks ran, so they were ended. Somebody has found something already:  %s" % (
            otherwise, command(place, "points", copy.ticket)))
    if text.split("\n")[-1].startswith("RESULT: INCOMPLETE"):  # nothing is red, so to send the ticket back would lead in a circle
        raise Stop("%s: not all checks pass, for some did not run. The lines above say what this computer lacks. No builder can mend "
                   "that. Leave the ticket in its stage, and put these lines into your answer." % otherwise)
    if ran.code != 0 or text.split("\n")[-1] != "RESULT: PASS":
        raise Stop(otherwise + red)
    return dict(before or {}, **{m[1]: m[2].strip() for m in re.finditer(r"^(C\d+)\s.*?\sPASS\s+(.*)$", text, re.M)})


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


def not_held(folder, old, new, otherwise):
    """Raise Stop, beginning with `otherwise`, when git could not replace a file on the way from one commit or tree to another."""
    held = _held_open(folder, between(folder, old, new))
    if held:
        raise Stop("%s, and nothing was changed: another program has these files open.\n%s\nClose it (Godot, an editor), "
                   "and run this again." % (otherwise, some(held)))


def forward(place, folder, old, new, otherwise, ticket=""):
    """Take a folder and the branch it is on from the commit `old` to a later one, `new`.

    ticket: one that was moved there and not committed since. Git stops at such a file, so it is what was committed for that
    moment, and is moved back after it. When git cannot do it everything is put back as it was, and it raises Stop,
    beginning with `otherwise`. As long as git is at work the file _BEGUN says at what: when this is cut off, `mend` finds it.
    """
    not_held(folder, old, new, otherwise)
    meta = records.split_front_matter(records.read_text(folder / ticket))[0] if ticket else {}
    begun = {"old": old, "new": new, "ticket": ticket, "stage": meta.get("stage", "backlog"), "given_up": meta.get("given_up", "")}
    said = Said(0, "", "")
    with one_at_a_time(place, "studio-forward", 60, "%s, and nothing was changed: another command is writing files." % otherwise):
        with begun_there(folder, **begun):
            if ticket:
                git(folder, "checkout", "-q", "HEAD", "--", ticket)
            said = git(folder, "merge", "--ff-only", "--no-autostash", "-q", new, fine=None)
    if commit_of(folder, "HEAD") != new:
        raise Stop("%s: git could not write the files in %s. What it had written was put back as it was.\ngit says: %s" % (
            otherwise, folder, said.err or "nothing"))


@contextlib.contextmanager
def begun_there(folder, **begun):
    """While git takes a folder from the commit `old` to `new` the file _BEGUN says so, for `mend`.

    mine: files that both sides have changed, where no commit holds what was done here. `left` is a commit that has them as they are here,
    `then` a tree that has them with what comes, and so they stand there while git is at work. log: the event log, when it is one of them.
    That is what HEAD has meanwhile. merge: the folder stays at `old`, `new` is what the next save takes in, and `tree` what git writes.
    """
    begun = dict({"ticket": "", "mine": [], "log": ""}, **begun)
    begun["was"] = [path for path in changes(folder) if path not in (begun["ticket"], begun["log"], *begun["mine"])]  # git writes none of these
    records.write_atomic(git_home(folder) / _BEGUN, json.dumps(begun).encode("ascii"), own_temp=True)
    try:
        yield
    finally:  # also after Ctrl+C
        _settle(folder, begun)


def _has_come(folder, begun):
    """True when git got to the end of what was begun in a folder (begun_there)."""
    return holds(folder, "HEAD", begun["new"]) or bool(begun.get("merge")) and coming_in(folder) == begun["new"]


def _settle(folder, begun):
    """End what was begun in a folder (begun_there). When git did not get to the end, what it had written goes out of the files again and is
    kept for some weeks, for somebody may have written there since. The ticket is in its stage in both cases, and given up or not."""
    there, mine, log = _has_come(folder, begun), begun.get("mine", ()), begun.get("log", "")
    if not there:
        now, came, fine = changes(folder), between(folder, begun["old"], begun.get("tree") or begun["new"]), set(begun.get("was", ()))
        for whole in (begun["left"], begun["then"]) if mine else ():
            fine |= set(mine).difference(git(folder, "diff", "--name-only", "-z", "--no-renames", whole).out.split("\0"))
        half = [path for path in sorted({change.path for change in came}.union(mine)) if path in now and path not in fine]
        if log in half and _only_longer(folder, log):
            half.remove(log)
        if half:
            try:
                _taken_out(folder, half)
            except Stop as e:
                raise Stop("the files in %s are half written, and that could not be taken back yet. Every command of this tool tries it "
                           "again, such as list. Put this right first:\n%s" % (folder, e))
        for where, source in (("--worktree", begun["left"]), ("--staged", begun["left"] + "^2")) if mine else ():
            git(folder, "restore", "-q", where, "--source=" + source, "--pathspec-from-file=-", "--pathspec-file-nul", given="\0".join(mine))
    if log:  # each line is an event, so nothing in it is ever written over
        fc.put_back((text_in(folder, begun["left"], log) or "").encode("utf-8", "surrogateescape").split(b"\n"))
    path = begun["ticket"]
    if path and path not in changes(folder, path):  # else somebody has written in it since then
        text = with_stage(records.read_text(folder / path, errors="surrogateescape"), begun["stage"], begun.get("given_up", ""))
        records.write_atomic(folder / path, text.encode("utf-8", "surrogateescape"), own_temp=True)
    (git_home(folder) / _BEGUN).unlink(missing_ok=True)


def _taken_out(folder, paths):
    """Make these files again what they are in HEAD, keep what stood there, and say how to see it. `git stash` starts other gits for that, and
    with some hundred files they failed with Windows' git."""
    listed, known = ("--pathspec-from-file=-", "--pathspec-file-nul"), set(files_of(folder, "HEAD"))
    old, new = [path for path in paths if path in known], [path for path in paths if path not in known]
    there, kept = [path for path in new if os.path.lexists(str(Path(folder) / path))], _some_aside(folder, paths, "What was half written")
    if kept:
        print("NOTE what was half written in %s is kept for some weeks:  git -C %s show %s" % (folder, as_typed(folder), kept))
    if there:
        git(folder, "add", "-f", "--sparse", *listed, given="\0".join(there))
    if new:  # first, for a folder may stand where a file was
        git(folder, "rm", "-q", "-f", "--sparse", "--ignore-unmatch", *listed, given="\0".join(new))
    if old:
        git(folder, "checkout", "-q", "--ignore-skip-worktree-bits", *listed, "HEAD", given="\0".join(old))
        git(folder, "sparse-checkout", "reapply", fine=None)  # what lies outside the game goes out of a copy again


def _only_longer(folder, log):
    """True when the event log has every line that HEAD has of it, and perhaps more: then git has not begun to write it."""
    try:
        return (Path(folder) / log).read_bytes().replace(b"\r\n", b"\n").startswith((text_in(folder, "HEAD", log) or "").encode("utf-8", "surrogateescape"))
    except OSError:
        return False


def mend(place, folder):
    """Put a folder in order in which a command was cut off while git wrote there, because a console was closed or a computer went off.
    Then some of the files are new and some are old, and nobody has changed them."""
    file = git_home(folder) / _BEGUN
    if not file.exists():
        return
    cut_off = "a command was cut off while git wrote files in %s" % folder
    with one_at_a_time(place, "studio-forward", 60, "another command is writing files in %s at this moment." % folder):
        try:
            begun = json.loads(file.read_text(encoding="ascii"))
        except (FileNotFoundError, ValueError):  # it has ended meanwhile, or the computer went off before the disk had all of it
            file.unlink(missing_ok=True)
            return
        with contextlib.suppress(OSError):  # the git that was at work there has left its lock. One from before the computer was started is nobody's any more
            lock = git_home(folder) / "index.lock"
            if lock.stat().st_mtime < time.time() - min(600, time.monotonic()):
                lock.unlink()
        no_lock(folder, cut_off)
        _settle(folder, begun)
        print("NOTE %s. They are in order again: all of them %s." % (
            cut_off, "are there now" if _has_come(folder, begun) else "are what they were before"))


def finish(place, copy, commit, yes, checks, godot):
    """The work is in the main branch. What is left: the stage, the event, a commit of both, and the copy goes.

    Each step is done only when it was not done before. So a landing that was cut off is ended by running it again.
    checks is None when the work was in the main branch already.
    """
    tid, again = copy.ticket, "It is in the game (%s). Put that right and run this again: it does what is left." % commit[:7]
    news, main = stage_of(place, tid) != "done", main_tip(place)
    landed = any(e.get("type") == "ticket.landed" and data_of(e).get("verified") == data_of(yes)["commit"]
                 and _is_in(place, main, data_of(e).get("commit")) for e in kept_events(place))
    if news and ticket_tool.move_ticket(place.game, tid, "done"):
        raise Stop("%s could not be moved to done. %s" % (tid, again))
    small, unkept = ([], []) if landed else left_over(kept_events(place), tid)
    rest = ticket_tool.leave_over(place.game, tid, small, unkept) if small else ticket_tool.left_from(place.game, tid)
    if not landed:
        lost = fc.not_written(note(
            place, tid, "ticket.landed", "it is in the game now (%s)%s" % (commit[:7], ", but for what was left over: %s" % rest if rest else ""), commit=commit, onto=place.branch,
            verified=data_of(yes)["commit"], by=yes["actor"], checks=checks, godot=godot, **({"left": rest} if rest else {})))
        if lost:
            raise Stop("the event log has no line about the landing of %s: %s. %s" % (tid, lost, again))
    try:
        _commit_the_end(place, tid, news or not landed, rest)
    except Stop as e:
        raise Stop("the stage of %s and the event log could not be committed. %s\n%s" % (tid, again, e))
    there, left = copy.folder.exists() or commit_of(place.top, "refs/heads/" + copy.branch), "Its copy and its branch are gone."
    if not there and landed and not news:
        print("%s has landed already." % tid)
        return 0
    import album  # here, as godot_run above
    album.keep(place.game, tid, copy.game, before=any(e.get("type") == "ticket.landed" and e.get("ticket") != tid for e in kept_events(place)))
    its, news_since = keep_look(place, copy), [e.get("ts") or "" for e in kept_events(place) if e.get("type") == "ticket.landed" and e.get("ticket") != tid]
    if godot is not False and (its is None or max(news_since, default="") > its):  # what came into the game after the picture was made is not in it
        with contextlib.suppress(OSError):
            look_anew(place.game)
    import grow
    with contextlib.suppress(OSError):
        grow.landed(place.game, tid)
    import versions
    with contextlib.suppress(OSError):
        versions.landed(place.game, tid)
    import reached
    with contextlib.suppress(OSError):
        reached.begin(place.game)  # when one comes to each moment of its story, and what it looks like there
    import pulse
    with contextlib.suppress(OSError):
        pulse.after(place.game, tid)  # how it runs now. These two wait for each other, and nobody waits for them
    try:
        _take_away(place, copy)
    except Stop as e:
        left = "But %s" % e
    print("%s has landed. %s has said yes to it, and %s is at %s now."
          % (tid, yes["actor"], place.branch, main_tip(place)[:7]))
    if small:
        print("%s holds what was left over in it, and is ready: it is built next, and the person plays meanwhile. It needs no other yes, for all of it is in the plan." % rest)
    if checks is None:
        print("Its work was in %s already when this command began, so nothing was checked by it." % place.branch)
    elif not godot:
        print("It was not started in Godot.")
    print(left)
    return 0


def keep_look(place, copy):
    """The picture that qa has made of the copy (tools/godot_run.py picture) is how the game looks now, and the dashboard shows it. It keeps its
    own time, so one that is older than the game's stays behind. The film of the same moment goes along, and an old one never stays beside a
    new picture. One of somebody who plays always goes before one of the tests' recording, whichever is newer. One with nothing to see on it stays behind, too.
    Returns when the picture was made that is there from this copy now, as the log writes a time, or None. A landing never fails for it."""
    import godot_run
    made, its = (game / ".studio" / "look.png" for game in (copy.game, place.game))
    with contextlib.suppress(OSError):
        if made.is_symlink() or not made.is_file() or godot_run.blank(made):
            return None
        plays, kept = godot_run.shows_play(made), godot_run.shows_play(its)
        if its.exists() and its.stat().st_mtime >= made.stat().st_mtime and (kept or not plays):
            return None
        if kept and not plays:
            print("The person's page keeps its picture and its film of the game: they show somebody who plays, and nobody does in those of this copy.")
            return None
        its.parent.mkdir(exist_ok=True)
        shutil.copy2(made, its.with_name("look.new"))
        # Windows refuses it while the page reads the old one
        for old in ("film.webp", "film.png"):  # the second is that of an older studio (tools/godot_run.py, film_of)
            records._past_a_meeting(lambda: its.with_name(old).unlink(missing_ok=True))
        records._past_a_meeting(lambda: os.replace(its.with_name("look.new"), its))
        film = godot_run.film_of(copy.game)
        if film.is_file() and not film.is_symlink():
            shutil.copy2(film, its.with_name("film.new"))
            records._past_a_meeting(lambda: os.replace(its.with_name("film.new"), its.with_name(film.name)))
        return datetime.fromtimestamp(its.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return None


def look_anew(game):
    """Let a program of its own play a round of the game as it is now, for its picture and its film on the person's page (tools/godot_run.py), and wait for
    nothing. The stand-in of a sketch has played one already (tools/sketch.py). What the program says lies in LOOKED."""
    if not (game / "Assets" / "Game").is_dir():  # nothing is drawn in it
        return
    (game / LOOKED).parent.mkdir(exist_ok=True)
    import godot_run
    how = ["--tape", game / godot_run.ROUND] if (game / "Assets/Sim/Sketch.cs").is_file() else ["--played"]
    fc.on_its_own([fc.TOOLS_DIR / "godot_run.py", "picture", game, *how], game / LOOKED)


def _commit_the_end(place, tid, news, rest=""):
    """Commit the ticket and the event log, with the piece that holds the rest of it and the request that lists that one, and nothing else that lies in the main folder."""
    now, path = changes(place.top), ticket_file(place, tid)
    its = [ticket_file(place, rest), "%srequests/%s.json" % (place.prefix, read_ticket(place, rest)[0].get("request_ref") or "-")] if rest else []
    paths = [one for one in (path, log_in(place), *its) if one in now]
    if paths and (news or its and now.get(its[0]) == "??" or path in now and _only_its_stage(place, path)):  # the second: it was cut off just before this
        git(place.top, "add", "--sparse", "--", *paths)
        git(place.top, "commit", "-q", "--cleanup=whitespace", "-F", "-", "--", *paths,
            given="%s is done: %s\n\nStudio-Ticket: %s\nStudio-Role: %s\n" % (
                tid, read_ticket(place, tid)[0].get("title", ""), tid, place.role))


# --------------------------------------------------------------------------- remove and list
def _drop(place, copy):
    """Take away the folder of a copy, and what git knows of it. Raises Stop when that is not possible; then all of it is there as it was.

    Windows deletes no file that a program has open, and git would find that out halfway. So the folder gets another name first:
    that is possible with all of it or not at all.
    """
    if copy.folder.exists():
        gone = copy.folder.with_name("%s%04x" % (GONE, time.time_ns() // 10 ** 6 % 0x10000))  # hardly longer than its name
        try:
            records._past_a_meeting(lambda: os.rename(str(copy.folder), str(gone)))
        except OSError as e:
            raise Stop("a program has a file of it open or is in its folder, such as Godot, an editor or a console (%s). Close that, and "
                       "run this again.\n%s" % (e.strerror or e, copy.folder))
    git(place.top, "worktree", "remove", "-f", "-f", copy.folder, fine=None)  # it may not know the folder
    being_made(place, copy).unlink(missing_ok=True)
    left = [folder for folder in copy.folder.parent.glob(GONE + "*") if not _deleted(folder)]
    if left:
        print("NOTE not all of it could be deleted, for a program may have a file open. The rest goes with the next copy "
              "that is made or taken away: %s" % as_typed(left[0]))


def _take_away(place, copy, force=None):
    """Remove the copy, and its branch when all of it has landed. Returns the commits that have not. What was not saved is kept in a commit
    without a name; without `force` it raises Stop then. force is None after a landing: a file that .gitignore names stops nothing there."""
    tip = commit_of(place.top, "refs/heads/" + copy.branch)
    own, left, ignored = own_commits(place, tip, main_tip(place)) if tip else [], [], []
    with contextlib.suppress(OSError):
        if copy.folder in [Path.cwd()] + list(Path.cwd().parents):  # Windows keeps a folder that a program is in
            os.chdir(str(fc.studio_root()))
    try:
        if copy.folder.is_dir():
            open_copy(place, copy.ticket)  # says what is wrong when it is not in order
            left, ignored = changes(copy.folder), left_out(place, copy)
        why = "\n".join(title + ":\n" + what for title, what in (
            ("Not saved", some(in_game(place, path) for path in left)),
            ("Never saved, because .gitignore names them", "" if force is None else some(in_game(place, path) for path in ignored)),
            ("Not landed", named(own))) if what)
        if why and not force:
            raise Stop("this is not in the game.\n%s\nTo take it away all the same:  %s" % (
                why, command(place, "remove", copy.ticket, " --force")))
        if left or ignored:
            kept_aside(place, copy, "What was not saved", ignored)
            print(some([in_game(place, path) for path in left] + [in_game(place, path) + "  (.gitignore names it)" for path in ignored]))
        _drop(place, copy)
    except Stop as e:
        raise Stop("the copy of %s was left alone, for %s" % (copy.ticket, e))
    if tip and not own:
        git(place.top, "branch", "-q", "-D", copy.branch)
    return own


def remove(place, tid, force=False):
    if place.role == "builder":
        raise Blocked("C12", "C12 worktree isolation (P4): the builder does not take away the copy of %s that it works in. "
                      "When the work cannot go on, save what is good, move the ticket to blocked and say why." % tid)
    copy, busy = copy_for(place, tid), "the copy of %s is still there: another command is making or removing one." % tid
    with contextlib.suppress(Stop):  # the person has decided already, and Claude Code asks in its window before each --force
        force = force or ticket_tool.given_up(read_ticket(place, tid)[0]) or is_sketch(place, tid) and stage_of(place, tid) == "done"
    with checks_of(place, tid, "the copy of %s is still there" % tid, REMOVE_WAIT), one_at_a_time(place, "studio-copies", 60, busy):
        if not (copy.folder.is_dir() or copy.folder in known_folders(place) or commit_of(place.top, "refs/heads/" + copy.branch)):
            raise Stop("%s has no copy." % tid)
        if is_sketch(place, tid) and stage_of(place, tid) == "done":
            import album  # here, as in land
            album.keep(place.game, tid, copy.game)  # the first picture of the game, and the only one of it
        own = _take_away(place, copy, force)
    event = note(place, tid, "note", "its copy is taken away", path=seen_from_studio(copy.game), branch=copy.branch,
                 commits=[commit.id for commit in own][-SHOWN:])  # the last one holds all of them
    ticket_tool._say_when_unlogged(event, "The copy of " + tid, "taken away")
    print("The copy of %s is taken away." % tid)
    if own:
        print("%s still on the branch %s, and create goes on from it:\n%s\nTo throw it away for good:  "
              "git -C %s branch -D %s" % ("The sketch is" if is_sketch(place, tid) else "What has not landed is", copy.branch, named(own), as_typed(place.top),
                                          copy.branch))
    return 0


def _begun_on(place, copy, tip, main):
    """The tickets whose work this one's branch holds and the main branch does not (`create --after`)."""
    saved = saves(place)
    return sorted({ticket_for(commit, saved) for commit in own_commits(place, tip, main)} - {"", copy.ticket})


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
            ahead = len(own_commits(place, tip, main))
            behind = git(place.top, "rev-list", "--count", main, "^" + tip).out.strip()
        state, where = "its folder is gone" if copy.folder in known else "no copy", "the branch " + copy.branch
        if copy.folder.is_dir():
            where = as_typed(copy.game)
            try:
                left = changes(open_copy(place, tid).folder)
                state = "a merge is not saved" if under_way(copy.folder) else "%d not saved" % len(left) if left else "saved"
            except Stop:
                state = "not in order"  # `save` says what is wrong
        print("%s  %-9s  %-20s  %s ahead, %s behind  %s" % (tid, stage, state, ahead, behind, where))
        if is_sketch(place, tid):
            print("        a sketch: it is there to be played, and never lands")
        for other in _begun_on(place, copy, tip, main) if tip else ():
            print("        begun on %s, which %s" % (other, "has landed without some of what is here" if other in _landed(place) else
                                                    "was given up" if _never_lands(place, other) else
                                                    "has not landed. It lands after that one, which is in stage %s" % stage_of(place, other)))
        saved = copy.folder.is_dir() and tip and never_here(place, copy, tip)
        if saved:
            print("        " + told_behind(place, saved).replace("\n", "\n        "))
    return 0


def ended(e, command, place, tid=None):
    """Say why a command could not go on, and write down what a control has stopped. Returns the exit code."""
    sys.stdout.flush()
    if isinstance(e, Blocked):
        fc.emit("control.blocked", str(e).split("\n")[0], project=place.slug, actor=place.role, ticket=tid,
                control=e.control, status="blocked", data=dict(e.data, command=command))
        sys.stderr.write("BLOCKED [%s] %s%s\n" % (e.control, e, "" if command.endswith(" create") else place.why))
    else:
        sys.stderr.write("STOP %s\n" % e)
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="A copy of the game for each ticket, and its way back (C12).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("create", "save", "points", "update", "verify", "land", "list", "remove"):
        s = sub.add_parser(name)
        s.add_argument("--project-dir", required=True, help="the game's own folder, never a copy")
        if name != "list":
            s.add_argument("ticket")
        if name == "create":
            s.add_argument("--from-main", action="store_true", help="what was saved on another computer is gone, or not wanted any more")
            s.add_argument("--after", metavar="T-0001", help="begin at the newest save of this ticket, whose tests are saved and which has not landed")
        if name == "save":
            s.add_argument("-m", "--message", action="append", required=True, help="what changed; may be given again")
            s.add_argument("--put-back", action="store_true", help="take back what this role may not change, save the rest")
        if name == "update":
            s.add_argument("--put-back", action="store_true", help="take back what was brought in and is not saved")
        if name == "verify":
            s.add_argument("--star", metavar="close", help="how the game looks beside the north star of the person's choice: close, or what is different, in one sentence for them")
            s.add_argument("--small", metavar="POINTS", help="from the second look on: what does not keep anybody from playing, as 1. ... 2. ..., for a piece of its own that is built next")
            s.add_argument("--unkept", metavar="3,5", help="with --small: the numbers of the ticket's promises that are not wholly kept for it, or none")
        if name == "land":
            s.add_argument("--without-godot", action="store_true", help="there is no Godot here, and it lands all the same")
        if name == "remove":
            s.add_argument("--force", action="store_true", help="also when something is not saved or has not landed")
    a = ap.parse_args(argv)
    tid, place = getattr(a, "ticket", None), None
    try:
        for one in (tid, getattr(a, "after", None)):
            if one is not None and not records.is_ticket_id(one):
                raise Stop("%r is not a ticket id. Use the form T-0001." % (one,))
        place = find_place(a.project_dir)
        mine = os.environ.get("STUDIO_TICKET")
        if place.role in ONE_TICKET and None not in (tid, mine) and records.is_ticket_id(mine) and mine != tid:
            raise Blocked("C12", "C12 worktree isolation (P4): this %s is at work on %s, so it leaves %s alone."
                          % (place.role, mine, tid))
        if a.cmd in ("update", "verify", "land"):
            no_sketch(place, tid)
        no_sketch(place, getattr(a, "after", None))
        mend(place, place.top)
        return {"create": lambda *it: create(*it, a.from_main, a.after), "verify": lambda *it: verify(*it, a.star, a.small, a.unkept), "list": lambda place, _: list_copies(place),
                "save": lambda *it: save(*it, a.message, a.put_back), "points": points, "update": lambda *it: update(*it, a.put_back),
                "land": lambda *it: land(*it, a.without_godot), "remove": lambda *it: remove(*it, a.force)}[a.cmd](place, tid)
    except (Stop, OSError) as e:  # OSError: a full disk, a file that stays closed. To run the command again does no harm
        return ended(e, "worktree.py " + a.cmd, place, tid)


def _newest_saved():
    """For goes_on: what a `verify` goes by, and what a `land` has left."""
    for place in goes_on.named():
        with contextlib.suppress(Stop, OSError):
            said = git(place, "for-each-ref", "refs/heads/ticket/", fine=None).out
            return "\n".join(line for line in said.splitlines() if line.endswith(tuple("-" + word for word in sys.argv[2:] if records.is_ticket_id(word))))
    return ""


if __name__ == "__main__":
    try:
        # A landing brings the main branch into the ticket's itself, so nothing may stop it for that
        its = {"verify": {"of": _newest_saved}, "land": {"ends": _newest_saved}}.get("".join(sys.argv[1:2]))
        sys.exit(goes_on.run(main, "worktree.py", **its) if its else main())
    except KeyboardInterrupt:
        sys.exit("STOP it was ended with Ctrl+C. The same command goes on where this one was.")
