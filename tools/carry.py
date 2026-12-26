"""Carries the work between this computer and GitHub, so that it goes on at home and in the cloud.

Controls: C12 (worktree isolation): a ticket goes on from where it was left, on whichever computer that was.
Principles: P4 (small reversible steps), P5 (evidence).

  python tools/carry.py fetch [--project-dir <game>]
  python tools/carry.py push  [--project-dir <game>]

It carries the studio's repository with all the games in it, or with --project-dir a game's own one that lies outside the
studio. "Here" is the branch that its folder is on: main at home, one with another name in the cloud. "There" is `origin`,
the person's own repository on GitHub: its branch main, and beside it a branch for each ticket in work, ticket/<slug>-T-0001.

fetch  brings what is there and not here. main is merged into the branch here. A ticket's branch is made, or goes on, in its
       copy too; one whose work has landed or was given up stays there. What no commit holds here stays in its files. When both
       sides have changed the same lines nothing is written, and the files are named. Then it says what is new, and of a
       ticket that waits for the person also why. In a clone that has only the newest commits, as in the cloud, the older ones
       come too, for `worktree.py` goes by them. What lies on GitHub beside its place, as aside/..., is named until a branch here
       holds it or it is deleted there.
push   commits the event log and the stages of the tickets, does what fetch does, and gives GitHub main and the tickets'
       branches. What GitHub holds other work on goes there beside it, as aside/<name>-<commit>, so nothing is on this computer
       alone; from the cloud also what `git stash` has put aside there. Then it says what stays here all the same. Refused
       while `origin` is the studio that everybody begins with, and while a decision of the person's is not committed.

Nothing is ever deleted or pushed with force. Only the person and the conversation with them carry: an agent keeps to its
ticket. Ends with exit code 1 when something could not be carried to its place, and says what helps.
"""
import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import studio_view  # noqa: E402
import worktree as wt  # noqa: E402
from worktree import Blocked, Stop, commit_of, git, holds, some  # noqa: E402

EVERYBODYS = re.compile(r"(?:^|[/:])solorzao/seedworks-grove(?:\.git)?/?$", re.I)  # the studio that everybody begins with
THERE = "refs/remotes/origin/"
ROUNDS = 3  # somebody may push between the look and the push
NEWS = 40  # commits that are named
_TICKET = re.compile(r"(?:.+/)?tickets/T-[0-9]+\.md")
_LAST_LINES = re.compile(r"(?:Co-Authored-By|Claude-Session|Studio-\w+): ")  # of a commit's text; they are not for the person


def find(project_dir):
    """The repository as the functions of worktree.py take it: a Place whose game is all of it."""
    top, common, _, branch = wt.repository(Path(project_dir or fc.studio_root()).resolve())
    begun = wt.under_way(top)
    if begun:
        raise Stop("a git %s was begun in %s and has not ended. End it, or take it back:  git -C %s %s --abort" % (begun, top, wt.as_typed(top), begun))
    if git(top, "remote", "get-url", "origin", fine=None).code:
        raise Stop("%s knows no repository on GitHub (git calls it `origin`), so there is nowhere to carry the work. README.md says how to get "
                   "one: \"A place of your own\"." % top)
    return wt.Place(top, "studio", wt.as_typed(top), top, "", common, branch, fc.current_role(), "")


def everybodys(place):
    return EVERYBODYS.search(git(place.top, "remote", "get-url", "origin").out.strip())


def look(place):
    """Ask GitHub what it has. Returns False when it has no main yet."""
    cut_off = ["--unshallow"] if (place.common / "shallow").is_file() else []
    said = git(place.top, "fetch", "-q", "--no-tags", "--prune", *cut_off, "origin", "+refs/heads/main:%smain" % THERE,
               *["+refs/heads/%s/*:%s%s/*" % (kind, THERE, kind) for kind in ("ticket", "aside")], fine=None)
    if said.code and "couldn't find remote ref" not in said.err.lower():
        raise Stop("GitHub could not be asked, and nothing was changed. git says:\n%s" % said.err)
    for name, _ in refs(place, THERE) if said.code else ():  # an empty repository. These are from the one that `origin` was before
        git(place.top, "update-ref", "-d", THERE + name)
    return not said.code


def refs(place, where):
    """[(name behind `where`, commit)] of the branches there."""
    said = git(place.top, "for-each-ref", "--format=%(objectname) %(refname)", where).out
    return [(name[len(where):], commit) for commit, name in (line.split(" ", 1) for line in said.splitlines())]


def copies(place):
    """{branch: folder} of the tickets' copies that are here."""
    found, folder = {}, None
    for line in git(place.top, "worktree", "list", "--porcelain", "-z").out.split("\0"):
        if line.startswith("worktree "):
            folder = Path(line[len("worktree "):])
        elif line.startswith("branch refs/heads/ticket/") and folder.is_dir():
            found[line[len("branch refs/heads/"):]] = folder
    return found


def ticket_of(branch):
    return "T-" + branch.rpartition("-T-")[2]


# --------------------------------------------------------------------------- what is there comes here
def bring(place):
    """Everything that GitHub has comes here. Returns {branch: why} of what could not come."""
    stuck = {}
    if look(place):
        try:
            bring_main(place)
        except Stop as e:
            stuck["main"] = str(e)
    folders = copies(place)
    for name, there in refs(place, THERE + "ticket/"):
        try:
            bring_ticket(place, "ticket/" + name, there, folders.get("ticket/" + name))
        except Stop as e:
            stuck["ticket/" + name] = str(e)
    return stuck


def bring_main(place):
    """Merge main into the branch here. What no commit holds here stays in its files."""
    here, there = commit_of(place.top, "HEAD"), commit_of(place.top, THERE + "main")
    if holds(place.top, here, there):
        return
    if git(place.top, "merge-base", here, there, fine=(0, 1)).code:
        raise Stop("the main version on GitHub has nothing in common with the studio here: that repository was begun with something else, "
                   "such as a file README. It has to be empty in the beginning. See README.md, \"A place of your own\".")
    tree, both = wt.merged(place, here, there)
    if both:
        raise Stop("the main version on GitHub and the one here have changed the same lines, so nothing of it was brought in:\n%s\nIn the "
                   "conversation with the person:  git -C %s merge origin/main\nThat marks the places in the files. Tell the person in plain "
                   "words what both say, write what they choose, commit it, and run this again." % (some(both), wt.as_typed(place.top)))
    left = git(place.top, "stash", "create", fine=(0, 1)).out.strip()  # a commit of all that none holds yet, or "". No file moves
    if left:
        then = git(place.top, "-c", "user.name=x", "-c", "user.email=x", "commit-tree", tree, "-p", here, "-m", "x").out.strip()
        both = wt.merged(place, then, left)[1]
        if both:
            raise Stop("GitHub has changed the same lines as somebody here, and no commit holds what is here. So nothing of the main version "
                       "there was brought in:\n%s\nLook at what changed (git -C %s diff), commit it or take it back, and run this again."
                       % (some(both), wt.as_typed(place.top)))
    otherwise = "the main version on GitHub was not brought in"
    wt.not_held(place.top, here, tree, otherwise)
    with wt.one_at_a_time(place, "studio-forward", 60, "%s: another command is writing files." % otherwise):
        said = git(place.top, "merge", "-q", "--ff", "--autostash", "-m", "Bring what was done on another computer into %s" % place.branch,
                   there, fine=None)
    if not holds(place.top, "HEAD", there):
        raise Stop("%s. git says:\n%s" % (otherwise, said.err or said.out.strip()))


def bring_ticket(place, branch, there, folder):
    """A ticket's branch here gets what the one on GitHub has more. folder: that of its copy, when it is here."""
    here, tid = commit_of(place.top, "refs/heads/" + branch), ticket_of(branch)
    if not here:
        copy = wt.Copy(tid, None, None, branch)
        last = wt.last_kept(place._replace(slug=branch[len("ticket/"):].rpartition("-T-")[0]), copy)
        if not holds(place.top, "HEAD", there) and (not last or last["type"] == "ticket.saved"):  # neither landed nor given up
            git(place.top, "branch", "-q", "--no-track", branch, there)
            print("%s was begun on another computer. Its work is here now, on the branch %s." % (tid, branch))
    elif holds(place.top, here, there):
        pass
    elif not holds(place.top, there, here):
        raise Stop("%s went on here and on another computer, each without the other. The other's work is origin/%s, the one here %s. Tell the "
                   "person, and let them say which of the two goes on." % (tid, branch, branch))
    else:
        if folder:
            wt.forward(place, folder, here, there, "%s went on on another computer, and that could not come into its copy" % tid)
        else:
            git(place.top, "update-ref", "refs/heads/" + branch, there, here)
        print("%s went on on another computer. Its work is here now%s." % (tid, ", in its copy" if folder else ""))


def told_new(place, before):
    """Say what has come into the branch here since the commit `before`: a line for each commit, and all words of one that says why a
    ticket waits."""
    said = git(place.top, "log", "--reverse", "--topo-order", "--no-merges", "--format=%s%x1f%b%x1e", before + "..HEAD").out
    news = [entry.strip("\n").split("\x1f") for entry in said.split("\x1e") if entry.strip()]
    if not news:
        return
    print("New here, the oldest first:")
    if len(news) > NEWS:
        print("  %d more before these" % (len(news) - NEWS))
    for subject, text in news[-NEWS:]:
        print("  " + subject)
        for line in text.strip().splitlines() if subject.endswith(" is blocked") else ():
            if line.strip() and not _LAST_LINES.match(line):
                print("      " + line)


def told_beside(place):
    """Name what lies on GitHub beside its place, for it could not go there, and what no branch here holds."""
    beside = [name for name, commit in refs(place, THERE + "aside/") if not git(place.top, "for-each-ref", "--contains", commit, "refs/heads/").out]
    if beside:
        at = "git -C %s " % wt.as_typed(place.top)
        print("NOTE this lies on GitHub beside its place, for it could not go there, and no branch here holds it. Each line shows one:\n%s\n"
              "Tell the person in plain words what it is, and bring in what they want of it. What they do not want goes away for good with:  "
              "%spush origin --delete aside/%s" % (some("%s%sorigin/aside/%s" % (
                  at, "stash show -p -u " if name.startswith("stash-") else "log -p HEAD..", name) for name in beside), at, beside[0]))


def fetch(place):
    before = commit_of(place.top, "HEAD")
    stuck = bring(place)
    told_new(place, before)
    told_beside(place)
    if stuck:
        raise Stop("not everything has come:\n" + "\n".join(stuck.values()))
    print("Everything that GitHub has is here.")
    if everybodys(place):
        print("NOTE that was the studio that everybody begins with, for `origin` is still its address, and no work of the person's own can be "
              "there. README.md says how this folder gets the address of their own repository: \"A place of your own\".")
    return 0


# --------------------------------------------------------------------------- what is here goes there
def commit_under_way(place):
    """Commit the event log and the tickets of which only the stage has changed. Both are written all the time, and by them the other
    computer knows what is in work."""
    now, log = wt.changes(place.top), wt.log_in(place)
    decided = studio_view.not_committed(fc.log_files()[0]) if log in now else []
    if decided:
        raise Stop("nothing was pushed: the person has decided this, and no commit holds it yet:\n%s\nCommit %s together with exactly the "
                   "files that were decided on (`git status --short` shows them), and run this again." % (
                       some("%s: %s" % (game, what) for _, game, _, what in decided), log))
    paths = [path for path in now if path == log or _TICKET.fullmatch(path)
             and wt._only_its_stage(place._replace(prefix=path.rpartition("tickets/")[0]), path)]
    if paths:
        git(place.top, "add", "--", *paths)
        git(place.top, "commit", "-q", "-m", "The event log, and where the tickets stand", "--", *paths)


def to_push(place, stuck):
    """[(commit, branch there)] of what GitHub lacks. What it holds other work on goes beside that."""
    head, found = commit_of(place.top, "HEAD"), []
    if commit_of(place.top, THERE + "main") != head:
        found.append((head, "aside/main-" + head[:7] if "main" in stuck else "main"))
    for name, here in refs(place, "refs/heads/ticket/"):
        there = commit_of(place.top, THERE + "ticket/" + name)
        if not holds(place.top, head, here) and not (there and holds(place.top, there, here)):  # not landed, and not there
            found.append((here, "aside/%s-%s" % (name, here[:7]) if "ticket/" + name in stuck else "ticket/" + name))
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        kept = git(place.top, "log", "-g", "--format=%H", "refs/stash", "--", fine=None).out.split()
        found += [(commit, "aside/stash-" + commit[:7]) for commit in kept]
    return found


def told_left(place):
    """Say what stays on this computer."""
    left = [path for path in wt.changes(place.top)]
    for branch, folder in copies(place).items():
        left += ["%s  (in the copy of %s)" % (path, ticket_of(branch)) for path in wt.changes(folder)]
    if left:
        print("NOTE no commit holds this, so it stays on this computer%s:\n%s" % (
            " and is lost with it" if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else "", some(left)))


def push(place):
    if everybodys(place):
        raise Stop("nothing was pushed: `origin` is the studio that everybody begins with, and no game belongs in it. The person needs a "
                   "repository of their own first: README.md, \"A place of your own\".")
    commit_under_way(place)
    before = commit_of(place.top, "HEAD")
    for _ in range(ROUNDS):
        stuck = bring(place)
        wanted = to_push(place, stuck)
        said = git(place.top, "push", "--porcelain", "origin", *["%s:refs/heads/%s" % pair for pair in wanted], fine=None) if wanted else None
        if not said or not said.code:
            break
        refused = [line.split("\t")[1:] for line in said.out.splitlines() if line.startswith("!\t")]
        if not refused or not all(re.search(r"fetch first|non-fast-forward|stale info", " ".join(why)) for why in refused):
            raise Stop("GitHub has not taken everything. git says:\n%s" % (
                "\n".join("  %s: %s" % (where.rpartition(":refs/heads/")[2], why) for where, why in refused) or said.err))
    else:
        raise Stop("GitHub has not taken everything: somebody else pushes there at this moment. Run this again.")
    told_new(place, before)
    told_left(place)
    work = [name for name, here in refs(place, "refs/heads/ticket/") if not holds(place.top, "HEAD", here) and "ticket/" + name not in stuck]
    if stuck:
        raise Stop("this could not go to its place on GitHub:\n%s\nWhat is here lies there beside it until then:\n%s" % (
            "\n".join(stuck.values()), some(where for _, where in wanted if where.startswith("aside/"))))
    print("GitHub has everything that is committed here: main is at %s%s." % (
        commit_of(place.top, "HEAD")[:7], ", and what is saved of %s goes along" % ", ".join(map(ticket_of, work)) if work else ""))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Carries the work between this computer and GitHub (C12).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("fetch", "push"):
        sub.add_parser(name).add_argument("--project-dir", help="a game with a repository of its own; else the studio is meant, with all its games")
    a, place = ap.parse_args(argv), None
    try:
        place = find(a.project_dir)
        if place.role != "human":
            raise Blocked("C12", "C12 worktree isolation (P4): role '%s' does not carry work between computers. Say in your answer what is "
                          "missing, and the conversation with the person brings it.%s" % (place.role, fc.role_note()))
        wt.mend(place, place.top)
        return {"fetch": fetch, "push": push}[a.cmd](place)
    except (Stop, OSError) as e:
        return wt.ended(e, "carry.py " + a.cmd, place)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("STOP it was ended with Ctrl+C. The same command goes on where this one was.")
