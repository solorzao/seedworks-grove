"""Carries the work between this computer and GitHub, so that it goes on at home and in the cloud.

Controls: C12 (worktree isolation): a ticket goes on from where it was left, on whichever computer that was.
Principles: P4 (small reversible steps), P5 (evidence).

  python tools/carry.py fetch  [--project-dir <game>]
  python tools/carry.py push   [--project-dir <game>]
  python tools/carry.py settle --project-dir <game> T-0001 both|here|there [--with aside/<name>]

The first two carry the studio's repository with all the games in it, or with --project-dir a game's own one that lies outside
the studio. "Here" is the branch that its folder is on: main at home, one with another name in the cloud. "There" is `origin`,
the person's own repository on GitHub: its branch main, and beside it a branch for each ticket in work, ticket/<slug>-T-0001.

fetch  brings what is there and not here. main is merged into the branch here. A ticket's branch is made, or goes on, in its
       copy too; one whose work has landed or was given up stays there. What no commit holds here stays in its files, also when
       the computer goes off meanwhile. When both sides have changed the same lines nothing is written, and the files are named.
       Then it says what is new, and of a ticket that waits for the person also why; which games both sides have changed, for no
       check has seen the two together; which tickets' copies are here though they have landed elsewhere; and which branches
       there hold work that none here has, such as aside/... In a clone that has only the newest commits, as in the cloud, the
       older ones come too, for `worktree.py` goes by them. The sketch of a game (tools/sketch.py) gets its copy here too, once it
       was handed over, for it can be played only there, and its pictures with it. Where the copy was taken away it stays gone.
push   commits the event log and the stages of the tickets, does what fetch does, and gives GitHub main and the tickets'
       branches. What GitHub holds other work on goes there beside it, as aside/<name>-<commit>, so nothing is on this computer
       alone; from the cloud also what `git stash` has put aside there. The pictures of a sketch, which no commit of the game
       holds, go there as look/<slug>-T-0001. Then it says what stays here all the same. Refused
       while `origin` is the studio that everybody begins with, while a decision of the person's is not committed, and at home
       from a folder that is on another branch than main.
settle for a ticket that went on on both computers, each without the other: puts into its copy what the person wants of it,
       both, what was made here alone, or what was made there alone. What has landed in the main version meanwhile stays in it
       in each case. Into a sketch nothing of the main version comes. Nothing is saved yet. The save after it has the work of both
       behind it, so nothing is lost and the ticket's branch goes to its place again.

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
import records  # noqa: E402
import studio_view  # noqa: E402
import worktree as wt  # noqa: E402
from worktree import Blocked, Stop, commit_of, git, holds, some  # noqa: E402

EVERYBODYS = re.compile(r"(?:^|[/:])solorzao/seedworks-grove(?:\.git)?/?$", re.I)  # the studio that everybody begins with
THERE = "refs/remotes/origin/"
ROUNDS = 3  # somebody may push between the look and the push
NEWS = 40  # commits that are named
WHERE_THINGS_STAND = "The event log, and where the tickets stand"
LOOK = "look/"  # and the name of a ticket: the branch on GitHub with the pictures of a sketch. It holds nothing else, and nobody merges it
PICTURES = ("look.png", "film.webp", "film.png", "looks.png")  # in .studio of its copy
_LOOKS = re.compile(re.escape(LOOK) + r".+-T-[0-9]+")
_TICKET = re.compile(r"(?:.+/)?tickets/T-[0-9]+\.md")
_BUILT = re.compile(r"((?:.+/)?)(?:Assets|SimTests|tests)/.+")  # what the checks of a game look at
_BESIDE = re.compile(r"aside/(.+-T-[0-9]+)-[0-9a-f]+")  # work on a ticket that could not go to its place
_LAST_LINES = re.compile(r"(?:Co-Authored-By|Claude-Session|Studio-\w+): ")  # of a commit's text; they are not for the person
_LOGIN = re.compile(r"could not read (?:Username|Password)|terminal prompts disabled|Authentication failed")


def in_the_cloud():
    return os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def find(project_dir):
    """The repository as the functions of worktree.py take it: a Place whose game is all of it."""
    top, common, _, branch = wt.repository(Path(project_dir or fc.studio_root()).resolve())
    begun = wt.under_way(top)
    if begun:
        raise Stop("a git %s was begun in %s and has not ended. End it, or take it back:  git -C %s %s --abort" % (begun, top, wt.as_typed(top), begun))
    if git(top, "remote", "get-url", "origin", fine=None).code:
        raise Stop("%s knows no repository on GitHub (git calls it `origin`), so there is nowhere to carry the work. README.md says how to get "
                   "one: \"A place of your own\", step 1. Then this tells git of it, with its own address, and after that run this again:\n"
                   "  git -C %s remote add origin https://github.com/your-name/your-repository" % (top, wt.as_typed(top)))
    return wt.Place(top, "studio", wt.as_typed(top), top, "", common, branch, fc.current_role(), "")


def everybodys(place):
    return EVERYBODYS.search(git(place.top, "remote", "get-url", "origin").out.strip())


def look(place):
    """Ask GitHub what it has. Returns False when it has no main yet."""
    cut_off = ["--unshallow"] if (place.common / "shallow").is_file() else []
    said = git(place.top, "fetch", "-q", "--no-tags", "--prune", *cut_off, "origin", "+refs/heads/main:%smain" % THERE,
               "+refs/heads/*:%s*" % THERE, fine=None)  # main is named so that it fails without one
    if said.code and "couldn't find remote ref" not in said.err.lower():
        raise Stop("GitHub could not be asked, so nothing came from there, and nothing went there. git says:\n%s%s" % (said.err, (
            "\nGitHub wants to know who asks, and nobody can type that here. The person logs in once so that git remembers it, for example with "
            "GitHub's own tool (https://cli.github.com):  gh auth login") if _LOGIN.search(said.err) and not in_the_cloud() else ""))
    for name, _ in refs(place, THERE) if said.code else ():  # an empty repository. These are from the one that `origin` was before
        git(place.top, "update-ref", "-d", THERE + name)
    return not said.code


def refs(place, where):
    """[(name behind `where`, commit)] of the branches there."""
    said = git(place.top, "for-each-ref", "--format=%(objectname) %(refname)", where).out
    return [(name[len(where):], commit) for commit, name in (line.split(" ", 1) for line in said.splitlines())]


def copies(place):
    """{branch: folder} of the tickets' copies that git knows here. Where the studio was moved, the folder is not there."""
    found, folder = {}, None
    for line in git(place.top, "worktree", "list", "--porcelain", "-z").out.split("\0"):
        if line.startswith("worktree "):
            folder = Path(line[len("worktree "):])
        elif line.startswith("branch refs/heads/ticket/"):
            found[line[len("branch refs/heads/"):]] = folder
    return found


def ticket_of(branch):
    return "T-" + branch.rpartition("-T-")[2]


def its_game(place, branch):
    return place._replace(slug=branch[len("ticket/"):].rpartition("-T-")[0])


def last_kept(place, branch):
    """What the event log says last of the work on a ticket's branch (worktree.py), or None."""
    return wt.last_kept(its_game(place, branch), wt.Copy(ticket_of(branch), None, None, branch))


def landed(place, branch, commit):
    """True when the ticket is in the game, and this work on it does not go on from there."""
    return any(e.get("type") == "ticket.landed" and e.get("ticket") == ticket_of(branch) and not wt._is_in(place, commit, wt.data_of(e).get("commit"))
               for e in wt.kept_events(its_game(place, branch)))


def given_up(place, branch, commit):
    """True when the event log says that a ticket's work is not wanted any more, and the commit is part of what was meant."""
    last = last_kept(place, branch)
    meant = wt.data_of(last).get("commits") or [] if last and last["type"] == "note" else []
    return any(commit_of(place.top, one) and holds(place.top, one, commit) for one in meant)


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
        folder = folders.get("ticket/" + name)
        try:
            if folder and folder.is_dir():
                wt.mend(place, folder)
            bring_ticket(place, "ticket/" + name, there, folder)
        except Stop as e:
            stuck["ticket/" + name] = str(e)
    return stuck


def sketches(place):
    """[(the Place of its game, its Copy)] of the sketches that have a branch here (tools/sketch.py)."""
    found = []
    for name, _ in refs(place, "refs/heads/ticket/"):
        slug, tid = its_game(place, "ticket/" + name).slug, ticket_of(name)
        for game in (place.top / "games" / slug, place.top):
            if (game / "game.json").is_file() and wt.slug_of(game) == slug:
                own = wt.find_place(game)
                found += [(own, wt.copy_for(own, tid))] if wt.is_sketch(own, tid) else []
                break
    return found


def pictures(place, copy):
    """(the commit on GitHub with the pictures of a sketch or None, when they were made, when those here were made). 0 stands for none."""
    there, here = commit_of(place.top, THERE + LOOK + copy.branch[len("ticket/"):]), copy.game / ".studio" / PICTURES[0]
    made = git(place.top, "log", "-1", "--format=%b", there).out.strip() if there else ""
    return there, int(made) if made.isdecimal() else 0, int(here.stat().st_mtime) if here.is_file() else 0


def lay_out(place, stuck):
    """Each sketch that was handed over gets its copy here, and its pictures: only there it can be looked at and played. Returns what went wrong.
    git allows one copy, so the folder that a session has for itself gets none: that folder goes away, and the person plays in the studio's own."""
    wrong, folders, main = [], copies(place), wt._same(wt.git_home(place.top), place.common)
    for own, copy in sketches(place):
        try:
            tip = commit_of(place.top, "refs/heads/" + copy.branch)
            if wt.stage_of(own, copy.ticket) in ("review", "done") and not given_up(place, copy.branch, tip):
                lies = folders.get(copy.branch)
                if lies and lies.is_dir() and not wt._same(lies, copy.folder):
                    print("NOTE the sketch %s of %s is on this computer already, in another folder of the studio: %s" % (copy.ticket, own.slug, lies))
                    continue
                if not main and not copy.folder.is_dir():
                    print("NOTE the sketch %s of %s can be played in the studio's own folder, and not in this one, which a session has for itself. In "
                          "that one:  python tools/carry.py fetch" % (copy.ticket, own.slug))
                    continue
                if wt.copy_of_sketch(own, copy.ticket):
                    print("%s is the sketch of %s. Its copy is here now: %s" % (copy.ticket, own.slug, wt.as_typed(copy.game)))
                if copy.branch not in stuck:  # else they show what the other computer has, and not what is here
                    bring_pictures(place, copy)
        except (Stop, OSError) as e:
            wrong.append("The sketch %s of %s could not be laid out here: %s" % (copy.ticket, own.slug, e))
    return wrong


def bring_pictures(place, copy):
    """Lay the pictures of a sketch into its copy, with the time at which they were made, unless those here are as new."""
    there, made, here = pictures(place, copy)
    if made <= here:
        return
    folder = copy.game / ".studio"
    folder.mkdir(exist_ok=True)
    for name in reversed(PICTURES):  # the one that the page goes by comes last, and no older film stands beside it
        said = git(place.top, "cat-file", "blob", "%s:%s" % (there, name), fine=(0, 128))
        if said.code:
            records._past_a_meeting(lambda: (folder / name).unlink(missing_ok=True))
        else:
            records.write_atomic(folder / name, said.out.encode("utf-8", "surrogateescape"), own_temp=True)
            os.utime(folder / name, (made, made))


def pictures_to_push(place, stuck):
    """[(commit, branch there)] of the pictures of sketches that GitHub lacks. Those of one that is stuck wait: there they would show another.
    One that cannot be read, for a program has it open, holds up no work."""
    found = []
    for _, copy in sketches(place):
        try:
            there, made, here = pictures(place, copy)
            if here > made and copy.branch not in stuck:
                files = [copy.game / ".studio" / name for name in PICTURES if (copy.game / ".studio" / name).is_file()]
                held = [(git(place.top, "hash-object", "-w", "--no-filters", "--", file).out.strip(), file.name) for file in files]
                tree = git(place.top, "mktree", given="".join("100644 blob %s\t%s\n" % one for one in held)).out.strip()
                made_now = git(place.top, "commit-tree", tree, *(("-p", there) if there else ()), "-F", "-",
                               given="%s: how its sketch looks\n\n%d\n" % (copy.ticket, here)).out.strip()
                found.append((made_now, LOOK + copy.branch[len("ticket/"):]))
        except (Stop, OSError) as e:
            print("NOTE the pictures of the sketch %s stay on this computer: %s" % (copy.ticket, e))
    return found


def bring_main(place):
    """Merge main into the branch here. What no commit holds here stays in its files."""
    here, there = commit_of(place.top, "HEAD"), commit_of(place.top, THERE + "main")
    if holds(place.top, here, there):
        return
    if git(place.top, "merge-base", here, there, fine=(0, 1)).code:
        raise Stop("the main version on GitHub has nothing in common with the studio here: that repository was begun with something else, "
                   "such as a file README. It has to be empty in the beginning. See README.md, \"A place of your own\".")
    tree, both = wt.merged(place, here, there, of_a_ticket=False)
    if both:
        raise Stop("the main version on GitHub and the one here have changed the same lines, so nothing of it was brought in:\n%s\n%s%s" % (
                       some(both), told_merge(place, "main"),
                       (" Code and tests are no question for them: make one text of the two yourself, so that both work, and before you commit "
                        "it  python tools/checks.py <game> --godot  has to pass." if any(_BUILT.fullmatch(path) for path in both) else "")
                       + (" Two tickets that only have the same number are no question for them either, for both are wanted: docs/layout.md, "
                          "\"Two computers\", says which one keeps it." if any(made_twice(place, path, here, there) for path in both) else "")))
    came, otherwise = wt.between(place.top, here, tree), "the main version on GitHub was not brought in"
    in_the_way = wt.in_a_new_place(place.top, here, came, wt.changes(place.top))
    if in_the_way:
        raise Stop("%s, for it has a new file where one stands that no commit holds.\n%s\nCommit it or put it somewhere else, and run this "
                   "again." % (otherwise, some(path + more for path, more in in_the_way.items())))
    wt.not_held(place.top, here, tree, otherwise)
    for _ in range(ROUNDS):
        said = written(place, here, there, tree, {change.path: change.letter for change in came}, otherwise)
        if holds(place.top, "HEAD", there):
            told_both(place, here, there)
            return
        if not wt.log_in(place) or wt.log_in(place) not in said.err:  # else an event was written just as git came to the log
            break
    said = said.err or said.out.strip()
    raise Stop("%s. git says:\n%s%s" % (otherwise, said, "\nDelete nothing for that: commit what is named here, and run this again."
                                        if re.search(r"would (?:be|lose) ", said) else ""))


def told_merge(place, branch):
    """How another main version comes in that has changed the same lines. git by itself would stop at what is written all the time."""
    at, first = "git -C %s " % wt.as_typed(place.top), written_all_the_time(place)
    return ("In the conversation with the person:\n%s  %smerge origin/%s\nThat marks the places in the files. Tell the person in plain words "
            "what both say, write what they choose, commit it, and run this again." % (
                "  %scommit -q -m \"%s\" -- %s\n" % (at, WHERE_THINGS_STAND, wt.typed(first)) if first else "", at, branch))


def made_twice(place, path, here, there):
    """Whether this is a ticket that both computers have made, each its own."""
    base = git(place.top, "merge-base", here, there).out.strip()
    return bool(_TICKET.fullmatch(path)) and wt.text_in(place.top, base, path) is None


def written(place, here, there, tree, came, otherwise):
    """git writes the files of a merge. One that is changed here alone stays as it is, and the program that has it open need not close it.
    One that comes too has both changes before git begins, and what comes in git's index: such a file git leaves alone. So what nobody has
    committed is in its file at every moment. came: {file: letter} of what git writes."""
    top, listed, log = place.top, ("--pathspec-from-file=-", "--pathspec-file-nul"), wt.log_in(place)
    left = git(top, "stash", "create", fine=(0, 1)).out.strip() or here  # a commit of all that none holds yet. No file moves
    then = git(top, "-c", "user.name=x", "-c", "user.email=x", "commit-tree", tree, "-p", here, "-m", "x").out.strip()
    then, both = wt.merged(place, then, left, of_a_ticket=False)
    ours = {change.path: change.letter for change in wt.between(top, here, left)}
    mine = [path for path, letter in ours.items() if path != log and letter in "MT" and came.get(path, "-") in "MT"]
    if both:
        why = "GitHub has changed the same lines as somebody here"
    else:  # each file has to become what it is in `then`, and it does not when one of the two has moved it, or has put a folder in its place
        both = {change.path for change in wt.between(top, tree, then) if change.path in came}
        both |= {change.path for change in wt.between(top, left, then) if change.path not in came}
        both |= {path for path, letter in ours.items() if path in came and (letter, came[path]) != ("D", "D")}
        gone = tuple(path + "/" for path in came)  # from a folder that stands where a file went git takes what is new in it, without a word
        both |= {path for path, letter in ours.items() if letter == "A" and path.startswith(gone)}
        lacks = git(top, "diff", "--name-only", "-z", "--no-renames", left).out.split("\0")  # what `left` has not got as it is here
        both = sorted(both.difference(mine).union(path for path in lacks if path in came).difference([log]))
        why = "GitHub and somebody here have changed the same file, and one of the two moved or replaced it"
    if both:
        raise Stop("%s, and no commit holds what is here. So nothing of the main version there was brought in:\n%s\nLook at what changed "
                   "(git -C %s diff), commit it or take it back, and run this again." % (why, some(both), wt.as_typed(top)))
    new = there if holds(top, there, here) else git(top, "commit-tree", tree, "-p", here, "-p", there, "-m", "Bring what was done on another "
                                                    "computer into %s" % place.branch).out.strip()
    with wt.one_at_a_time(place, "studio-forward", 60, "%s: another command is writing files." % otherwise):
        with wt.begun_there(top, old=here, new=new, left=left, then=then, mine=mine, log=log if log in came else ""):
            if log in ours and log in came:  # it gets back what it had (begun_there)
                git(top, "checkout", "-q", "HEAD", "--", log)
            if mine:
                git(top, "checkout", "-q", then, *listed, given="\0".join(mine))
                git(top, "reset", "-q", new, *listed, given="\0".join(mine))
            return git(top, "merge", "-q", "--ff-only", "--no-autostash", new, fine=None)


def told_both(place, here, there):
    """Name the games that are now what neither side had: each was checked alone. What both have in the same way, as a newer studio that each
    has brought in, does not count."""
    def built(commit):
        found = {match[1] for match in (_BUILT.fullmatch(change.path) for change in wt.between(place.top, commit, "HEAD")) if match}
        return {wt.as_typed(place.top / name) for name in found if (place.top / name / "game.json").is_file()}
    for game in sorted(built(here) & built(there)):
        print("NOTE %s was changed here and on another computer, and no check has seen the two together. Before somebody plays it, or a ticket "
              "of it goes on:  python tools/checks.py %s --godot" % (game, game))


def bring_ticket(place, branch, there, folder):
    """A ticket's branch here gets what the one on GitHub has more. folder: that of its copy, when it is here."""
    here, tid = commit_of(place.top, "refs/heads/" + branch), ticket_of(branch)
    if not here:
        if not (holds(place.top, "HEAD", there) or landed(place, branch, there) or given_up(place, branch, there)):
            git(place.top, "branch", "-q", "--no-track", branch, there)
            print("%s was begun on another computer. Its work is here now, on the branch %s." % (tid, branch))
    elif holds(place.top, here, there):
        pass
    elif not holds(place.top, there, here):
        raise Stop(told_apart(place, branch, folder))
    else:
        otherwise = "%s went on on another computer, and that was not brought here" % tid
        if folder and not folder.is_dir():
            raise Stop("%s: git looks for its copy in %s, and nothing is there. When the studio's folder was moved, this makes git find the "
                       "copy again, with the folder behind it where the copy is now:  git -C %s worktree repair\nWhen the copy is gone:  "
                       "git -C %s worktree prune\nThen run this again." % (otherwise, folder, wt.as_typed(place.top), wt.as_typed(place.top)))
        if folder:
            nothing_unsaved(place, branch, folder, here, there, otherwise)
            wt.forward(place, folder, here, there, otherwise)
        else:
            git(place.top, "update-ref", "refs/heads/" + branch, there, here)
        print("%s went on on another computer. Its work is here now%s." % (tid, ", in its copy" if folder else ""))


def game_of(place, branch, folder):
    """The game of a ticket, as it is written in a command. folder: that of its copy, when there is one."""
    for game in (fc.own_game(folder) if folder else None, place.top / "games" / its_game(place, branch).slug, place.top):
        if game and (Path(game) / "game.json").is_file():
            return wt.as_typed(game)
    return "<its game>"


def told_apart(place, branch, folder, beside=None):
    """What to do about a ticket that went on here and on another computer, each without the other (see `settle`). beside: the branch on
    GitHub that holds what the other computer has, when it lies beside its place."""
    tid, top, other = ticket_of(branch), "git -C %s log -p --no-merges " % wt.as_typed(place.top), "origin/" + (beside or branch)
    one_of = "  python tools/carry.py settle --project-dir %s %s %%s%s\n" % (
        game_of(place, branch, folder), tid, " --with " + wt.typed([beside]) if beside else "")
    if holds(place.top, "HEAD", "refs/remotes/" + other):
        return ("%s has landed on another computer, so what was made there is in the game. It went on here without that. This shows what is "
                "here:\n  %s%s..%s --not HEAD\nTell the person in plain words what it is, and let them say whether it is wanted. Save "
                "everything in the copy here first%s. Then, when it is:\n%sand when it is not:\n%sIt says what comes after that." % (
                    tid, top, other, branch, "" if folder and folder.is_dir() else " (worktree.py create makes one)", one_of % "both", one_of % "there"))
    return ("%s went on here and on another computer, each without the other. These show what the other has, and what is here:\n"
            "  %s%s..%s --not HEAD\n  %s%s..%s --not HEAD\nTell the person in plain words what each is, and let them say what goes on: both, "
            "the one here alone, or the other's alone. (After a `git reset` in its copy, with nobody at work elsewhere, it is the one here.) "
            "Save everything in the copy here first%s. Then one of these:\n%sIt says what comes after that." % (
                tid, top, branch, other, top, other, branch, "" if folder and folder.is_dir() else " (worktree.py create makes one)",
                "".join(one_of % which for which in ("both", "here", "there"))))


def nothing_unsaved(place, branch, folder, old, new, otherwise):
    """Raise Stop, beginning with `otherwise`, when something in a copy that nobody has saved is in the way of what comes."""
    begun, now, came, at = wt.under_way(folder), wt.changes(folder), wt.between(folder, old, new), wt.as_typed(folder)
    if begun == "merge":
        raise Stop("%s, for something was brought into its copy (`worktree.py update`, `carry.py settle`) and is not saved yet. Solve it and "
                   "save, or take it back, and run this again:  python tools/worktree.py update --project-dir %s %s --put-back" % (
                       otherwise, game_of(place, branch, folder), ticket_of(branch)))
    if begun:
        raise Stop("%s, for a git %s was begun in its copy and has not ended. End it, or take it back, and run this again:  git -C %s %s --abort"
                   % (otherwise, begun, at, begun))
    found = {change.path: "" for change in came if change.path in now}
    found.update(wt.in_a_new_place(folder, old, came, now))
    away = [path + more for path, more in found.items() if more]
    if away:
        raise Stop("%s, for a new file comes where one stands that no save holds:\n%s\nPut it somewhere else, and run this again."
                   % (otherwise, some(away)))
    if found:
        raise Stop("%s, for nobody has saved this in its copy:\n%s\nSave it, and run this again. Then it asks which of the two goes on:\n"
                   "  python tools/worktree.py save --project-dir %s %s -m \"What nobody had saved\"" % (
                       otherwise, some(found), game_of(place, branch, folder), ticket_of(branch)))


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


def told_landed(place):
    """Name the copies here of tickets that are in the game, on whichever computer they landed."""
    for branch, folder in copies(place).items():
        last = last_kept(place, branch)
        if last and last["type"] == "ticket.landed" and folder.is_dir():
            more = git(place.top, "rev-list", "-n1", "--no-merges", branch, "--not", "HEAD", "--").out
            print("NOTE %s is in the game now, and its copy is still here%s:  python tools/worktree.py remove --project-dir %s %s" % (
                ticket_of(branch), ", with something in it that nobody has saved" if wt.changes(folder) else ", with something in it that did not "
                "land" if more else "", game_of(place, branch, folder), ticket_of(branch)))
    for own, copy in sketches(place):
        if copy.folder.is_dir() and given_up(place, copy.branch, commit_of(place.top, "refs/heads/" + copy.branch)):
            print("NOTE the sketch %s has done its work, and its copy was taken away on another computer. Here it is still there:  %s" % (
                copy.ticket, wt.command(own, "remove", copy.ticket)))


def told_beside(place, stuck):
    """Name the branches on GitHub with work that no branch here has: aside/... could not go to its place, a session in the cloud may have
    sent its own, claude/..., and a ticket may have landed here without what was saved for it there. Returns whether there are any.
    stuck: those of which more is said."""
    beside = {name: commit for name, commit in refs(place, THERE) if name not in ("main", "HEAD", *stuck) and not everybodys(place)
              and not _LOOKS.fullmatch(name)
              and not (name.startswith("ticket/") and given_up(place, name, commit))
              and not git(place.top, "for-each-ref", "--contains", commit, "refs/heads/").out}
    beside = [name for name, commit in beside.items() if not any(more != commit and holds(place.top, more, commit) for more in beside.values())]
    folders, rest = copies(place), []
    for name in beside:
        branch = _BESIDE.sub(r"ticket/\1", name)
        if branch != name and branch not in stuck and commit_of(place.top, "refs/heads/" + branch):
            print("NOTE " + told_apart(place, branch, folders.get(branch), name))
        else:
            rest.append(name)
    if rest:
        at = "git -C %s " % wt.as_typed(place.top)
        print("NOTE these branches on GitHub hold work that none here has. Each line shows one:\n%s\nTell the person in plain words what it is, "
              "and bring in what they want of it. What they do not want goes away for good with:  %spush origin --delete %s" % (
                  some("%s%sorigin/%s" % (at, "stash show -p -u " if name.startswith("aside/stash-") else "log -p HEAD..", name)
                       for name in rest), at, wt.typed(rest[:1])))
    return bool(beside)


def fetch(place):
    before = commit_of(place.top, "HEAD")
    stuck = bring(place)
    told_new(place, before)
    wrong = lay_out(place, stuck)
    told_landed(place)
    beside = told_beside(place, stuck)
    if stuck or wrong:
        raise Stop("not everything has come:\n" + "\n".join([*stuck.values(), *wrong]))
    print("Everything %sthat GitHub has is here." % ("else " if beside else ""))
    if everybodys(place):
        print("NOTE that was the studio that everybody begins with, for `origin` is still its address, and no work of the person's own can be "
              "there. README.md says how this folder gets the address of their own repository: \"A place of your own\".")
    return 0


# --------------------------------------------------------------------------- what is here goes there
def written_all_the_time(place):
    """The files that change while anybody works, and that nobody commits by hand: the event log, and the tickets of which only the stage has
    changed. By them the other computer knows what is in work."""
    log = wt.log_in(place)
    if log:
        fc.put_back()  # what a `git checkout` or `git stash` has taken out of it
    now = wt.changes(place.top)
    decided = studio_view.not_committed(fc.log_files()[0]) if log in now else []
    if decided:
        raise Stop("the person has decided or said this, and no commit holds it yet:\n%s\nCommit %s together with exactly the files that were decided "
                   "on (`git status --short` shows them), and run this again." % (
                       some("%s: %s" % (game, what) for _, game, _, what in decided), log))
    return [path for path in now if path == log or _TICKET.fullmatch(path)
            and wt._only_its_stage(place._replace(prefix=path.rpartition("tickets/")[0]), path)]


def commit_under_way(place):
    try:
        paths = written_all_the_time(place)
    except Stop as e:
        raise Stop("nothing was pushed: %s" % e)
    if paths:
        git(place.top, "add", "--", *paths)
        git(place.top, "commit", "-q", "-m", WHERE_THINGS_STAND, "--", *paths)


def to_push(place, stuck):
    """[(commit, branch there)] of what GitHub lacks. What it holds other work on goes beside that."""
    head, found = commit_of(place.top, "HEAD"), []
    if commit_of(place.top, THERE + "main") != head:
        found.append((head, "aside/main-" + head[:7] if "main" in stuck else "main"))
    for name, here in refs(place, "refs/heads/ticket/"):
        there = commit_of(place.top, THERE + "ticket/" + name)
        if not holds(place.top, head, here) and not (there and holds(place.top, there, here)):  # not landed, and not there
            found.append((here, "aside/%s-%s" % (name, here[:7]) if "ticket/" + name in stuck else "ticket/" + name))
    found += pictures_to_push(place, stuck)
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        kept = git(place.top, "log", "-g", "--format=%H", "refs/stash", "--", fine=None).out.split()
        found += [(commit, "aside/stash-" + commit[:7]) for commit in kept]
    return found


def told_left(place):
    """Say what stays on this computer."""
    others = [name for name, commit in refs(place, "refs/heads/") if not name.startswith("ticket/") and not any(
        holds(place.top, held, commit) for held in ["HEAD"] + [there for _, there in refs(place, THERE)])]
    if others:
        print("NOTE these branches have commits that are nowhere else, and they do not go to GitHub:\n%s" % some(others))
    left = [path for path in wt.changes(place.top)]
    for branch, folder in copies(place).items():
        left += ["%s  (in the copy of %s)" % (path, ticket_of(branch)) for path in (wt.changes(folder) if folder.is_dir() else [])]
    if left:
        print("NOTE no commit holds this, so it stays on this computer%s:\n%s" % (
            " and is lost with it" if in_the_cloud() else "", some(left)))
    for game in studio_view.list_games(fc.load_studio_json())[0] if wt._same(place.top, fc.studio_root()) else ():
        if not game["problem"] and place.top not in game["dir"].resolve().parents and not_there(game["dir"]):
            shown, carried = fc.typed(game["dir"]), "  python tools/carry.py push --project-dir "
            if git(game["dir"], "rev-parse", "HEAD", fine=None).code:
                print("NOTE %s lies outside the studio and does not go along with it, and nothing of it is saved in git yet. These lines save and carry "
                      "it, one after the other:\n  git -C %s init\n  git -C %s add -A\n  git -C %s commit -m \"Initial scaffold\"\n%s%s" % (
                          game["slug"], shown, shown, shown, carried, shown))
            else:
                print("NOTE %s has a repository of its own and does not go along with the studio. This carries it:%s%s" % (
                    game["slug"], carried, shown))


def not_there(game):
    """Whether a game with a repository of its own has something that no GitHub has, as far as this computer knows."""
    ahead = git(game, "rev-list", "-n1", "--branches", "--not", "--remotes", fine=None)
    return bool(ahead.code or ahead.out.strip() or wt.changes(game))


def sent(place, wanted):
    return git(place.top, "push", "--porcelain", "origin", *["%s:refs/heads/%s" % pair for pair in wanted], fine=None, hooks=True)


def push(place):
    if everybodys(place):
        raise Stop("nothing was pushed: `origin` is the studio that everybody begins with, and no game belongs in it. The person needs a "
                   "repository of their own first: README.md, \"A place of your own\".")
    if place.branch != "main" and commit_of(place.top, "refs/heads/main") and not in_the_cloud():
        raise Stop("nothing was pushed: GitHub gets the branch main, and this folder is on %s, such as a session has that works in a folder of its "
                   "own. When that work is wanted, commit it here, and in the folder that is on main run  git merge %s  and then this again."
                   % (place.branch, place.branch))
    commit_under_way(place)
    before = commit_of(place.top, "HEAD")
    for _ in range(ROUNDS):
        stuck = bring(place)
        wanted = to_push(place, stuck)
        said = sent(place, wanted) if wanted else None
        if not said or not said.code:
            break
        refused = [line.split("\t")[1:] for line in said.out.splitlines() if line.startswith("!\t")]
        if not refused or not all(re.search(r"fetch first|non-fast-forward|stale info", " ".join(why)) for why in refused):
            left = [there for commit, there in wanted if sent(place, [(commit, there)]).code]  # it takes none when it refuses one of them
            if not left:
                break
            its_words = dict.fromkeys(line[len("remote:"):].strip() for line in said.err.splitlines() if line.startswith("remote:"))
            raise Stop("GitHub has not taken this%s. Nothing of it is lost here.\n%s\nIt says:\n%s" % (
                ", but the rest" if len(left) < len(wanted) else "", some(left), "\n".join("  " + line for line in its_words if line) or said.err))
    else:
        raise Stop("GitHub has not taken everything: somebody else pushes there at this moment. Run this again.")
    told_new(place, before)
    told_left(place)
    work = [name for name, here in refs(place, "refs/heads/ticket/") if not holds(place.top, "HEAD", here) and "ticket/" + name not in stuck]
    if stuck:
        raise Stop("this could not go to its place on GitHub:\n%s\nWhat is here lies there beside it until then:\n%s" % (
            "\n".join(stuck.values()), some(where for _, where in wanted if where.startswith("aside/"))))
    titles = {g["slug"]: g["title"] for g in studio_view.list_games(fc.load_studio_json())[0]}
    of = [its_game(place, "ticket/" + name).slug for name in work]
    named = ["%s (%s)" % (ticket_of(name), titles.get(slug, slug)) if len(set(of)) > 1 else ticket_of(name)  # each game has a T-0001
             for name, slug in zip(work, of)]
    print("GitHub has everything that is committed here: main is at %s%s." % (
        commit_of(place.top, "HEAD")[:7], ", and what is saved of %s goes along" % ", ".join(named) if work else ""))
    return 0


# --------------------------------------------------------------------------- a ticket that went on on both computers
WANTED = {"both": "what was made here and what was made on the other computer", "here": "what was made here and not what was made on the "
          "other computer", "there": "what was made on the other computer and not what was made here"}


def settle(place, tid, wanted, beside):
    otherwise = "the copy of %s was left as it is" % tid
    copy = wt.settled_copy(place, tid, "nothing can be brought into it")
    wt.lands_here(place, copy)
    here, newest, name = commit_of(copy.folder, "HEAD"), wt.main_tip(place), "origin/" + (beside or copy.branch)
    there, main = commit_of(place.top, "refs/remotes/" + name), commit_of(place.top, THERE + "main")
    if _BESIDE.sub(r"ticket/\1", beside or copy.branch) != copy.branch:
        raise Stop("%s: %s holds no work on it." % (otherwise, beside))
    if not there:
        raise Stop("%s: this computer knows no branch %s on GitHub. This asks what is there:  %s" % (otherwise, name, wt.carrying(place, "fetch")))
    if holds(place.top, here, there):
        print("The copy of %s has all of that already." % tid)
        return 0
    if holds(place.top, there, here) or main and not holds(place.top, newest, main):
        raise Stop("%s: first this, and what it says:  %s" % (otherwise, wt.carrying(place, "fetch")))
    # what has landed on one of the two would go out of the game again with the work of the other, if the copy did not have all of it
    for lies, commit in refs(place, THERE + "aside/"):
        base = git(place.top, "merge-base", commit, there, fine=(0, 1)).out.strip() if lies.startswith("main-") else ""
        if base and not holds(place.top, newest, base):
            raise Stop("%s: what was made of it on the other computer goes on from a main version that is not here yet, for it could not go to its "
                       "place on GitHub. That one comes first.\n%s" % (otherwise, told_merge(place, "aside/" + lies)))
    before, sketch = here, wt.is_sketch(place, tid)  # the game itself has no place in a sketch
    if not sketch:
        here = wt.bring_in(place, copy, newest, here, otherwise, "run this again. When the person wants the other's alone, either version will do.")
    if here != before:
        otherwise = "%s is in the copy of %s now, and nothing else was brought in" % (place.branch, tid)
    ours, theirs, (tree, both) = ("this computer", here), ("the other computer", there), wt.merged_or_stop(place, copy.branch, name, otherwise)
    if wanted == "here":
        tree, both = wt.tree_of(place.top, here), {}
    elif wanted == "there" and sketch:
        tree, both = wt.tree_of(place.top, there), {}
    elif wanted == "there":
        ours, theirs, (tree, both) = theirs, (place.branch, newest), wt.merged_or_stop(place, name, place.branch, otherwise)
    if both:  # with one side alone goes what qa or the person has saved on the other
        out = [change for _, change, _ in wt.judge(place, copy, "builder", wt.merged(place, here, there)[0], tree, both) if change.path not in both]
        after = wt.told_marks(place, copy, tree, both, ours, theirs, *["the person"] * bool(out))
    else:
        after = "Next:  %s\nThen:  %s\nTo take it back before that:  %s" % (
            wt.command(place, "save", tid, ' -m "..."'), wt.carrying(place, "push"), wt.command(place, "update", tid, " --put-back"))
    wt.bring_unsaved(place, copy, here, there, tree, both, "The copy of %s has %s now, and it is not saved yet.\n%s" % (
        tid, WANTED[wanted], after), otherwise)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Carries the work between this computer and GitHub (C12).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("fetch", "push"):
        sub.add_parser(name).add_argument("--project-dir", help="a game with a repository of its own; else the studio is meant, with all its games")
    s = sub.add_parser("settle")
    s.add_argument("--project-dir", required=True, help="the game's own folder, never a copy")
    s.add_argument("ticket")
    s.add_argument("wanted", choices=tuple(WANTED), help="what the person wants of it: both, or what was made on one of the two alone")
    s.add_argument("--with", dest="beside", metavar="BRANCH", help="the branch on GitHub with the other's work, when it lies beside its place")
    a, place = ap.parse_args(argv), None
    try:
        if a.cmd == "settle" and not records.is_ticket_id(a.ticket):
            raise Stop("%r is not a ticket id. Use the form T-0001." % a.ticket)
        place = wt.find_place(a.project_dir) if a.cmd == "settle" else find(a.project_dir)
        if place.role != "human":
            raise Blocked("C12", "C12 worktree isolation (P4): role '%s' does not carry work between computers. Say in your answer what is "
                          "missing, and the conversation with the person brings it.%s" % (place.role, fc.role_note()))
        wt.mend(place, place.top)
        if a.cmd == "settle":
            return settle(place, a.ticket, a.wanted, a.beside)
        return {"fetch": fetch, "push": push}[a.cmd](place)
    except (Stop, OSError) as e:
        return wt.ended(e, "carry.py " + a.cmd, place)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("STOP it was ended with Ctrl+C. The same command goes on where this one was.")
