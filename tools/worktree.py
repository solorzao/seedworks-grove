"""One ticket, one copy of the game, one way back.

Controls: C12 (worktree isolation). On the way back C3, C5, C16 and C24 once more, for what has really changed, and the
checks of tools/checks.py (C7 to C9) for exactly what lands. C1 (no copy for a ticket that was never ready, no landing for
one that has lost what C1 asks for).
Principles: P2 (who builds does not grade), P3 (enforce, don't ask), P4 (small reversible steps), P5 (evidence).

  python tools/worktree.py create --project-dir <game> T-0001
  python tools/worktree.py save   --project-dir <game> T-0001 -m "what changed" [--put-back]
  python tools/worktree.py update --project-dir <game> T-0001 [--put-back]
  python tools/worktree.py verify --project-dir <game> T-0001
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
        that is still there with work that has not landed is taken up again.
save    commits everything in the copy, for whoever asks (factory_common.current_role). Each file that changed is judged
        first, by hooks/protect_tests.py and for that role, however it was written: what a builder's own program wrote went
        past the hooks and ends here. What only Godot writes (C24) may be saved, for tools/godot_run.py writes it; when such
        a file lies in a folder that this role may not write, that folder's rule holds. In tickets/ the builder may fill in
        the Evidence of its own ticket and nothing else. The commit ends with the lines Studio-Ticket and Studio-Role.
        --put-back takes back what this role may not change, and saves the rest.
update  brings the main branch into the copy. Where both changed the same lines, the places are marked in the files, and
        whoever solves them saves. land does the same by itself as long as there is nothing to solve. --put-back takes back
        what was brought in and is not saved.
verify  records the yes of qa, the reviewer or the person, for what is saved at that moment (event ticket.verified). What is
        saved later has no yes, and to send the ticket back takes the yes back.
land    brings the ticket into the game, one ticket at a time; see `land` below. The builder may not (C12).
list    shows each copy: the ticket's stage, whether all is saved, how far it is ahead of the main branch and behind it.
remove  takes the copy away. Refused while it holds something that is not saved or has not landed. With --force the branch
        stays when it has commits of its own, and what was not saved is kept for some weeks in a commit without a name.
        While a program has a file of the copy open, all of it stays, and the same command does it later.

A program that a builder writes and starts reaches past the hooks, and further than the ticket's copy: to what judges the
ticket. So `verify` and `land` stop (C3) when the studio's own files (STUDIO_OWN below), or tests/, SimTests/ and Assets/ in
the game's own folder, hold a change that is not committed.

A ticket's stage is kept in the game's own folder and nowhere else (tools/ticket.py move). So `save` puts the stage line
of a ticket in the copy back as it was, and Evidence written in the copy never meets another stage at the landing. And the
checks of a landing see every ticket in the stage that it has there.

Where the studio's guards do not run in a session, nobody can tell an agent from the person. There the builder's rules hold
for everybody: no test is saved, nobody says yes, nothing lands.

Every refusal ends with exit code 1 and says what to do next. Whatever stops a landing, the main branch and the files in
the main folder are then as they were before.
"""
import argparse
import collections
import contextlib
import os
import re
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
_PAUSES = (0.05, 0.1, 0.2, 0.4, 0.8, 1.6)  # seconds
_HELD = re.compile(r"Permission denied|Access is denied|used by another process|unable to unlink", re.I)
_MARKS = re.compile(r"^(?:<{7}|>{7})(?: |$)", re.M)  # what git puts around a place that both sides changed
_EVIDENCE = re.compile(r"^##[ \t]+Evidence[ \t]*$.*?(?=^##[ \t]|\Z)", re.S | re.M | re.I)  # as records.section_text reads it
_NO_TEXT = re.compile("[\0\udc80-\udcff]")  # in what `git` below gave: bytes that no UTF-8 text has
_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_GENERATED = re.compile(r"/(?:bin|obj|\.godot)/")  # .gitignore leaves these out for good reason

Said = collections.namedtuple("Said", "code out err")  # what a git command gave
Place = collections.namedtuple("Place", "game slug shown top prefix common branch role why")  # see find_place
Copy = collections.namedtuple("Copy", "ticket folder game branch")
Change = collections.namedtuple("Change", "letter path mode id")  # A new, D gone, M or T changed; the new mode, the new id
Commit = collections.namedtuple("Commit", "id parents says subject")  # says: the role in its last lines, or ""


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
    text = seen_from_studio(path)
    return text if re.fullmatch(r"[A-Za-z0-9_./:-]+", text) else '"%s"' % text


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


# --------------------------------------------------------------------------- git
def git(folder, *words, given="", index=None, fine=(0,)):
    """Run git in a folder and return what it Said. given: what it reads; index: another file than the folder's own index.

    Raises Stop with git's own words when it ends with a code that is not in `fine` (None: any is fine). Another git that is
    at work in the same repository holds a lock file for a moment: then this one waits and asks again.
    """
    program = shutil.which("git")
    if program is None:
        raise Stop("git was not found. Install it, and open a new console so that it is on the PATH.")
    env = {k: v for k, v in os.environ.items() if k.upper() not in _NOT_OURS}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LANGUAGE="en")
    if index:
        env["GIT_INDEX_FILE"] = str(index)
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
        if fine is None or said.code in fine:
            return said
        if pause is None or not _BUSY.search(said.err):
            break
        time.sleep(pause)
    raise Stop("git %s failed in %s:\n%s%s" % (
        words[0], folder, said.err or said.out.strip() or "exit code %s" % said.code,
        "\nAnother program may have the file open, such as Godot or an editor. Close it and run this again."
        if _HELD.search(said.err) else ""))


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
    slug, tid = fc.copy_of(str(game))
    if tid:
        beside = Path(str(game).rsplit(".worktrees", 1)[0])
        own = [beside / name for name in (game.name, slug) if (beside / name / "game.json").is_file()]
        raise Stop("%s is the copy of %s. Give the game's own folder%s."
                   % (game, tid, ": " + as_typed(own[0]) if own else ""))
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
        begun = under_way(game)
        raise Stop("%s is on no branch%s, so there is nothing a ticket could land on. %s" % (
            top, ", for a git %s has not ended" % begun if begun else " (git calls that a detached HEAD)",
            "End it first." if begun else "Go to the branch first: git switch <branch>."))
    if re.fullmatch(r"ticket/.+-T-[0-9]+", branch):
        raise Stop("%s is on %s, which is the branch of a ticket. What lands there is not in the game. Go back first:  "
                   "git -C %s switch -" % (top, branch, as_typed(top)))
    return Place(game, slug, as_typed(game), Path(top), prefix, Path(common), branch, *asking())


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


def open_copy(place, tid):
    """The copy of a ticket, there and in order. Else Stop, with what is wrong."""
    copy = copy_for(place, tid)
    if not copy.folder.is_dir():
        left = commit_of(place.top, "refs/heads/" + copy.branch)
        raise Stop("%s has no copy.%s Make one: %s" % (tid, " Its branch %s is still there, and create goes on from it."
                                                       % copy.branch if left else "", command(place, "create", tid)))
    said = git(copy.folder, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", fine=(0, 128)).out
    top, common = (said.split("\n") + ["", ""])[:2]
    if not _same(top, copy.folder) or not _same(common, place.common):  # git would answer for the studio around it
        raise Stop("%s is no copy that git knows. Look at what is in it. When nothing there is needed, delete the folder "
                   "and run create again." % copy.folder)
    if not git(copy.folder, "ls-files", "-z").out:
        raise Stop("the copy of %s is not whole: its making was cut off. Take it away and make it again: %s"
                   % (tid, command(place, "remove", tid, " --force")))
    begun = under_way(copy.folder)
    if begun and begun != "merge":
        raise Stop("a git %s was begun in the copy of %s and has not ended. End it, or take it back: git -C %s %s --abort"
                   % (begun, tid, as_typed(copy.folder), begun))
    branch = branch_of(copy.folder)
    if branch != copy.branch:
        raise Stop("the copy of %s is on %s and not on its own. Go back there: git -C %s switch %s"
                   % (tid, "the branch " + branch if branch else "no branch", as_typed(copy.folder), copy.branch))
    return copy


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


def settled_copy(place, tid, so):
    """The copy of a ticket with everything saved. `so` says what cannot be done otherwise."""
    copy = open_copy(place, tid)
    how = command(place, "save", tid, ' -m "..."')
    if under_way(copy.folder):
        raise Stop("%s was brought into the copy of %s and that is not saved yet, so %s. Solve what is marked in the files, "
                   "then:  %s\nOr take it back:  %s"
                   % (place.branch, tid, so, how, command(place, "update", tid, " --put-back")))
    left = unsaved(place, copy)
    if left:
        raise Stop("not everything in the copy of %s is saved, so %s:\n%s\nWhoever wrote it saves it: %s"
                   % (tid, so, some(in_game(place, path) for path in left), how))
    return copy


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
    try:
        events = [e for e in studio_events.read_log(tool_calls=False)[0] if e.get("project") == place.slug]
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


def saved_by(place):
    """{commit: the role that `save` made it for}, as the event log has it."""
    return {data_of(e).get("commit"): e.get("actor") for e in kept_events(place) if e.get("type") == "ticket.saved"}


# --------------------------------------------------------------------------- the commits of a ticket
def made_from(place, tid):
    """The commits of the main branch that a ticket's copy was made from, as far as they are here."""
    found = dict.fromkeys(str(data_of(e).get("commit")) for e in kept_events(place) if e.get("type") == "ticket.copied"
                          and e.get("ticket") == tid and e.get("actor") not in ("builder", "system"))
    return [commit for commit in found if _ID.fullmatch(commit) and commit_of(place.top, commit) == commit]


def own_commits(place, tid, tip, *seen):
    """[Commit] of a ticket, oldest first: what is in `tip`, and in none of the commits `seen` (the main branch).

    What the main branch held when the copy was made is not the ticket's either. The main branch may have the same work in
    other commits since then: "Squash and merge" on GitHub does that, and `git pull --rebase`.
    """
    said = git(place.top, "log", "--no-show-signature", "--reverse", "--topo-order",
               "--format=%H%x1f%P%x1f%(trailers:key=Studio-Role,valueonly,separator=%x2C)%x1f%s%x1e",
               tip, "--not", *seen, *made_from(place, tid))
    found = []
    for entry in said.out.split("\x1e"):
        parts = entry.strip("\r\n").split("\x1f", 3)
        if len(parts) == 4:
            found.append(Commit(parts[0], parts[1].split(), parts[2].strip().lower(), parts[3]))
    return found


def brought_in(place, tid, ours, theirs):
    """The commit that git gets when the main branch, `theirs`, comes into a ticket's branch, `ours`: most often `theirs`.

    "Squash and merge" on GitHub and `git pull --rebase` write what the main branch had when the copy was made into other
    commits. Git would then compare both sides with how it was before all of that, and stop wherever it has gone on since.
    So it is told that the main branch follows the commit that the copy was made from. Not so when the main branch has
    nothing of that work in one of the files: then that work is not in there, and comes with the ticket.
    """
    for old in reversed(made_from(place, tid)):
        if holds(place.top, ours, old) and not holds(place.top, theirs, old):
            begin = git(place.top, "merge-base", old, theirs, fine=(0, 1)).out.strip()
            has = {change.path for change in between(place.top, begin, theirs)} if begin else ()
            if begin and all(change.path in has for change in between(place.top, begin, old)):
                return git(place.top, "commit-tree", theirs + "^{tree}", "-p", old, "-m", "as if it followed").out.strip()
    return theirs


def merged(place, tid, ours, theirs):
    """(tree, [files]) of bringing the main branch into a ticket's. The files are those in which both changed the same
    lines: in the tree they hold both versions, with git's marks around them. No branch and no file is touched."""
    said = git(place.top, "merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", ours,
               brought_in(place, tid, ours, theirs), fine=(0, 1))
    names = said.out.split("\0")
    if not _ID.fullmatch(names[0]):  # it ends with 1 for a conflict, and for a name that is no commit too
        raise Stop("git could not bring %s and %s together: %s" % (ours[:7], theirs[:7], said.err or "it does not say why"))
    files = list(dict.fromkeys(name for name in names[1:] if name))
    return names[0], (files or ["(git does not say which)"]) if said.code else []


def named(commits):
    return some('%s "%s"' % (commit.id[:7], commit.subject[:70]) for commit in commits)


def is_plain_merge(place, tid, commit, main):
    """True for a merge that brought the main branch in and in which nobody decided anything: git makes the same again."""
    if len(commit.parents) != 2 or not holds(place.top, main, commit.parents[1]):
        return False
    tree, both = merged(place, tid, *commit.parents)
    return not both and tree == tree_of(place.top, commit.id)


def wrong_commits(place, copy, commits):
    """[(Commit, the role it counts for, what `judge` found)] of the commits that hold what their author may not change.

    A commit counts for the role in its last line only when the event log knows that `save` made it for that role. Any other
    counts as the builder's: whoever commits by hand can write any line into it. A merge is judged by what it holds beyond
    what git itself makes of the two sides.
    """
    saved, found = saved_by(place), []
    for commit in commits:
        role = commit.says if commit.says in fc.ACTORS and saved.get(commit.id) == commit.says else "builder"
        if len(commit.parents) == 2:
            before = merged(place, copy.ticket, *commit.parents)[0]
        elif commit.parents:  # of a merge of three or more, all that the others brought counts
            before = commit.parents[0]
        else:
            before = git(copy.folder, "hash-object", "-t", "tree", "--stdin").out.strip()  # nothing at all
        wrong = judge(place, copy, role, before, commit.id)
        if wrong:
            found.append((commit, role, wrong))
    return found


def all_allowed(place, copy, main, commits, otherwise):
    """Raise Blocked, beginning with `otherwise`, when one of the ticket's commits holds what its author may not change."""
    found = wrong_commits(place, copy, commits)
    if not found:
        return
    lines, base = [], git(copy.folder, "merge-base", main, "HEAD").out.strip()
    for commit in made_from(place, copy.ticket):
        base = commit if holds(copy.folder, commit, base) and holds(copy.folder, "HEAD", commit) else base
    for commit, role, _ in found:
        whose = "it is by " + role
        if role == "builder" and commit.says != role:
            whose = "it counts as the builder's, for no save of this tool made it" if not commit.says else \
                "it says that it is by %s, but the event log knows no such save, so it counts as the builder's" % commit.says
        lines.append('%s "%s": %s' % (commit.id[:7], commit.subject[:60], whose))
    wrong = [item for _, _, items in found for item in items]
    folder = as_typed(copy.folder)
    raise Blocked(wrong[0][0], (
        "%s: on its branch files were changed by somebody who may not change them.\n%s\n%s\nqa decides what is right. This "
        "makes all of the ticket's commits unsaved changes again, and loses nothing:  git -C %s reset --soft %s\nThen qa "
        "looks through them (git -C %s diff --cached), puts right what is wrong, and saves them in its own name:  %s") % (
            otherwise, some(lines), told_off(place, wrong), folder, base[:12], folder,
            command(place, "save", copy.ticket, ' -m "..."')),
        commits=[commit.id for commit, _, _ in found][:SHOWN],
        files=[in_game(place, change.path) for _, change, _ in wrong][:SHOWN])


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
                word = "new" if state == "??" or "A" in state else "gone" if "D" in state else "changed"
                found.append("%-8s %s" % (word, seen_from_studio(Path(top) / path)))
                where.setdefault(top, set()).add(prefix + inside.split("/")[0])
    return found, where, unseen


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
    look, back = [], []
    for top, names in where.items():
        at = "" if _same(top, fc.studio_root()) else "-C %s " % as_typed(top)
        names = " ".join(as_typed(name) for name in sorted(names))
        look.append("To look at it:  git %sdiff HEAD -- %s" % (at, names))
        back.append("When it is not, this takes it back and keeps it aside:  git %sstash push -u -- %s" % (at, names))
    then = ("The person decides. When the change is right, commit it.\n%s\nThen run this again." % "\n".join(back)
            if place.role == "human" else "Leave it as it is, and name it in your answer: the person decides whether it is "
            "committed or taken back.")
    raise Blocked("C3", "C3 spec change control (P3, P2): %s, for something outside its copy was changed and is not "
                  "committed. No hook sees what a program does that a builder starts, so somebody has to look at it first.\n"
                  "%s\n%s\n%s" % (otherwise, some(found), "\n".join(look), then),
                  files=[line.split(None, 1)[1] for line in found][:SHOWN])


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
    """The yes to what the branch holds: nothing has come to it since but the main branch. Else Stop."""
    lacks = []
    for yes in said_yes(place, copy.ticket):
        commit = data_of(yes)["commit"]
        whose = "the yes of %s was for %s" % (yes["actor"], commit[:7])
        if commit_of(place.top, commit) != commit or not holds(place.top, tip, commit):
            lacks.append("%s, and that is not on the branch any more." % whose)
            continue
        since = [c for c in own_commits(place, copy.ticket, tip, main, commit)
                 if not is_plain_merge(place, copy.ticket, c, main)]
        if not since:
            return yes
        lacks.append("%s, and this was saved after it.\n%s" % (whose, named(since)))
    raise Stop("%s has not landed: %s\nqa looks at what is saved now, and says yes with:  %s" % (
        copy.ticket, (lacks + ["nobody has said yes to it, or it was sent back since then."])[0],
        command(place, "verify", copy.ticket)))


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
    """The files of the game that a copy would lack, or have as they were. What every ticket changes on its way in the main
    folder does not count: the stage line of a ticket, and the event log."""
    logs = [os.path.normcase(str(Path(path).resolve())) for path in (fc.events_path(), fc.trace_path())]
    return [path for path in changes(place.top, place.prefix)
            if os.path.normcase(str((place.top / path).resolve())) not in logs and not _only_its_stage(place, path)]


def create(place, tid):
    refused = fc.guards_seen()
    if refused:
        raise Blocked("C12", "%s gets no copy: %s." % (tid, refused.rstrip(".")))
    stage = stage_of(place, tid)
    if stage not in MAY_HAVE_A_COPY:
        raise Blocked("C1", "%s gets no copy: it is in stage %s. %s" % (
            tid, stage, "Its work is in the game." if stage == "done" else "A ticket gets one when it is ready:  "
            "python tools/ticket.py move --project-dir %s %s ready" % (place.shown, tid)))
    copy = copy_for(place, tid)
    with one_at_a_time(place, "studio-copies", 60, "%s got no copy: another command is making or removing one." % tid):
        if copy.folder.is_dir() and any(copy.folder.iterdir()):
            open_copy(place, tid)  # says what is wrong when it is not in order
            raise Stop("%s has its copy already: %s" % (tid, as_typed(copy.game)))
        left = not_committed(place)
        if left:
            raise Stop("%s gets no copy: a copy is made from the last commit, and that does not have these files as they "
                       "are now.\n%s\nCommit them first, in %s: git add, then git commit." % (tid, some(left), place.top))
        head = commit_of(place.top, "HEAD")
        paths = files_of(place.top, head, place.prefix)
        lacks = [path for path in (place.prefix + "game.json", ticket_file(place, tid)) if path not in paths]
        if lacks:
            raise Stop("%s gets no copy: the last commit does not hold these files, because .gitignore names them.\n%s"
                       % (tid, some(lacks)))
        known = known_folders(place)
        _sweep(copy)
        elsewhere = [folder for folder, branch in known.items() if branch == copy.branch and folder != copy.folder]
        if elsewhere:
            raise Stop("%s gets no copy: its branch %s is in use in %s." % (tid, copy.branch, elsewhere[0]))
        if copy.folder in known:  # what was in it was deleted by hand
            held = _take_away(place, copy)
            if held:
                raise Stop("%s gets no copy. %s" % (tid, held))
        old = commit_of(place.top, "refs/heads/" + copy.branch)
        kept = own_commits(place, tid, old, head) if old else []
        _make(place, copy, head, old, bool(kept))
        begin = git(place.top, "merge-base", old, head, fine=(0, 1)).out.strip() if kept else ""
    event = note(place, tid, "ticket.copied", "its copy is made", commit=begin or head, branch=copy.branch,
                 onto=place.branch, path=seen_from_studio(copy.game))
    ticket_tool._say_when_unlogged(event, "The copy of " + tid, "made")
    if kept:
        print("%s has a copy again. Its branch was still there with work that has not landed, and it goes on from that:\n%s"
              % (tid, named(kept)))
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


def _make(place, copy, head, old, go_on):
    """Make the copy, on its old branch as it is (go_on) or on one that begins at `head`. When it fails nothing is left.

    A part of a repository has .gitattributes of the whole beside it. Without it git would not know here how the event log is
    merged, and a ticket that changed one script could stop at the log.
    """
    how = [copy.folder, copy.branch] if go_on else ["-B", copy.branch, copy.folder, head]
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
        raise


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


def _all_taken(copy):
    """Take everything in the copy into git's index. Returns the tree of it."""
    git(copy.folder, "add", "-A", "--sparse")
    return git(copy.folder, "write-tree").out.strip()


def _keep_aside(copy, tree, why):
    """Keep a state of the copy in a commit that is on no branch. Git throws such a commit away after some weeks."""
    return git(copy.folder, "commit-tree", tree, "-p", "HEAD", "-F", "-", given=why + "\n").out.strip()


def _put_back(place, copy, base, refused):
    """Make each of these files again what it is in `base`."""
    for _, change, _ in refused:
        if change.letter == "A":
            git(copy.folder, "rm", "-q", "-f", "--cached", "--sparse", "--", change.path)
            (copy.folder / change.path).unlink(missing_ok=True)
        else:
            git(copy.folder, "checkout", "-q", "--ignore-skip-worktree-bits", base, "--", change.path)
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
                "say so: %s solves what is marked, and saves all of it." % (who, who))
    more = "If they changed by accident, the same command with --put-back makes them what they were and saves the rest."
    if role == "builder" and {control for control, _, _ in refused} & {"C3", "C5"}:
        return "If qa wrote them, qa saves them first. %s If a test or the spec is wrong, stop and say so." % more
    return more


def save(place, tid, messages, back=False):
    role = place.role
    text = commit_text(messages, tid, role)
    with one_at_a_time(place, "studio-saving", 60, "%s was not saved: another command is saving at this moment." % tid):
        copy = open_copy(place, tid)
        head, merge = commit_of(copy.folder, "HEAD"), commit_of(copy.folder, "MERGE_HEAD")
        base, both = merged(place, tid, head, merge) if merge else (head, [])
        for name in _stage_lines_back(place, copy, base):
            print("The stage of a ticket is kept in the game's own folder, so the stage line of %s in the copy was put "
                  "back." % name)
        tree = _all_taken(copy)
        refused = judge(place, copy, role, base, tree)
        if refused and back and not any(change.path in both or change.mode == "160000" for _, change, _ in refused):
            aside = _keep_aside(copy, tree, "%s: all that was in the copy before some of it was put back" % tid)
            _put_back(place, copy, base, refused)
            print("Put back, because role '%s' may not change them:\n%s\nEverything as it was before is kept for some "
                  "weeks:  git -C %s show %s" % (role, some(in_game(place, change.path) for _, change, _ in refused),
                                                as_typed(copy.folder), aside[:12]))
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
            return 0
        git(copy.folder, "commit", "-q", "--cleanup=whitespace", "-F", "-", given=text)
        commit = commit_of(copy.folder, "HEAD")
    files = [in_game(place, change.path) for change in between(copy.folder, base, commit)]
    subject = text.split("\n")[0]
    lost = fc.not_written(note(
        place, tid, "ticket.saved", "%s saved %s: %s" % (role, counted(len(files), "file"), subject), commit=commit,
        role=role, files=files[:2 * SHOWN], count=len(files), message=subject))
    print("Saved for %s as %s, %s:\n%s" % (role, commit[:7], counted(len(files), "file"), some(files)))
    answers = judge(place, copy, "builder", base, commit) if role != "builder" else []
    if answers:  # what a builder's program left in the copy would come in under another name
        which = some(in_game(place, change.path) for _, change, _ in answers)
        print("The builder may not change %s, so %s answers for them now%s\nIf you did not write one of them, somebody left "
              "it there. Put it back as it was (git checkout HEAD~1 -- <file>, or delete a new one), and save again."
              % (("these files", role, ".") if len(answers) == len(files) else ("some of these files", role, ":\n" + which)))
    if lost:
        print("WARNING: the event log has no line about this save: %s.%s" % (lost, "" if role == "builder" else " So the "
              "landing will take this commit for the builder's; when it stops at it, it says what to do."))
    said = git(copy.folder, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    ignored = [in_game(place, path) for path in said.out.split("\0") if not _GENERATED.search("/" + path)]
    ignored = [path for path in ignored if path.startswith(("Assets/", "SimTests/", "tests/"))]
    if ignored:
        print("Left out, because .gitignore names them, so the game will not have them:\n%s" % some(ignored))
    return 0


# --------------------------------------------------------------------------- the main branch comes into the copy
def main_tip(place):
    return commit_of(place.top, "refs/heads/" + place.branch)


def lands_here(place, copy):
    """Raise Stop when the main folder has gone to another branch than the one the copy was made from."""
    said = git(place.top, "for-each-ref", "--format=%(upstream)", "refs/heads/" + copy.branch)
    onto, now, top = said.out.strip().replace("refs/heads/", "", 1), place.branch, as_typed(place.top)
    if onto and onto != now:
        back = "Let"
        if commit_of(place.top, "refs/heads/" + onto):
            back = "Go back there:  git -C %s switch %s\nOr let" % (top, onto)
        raise Stop("the copy of %s was made from the branch %s, and %s is on %s now. %s the ticket land on %s:  git -C %s "
                   "branch --set-upstream-to=%s %s" % (copy.ticket, onto, place.top, now, back, now, top, now, copy.branch))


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
    if holds(copy.folder, tip, main):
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
    forward(copy.folder, tip, commit, "%s could not be brought into the copy of %s" % (place.branch, copy.ticket))
    return commit


def update(place, tid, back=False):
    if back:
        copy = open_copy(place, tid)
        if not under_way(copy.folder):
            raise Stop("nothing was brought into the copy of %s that is not saved, so there is nothing to take back." % tid)
        with one_at_a_time(place, "studio-saving", 60, "%s was left as it is: another command is saving." % tid):
            # Into git's index first: git takes nothing back once a file that was brought in has changed after that.
            aside = _keep_aside(copy, _all_taken(copy), "%s: all that was in the copy with %s" % (tid, place.branch))
            git(copy.folder, "merge", "--abort")
        print("The copy of %s is again as it was saved last (%s).\nEverything as it was before is kept for some weeks:  "
              "git -C %s show %s" % (tid, commit_of(copy.folder, "HEAD")[:7], as_typed(copy.folder), aside[:12]))
        return 0
    copy = settled_copy(place, tid, "%s cannot be brought in" % place.branch)
    lands_here(place, copy)
    tip, main = commit_of(copy.folder, "HEAD"), main_tip(place)
    if holds(copy.folder, tip, main):
        print("The copy of %s has everything that is in %s (%s)." % (tid, place.branch, main[:7]))
        return 0
    tree, both = merged(place, copy.ticket, tip, main)
    if not both:
        print("%s (%s) is in the copy of %s now, as %s. There was nothing to solve. See whether both work together:  python "
              "tools/checks.py %s --godot"
              % (place.branch, main[:7], tid, bring_in(place, copy, main, tip)[:7], as_typed(copy.game)))
        return 0
    found, theirs = to_solve(place, copy, main, tree, both), brought_in(place, tid, tip, main)
    said = git(copy.folder, "merge", "-q", "--no-ff", "--no-commit", theirs, fine=(0, 1))
    if under_way(copy.folder) != "merge":
        raise Stop("git could not bring %s into the copy of %s: %s" % (place.branch, tid, said.err or said.out.strip()))
    if theirs != main:  # what will be saved comes from the main branch itself
        (git_home(copy.folder) / "MERGE_HEAD").write_text(main + "\n", encoding="ascii", newline="\n")
    for path in both:
        if _by_godot(copy, path):
            there = _in_commit(copy.folder, main, path)
            git(copy.folder, *(["checkout", "-q", main, "--", path] if there else ["rm", "-q", "-f", "--", path]))
    print("%s (%s) is in the copy of %s now, and not saved yet. The ticket and %s changed the same lines. Who solves it "
          "stands behind each file.\n%s" % (place.branch, main[:7], tid, place.branch, told_solvers(found)))
    print("In the files the ticket's version stands between <<<<<<< and =======, that of %s between ======= and >>>>>>>. "
          "Make one text of the two so that both work, take the marks out, and run the checks. Then:  %s"
          % (place.branch, command(place, "save", tid, ' -m "..."')))
    last = max((who for _, who, _ in found), key=("builder", "qa", "the person").index)
    if last != "builder":
        print("%s saves, after everything is solved: nobody else may save each of these files." % last)
    print("To take all of this back:  %s" % command(place, "update", tid, " --put-back"))
    return 0


# --------------------------------------------------------------------------- verify
def verify(place, tid):
    role = place.role
    if role not in JUDGES:
        raise Blocked("C5", "C5 test protection (P2): role '%s' cannot say yes to %s. Whoever builds does not grade: qa, "
                      "the reviewer or the person says it." % (role, tid))
    stage = stage_of(place, tid)
    if stage not in MAY_LAND:
        raise Stop("%s is in stage %s, so there is nothing to say yes to yet. First:  python tools/ticket.py move "
                   "--project-dir %s %s qa" % (tid, stage, place.shown, tid))
    copy = settled_copy(place, tid, "nobody could tell what the yes is for")
    main, tip = main_tip(place), commit_of(copy.folder, "HEAD")
    commits = own_commits(place, tid, tip, main)
    if not commits:
        raise Stop("in the copy of %s nothing is saved that %s does not have, so there is nothing to say yes to."
                   % (tid, place.branch))
    nothing_outside(place, "%s cannot have a yes" % tid)
    all_allowed(place, copy, main, commits, "%s cannot have a yes" % tid)
    lost = fc.not_written(note(place, tid, "ticket.verified", "%s says yes to %s" % (role, tip[:7]), commit=tip, role=role,
                               sent_back=times_sent_back(kept_events(place), tid)))
    if lost:
        raise Stop("the yes was not recorded: %s." % lost)
    print("The yes of %s to %s is recorded, for %s and for nothing that is saved later:\n%s"
          % (role, tid, tip[:7], named(commits)))
    print("Next:  %s" % command(place, "land", tid))
    return 0


# --------------------------------------------------------------------------- land
def land(place, tid, without_godot=False):
    """Bring a ticket into the game, one ticket at a time.

    1. The ticket is in review or qa, and everything in its copy is saved.
    2. Each commit of the ticket holds only what its author may change (`wrong_commits`), and nothing outside its copy was
       changed that nobody has committed (`nothing_outside`). That is looked at once more after 6.
    3. qa, the reviewer or the person said yes to it, and nothing was saved since (`approved`). That too once more after 6.
    4. The main branch comes into the copy. When both changed the same lines the landing ends here.
    5. The checks pass on exactly that commit (`check`).
    6. The main branch has not moved meanwhile. When it has, again from 4.
    7. The main branch and the main folder go to that commit, when nothing is in the way there.
    8. The ticket moves to done, that and the event log are committed, and the copy and its branch go (`finish`).
    """
    if place.role == "builder":
        raise Blocked("C12", "C12 worktree isolation (P4, P2): the builder does not land its own work. %s lands after qa's "
                      "yes. Move it to review and end your work." % tid)
    with one_at_a_time(place, "studio-landing", None, "%s has not landed: another ticket is landing at this moment." % tid):
        copy, main = copy_for(place, tid), main_tip(place)
        tip = commit_of(place.top, "refs/heads/" + copy.branch)
        inside = [yes for yes in said_yes(place, tid) if _is_in(place, main, data_of(yes)["commit"])]
        if inside and (tip is None or _is_in(place, main, tip)):  # cut off before, or merged by hand
            return finish(place, copy, tip or data_of(inside[0])["commit"], inside[0], None, None)
        stage, lacks = stage_of(place, tid), ticket_tool.c1_problems(read_ticket(place, tid)[1])
        if stage not in MAY_LAND:
            raise Stop("%s has not landed: it is in stage %s. A ticket lands from review or qa, after a yes." % (tid, stage))
        if lacks:  # it could not go to done
            raise Blocked("C1", "C1 ticket contract (P1): %s has not landed, for nothing stands in these sections of the "
                          "ticket: %s. Write them first." % (tid, ", ".join(lacks)))
        copy = settled_copy(place, tid, "it cannot land")
        begun = under_way(place.top)
        if begun:
            raise Stop("%s has not landed: a git %s was begun in %s and has not ended. End it first."
                       % (tid, begun, place.top))
        lands_here(place, copy)
        commits = own_commits(place, tid, tip, main)
        if not commits:
            raise Stop("%s has not landed: nothing is saved in its copy that %s does not have. When its work is in the game "
                       "already, that is all:  python tools/ticket.py move --project-dir %s %s done" % (
                           tid, place.branch, place.shown, tid))
        nothing_outside(place, "%s has not landed" % tid)
        all_allowed(place, copy, main, commits, "%s has not landed" % tid)
        yes = approved(place, copy, main, tip)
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
            raise Stop("%s has not landed: %s has moved %d times while the checks ran. Nothing in the game was changed. "
                       "Run this again when nobody else is committing." % (tid, place.branch, ROUNDS))
        if commit_of(copy.folder, "HEAD") != tip or unsaved(place, copy):
            raise Stop("%s has not landed: somebody wrote in its copy while the checks ran. Nothing in the game was changed."
                       % tid)
        if find_place(place.game).branch != place.branch:
            raise Stop("%s has not landed: %s went to another branch while the checks ran." % (tid, place.top))
        nothing_outside(place, "%s has not landed" % tid, first=False)  # the checks have run what the builder wrote
        yes = approved(place, copy, main, tip)  # somebody may have sent the ticket back meanwhile
        nothing_in_the_way(place, copy, main, tip)
        _into_the_game(place, copy, main, tip)
        return finish(place, copy, tip, yes, checks, godot)


def _is_in(place, main, commit):
    return commit_of(place.top, commit) == commit and holds(place.top, main, commit)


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
    """Raise Stop when the main folder holds something that is not committed at a place where the landing would write."""
    now = changes(place.top, place.prefix)
    known = {path.casefold() for path in files_of(place.top, main, place.prefix)}
    found = []
    for change in between(place.top, main, commit):
        if change.path in now:
            if change.path == ticket_file(place, copy.ticket) and _only_its_stage(place, change.path):
                continue
            same = change.letter != "D" and _id_of(place.top, change.path) == change.id
            found.append(change.path + ("  (just what the ticket brings, so it can be thrown away)" if same else ""))
        elif change.letter == "A" and change.path.casefold() not in known and os.path.lexists(str(place.top / change.path)):
            found.append(change.path + "  (.gitignore names it)")  # git would write over it without a word
    if found:
        raise Stop("%s has not landed, and nothing in the game was changed: these files in %s are not committed, and the "
                   "ticket changes them too.\n%s\nCommit them, or put them away, and run this again."
                   % (copy.ticket, place.top, some(found)))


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


def forward(folder, old, new, otherwise):
    """Take a folder and the branch it is on from the commit `old` to a later one, `new`.

    When that fails everything is put back as it was, and it raises Stop, beginning with `otherwise`.
    """
    changed = between(folder, old, new)
    held = _held_open(folder, changed)
    if held:
        raise Stop("%s, and nothing was changed: another program has these files open.\n%s\nClose it (Godot, an editor), "
                   "and run this again." % (otherwise, some(held)))
    try:
        said = git(folder, "merge", "--ff-only", "--no-autostash", "-q", new, fine=None)
    except BaseException:  # Ctrl+C
        _taken_back(folder, changed, old)
        raise
    if said.code == 0 and commit_of(folder, "HEAD") == new:
        return
    left = _taken_back(folder, changed, old)
    now = "What it had written was put back as it was." if not left else (
        "Some of them could not be put back as they were:\n%s\nClose the program that has them open. Then, for each:  "
        "git -C %s checkout -- <file>" % (some(left), as_typed(folder)))
    raise Stop("%s: git could not write the files in %s. %s\ngit says: %s" % (otherwise, folder, now, said.err or "nothing"))


def _taken_back(folder, changed, old):
    """After `forward` broke off: put back the files that git had already written. Returns those that are not as they were.

    Git moves the branch last, so that is where it was. None of the files had changes that were not committed. So one that is
    now as the new commit has it was written by git, and one that is anything else is the work of somebody else.
    """
    for _ in range(2):  # a program may have let go of a file meanwhile
        now = changes(folder)
        for change in changed:
            file = folder / change.path
            written = not file.exists() if change.letter == "D" else _id_of(folder, change.path) == change.id
            if change.path in now and written:
                if change.letter == "A":
                    with contextlib.suppress(OSError):
                        file.unlink()
                        os.removedirs(str(file.parent))  # the folders above it, as long as they are empty
                else:
                    git(folder, "checkout", "-q", old, "--", change.path, fine=None)
    now = changes(folder)
    return [change.path for change in changed if change.path in now]


def _into_the_game(place, copy, main, commit):
    """The main branch and the main folder go to the commit that was checked.

    The ticket's stage is changed there and not committed. Git stops at such a file when the commit has another version of
    it, so the ticket is what was committed for that moment, and gets its stage back after it.
    """
    path, otherwise = ticket_file(place, copy.ticket), "%s has not landed" % copy.ticket
    if path not in changes(place.top, path) or path not in [change.path for change in between(place.top, main, commit)]:
        return forward(place.top, main, commit, otherwise)
    file, stage = place.top / path, stage_of(place, copy.ticket)
    data = file.read_bytes()
    try:
        git(place.top, "checkout", "-q", "HEAD", "--", path)
        forward(place.top, main, commit, otherwise)
    finally:
        if main_tip(place) == commit:
            data = with_stage(records.read_text(file, errors="surrogateescape"), stage).encode("utf-8", "surrogateescape")
        if not file.exists() or file.read_bytes() != data:  # a program that has it open has stopped git before it wrote
            records.write_atomic(file, data, own_temp=True)


def finish(place, copy, commit, yes, checks, godot):
    """The work is in the main branch. What is left: the stage, the event, a commit of both, and the copy goes.

    Each step is done only when it was not done before. So a landing that was cut off is ended by running it again.
    checks is None when the work was in the main branch already.
    """
    tid, again = copy.ticket, "It is in the game (%s). Put that right and run this again: it does what is left." % commit[:7]
    news = stage_of(place, tid) != "done"
    if news and ticket_tool.move_ticket(place.game, tid, "done"):
        raise Stop("%s could not be moved to done. %s" % (tid, again))
    commits = [data_of(e)["commit"] for e in said_yes(place, tid)]
    if not any(e.get("type") == "ticket.landed" and data_of(e).get("verified") in commits for e in kept_events(place)):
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
    now, paths = changes(place.top), [ticket_file(place, tid)]
    if not news and paths[0] not in now:
        return None
    with contextlib.suppress(ValueError):  # of a game with a repository of its own the log is the studio's
        paths.append(Path(fc.events_path()).resolve().relative_to(place.top.resolve()).as_posix())
    paths = [path for path in paths if path in now]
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
    if "locked" in worktrees(place).get(copy.folder, {}):
        return "somebody told git to keep it, with git worktree lock. Take that back (git worktree unlock)"
    if copy.folder.exists():
        gone = copy.folder.with_name("%s%04x" % (GONE, time.time_ns() // 10 ** 6 % 0x10000))  # hardly longer than its name
        try:
            records._past_a_meeting(lambda: os.rename(str(copy.folder), str(gone)))
        except OSError as e:
            return ("a program has a file of it open or is in its folder, such as Godot, an editor or a console (%s). "
                    "Close that" % (e.strerror or e))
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
            except Stop as e:
                return "Its copy was left alone: %s" % e
            if left:
                return ("Its copy was left alone, for something in it is not saved. When nobody needs that:  %s --force"
                        % again)
        held = _drop(place, copy)
        if held:
            return "Its copy is still there, and nothing in it has changed: %s, then:  %s" % (held, again)
    elif copy.folder.exists():
        return UNKNOWN % copy.folder
    ours, main = "refs/heads/" + copy.branch, "refs/heads/" + place.branch
    in_use = copy.branch in known_folders(place).values()
    if commit_of(place.top, ours) and not in_use and not own_commits(place, copy.ticket, ours, main):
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
        own = own_commits(place, tid, tip, "refs/heads/" + place.branch) if tip else []
        if not known and copy.folder.exists():
            raise Stop(UNKNOWN % copy.folder)
        if not known and tip is None:
            raise Stop("%s has no copy." % tid)
        there = known and copy.folder.is_dir()
        whole = there and git(copy.folder, "ls-files", "-z", fine=(0, 128)).out != ""
        left = list(unsaved(place, copy)) if whole else []
        why = ["Not saved:\n" + some(in_game(place, path) for path in left)] if left else []
        why += ["It is not whole, for its making was cut off."] if there and not whole else []
        why += ["Not landed:\n" + named(own)] if own else []
        if why and not force:
            raise Stop("the copy of %s was left alone.\n%s\nTo take it away all the same:  %s"
                       % (tid, "\n".join(why), command(place, "remove", tid, " --force")))
        aside = None
        if left:
            with contextlib.suppress(Stop):  # what git cannot take in cannot be kept
                aside = _keep_aside(copy, _all_taken(copy), "%s: what was not saved when its copy was taken away" % tid)
        held = _take_away(place, copy, force)
        if held:
            raise Stop("%s: %s" % (tid, held))
    event = note(place, tid, "note", "its copy is taken away", path=seen_from_studio(copy.game), branch=copy.branch,
                 commits=[commit.id for commit in own][:SHOWN])
    ticket_tool._say_when_unlogged(event, "The copy of " + tid, "taken away")
    print("The copy of %s is taken away." % tid if known else "%s has no copy any more." % tid)
    if left:
        print("What was not saved is kept for some weeks:  git -C %s show %s" % (as_typed(place.top), aside[:12]) if aside
              else "What was not saved could not be kept.")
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
        ours, main, ahead, behind = "refs/heads/" + copy.branch, "refs/heads/" + place.branch, "?", "?"
        if commit_of(place.top, ours):
            ahead = len(own_commits(place, tid, ours, main))
            behind = git(place.top, "rev-list", "--count", main, "--not", ours).out.strip()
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
        if name == "land":
            s.add_argument("--without-godot", action="store_true", help="GODOT_BIN is not set, and it lands all the same")
        if name == "remove":
            s.add_argument("--force", action="store_true", help="also when something is not saved or has not landed")
    a = ap.parse_args(argv)
    tid = getattr(a, "ticket", None)
    try:
        if tid is not None and not records.is_ticket_id(tid):
            raise Stop("%r is not a ticket id. Use the form T-0001." % (tid,))
        place = find_place(a.project_dir)
        mine = os.environ.get("STUDIO_TICKET")
        if place.role == "builder" and None not in (tid, mine) and records.is_ticket_id(mine) and mine != tid:
            raise Blocked("C12", "C12 worktree isolation (P4): this builder is at work on %s, so it leaves %s alone."
                          % (mine, tid))
        if a.cmd == "save":
            return save(place, tid, a.message, a.put_back)
        if a.cmd == "update":
            return update(place, tid, a.put_back)
        if a.cmd == "land":
            return land(place, tid, a.without_godot)
        if a.cmd == "remove":
            return remove(place, tid, a.force)
        if a.cmd == "list":
            return list_copies(place)
        return {"create": create, "verify": verify}[a.cmd](place, tid)
    except Blocked as e:
        sys.stdout.flush()
        fc.emit("control.blocked", str(e).split("\n")[0], project=place.slug, actor=place.role, ticket=tid,
                control=e.control, status="blocked", data=dict(e.data, command="worktree.py " + a.cmd))
        sys.stderr.write("BLOCKED [%s] %s%s\n" % (e.control, e, "" if a.cmd == "create" else place.why))
    except (Stop, OSError) as e:  # OSError: a full disk, a file that stays closed. To run the command again does no harm
        sys.stdout.flush()
        sys.stderr.write("STOP %s\n" % e)
    return 1


if __name__ == "__main__":
    sys.exit(main())
