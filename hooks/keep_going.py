"""Hook: keeps the studio going while a conversation runs it by itself, and notes how it stands (tools/running.py).

Controls: C19 (nobody decides for the person while the studio works by itself). Principles: P3 enforce, don't ask, P6 the person decides.
Registered in .claude/settings.json for what stands below. In every conversation that does not run the studio it does nothing. It
never breaks anything: exit 0, but where it wakes the conversation. What it wants to stop it says on stdout, as JSON.

- Stop: the conversation wants to rest. With a bell that waits (`python tools/whats_next.py --bell`, in the background) it may, and what it
  leaves behind is noted for the bell. Without one nothing would ever wake it, so it is sent back to set one, MOST times in a row;
  then the run counts as failed. When that cannot be counted, it may rest at once. What Claude Code will send at a set time is noted
  too, for it comes as if the person had typed it.
- StopFailure: its turn ended with an error, such as the usage limit. This one runs in the background ("asyncRewake") and waits: SOON,
  then longer each time, up to LATE. It ends with 2 then, and that wakes the conversation. When that fails as well, the next one waits.
- SessionEnd: it was closed.
- PermissionRequest: Claude Code asks in its own window, and the question stands there while this one waits. When nobody has answered
  after WAIT, it says no, never yes: whoever asked does without, the run goes on, and the log says what was left undone (`asks`).
  Notification (permission_prompt), some seconds after the question: nobody has answered yet, so the page says that it is there.
- PreToolUse of the tools that wait for the person in the window: nobody looks there in a run, and the page is the place to ask. And of
  those that send this conversation a message later: it would look like one that the person has typed. And of those that work a
  browser or the screen: a click on the dashboard is the person's.
"""
import contextlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
MOST = 3
SOON, LATE, LOOK = 600, 3600, 2  # seconds
WAIT = 110  # seconds. After 120 Claude Code itself ends some of its questions, but not all, and nothing would say what was left undone
BELL = ("whats_next.py", "--bell")
NO_WORK = (BELL, ("dashboard", "server.py"), ("godot_run.py", "play"))  # programs in the background that the studio does not wait for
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
        asks = run.get("state") == running.ASKING and run.get("asks")  # that agent still waits in the window for the person
        how = {"was": running.RESTING} if asks and any(task.get("id") == asks for task in tasks) else {"state": running.RESTING, "why": ""}
        running.note(only=who, at=now, helpers=helpers, left=left(run.get("seen")), nudged=0, here=False, failing="", **how)
        return None
    nudged = running.read().get("nudged")
    nudged = nudged if isinstance(nudged, int) else MOST
    if nudged >= MOST:
        running.note(only=who, state=running.FAILED, at=now, why="It came to rest without a bell that would wake it.", nudged=0)
        return None
    running.note(only=who, nudged=nudged + 1)
    return {"decision": "block", "reason": NO_BELL}


def wait(running, who, at, failing):
    """Until the turn that failed at `at` is tried again. What the conversation is told then, None when the run ended or went on before."""
    there, pause = running.window(), min(max(running.age(failing), SOON), LATE)  # as long again as it has been failing
    while there():
        run = running.read()
        if run and (run["session"] != who or run.get("state") != running.FAILED or run.get("at") != at):
            return None
        if run and not running.paused() and not 0 <= running.age(at) < pause:
            return AGAIN
        time.sleep(LOOK)
    return None


def answered(fc, call, since):
    """Has the call that was asked about ended since? Then the person has answered in the window. Others of the same response run beside it."""
    given = call.get("tool_input") if isinstance(call.get("tool_input"), dict) else {}
    asked = {"file_path": given.get("file_path") or given.get("notebook_path"), **{key: call.get(key) for key in ("session_id", "agent_id", "tool_name")}}

    def its(e):
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        return e.get("type") == "tool.used" and all(data.get(key) == (value or None) for key, value in asked.items())
    return any(its(e) for e in fc.read_log(fc.trace_path(), tool_calls=since, quietly=True)[0] if str(e.get("ts")) >= since)


def asks(running, fc, call, who, now):
    """Claude Code asks in its window, for the conversation or for one of its agents. The no that it gets when nobody answers, or None: then
    the question stands there until the person comes. So it is while they have just typed there (`here`), and after MOST such answers in a
    window that asks before nearly every command: more of them would only burn the night. That a call went through means nothing there,
    for the studio's own tools need no yes in any mode. In the others Claude Code looks at each command again by itself."""
    from session_facts import DO_NOT_WAIT
    given, agent = call.get("tool_input") if isinstance(call.get("tool_input"), dict) else {}, str(call.get("agent_id") or "")
    what = next(filter(None, (text(given.get(key)) for key in ("description", "command", "url", "file_path"))), "") or text(call.get("tool_name"))
    run = running.read()
    noes = run.get("noes") or {}
    stands = not running.alone(who) or noes.get("times", 0) >= MOST and call.get("permission_mode") not in DO_NOT_WAIT
    pause = 0 if 0 <= running.age(noes.get("at")) < WAIT else WAIT  # nobody was there a moment ago
    # The question of another one that stands there until the person comes stays on the page: this one is soon over, and that one is not
    if stands or run.get("state") != running.ASKING or run.get("until") or run.get("asks") == agent:
        with contextlib.suppress(OSError):
            running.note(only=who, why=what, asks=agent, until="" if stands else running.later(pause))
    if stands:
        return None
    there = running.window()
    while 0 <= running.age(now) < pause:
        time.sleep(LOOK)
        if not there():
            return None
        if not running.alone(who):  # they have come
            running.note(only=who, until="")
            return None
    with contextlib.suppress(Exception):
        from shell_guard import COMMAND_SHOWN, SECRET
        if answered(fc, call, now):  # what is said here now is not read any more
            running.note(only=who, noes={})
        else:
            running.note(only=who, noes={"times": (running.read().get("noes") or {}).get("times", 0) + 1, "at": fc._now()})
            by, command = fc.asker(call), text(given.get("command"), COMMAND_SHOWN * 20)
            fc.emit("control.blocked", "Nobody answered in Claude Code's own window, so this was left undone: " + SECRET.sub(r"\1***", what),
                    project=by.project, actor="system" if by.role == "human" else by.role, ticket=by.ticket, control="C19", status="blocked",
                    data={"tool_name": call.get("tool_name"), "agent_id": agent or None, "command": SECRET.sub(r"\1***", command)[:COMMAND_SHOWN],
                          "left_undone": SECRET.sub(r"\1***", what)})
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "deny", "message": (
        "BLOCKED [C19] Claude Code asked the person in its window whether this may be done. The studio works by itself here, and nobody was there to "
        "answer, so the answer is no. Do without it, and do not try to get the same in another way. Go on with everything else. When your work "
        "cannot go on without it, " + (
            "end your work and say what you need and why." if agent else
            "put onto the dashboard what you need and why (python tools/question.py ask), and go on with something else."))}}}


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
        return asks(running, fc, call, who, now)
    elif event == "Notification" and call.get("notification_type") == "permission_prompt":
        was = running.read()
        was = was.get("was") if was.get("state") == running.ASKING else was.get("state")
        running.note(only=who, state=running.ASKING, at=now, was=was)
    elif call.get("agent_id"):
        return None
    elif event == "Stop":
        return stop(running, now, call, who)
    elif event == "StopFailure":
        said = next(filter(None, (text(call.get(key)) for key in ("last_assistant_message", "error_details", "error"))), "")
        run = running.read()
        failing = run.get("failing") if 0 <= running.age(run.get("at")) < SOON else ""  # a turn that lasted longer got somewhere
        running.note(only=who, state=running.FAILED, at=now, why=said, failing=failing or now)
        return wait(running, who, now, failing or now)
    elif event == "SessionEnd":
        running.note(only=who, state=running.ENDED, at=now, why="The conversation was closed.")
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
