"""A newer studio: whether there is one, what is new in it, and how it comes in here.

Controls: C19 (only the person brings it in), C12 (one thing at a time comes into the main branch). Principles: P6 (the person decides), P4, P5.

  python tools/newer.py          look whether there is one, and say what is new in it
  python tools/newer.py bring    bring it in: the person's, and on the dashboard a button

The studio is made better at ADDRESS. `ask` puts git's own question to that address, and nothing else goes there. What it has and this
studio has not is fetched into REF, which is no branch of anybody's. `found` says what that is, without the network: the lines of its NEWS.md
that the one here has not, and when it has none of them, the headlines of the commits. Both say nothing where there is no git, no network
or no repository, for a pretend studio, and when studio.json says "newer": false.

`bring` does what `git pull --no-rebase --no-edit <ADDRESS> main` does, and less: first git works out the whole merge without touching a file,
and it is brought in only when nobody has changed the same lines and nothing that is not saved is in the way. It has the turn of a landing
(worktree.py) meanwhile. Else everything stays as it is, and it raises Refused. Nothing is ever put aside, taken back or written over.
The log gets `studio.updated`, and a run is told to read its rules again (running.py, `newer`).

Python stdlib only.
"""
import argparse
import contextlib
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import setup_computer  # noqa: E402
import worktree as wt  # noqa: E402

ADDRESS, BRANCH = "https://github.com/solorzao/seedworks-grove", "refs/heads/main"  # where everybody's studio comes from
REF = "refs/studio/newer"
_named = ""  # the commit that ADDRESS itself has named to this program. REF alone proves nothing: every agent can write a ref
ASK, FETCH = 10, 300  # seconds for git's question, and for what is new
TURN = 15  # seconds for a piece of a game that is landing. The person has pressed a button and waits
NEWS = "NEWS.md"  # one line, "- ...", for each thing that somebody who makes games gets, the newest first
MOST = 12  # lines that are shown
SAY = " Say to Claude: \u201c%s\u201d"
SAVE_IT = SAY % "Save everything in git, and then bring in what is new in the studio."
LOOK_AT_IT = SAY % "Bring in what is new in the studio. The same lines were changed here and there: show me both, and I choose."
WHOLE = SAY % "Get the whole history of this studio from GitHub, and then bring in what is new in the studio."
HELP = SAY % "Bring in what is new in the studio, and tell me what is in the way."


class Refused(Exception):
    """Nothing was brought in. The message is for the person, `more` for the conversation with them."""

    def __init__(self, message, more="", so="Nothing was changed. "):
        super().__init__(so + message)
        self.more = more


def _top():
    """This studio's folder, or None when nothing newer can come into it."""
    top = fc.TOOLS_DIR.parent
    if fc.load_studio_json().get("newer") is False or not wt._same(fc.studio_root(), top) or not shutil.which("git"):
        return None
    said = wt.git(top, "rev-parse", "--show-toplevel", fine=None)
    return top if said.code == 0 and wt._same(said.out.rstrip("\r\n"), top) and wt.commit_of(top, "HEAD") else None


def _from_there(top, limit, *words):
    """What git says when it has asked ADDRESS, None when it got no answer. Nobody is asked for a name or a password, and no stored one is sent."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in wt._NOT_OURS}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", SSH_ASKPASS="", GCM_INTERACTIVE="never")
    cmd = ["git", "-c", "credential.helper=", "-c", "core.askPass=", "-c", "core.hooksPath=" + os.devnull, "-c", "gc.auto=0",
           "-c", "maintenance.auto=false", "-C", str(top), *words]
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=os.name != "nt") as at_work:
        try:
            out = at_work.communicate(timeout=limit)[0]
        except BaseException as e:  # with the program that git has started for the network: it holds the pipe open
            with contextlib.suppress(OSError):
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(at_work.pid)], capture_output=True)
                else:
                    os.killpg(at_work.pid, signal.SIGKILL)
            at_work.kill()
            if not isinstance(e, subprocess.TimeoutExpired):
                raise
            return None
    return out.decode("utf-8", "replace") if at_work.returncode == 0 else None


def ask():
    """Ask whether there is something new, and fetch it into REF. Never raises for what git or the network does."""
    global _named
    try:
        top = _top()
        there = ((top and _from_there(top, ASK, "ls-remote", ADDRESS, BRANCH)) or "").partition("\t")[0]
        if not wt._ID.fullmatch(there):
            return
        if wt.commit_of(top, there) and wt.holds(top, "HEAD", there):
            wt.git(top, "update-ref", REF, there)
        elif wt.commit_of(top, REF) != there:
            whole = ["--unshallow"] if _cut_off(top) else []  # otherwise git takes old commits for new ones
            _from_there(top, FETCH, "fetch", "-q", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", *whole, ADDRESS,
                        "+%s:%s" % (BRANCH, REF))
        if wt.commit_of(top, there):
            _named = there
    except (OSError, wt.Stop):
        pass


def _cut_off(top):
    """Whether git has only the newest part of the history here."""
    return wt.git(top, "rev-parse", "--is-shallow-repository").out.strip() == "true"


def found():
    """{"id": the newest commit there, "new": [what is missing here, a line each, the newest first], "more": how many more}, or None when
    nothing is missing, or nobody knows of anything. No lines: the history here is too short to say what is missing."""
    try:
        top = _top()
        there = top and _named and wt.commit_of(top, _named)
        if not there or wt.holds(top, "HEAD", there):
            return None
        together = wt.git(top, "merge-base", "HEAD", there, fine=(0, 1)).code == 0
        new = _news(top, there) if together else []
        said = wt.git(top, "log", "--format=%s", "HEAD.." + there).out if together and not new else ""
    except (OSError, wt.Stop):
        return None
    new = [records.one_line(line)[:200] for line in new or said.splitlines() if line.strip() and not line.startswith("Join:")]
    return {"id": there, "new": new[:MOST], "more": max(0, len(new) - MOST)}


def _news(top, there):
    """The lines of NEWS.md there that the one here has not."""
    def lines(at):
        text = wt.git(top, "show", "%s:%s" % (at, NEWS), fine=None).out or ""
        return [line[2:] for line in text.splitlines() if line.startswith("- ")]
    here = set(lines("HEAD"))
    return [line for line in lines(there) if line not in here]


def bring(seen=None):
    """Bring in what `found` tells of. seen: its id as the person has read it. Raises Refused when nothing was changed."""
    refused = fc.not_the_person("To bring in a newer studio")
    if refused:
        raise Refused(refused)
    new = found()
    if not new:
        raise Refused("There is nothing new, or it is here already.")
    if seen not in (None, new["id"]):
        raise Refused("There is something newer still. Look at what is new, and press it again.")
    try:
        top, common, _, branch = wt.repository(fc.TOOLS_DIR.parent)
        place = wt.Place(top, "studio", wt.as_typed(top), top, "", common, branch, "human", "")
        with records.locked(common / "studio-landing", TURN):  # as worktree.py _turn_to_land
            here, now = _merged(place, new["id"])
    except records.Busy as e:
        raise Refused("A piece of a game is just being put into its game. Try it again in a minute or two.", str(e))
    except (OSError, wt.Stop) as e:
        if _half_written():
            raise Refused("Not all of it could be written, perhaps because the disk is full. Nothing of yours is lost. Make some room, and press it again. "
                          "Does that not help?" + HELP, str(e), so="")
        raise Refused("It did not work just now." + HELP, str(e))
    fc.emit("studio.updated", "Human brought in a newer studio (%s to %s)" % (here[:7], now[:7]), actor="human", control="C19",
            data={"from": here, "to": now, "newest": new["id"]})
    with contextlib.suppress(OSError):  # the page and the tools are the new ones all the same
        running.note(only=running.read().get("session") or "none", newer=True)


def _half_written():
    """Whether git was cut off here and what it had written is still there. The next try puts that in order first (worktree.py, mend)."""
    with contextlib.suppress(OSError, wt.Stop):
        return (wt.git_home(fc.TOOLS_DIR.parent) / wt._BEGUN).exists()
    return False


def _merged(place, there):
    """Bring the commit `there` into the folder. Returns what it stood at, and what it stands at now."""
    top = place.top
    wt.mend(place, top)
    begun, here = wt.under_way(top), wt.commit_of(top, "HEAD")
    if wt.holds(top, here, there):  # a second click, or one from another window, has waited for its turn
        raise Refused("It is here already.")
    if begun:
        raise Refused("Something was begun with git here and has not ended." + HELP, "a git %s was begun in %s" % (begun, top))
    if wt.git(top, "merge-base", here, there, fine=(0, 1)).code:
        raise Refused("Only the newest part of this studio's history is on this computer." + WHOLE if _cut_off(top)
                      else "This studio and the newer one have no beginning in common." + HELP)
    new = there
    if not wt.holds(top, there, here):
        tree, both = wt.merged(place, here, there, of_a_ticket=False)
        if both:
            raise Refused("The same lines were changed here and in the newer studio." + LOOK_AT_IT, wt.some(sorted(both)))
        setup_computer.name_for_git()  # without one git makes no commit
        new = wt.git(top, "commit-tree", tree, "-p", here, "-p", there, "-m", "Bring in what is new in the studio").out.strip()
    came, unsaved = wt.between(top, here, new), wt.changes(top)
    way = {change.path: "" for change in came if change.path in unsaved}
    way.update(wt.in_a_new_place(top, here, came, unsaved))
    if way:
        raise Refused("Some files that it brings were changed here, and git has not saved that yet." + SAVE_IT,
                      wt.some(path + more for path, more in way.items()))
    wt.no_lock(top, "nothing was brought in")
    wt.forward(place, top, here, new, "nothing was brought in")
    return here, new


def main(argv=None):
    ap = argparse.ArgumentParser(description="A newer studio")
    ap.add_argument("cmd", nargs="?", choices=["bring"])
    args = ap.parse_args(argv)
    ask()
    if args.cmd:
        try:
            bring()
        except Refused as e:
            blocked = fc.not_the_person("To bring in a newer studio")
            if blocked:
                fc.emit("control.blocked", "C19 human gates (P6): " + blocked, actor=fc.current_role(), control="C19", status="blocked",
                        data={"command": "newer.py bring"})
            print("%s%s%s" % ("BLOCKED [C19] " if blocked else "STOP ", blocked or e, "\n" + e.more if e.more else ""), file=sys.stderr)
            return 1
        print("This is the newer studio now. Read CLAUDE.md again. A dashboard that is open is the old one: close it, and start it again.")
        return 0
    new = found()
    print("There %s a newer studio. The person brings it in, with the button on the dashboard.\nWhat is new, the newest first:\n%s%s" % (
        "is" if new["new"] else "may be", "\n".join("  " + line for line in new["new"]) or
        "  nobody can say: the beginning that both have in common is not here",
        "\n  and %d more" % new["more"] if new["more"] else "") if new else "Nobody here knows of a newer studio.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
