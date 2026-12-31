"""The studio while it works by itself: which conversation runs it, and whether it is at work, rests, is held or has ended.

Controls: C19 (human gates: nobody decides for the person while the studio works by itself), C16 (event log, read side).
Principles: P6 (the person decides), P3 (enforce, don't ask).

  python tools/running.py begin                 this conversation runs the studio from now on
  python tools/running.py state                 how it stands
  python tools/running.py end [--why "..."]     it does not any more
  python tools/running.py pause | go-on         begin nothing new / go on: the person's, and on the dashboard a button

One conversation of Claude Code runs the studio (the skill run-studio). It does what tools/whats_next.py names, puts every
question on the dashboard, and rests when nothing is left that can go on without the person. A bell wakes it (whats_next.py --bell): a program in the
background that ends as soon as there is something new to do.

.studio/run.json holds the run of this computer. It is no record of anything decided, and git leaves it out:
  session    the conversation that runs the studio
  since      when it began
  state      working, resting, asking (Claude Code shows a question in its own window), failed (its last turn ended with an
             error), ended
  at         when that was so last. A bell that waits renews it every few seconds
  here       the person has just written into this conversation themselves (hooks/session_facts.py)
  why        what it asks, or why it failed or ended
  helpers    how many agents and programs it had left at work when it rested last (hooks/keep_going.py)
  left       what it could have gone on with when it rested last (the keys of whats_next.py)
  bell       {"at": the last sign of the bell that waits, "pid": its process}
  rung       {"what": the fingerprint of what it rang for last, "times": how often in a row, "at": when}
  nudged     how often in a row the hook has sent it back to set a bell
.studio/paused is there while the person wants nothing new begun.

Python stdlib only.
"""
import argparse
import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402

WORKING, RESTING, ASKING, FAILED, ENDED = "working", "resting", "asking", "failed", "ended"
SIGN = 60           # seconds without a sign after which a bell that waited is gone
SILENT = 30 * 60    # seconds without a sign after which a conversation at work counts as gone
MOST_RINGS = 4      # times in a row that the bell rings for the same things. After that they have to change first


def home():
    """The folder that this computer keeps such things in: that of the trace."""
    return fc.trace_path().parent


def run_file():
    return home() / "run.json"


def session():
    """The conversation that this program was started in, "" outside of Claude Code."""
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or ""


def read():
    """What run.json says, {} when there is none that can be read. Never raises."""
    try:
        value = records.read_json(run_file())[0]
    except Exception:  # noqa: BLE001  (a hook asks too, and must not end over it)
        value = None
    return value if isinstance(value, dict) and isinstance(value.get("session"), str) else {}


def age(ts):
    """Seconds since a time of the log's form; endless when it is none."""
    try:
        then = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return float("inf")
    return (datetime.datetime.now(datetime.timezone.utc) - then).total_seconds()


def note(only=None, **changes):
    """Change what run.json says. only: the conversation whose run it has to be; for another one nothing is written.

    Returns what it says then, {} when nothing was written. Raises OSError when it cannot be written.
    """
    file = run_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    with records.locked(file):
        now = read()
        if only is not None and now.get("session") != only:
            return {}
        now.update(changes)
        records.write_atomic(file, (json.dumps(now, indent=1, ensure_ascii=False) + "\n").encode("utf-8"), own_temp=True)
        return now


def mine(run=None, who=None):
    """Is it this conversation that runs the studio?"""
    run, who = read() if run is None else run, who or session()
    return bool(who) and run.get("session") == who and run.get("state") != ENDED


def alone():
    """True where a command comes from a studio that works by itself: from the conversation that runs it, or from one of its agents,
    and the person has not just written into it. Nobody is there then who could have decided anything."""
    run = read()
    return mine(run) and not run.get("here")


def heard(run=None):
    """The last sign of the conversation that runs the studio: its own note, its bell's, or the mark that the guards leave
    before every shell command of it and of its agents (factory_common.note_guards)."""
    run = read() if run is None else run
    bell = run.get("bell") if isinstance(run.get("bell"), dict) else {}
    try:
        mark = datetime.datetime.fromtimestamp(fc._mark(run.get("session")).stat().st_mtime, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    except (OSError, AttributeError, ValueError, OverflowError):
        mark = ""
    return max(str(run.get("at") or ""), str(bell.get("at") or ""), mark if run.get("state") in (WORKING, ASKING) else "")


def status():
    """How the studio stands, for the page: {"state", "since", "at", "why", "paused", "stuck"}. Never raises.

    state: "none" (it has never worked by itself here), "ended", "failed", "working", "asking" (Claude Code shows a question in its
    own window, and nothing has happened since), "resting" (its bell wakes it), or "silent": it should be at work or have a bell
    that waits, and nothing is heard of it any more. at: its last sign. paused: since when the
    person wants nothing new begun, or "". stuck: it was woken again and again for the same things and does not get on with them.
    """
    run = read()
    state, at = run.get("state") if run else "none", heard(run)
    if state == ASKING and at > str(run.get("at") or ""):  # the guards have seen a command since: it was answered
        state = WORKING
    if state == RESTING and age(at) > SIGN or state == WORKING and age(at) > SILENT:
        state = "silent"
    rung = run.get("rung") if isinstance(run.get("rung"), dict) else {}
    return {"state": state if state in ("none", WORKING, RESTING, ASKING, FAILED, ENDED, "silent") else "none", "since": str(run.get("since") or ""), "at": at,
            "why": str(run.get("why") or ""), "paused": paused(), "stuck": rung.get("times", 0) >= MOST_RINGS if isinstance(rung.get("times", 0), int) else False}


def paused():
    """Since when the person wants nothing new begun, "" when they do not."""
    try:
        return (home() / "paused").read_text(encoding="utf-8").strip() or fc._now()
    except (OSError, ValueError):
        return ""


def pause():
    home().mkdir(parents=True, exist_ok=True)
    if not paused():
        records.write_atomic(home() / "paused", fc._now().encode("ascii"), own_temp=True)


def go_on():
    (home() / "paused").unlink(missing_ok=True)


def begin():
    """This conversation runs the studio from now on. Returns why not, or None."""
    if not session():
        return "only a conversation of Claude Code can run the studio, and this program was not started by one"
    if fc.current_role() != "human":
        return "the conversation runs the studio, and none of its agents does"
    unseen = fc.guards_seen()
    if unseen:
        return "the studio can work by itself only where its guards run: %s" % unseen
    run = read()
    if run and not mine(run) and run.get("state") != ENDED and age(heard()) < (SIGN if run.get("state") == RESTING else SILENT):
        return ("another conversation of Claude Code runs the studio already; its last sign was at %s UTC. Two at once are in each other's way. "
                "End that one, or wait until it has given no sign for half an hour" % heard()[11:16])
    now = fc._now()
    note(session=session(), since=now, at=now, state=WORKING, here=False, why="", helpers=0, left=[], bell={}, rung={}, nudged=0)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="The studio while it works by itself")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("begin", "state", "pause", "go-on"):
        sub.add_parser(name)
    sub.add_parser("end").add_argument("--why", default="")
    args = ap.parse_args(argv)
    if args.cmd == "begin":
        why = begin()
        if why:
            print("STOP %s." % why.rstrip("."), file=sys.stderr)
            return 1
        print("This conversation runs the studio now. What there is to do: python tools/whats_next.py")
    elif args.cmd == "end":
        if not note(only=session(), state=ENDED, at=fc._now(), why=args.why):
            print("STOP this conversation does not run the studio, so there is nothing to end.", file=sys.stderr)
            return 1
        print("The studio does not work by itself any more.")
    elif args.cmd in ("pause", "go-on"):
        refused = fc.not_the_person("To hold the studio" if args.cmd == "pause" else "To let the studio go on")
        if refused:
            print("BLOCKED [C19] %s" % refused, file=sys.stderr)
            return 1
        (pause if args.cmd == "pause" else go_on)()
        print("The studio begins nothing new until you let it go on." if args.cmd == "pause" else "The studio goes on.")
    else:
        run = read()
        print(json.dumps(dict(run, paused=paused(), mine=mine(run)), indent=1, ensure_ascii=False) if run else "The studio does not work by itself on this computer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
