"""The studio while it works by itself: which conversation runs it, and whether it is at work, rests, is held or has ended.

Controls: C19 (human gates: nobody decides for the person while the studio works by itself), C16 (event log, read side).
Principles: P6 (the person decides), P3 (enforce, don't ask).

  python tools/running.py begin                 this conversation runs the studio from now on
  python tools/running.py state                 how it stands
  python tools/running.py end [--why "..."]     it does not any more. In a terminal of the person's own it ends the run of any conversation
  python tools/running.py pause | go-on         begin nothing new / go on: the person's, and on the dashboard a button
  python tools/running.py plans at-once | ask-first    whether it begins with the plan of a game before their yes: theirs too, for every game
  python tools/running.py wishes at-once | ask-first   whether it builds what they wish in their own words without a second yes: the same
  python tools/running.py awake on | off | on-battery  whether this computer is kept awake while the studio works, or also on battery: the same
  python tools/running.py numbers on | off     whether a game shows how it runs while they play it from the page: the same

One conversation of Claude Code runs the studio (the skill run-studio). It does what tools/whats_next.py names, puts every
question on the dashboard, and rests when nothing is left that can go on without the person. A bell wakes it (whats_next.py --bell): a program in the
background that ends as soon as there is something new to do.

.studio/run.json holds the run of this computer. It is no record of anything decided, and git leaves it out:
  session    the conversation that runs the studio
  since      when it began
  state      working, resting, asking (Claude Code shows a question in its own window), failed (its last turn ended with an
             error), ended
  at         when that was so last. A bell that waits renews it every few seconds
  here       the person has just written into this conversation themselves (hooks/session_facts.py). This counts after the end
             of the run as well: until they write there, nobody is there who could decide anything
  over       they have written into it after its end: from then on it is a conversation as every other
  before     the conversations that ran the studio earlier, and into which the person has not written since
  later      the fingerprints of messages that Claude Code sends by itself at a set time (hooks/keep_going.py): they look typed
  why        why it failed or ended
  helpers    how many agents and programs it had left at work when it rested last (hooks/keep_going.py)
  seen       what whats_next.py has named to it last (the keys)
  left       what of that it could have gone on with when it rested last
  asked      what Claude Code asks in its window, the oldest first: {"agent": for whom, "" for the conversation itself, "call": the fingerprint
             of the call, "why": what it wants to do, "until": when the answer is no if nobody has given one (hooks/keep_going.py), "" when
             it stands there until the person comes, "tool": what it wants to do it with, "at": since when}; was: how the run stood before
  noes       {"times": how many such answers there were since the person was last there, "at": when the last one was given}
  bell       {"at": the last sign of the bell that waits, "pid": its process}
  claude     {"pid": the process of its Claude Code, "on": the system that the number holds on}: once that is gone, so is the run
  windows    {conversation: the same as claude} of the runs before this one whose Claude Code was still there when this one began
  cut        {conversation: until when} of those whose Claude Code went away without a word, and their agents with it (cut_off)
  rung       {"what": the fingerprint of what it rang for last, "times": how often in a row, "at": when}
  newer      a newer studio was brought in since it read its rules (tools/newer.py), and whats_next.py has not told it yet
  failing    since when its turns end with an error, one after the other, "" since one ended well
  stops      why the last turn ended with an error: {"kind": "limit" (what their plan allows for is used up), "login", "pay" or "error", "until": when
             the limit is over, "" when nobody knows, "again": when the next try is made by itself}. {} when none is made
  nudged     how often in a row the hook has sent it back to set a bell
  said       the last words of its last turns for the person, the newest last: [{"at", "text"}]. The page shows them (hooks/keep_going.py)
  asleep     {"from", "to"}: when this computer slept last while the studio would have gone on (tools/awake.py)
.studio/behind.lock is there while something is at work that the studio does by itself after a landing: one after the other (in_line). .studio/plays.lock
is there while the window of a game is open that somebody plays (plays).
.studio/paused is there while the person wants nothing new begun.

Whether the studio waits for the person's yes to a plan stands in the kept log and in no file: `plans.set` with `at_once`, and the last one
counts. So it goes wherever their repository goes, and no newer studio changes it. Without one the studio asks first. `wishes.set` says the
same of what they wish in their own words (tools/request.py `begin`). Neither says anything about the other.
Whether the computer is kept awake stands there as `awake.set` with `how`, and without one it is (tools/awake.py).
Whether the person is called stands there as `calls.set` with `on`, and whether not at night as `quiet.set` with `on` (tools/calls.py).
Whether the numbers are shown while they play stands there as `numbers.set` with `on`, and without one they are not.
Whether the studio may fetch photographs stands there as `photos.set` with `on`, and without one it may not (tools/photos.py).

Python stdlib only.
"""
import argparse
import contextlib
import datetime
import json
import os
import platform
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402

WORKING, RESTING, ASKING, FAILED, ENDED = "working", "resting", "asking", "failed", "ended"
ON = (WORKING, RESTING, ASKING, FAILED, "silent")  # a run is on
CLOSED = "The conversation was closed."  # so an end reads that nobody has asked for
SIGN = 60           # seconds without a sign after which a bell that waited is gone
SILENT = 30 * 60    # seconds without a sign after which a conversation at work counts as gone
HELD = 2.0 if os.name == "nt" else 0.0  # seconds that another program, such as one that looks for viruses, may hold run.json there
HANGS = 3600        # seconds after which an agent that is still at work holds nothing back any more: it may never end
MOST_SAID, LONGEST_SAID = 10, 320  # turns whose words are kept, and characters of one
LOOKED_AT = 4000    # characters of a turn's words that are looked at for them: the hook that waits for this must not take long
_LINK, _ADDRESS = re.compile(r"\[([^\]]*)\]\([^)]*\)"), re.compile(r"(?:\s*:|\s+at)?\s*[(<]?\bhttps?://[^\s,;)>]*[^\s,;)>.:!?][)>]?")
_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_NO_WORDS = re.compile(r"\s*(?:\||([-*_=])(?:\s*\1)+\s*$)")  # a line of a table, and one that only parts what is above from what is below
_SIGNS = re.compile(r"\*\*|__|^\s*#+\s|^(?:\s*>)+\s?|(?<!\w)([*_])(?=\S)([^*_]*[^*_\s])\1(?!\w)")
_NOT_FOR_THEM = re.compile(r"`|\b[TRQEW]-[0-9a-f]{4,}\b|\bpython3? -|\b(?:git|dotnet) [a-z]|(?<![\w/<])/[a-z]+(?:-[a-z]+)*\b"  # an id, a command
                           r"|[\w.-]+/[\w.-]+/|\w\\\w|\w:\\|[\w-]+\.(?:py|md|cs|csproj|jsonl?|html|tscn|tres|godot|txt|svg|png|webp|ogg|wav|sh|ya?ml|log)\b"
                           r"|\b(?=[a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,40}\b")  # a folder, a file, a commit
AWAKE = {"on": "this computer does not fall asleep while the studio works, unless it runs on battery",
         "off": "this computer may fall asleep while the studio works", "on-battery": "this computer does not fall asleep while the studio works, also on battery"}
MOST_RINGS = 4      # times in a row that the bell rings for the same things. After that they have to change first


def home():
    """The folder that this computer keeps such things in: that of the trace."""
    return fc.trace_path().parent


def run_file():
    return home() / "run.json"


def session():
    """The conversation that this program was started in, "" outside of Claude Code."""
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or ""


def read(to_change=False):
    """What run.json says, {} when there is none that can be read. Never raises. A computer that lost its power can leave an empty one.
    to_change: raises OSError when it is there and is held by another program, for then nobody knows what would be written over."""
    try:
        value, _, wrong = records.read_json(run_file())
    except Exception:  # noqa: BLE001  (a hook asks too, and must not end over it)
        value = wrong = None
    if to_change and isinstance(wrong, OSError) and not isinstance(wrong, FileNotFoundError):
        raise wrong
    return value if isinstance(value, dict) and isinstance(value.get("session"), str) and value["session"] else {}


def age(ts):
    """Seconds since a time of the log's form; endless when it is none, and below 0 when the clock was set back since."""
    try:
        then = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return float("inf")
    return (datetime.datetime.now(datetime.timezone.utc) - then).total_seconds()


def later(seconds):
    """The time so many seconds from now, in the log's form."""
    then = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds)
    return then.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _change(how):
    """Write what how(what run.json says) gives, and return it; {} when it gives nothing, and then nothing is written. Raises OSError.
    What a hook cannot note is lost: a run whose rest nobody noted would never hear its bell. So this is patient (HELD)."""
    file, ends = run_file(), time.monotonic() + HELD
    while True:
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            with records.locked(file):
                now = how(read(to_change=True))
                if now:
                    records.write_atomic(file, (json.dumps(now, indent=1, ensure_ascii=False) + "\n").encode("utf-8", "backslashreplace"), own_temp=True)
                return now or {}
        except OSError:
            if time.monotonic() >= ends:
                raise
            time.sleep(0.1)


def note(only=None, **changes):
    """Change what run.json says. only: the conversation whose run it has to be, and has not ended; else nothing is written.

    Returns what it says then, {} when nothing was written. Raises OSError when it cannot be written.
    """
    return _change(lambda run: None if only is not None and not mine(run, only) else dict(run, **changes))


def in_short(words):
    """One or two whole sentences of what the conversation said, as the page shows them: without signs of markup, the address of the page (they are on
    it), and every sentence that only Claude Code needs. "" when nothing is left."""
    kept, words = [], re.sub(r"(```|~~~).*?(?:\1|$)", "", re.sub(r"[^\S\n]+", " ", words[:LOOKED_AT]), flags=re.S)
    for line in _ADDRESS.sub("", _LINK.sub(r"\1", words)).splitlines():
        if _ITEM.match(line) and kept:  # what stands before a list says enough
            break
        if _NO_WORDS.match(line):
            continue
        line = " ".join(_SIGNS.sub(r"\2", _ITEM.sub("", line, count=1)).split())
        if line and line[-1] not in ".!?\u2026\"\u201d')":
            line = line.rstrip(":;,") + "."
        kept += [one for one in re.split(r"(?<=[.!?\u2026])\s+|(?<=[.!?\u2026][\"\u201d')])\s+", line) if one and not _NOT_FOR_THEM.search(one)]
    short = " ".join(kept[:2])
    short = short if len(short) <= LONGEST_SAID else "".join(kept[:1])
    return short if len(short) <= LONGEST_SAID else short[:LONGEST_SAID - 4].rsplit(" ", 1)[0] + " ..."


def said(run):
    return [one for one in run["said"] if isinstance(one, dict) and all(isinstance(one.get(k), str) for k in ("at", "text"))] \
        if isinstance(run.get("said"), list) else []


def says(who, words):
    """The conversation `who` ends a turn with these words. Raises OSError."""
    words = in_short(words) if isinstance(words, str) else ""
    if words:
        _change(lambda run: dict(run, said=[*said(run), {"at": fc._now(), "text": words}][-MOST_SAID:])
                if mine(run, who) and words not in [one["text"] for one in said(run)[-1:]] else None)


def _print(message):
    return records.fingerprint(message.split())


def comes_later(who, messages):
    """Claude Code will send these into the conversation `who` by itself (/loop, set before the run began). Raises OSError."""
    new = [_print(m) for m in messages if isinstance(m, str)]
    if set(new) - set(_names(read(), "later")):
        _change(lambda run: dict(run, later=list(dict.fromkeys(_names(run, "later") + new))[-50:]) if run.get("session") == who else None)


def came_by_itself(message):
    """Such a message looks as if the person had typed it."""
    return _print(message) in _names(read(), "later")


def _names(run, key):
    return [s for s in run[key] if isinstance(s, str)] if isinstance(run.get(key), list) else []


def prompted(who, typed):
    """A message has come into the conversation `who`. typed: the person wrote it themselves. Raises OSError."""
    run = read()
    # A damaged one holds every conversation (alone), until the person is there. One that only cannot be opened just now is none
    if not run and typed and who and not isinstance(records.read_json(run_file())[2], OSError):
        run_file().unlink(missing_ok=True)

    def how(run):
        if not run:
            return None
        if who and run.get("session") == who:
            on, known = {"over": True} if typed else {}, run.get("claude") or {}
            there = window(known)()
            if run.get("state") != ENDED:  # what its agents ask for in the window is still asked, whatever comes into the conversation
                still = [q for q in asked(run) if q["agent"]] if there else []
                on = dict({"was": WORKING} if run.get("state") == ASKING and still else {"state": WORKING, "why": ""},
                          asked=still, at=fc._now(), nudged=0)
            if typed:
                on["noes"] = {}
            return dict(run, here=typed, cut=cut_off(run), claude=_claude() or (known if there else {}), **on)  # one that is gone is not what this came into
        return dict(run, before=[s for s in _names(run, "before") if s != who], cut=cut_off(run),
                    windows=dict(_windows(run), **{who: _claude()} if who in _windows(run) else {}))  # opened again, it is another process
    if who and run and (run["session"] == who or typed and (who in _names(run, "before") or who in _windows(run))):
        _change(how)


def _on():
    """The system that the numbers of its processes hold on: Linux inside of Windows (WSL) has its own, and both can see this folder."""
    return "%s %s" % (os.name, platform.node())


def _claude():
    """The Claude Code that started this program, for run.json. {} when nobody can tell. The shell between the two says nothing."""
    try:
        return {"pid": int(os.environ["CLAUDE_PID"]), "on": _on()}
    except (KeyError, ValueError):
        return {}


def window(claude=None):
    """A function that says whether the Claude Code that started this program, or the one of run.json, is still there; yes where nobody
    can tell. Killed hard, or closed with its terminal, it notes no end, and leaves programs behind."""
    claude = _claude() if claude is None else claude
    pid = claude.get("pid") if isinstance(claude, dict) and claude.get("on") == _on() else None
    if type(pid) is not int or pid <= 0:
        return lambda: True
    if os.name == "nt":  # os.kill would end it there. While its handle is held, Windows gives the number to no other program
        import ctypes
        import weakref
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = ctypes.c_void_p(kernel32.OpenProcess(0x00100000, False, min(pid, 0xFFFFFFFF)))  # SYNCHRONIZE
        if not handle:
            gone = ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER: there is no such process
            return lambda: not gone

        def there():
            return kernel32.WaitForSingleObject(handle, 0) != 0
        weakref.finalize(there, kernel32.CloseHandle, handle)
        return there

    def there():
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, OverflowError):
            return False
        except OSError:
            pass
        return True
    return there


def _gone(run):
    """Its Claude Code has ended, and nobody noted the end of the run."""
    return bool(run) and run.get("state") != ENDED and not window(run.get("claude") or {})()


def cut_off(run=None):
    """{conversation: until when} of those whose Claude Code is gone. Nothing that was at work in them until then is at work any more, and
    no hook ever says so of their agents, or it had no time to: SessionEnd has a second and a half."""
    run = read() if run is None else run
    cut = {who: at for who, at in run["cut"].items() if isinstance(at, str)} if isinstance(run.get("cut"), dict) else {}
    there = dict(_windows(run), **{run["session"]: run.get("claude")}) if run else {}
    return dict(cut, **{who: fc._now() for who, claude in there.items() if not window(claude or {})()})


def _windows(run):
    return run["windows"] if isinstance(run.get("windows"), dict) else {}


def mine(run=None, who=None):
    """Is it this conversation that runs the studio?"""
    run, who = read() if run is None else run, who or session()
    return bool(who) and run.get("session") == who and run.get("state") != ENDED


def alone(who=None):
    """True where a command comes from a studio that works by itself: from the conversation that runs it, or from one of its agents,
    and the person has not just written into it. Nobody is there then who could have decided anything. The end of the run
    changes nothing about that, nor does another conversation that runs the studio now: else either would open the door."""
    run, who = read(), who or session()
    if not who:
        return False
    if not run:
        return os.path.lexists(run_file())  # it is there, and nobody can tell whose run it is
    return who in _names(run, "before") or run["session"] == who and True not in (run.get("here"), run.get("over"))


def heard(run=None):
    """The last sign of the conversation that runs the studio: its own note, and at work the mark that the guards leave before
    every shell command of it and of its agents (factory_common.note_guards), else its bell's, also while only an agent asks. At work the
    bell's is none: it goes on waiting beside a turn that was cut off. One from the future is none either: the clock was wrong then, and it
    would hold for hours."""
    run = read() if run is None else run
    signs = [run.get("at")]
    if run.get("state") in (WORKING, ASKING):
        try:
            mark = fc._mark(run.get("session")).stat().st_mtime
            signs.append(datetime.datetime.fromtimestamp(mark, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
        except (OSError, AttributeError, ValueError, OverflowError):
            pass
    if (rests(run) or run.get("state") not in (WORKING, ASKING)) and isinstance(run.get("bell"), dict):
        signs.append(run["bell"].get("at"))
    return min((sign for sign in signs if -SIGN < age(sign) < float("inf")), key=age, default="")


def asked(run):
    """What Claude Code asks in its window, the oldest first. The number of the agent is "" for the conversation itself."""
    return [q for q in run["asked"] if isinstance(q, dict) and isinstance(q.get("agent"), str)] if isinstance(run.get("asked"), list) else []


def rests(run):
    """It waits for its bell, also while one of its agents asks for something in the window."""
    asking = [q["agent"] for q in asked(run)]
    return run.get("state") == RESTING or run.get("state") == ASKING and run.get("was") == RESTING and bool(asking) and "" not in asking


def knows_of(run=None):
    """The conversation while it rests: what is at work in it was named at the end of its last turn (hooks/emit_event.py), and Claude Code wakes
    it as soon as one of these agents ends. So a long silence of theirs means nothing. "" when nobody can say so, or when it rests for too long."""
    run = read() if run is None else run
    return run["session"] if run and rests(run) and 0 <= age(run.get("at")) < HANGS and window(run.get("claude") or {})() else ""


def name_of(call):
    """By this a call is known again: Claude Code gives its question no number."""
    return records.fingerprint([call.get("tool_name"), call.get("tool_input")])


def asks(who, agent, call, why, until, tool=""):
    """Claude Code asks for this agent of the conversation `who` in its window. Raises OSError."""
    one = {"agent": agent, "call": call, "why": why, "until": until, "tool": tool, "at": fc._now()}
    _change(lambda run: dict(run, asked=[*asked(run), one][-20:]) if mine(run, who) else None)


def went_on(who, agent, call=None, yes=False):
    """This call of the agent, or of the conversation (""), is over, or without one everything that it had begun at the same time. So is what
    Claude Code asked for it in the window, and when nothing else is asked there, the run stands as it did before. What the others do
    meanwhile answers nothing. yes: it ran, so the person has said yes to what was asked. Raises OSError."""
    def left(run):
        return [q for q in asked(run) if q["agent"] != agent or call and q.get("call") != call]

    def over(run):
        return mine(run, who) and (len(left(run)) < len(asked(run)) or run.get("state") == ASKING and not asked(run))

    def how(run):
        state = run.get("was") or WORKING if run.get("state") == ASKING and not left(run) else run.get("state")
        return dict(run, state=state, asked=left(run), noes={} if yes else run.get("noes") or {})
    if over(read()):
        _change(lambda run: how(run) if over(run) else None)


def status():
    """How the studio stands, for the page: {"state", "since", "at", "why", "until", "kind", "tool", "paused", "stuck", "gone", "said"}. Never raises.

    state: "none" (it has never worked by itself here), "ended", "failed", "working", "asking" (Claude Code shows a question in its
    own window), "resting" (its bell wakes it), or "silent": it should be at work or have a bell
    that waits, and nothing is heard of it any more. at: its last sign. paused: since when the
    person wants nothing new begun, or "". stuck: it was woken again and again for the same things and does not get on with them.
    gone: it is silent, for its Claude Code is not there any more, or its conversation was closed. until: when the question in the window gets a no
    if nobody answers, "" when it stands there until the person comes. When it failed: when the limit is over, or when it is tried again.
    kind: as in `stops` when it failed, "" when nothing tries it again. tool: what the question is about. said: as in run.json.
    """
    run = read()
    state, at = run.get("state") if run else "none", heard(run)
    open = asked(run) if state == ASKING else []
    one = next((q for q in open if not q.get("until")), open[-1] if open else {})  # first what does not end by itself
    why, gone = run.get("why") if state in (FAILED, ENDED) else one.get("why"), _gone(run) or state == ENDED and run.get("why") == CLOSED
    stops = run["stops"] if state == FAILED and isinstance(run.get("stops"), dict) else {}
    if gone or state == RESTING and age(at) > SIGN or state == WORKING and age(at) > SILENT:
        state = "silent"
    rung = run.get("rung") if isinstance(run.get("rung"), dict) else {}
    known = state in (WORKING, RESTING, ASKING, FAILED, ENDED, "silent")
    return {"state": state if known else "none", "since": str(run.get("since") or ""), "at": at,
            "why": str(why or ""), "until": str((one if state == ASKING else stops).get("again" if stops.get("kind") == "error" else "until") or ""),
            "kind": str(stops.get("kind") or ""), "tool": str(one.get("tool") or "") if state == ASKING else "",
            "paused": paused(), "gone": gone, "said": said(run),
            "stuck": isinstance(rung.get("times"), int) and rung["times"] >= MOST_RINGS}


def paused():
    """Since when the person wants nothing new begun, "" when they do not."""
    try:
        return records.read_text(home() / "paused").strip() or fc._now()
    except FileNotFoundError:
        return ""
    except (OSError, ValueError):  # it is there, and another program has it just now
        return fc._now()


def pause():
    """Nothing new begins until they let it go on. Returns why not, or None."""
    refused = fc.not_the_person("To hold the studio")
    if refused:
        return refused
    home().mkdir(parents=True, exist_ok=True)
    if not paused():
        records.write_atomic(home() / "paused", fc._now().encode("ascii"), own_temp=True)


def go_on():
    """Returns why not, or None."""
    refused = fc.not_the_person("To let the studio go on")
    if refused:
        return refused
    records._past_a_meeting(lambda: (home() / "paused").unlink(missing_ok=True))  # Windows refuses it while the page reads it


def in_line(wait=0):
    """The turn of something that the studio does by itself behind the person's back: the pictures of a story, those of the models, a measuring. They take
    the computer one after the other. Raises records.Busy when the turn did not come within so many seconds."""
    home().mkdir(parents=True, exist_ok=True)
    return records.locked(home() / "behind", wait)


WINDOWS = ("plays", "plays-2", "plays-3")  # each window holds one of its own, for the one that was opened first may be closed first


@contextlib.contextmanager
def plays():
    """While this lasts, somebody plays a game of the studio: nothing is measured meanwhile, and nobody takes the computer from them for it."""
    with contextlib.ExitStack() as stack:
        for name in WINDOWS:
            with contextlib.suppress(OSError):
                home().mkdir(parents=True, exist_ok=True)
                stack.enter_context(records.locked(home() / name, 0))
                break
        yield


def somebody_plays():
    try:
        for name in WINDOWS:
            if (home() / (name + ".lock")).exists():
                with records.locked(home() / name, 0):
                    pass
        return False
    except OSError:
        return True


def plans_at_once(events=None):
    """Has the person decided that a studio that works by itself begins with a plan before their yes to it? None when they never said anything.
    events: the log, for who has read it already."""
    return _said_last("plans.set", events)


def wishes_at_once(events=None):
    """The same for a wish in their own words: is it built without a second yes?"""
    return _said_last("wishes.set", events)


def awake(events=None):
    """Whether this computer is kept awake while the studio works, as the person has said: one of AWAKE. "on" when they never said anything, for
    whoever starts the studio and goes to bed expects it."""
    return _said_last("awake.set", events, "how", lambda value: isinstance(value, str) and value in AWAKE) or "on"


def numbers(events=None):
    """Does the person want to see how a game runs while they play it from the page?"""
    return bool(_said_last("numbers.set", events, "on"))


def photos(events=None):
    """May the studio fetch photographs for the looks that are as real as it gets (tools/photos.py)? Not before they say so."""
    return bool(_said_last("photos.set", events, "on"))


def calls_them(events=None):
    """Does the person want to be called when something is worth it (tools/calls.py)? None when they never said anything."""
    return _said_last("calls.set", events, "on")


def quiet_at_night(events=None):
    """Do they want none of that at night?"""
    return bool(_said_last("quiet.set", events, "on"))


def _said_last(kind, events, key="at_once", sound=lambda value: isinstance(value, bool)):
    """What the person has said last in an event of this kind, None when they never did."""
    return next((e["data"][key] for e in reversed(fc.read_log(tool_calls=False, quietly=True)[0] if events is None else events) if e.get("type") == kind
                 and e.get("actor") == "human" and isinstance(e.get("data"), dict) and sound(e["data"].get(key))), None)


def set_plans(at_once):
    """Write down whether it does, for every game. Returns why not, or None."""
    return _set("plans.set", "Whether the studio waits for the yes to a plan", plans_at_once, at_once,
                "the studio " + ("begins with each plan at once, without waiting for a yes" if at_once else "waits for the yes to each plan"))


def set_wishes(at_once):
    """The same for what they wish in their own words."""
    return _set("wishes.set", "Whether the studio waits for a second yes to the person's own words", wishes_at_once, at_once,
                "the studio " + ("builds what you wish in your own words at once" if at_once else "asks you once more before it builds a wish of yours"))


def set_awake(how):
    """Write down whether this computer is kept awake. Returns why not, or None."""
    return _set("awake.set", "Whether the studio keeps this computer awake", awake, how, AWAKE[how], "how")


def set_numbers(on):
    """Write down whether they want to see how a game runs while they play it. Returns why not, or None."""
    return _set("numbers.set", "Whether a game shows its numbers while the person plays", numbers, on,
                "the numbers of a game are %s while you play it from the page" % ("shown" if on else "not shown"), "on")


def set_photos(on):
    """Write down whether the studio may fetch photographs. Returns why not, or None. What is done about it then: tools/photos.py `begin` and `end`."""
    return _set("photos.set", "Whether the studio fetches photographs from the Internet", photos, on,
                "the studio %s photographs of real materials from polyhaven.com" % ("fetches" if on else "has no"), "on")


def set_calls(on):
    """Write down whether they want to be called. Returns why not, or None."""
    return _set("calls.set", "Whether the studio calls the person", lambda: calls_them() is not False, on,
                "the studio %s when there is something to play or to answer" % ("tells you" if on else "does not tell you"), "on")


def set_quiet(on):
    """Write down whether they are left alone at night. Returns why not, or None."""
    return _set("quiet.set", "Whether the studio calls the person at night", quiet_at_night, on,
                "the studio calls you %s" % ("at no time between 10 pm and 8 am" if on else "at any hour"), "on")


def _set(kind, what, now, value, words, key="at_once"):
    """One of these, and only the person may: nothing is written when it is so already."""
    refused = fc.not_the_person(what)
    if refused:
        return refused
    if (now() or False) != value:
        why = fc.not_written(fc.emit(kind, "From now on " + words, actor="human", control="C19", data={key: value}))
        return why and "nothing was written down: %s" % why


def begin():
    """This conversation runs the studio from now on. Returns why not, or None."""
    if not session():
        return "only a conversation of Claude Code can run the studio, and this program was not started by one"
    if fc.current_role() != "human":
        return "the conversation runs the studio, and none of its agents does"
    unseen = fc.guards_seen()
    if unseen:
        return "the studio can work by itself only where its guards run: %s" % unseen
    who, busy, last = session(), [], []

    def how(run):
        if run and not mine(run) and run.get("state") != ENDED and age(heard(run)) < (SIGN if run.get("state") in (RESTING, FAILED) else SILENT) \
                and not _gone(run):
            busy.append(heard(run))
            return None
        now, before = fc._now(), _names(run, "before")
        claude = run.get("claude") or {}
        over = not window(claude)() or claude and claude == _claude()  # the same window has begun another conversation since (/clear)
        last[:] = [run["session"]] if run and run["session"] != who and over else []
        if run and run["session"] != who and True not in (run.get("here"), run.get("over")):
            before.append(run["session"])
        again = mine(run)  # typed once more: its bell goes on waiting
        cut = dict(list(cut_off(run).items())[-5:])
        windows = {s: c for s, c in {**_windows(run), **({run["session"]: claude} if run and claude else {})}.items() if s != who and window(c)()}
        return {"session": who, "since": run["since"] if again and run.get("since") else now, "at": now, "state": WORKING, "here": False,
                "before": [s for s in dict.fromkeys(before) if s != who][-20:], "later": _names(run, "later"), "why": "", "helpers": 0, "left": [],
                "bell": run.get("bell") or {} if again else {}, "claude": _claude(), "cut": cut,
                "windows": dict(list(windows.items())[-5:]), "rung": {}, "nudged": 0, "said": said(run) if again else []}
    try:
        _change(how)  # looked at and written in one: of two that begin at once, one hears of the other
    except OSError as e:
        return "nothing was written down: %s" % e
    for mark in filter(None, map(fc._mark, last)):  # /build leaves the tickets of a session alone that has a fresh one
        try:
            mark.unlink()
        except OSError:
            pass
    if not busy:
        with contextlib.suppress(OSError):
            import calls  # here: it imports this file
            calls.begins()
    return busy and ("another conversation of Claude Code runs the studio already; its last sign was at %s UTC. Two at once are in each other's way. "
                     "End that one, or type this in a terminal of your own when it is gone: python tools/running.py end"
                     % busy[0][11:16]) or None


def end(why=""):
    """The studio does not work by itself any more. Returns why not, or None."""
    if fc.current_role() != "human":
        return "the conversation ends the run, and none of its agents does"
    unseen = None if session() else fc.guards_seen()
    if unseen:
        return "nobody can tell here whether the person asks: %s" % unseen
    try:
        if _change(lambda run: dict(run, state=ENDED, at=fc._now(), why=why) if run and session() in ("", run["session"]) else None):
            return None
    except OSError as e:
        return "nothing was written down: %s" % e
    return "%s, so there is nothing to end" % ("this conversation does not run the studio" if session() else "nothing runs the studio")


def main(argv=None):
    ap = argparse.ArgumentParser(description="The studio while it works by itself")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("begin", "state", "pause", "go-on"):
        sub.add_parser(name)
    sub.add_parser("end").add_argument("--why", default="")
    for name in ("plans", "wishes"):
        sub.add_parser(name).add_argument("how", choices=["at-once", "ask-first"])
    sub.add_parser("awake").add_argument("how", choices=list(AWAKE))
    sub.add_parser("numbers").add_argument("how", choices=["on", "off"])
    args = ap.parse_args(argv)
    if args.cmd in ("begin", "end"):
        why = begin() if args.cmd == "begin" else end(args.why)
        if why:
            print("STOP %s." % why.rstrip("."), file=sys.stderr)
            return 1
        print("This conversation runs the studio now. What there is to do: python tools/whats_next.py" if args.cmd == "begin"
              else "The studio does not work by itself any more.")
    elif args.cmd in ("pause", "go-on", "plans", "wishes"):
        refused = pause() if args.cmd == "pause" else go_on() if args.cmd == "go-on" else \
            (set_plans if args.cmd == "plans" else set_wishes)(args.how == "at-once")
        if refused:
            print("BLOCKED [C19] %s" % refused, file=sys.stderr)
            return 1
        print("The studio begins nothing new until you let it go on." if args.cmd == "pause" else "The studio goes on." if args.cmd == "go-on" else
              "When it works by itself, the studio builds what you wish in your own words at once, in every game." if args.cmd == "wishes" and args.how == "at-once" else
              "The studio asks you once more before it builds a wish of yours. What is begun goes on." if args.cmd == "wishes" else
              "When it works by itself, the studio begins with each plan at once, in every game." if args.how == "at-once" else
              "The studio waits for the yes to each plan. What is begun goes on.")
    elif args.cmd == "numbers":
        refused = set_numbers(args.how == "on")
        if refused:
            print("BLOCKED [C19] %s" % refused, file=sys.stderr)
            return 1
        print("From now on a game %s how it runs while you play it from the page." % ("shows" if args.how == "on" else "does not show"))
    elif args.cmd == "awake":
        refused = set_awake(args.how)
        if refused:
            print("BLOCKED [C19] %s" % refused, file=sys.stderr)
            return 1
        print("From now on %s." % AWAKE[args.how])
    else:
        run = read()
        print(json.dumps(dict(run, paused=paused(), mine=mine(run), plans_at_once=bool(plans_at_once()), wishes_at_once=bool(wishes_at_once())), indent=1, ensure_ascii=False) if run
              else "The studio does not work by itself on this computer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
