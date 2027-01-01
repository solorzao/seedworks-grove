"""Hook: keeps the studio going while a conversation runs it by itself, and notes how it stands (tools/running.py).

Controls: C19 (nobody decides for the person while the studio works by itself). Principles: P3 enforce, don't ask, P6 the person decides.
Registered in .claude/settings.json for what stands below. In every conversation that does not run the studio it does nothing. It
never breaks anything: exit 0, but where it wakes the conversation. What it wants to stop it says on stdout, as JSON.

- Stop: the conversation wants to rest. With a bell that waits (`python tools/whats_next.py --bell`, in the background) it may, and what it
  leaves behind is noted for the bell. Without one nothing would ever wake it, so it is sent back to set one, MOST times in a row;
  then the run counts as failed. When that cannot be counted, it may rest at once. What Claude Code will send at a set time is noted
  too, for it comes as if the person had typed it. Its last words are for the person, and nobody looks into its window: they are noted for
  the page (running.says). Those with which it only sets its bell say nothing.
- StopFailure: its turn ended with an error, such as the usage limit. This one runs in the background ("asyncRewake") and waits: SOON,
  then longer each time, up to LATE, and no longer than to the end of a limit that names its time. It ends with 2 then, and that wakes the
  conversation. When that fails as well, the next one waits. Meanwhile it keeps the computer awake (tools/awake.py): the dashboard's server may
  end in that time, and nobody starts it again before the next turn.
- SessionEnd: it was closed.
- PermissionRequest: Claude Code asks in its own window, and the question stands there while this one waits. When nobody has answered
  after WAIT, it says no, never yes: whoever asked does without, the run goes on, and the log says what was left undone (`asks`, `left_undone`).
  Notification (permission_prompt), some seconds after the question: nobody has answered yet, so the page says that it is there.
- PreToolUse of the tools that wait for the person in the window: nobody looks there in a run, and the page is the place to ask. And of
  those that send this conversation a message later: it would look like one that the person has typed. And of those that work a
  browser or the screen: a click on the dashboard is the person's.
"""
import contextlib
import datetime
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
MOST = 3
SOON, LATE, LOOK = 600, 3600, 2  # seconds
WAIT = 110  # seconds. After 120 Claude Code itself ends some of its questions, but not all, and nothing would say what was left undone
BELL = ("whats_next.py", "--bell")
NO_WORK = (BELL, ("dashboard", "server.py"), ("godot_run.py", "play"))  # programs in the background that the studio does not wait for
NOBODY = "BLOCKED [C19] Claude Code asked the person in its window"
LIMIT = re.compile(r"(?:hit|reached) your [\w -]*limit|(?<!not your )(?:usage|session|hour|weekly) limit", re.I)  # "not your": it is busy
PAY = re.compile(r"spend limit|credit balance|out of (?:usage )?credits|out of extra usage", re.I)  # no time ends these
ENDS = re.compile(r"(?:resets?|lifted|again)\b(?: at| on)? (?:([A-Z][a-z]{2})[a-z]* (\d{1,2}),? (?:at )?)?(\d{1,2})(?::(\d\d))? ?([ap])m\b", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
LATER = ("CronCreate", "ScheduleWakeup")
NO_BELL = ("This conversation runs the studio, and no bell waits that would wake it. Start this in the background (run_in_background), and then "
           "end the turn: python tools/whats_next.py --bell")
AGAIN = "Your last turn ended with an error. Go on where you were. What else there is to do: python tools/whats_next.py"


def text(value, most=300):
    """A value of the input as one line, "" when it is no text."""
    value = " ".join(value.split()) if isinstance(value, str) else ""
    return value if len(value) <= most else value[:most - 4] + " ..."


def runs(task, words):
    return all(word in str(task.get("command")) for word in words)


def left(seen=None):
    """The keys of what could go on now, and what it was shown (`seen`), so it knows of it. The bell rings for everything when nobody can say."""
    try:
        import studio_view
        import whats_next
        found = whats_next.items(studio_view.build())["now"]
        new = whats_next.new_among(found, seen) if isinstance(seen, list) else []
        return [item["key"] for item in found if item not in new]
    except Exception:
        return []


def stop(running, now, call, who):
    crons = call.get("session_crons")
    running.comes_later(who, [c.get("prompt") for c in crons if isinstance(c, dict)] if isinstance(crons, list) else [])
    tasks = call.get("background_tasks")
    tasks = [t for t in tasks if isinstance(t, dict) and t.get("status") == "running"] if isinstance(tasks, list) else []
    if any(runs(task, BELL) for task in tasks):
        helpers, run = sum(not any(runs(task, words) for words in NO_WORK) for task in tasks), running.read()
        asked = [q for q in running.asked(run) if q["agent"] in [task.get("id") for task in tasks]]  # these agents still wait in the window
        how = {"was": running.RESTING} if run.get("state") == running.ASKING and asked else {"state": running.RESTING, "why": ""}
        running.note(only=who, at=now, asked=asked, helpers=helpers, left=left(run.get("seen")), nudged=0, here=False, failing="", **how)
        return None
    nudged = running.read().get("nudged")
    nudged = nudged if isinstance(nudged, int) else MOST
    if nudged >= MOST:
        running.note(only=who, state=running.FAILED, at=now, why="It came to rest without a bell that would wake it.", nudged=0, failing="", stops={})
        return None
    running.note(only=who, nudged=nudged + 1)
    return {"decision": "block", "reason": NO_BELL}


def limit_ends(said, now=None):
    """When a limit is over that Claude Code names with its end ("resets 6pm", "resets Jan 5, 6:30pm"), in the log's form and "" when it names none.
    It says so in the time of this computer."""
    found, now = ENDS.search(said), now or datetime.datetime.now()
    if not found:
        return ""
    month, day, hour, minute, half = found.groups()
    try:
        then = now.replace(hour=int(hour) % 12 + (12 if half.lower() == "p" else 0), minute=int(minute or 0), second=0, microsecond=0)
        if month:
            then = then.replace(month=MONTHS.index(month.lower()) + 1, day=int(day))
            then = then.replace(year=now.year + 1) if then < now - datetime.timedelta(days=30) else then
        elif then < now - datetime.timedelta(minutes=10):
            then += datetime.timedelta(days=1)
    except ValueError:
        return ""
    return then.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def kind_of(error, said):
    """What has to happen before it can go on: a limit that ends by itself, or something that only the person can do, or nobody knows."""
    if error == "billing_error" or PAY.search(said):
        return "pay"
    if error in ("authentication_failed", "oauth_org_not_allowed") or "/login" in said:
        return "login"
    return "limit" if LIMIT.search(said) else "error"


def pause_of(running, failing, until):
    """Seconds to the next try: as long again as it has been failing, but no longer than a minute after the end of the limit."""
    pause = min(max(running.age(failing), SOON), LATE)
    return min(pause, max(-running.age(until), 0) + 60) if until else pause


def wait(running, who, at, pause):
    """Until the turn that failed at `at` is tried again. What the conversation is told then, None when the run ended or went on before."""
    there = running.window()
    while there():
        run = running.read()
        if run and (run["session"] != who or run.get("state") != running.FAILED or run.get("at") != at):
            return None
        if run and not running.paused() and not 0 <= running.age(at) < pause:
            return AGAIN
        time.sleep(LOOK)
    return None


@contextlib.contextmanager
def awake(running):
    """In here the computer does not fall asleep, as far as the person wants that. Without it the wait goes on all the same."""
    keeper = None
    with contextlib.suppress(Exception):
        import awake
        keeper = awake.Keeper(lambda: awake.goes_on(running.read(), running.status(), lambda: False))
        keeper.start()
    try:
        yield
    finally:
        if keeper:
            keeper.end()


def what_of(call):
    """What a call wants to do, in one line for the person."""
    given = call.get("tool_input") if isinstance(call.get("tool_input"), dict) else {}
    return next(filter(None, (text(given.get(key)) for key in ("description", "command", "url", "file_path"))), "") or text(call.get("tool_name"))


def asks(running, call, who, now):
    """Claude Code asks in its window, for the conversation or for one of its agents. The no that it gets when nobody answers, or None: then
    the question stands there until the person comes. So it is after MOST such answers in a window that asks before nearly every command:
    more of them would only burn the night. That a call went through means nothing there, for the studio's own tools need no yes in any mode.
    In the others Claude Code looks at each command again by itself. Who has just typed something gets as long as everybody: it may have been
    "good night". The person's yes does not end this program, and what it says afterwards nobody reads. So it says no more than that this
    question is over: hooks/emit_event.py sees in the call itself whether the no was read (`left_undone`)."""
    from session_facts import DO_NOT_WAIT
    agent, noes = str(call.get("agent_id") or ""), running.read().get("noes") or {}
    stands = noes.get("times", 0) >= MOST and call.get("permission_mode") not in DO_NOT_WAIT
    pause = 0 if 0 <= running.age(noes.get("at")) < WAIT else WAIT  # nobody was there a moment ago
    with contextlib.suppress(OSError):
        running.asks(who, agent, running.name_of(call), what_of(call), "" if stands else running.later(pause), text(call.get("tool_name")))
    if stands:
        return None
    from shell_guard import NO_YES
    there = running.window()
    while 0 <= running.age(now) < pause:
        time.sleep(LOOK)
        if not there() or not running.mine(who=who):
            return None
    with contextlib.suppress(OSError):
        running.went_on(who, agent, running.name_of(call))
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "deny", "message": (
        NOBODY + " whether this may be done. The studio works by itself here, and nobody was there to "
        "answer, so the answer is no. Do without it, and do not try to get the same in another way. " + (
            "Go on with everything else. When your work cannot go on without it, end your work and say what you need and why." if agent else NO_YES))}}}


def left_undone(running, fc, call):
    """A call that is over without having run: note it when it got the no of `asks`."""
    if NOBODY not in json.dumps(call.get("tool_response")):
        return
    from shell_guard import COMMAND_SHOWN, SECRET
    given = call.get("tool_input") if isinstance(call.get("tool_input"), dict) else {}
    by, what, command = fc.asker(call), SECRET.sub(r"\1***", what_of(call)), SECRET.sub(r"\1***", text(given.get("command"), COMMAND_SHOWN * 20))
    fc.emit("control.blocked", "Nobody answered in Claude Code's own window, so this was left undone: " + what,
            project=by.project, actor="system" if by.role == "human" else by.role, ticket=by.ticket, control="C19", status="blocked",
            data={"tool_name": call.get("tool_name"), "agent_id": call.get("agent_id"), "command": command[:COMMAND_SHOWN], "left_undone": what})
    running.note(only=call.get("session_id"), noes={"times": (running.read().get("noes") or {}).get("times", 0) + 1, "at": fc._now()})


def main():
    import factory_common as fc
    import running
    call = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace"))  # as text, Windows would read it in its own code page
    event, who, now = call.get("hook_event_name"), call.get("session_id"), fc._now()
    if not isinstance(who, str) or not who:
        return None
    if event == "PreToolUse":
        if not running.alone(who):
            return None
        why = ("BLOCKED [C19] The studio works by itself here, and nobody looks into this window. " + (
            "A message that this conversation sends itself would look like the person's. What wakes it is the bell: python tools/whats_next.py --bell"
            if call.get("tool_name") in LATER else
            "A click that it makes on the dashboard would count as the person's. What the page shows: python tools/whats_next.py"
            if str(call.get("tool_name")).startswith("mcp__") else
            "What the person has to say goes onto the dashboard: python tools/question.py ask. What is not theirs to decide, decide yourself. "
            "Go on with something else meanwhile."))
        return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny", "permissionDecisionReason": why}}
    if not running.mine(who=who):
        return None
    if event == "PermissionRequest":  # also one of its agents
        return asks(running, call, who, now)
    elif event == "Notification" and call.get("notification_type") == "permission_prompt":
        was = running.read()
        was = was.get("was") if was.get("state") == running.ASKING else was.get("state")
        running.note(only=who, state=running.ASKING, at=now, was=was)
    elif call.get("agent_id"):
        return None
    elif event == "Stop":
        if not running.read().get("nudged"):
            with contextlib.suppress(OSError):
                running.says(who, call.get("last_assistant_message"))
        return stop(running, now, call, who)
    elif event == "StopFailure":
        said = next(filter(None, (text(call.get(key)) for key in ("last_assistant_message", "error_details", "error"))), "")
        run = running.read()
        failing = run.get("failing")
        if not 0 <= running.age(run.get("at")) < SOON and running.heard(run) != run.get("at"):  # it lasted longer, and ran something: it got somewhere
            failing = ""
        kind = kind_of(call.get("error"), " ".join(filter(None, (said, text(call.get("error_details"))))))
        until = limit_ends(said) if kind == "limit" else ""
        pause = pause_of(running, failing or now, until)
        running.note(only=who, state=running.FAILED, at=now, why=said, failing=failing or now,
                     stops={"kind": kind, "until": until, "again": running.later(pause)})
        with awake(running):
            return wait(running, who, now, pause)
    elif event == "SessionEnd":
        here = call.get("reason") in ("clear", "resume")  # somebody sits there, and has begun another one in the same window
        running.note(only=who, state=running.ENDED, at=now, why="Another conversation was begun in its window." if here else running.CLOSED)
    return None


if __name__ == "__main__":
    try:
        said = main()
        if isinstance(said, str):
            print(said, file=sys.stderr)
            sys.exit(2)
        if said:
            print(json.dumps(said))
    except Exception:
        pass
    sys.exit(0)
