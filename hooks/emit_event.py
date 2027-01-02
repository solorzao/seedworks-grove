"""Hook: write one event per tool call / agent start / agent stop to the trace.

Control: C16 Event log.  Principle: P5 Everything leaves evidence.
Registered in .claude/settings.json for PostToolUse, PostToolUseFailure, PostToolBatch, SubagentStart,
SubagentStop, Stop and SessionEnd. Reads the hook JSON on stdin. Never blocks, never prints and never
crashes: exit 0 always.

- PostToolUse gives `tool.used`; C14 (hooks/budget_guard.py) counts these. PostToolUseFailure gives the
  same with data.failed. Claude Code starts that one instead when a call failed, also for a command
  that ended with an error, and a builder that goes in circles makes many of those.
- PostToolBatch comes when all calls made at the same time are over, and names each of them. For a call
  that a guard, a rule or the person refused, and for an Edit whose text is not in the file, Claude Code
  starts neither of the two above. So a call that has no line yet gets one here, with data.failed. Not so
  a call that C14 itself refused: the count would go up without end. A call that was cut off with Esc
  leaves no line.
- SubagentStart gives `agent.started`, SubagentStop `agent.stopped`, each for that very agent. When an
  agent first starts, nobody can say on which ticket: that event names none, and "studio" as its project.
- An agent that is stopped with TaskStop or with Esc sends no SubagentStop. TaskStop gives its
  `agent.stopped` here; for Esc the next Stop does, which names the agents still at work, or SessionEnd.
- Stop gives `agent.stopped` for the conversation itself: it came to the end of a turn. SessionEnd gives
  the same: a turn that was cut off has no Stop.

The actor, the ticket and the project are those of whoever made the call (tools/factory_common.py
`asker`). data.agent_id and data.agent_type tell the agents apart; the conversation has neither.
What a command said is not kept: it can hold a password. What it wrote in a ticket's copy is, as far as hooks/shell_guard.py can read it (data.wrote):
when two are at work in one copy, `tools/worktree.py save` goes by who wrote a file.
After a call and at the end of an agent the run is told that it went on there (tools/running.py `went_on`), and a call that got a no
because nobody answered in the window is noted as left undone (hooks/keep_going.py `left_undone`). What became of a message to the person's phone
is noted for the page (tools/calls.py `answered`).
"""
import contextlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

BATCH_READ = 4 * 1024 * 1024  # bytes at the end of the trace in which the lines of a batch are looked for: some 10,000 calls
WRITERS = ("Edit", "Write", "NotebookEdit")
IN_A_COPY = re.compile(r"(?i)/[.]worktrees/([^/]+-T-[0-9]{4,}/.+)")
MOST = 60  # files of one call that are named


def whole(text):
    """text with a ? for every half character, as a text has it that was cut: no file can hold one."""
    return str(text).encode("utf-8", "replace").decode("utf-8")


def with_writes(call):
    """The call with what its command has done, for `asker`: an agent keeps the first ticket for which it did something.
    Only hooks/shell_guard.py can read that out of a command, and this hook goes on without it."""
    try:
        from shell_guard import told
        return told(call)
    except BaseException:
        return call


def wrote(call, target, failed):
    """The files in tickets' copies that a call has written, from the folder of the copy on, as in "pong-T-0001/games/pong/SimTests/Tests.cs".
    A command that ended with an error has written all the same, and an edit that failed has not."""
    paths = ([] if failed else [target]) if call.get("tool_name") in WRITERS else call.get("wrote") or ()
    found = [IN_A_COPY.search(path.replace("\\", "/")) for path in paths if isinstance(path, str)]
    return [whole(one[1])[:300] for one in found if one][:MOST]


def at_work(fc, session):
    """{an agent's id: its kind} of those that this session has started and that have not stopped, as the trace has it."""
    found = {}
    for event in fc.read_log(fc.trace_path(), tool_calls=False, quietly=True)[0] if session else ():
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        if data.get("session_id") == session and isinstance(data.get("agent_id"), str):
            if event.get("type") == "agent.started":
                found[data["agent_id"]] = data.get("agent_type")
            elif event.get("type") == "agent.stopped":
                found.pop(data["agent_id"], None)
    return found


def without_a_line(fc, calls):
    """Those calls of a batch that have no line in the trace. The lines of the others were written a moment ago."""
    lines = fc._lines(fc.trace_path(), BATCH_READ)
    if lines is None:  # it cannot be read at this moment
        return []
    end = b"\n".join(lines)
    return [call for call in calls if call.get("tool_use_id") and json.dumps(call["tool_use_id"]).encode("ascii") not in end]


def main():
    import factory_common as fc
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")  # as text, Windows would read it in its own code page
    payload = json.loads(raw) if raw.strip() else {}
    event_name, session = payload.get("hook_event_name", ""), payload.get("session_id")

    def tell(type, summary, call, **more):
        """Write an event of whoever made this call, or of the agent that `call` names."""
        who = fc.asker(call)
        data = {"session_id": who.session_id}
        data.update((k, v) for k, v in (("agent_id", who.agent_id), ("agent_type", who.agent_type)) if v)
        fc.emit(type, summary, project=whole(who.project), actor=who.role, ticket=who.ticket, data=dict(data, **more))

    def tool_used(call, failed, ran=True):
        tool, tool_input = call.get("tool_name", "?"), call.get("tool_input") or {}
        target = whole(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        more = {"tool_name": tool}
        if target:
            more["file_path"] = target
        if failed:
            more["failed"] = True
        if call.get("tool_use_id"):
            more["tool_use_id"] = call["tool_use_id"]
        call = with_writes(call) if tool_input.get("command") else call
        its = wrote(call, target, failed) if ran else []
        if its:
            more["wrote"] = its
        tell("tool.used", tool + (" " + Path(target).name if target else ""), call, **more)

    def stopped(summary, which):
        """agent.stopped for each agent of this session that is at work and that `which` is true for."""
        for agent_id, agent_type in at_work(fc, session).items():
            if which(agent_id):
                tell("agent.stopped", summary, {"session_id": session, "cwd": payload.get("cwd"), "agent_id": agent_id,
                                                "agent_type": agent_type}, hook_event=event_name)

    if event_name in ("PostToolUse", "PostToolUseFailure"):
        tool_used(payload, event_name == "PostToolUseFailure")
        if payload.get("tool_name") == "TaskStop":  # it stops commands in the background as well, and those are no agents
            told = [given.get("task_id") for given in (payload.get("tool_input"), payload.get("tool_response")) if isinstance(given, dict)]
            stopped("TaskStop", lambda agent_id: agent_id in told)
        if event_name == "PostToolUse" and payload.get("tool_name") == "PushNotification":  # one that failed says nothing of why
            with contextlib.suppress(OSError):
                import calls
                calls.answered(payload.get("tool_response"))
    elif event_name == "PostToolBatch":
        for call in without_a_line(fc, payload["tool_calls"]):
            said = call.get("tool_response")
            if not (isinstance(said, str) and said.startswith("PreToolUse:") and "BLOCKED [C14]" in said):
                tool_used(dict(payload, **call), True, ran=False)
                import keep_going
                import running
                keep_going.left_undone(running, fc, dict(payload, **call))
    elif event_name == "SubagentStart":
        tell("agent.started", event_name, payload, hook_event=event_name)
    elif event_name in ("SubagentStop", "Stop", "SessionEnd"):
        tell("agent.stopped", event_name, payload, hook_event=event_name)
        if event_name == "SessionEnd":
            stopped(event_name, lambda agent_id: True)
        elif event_name == "Stop" and isinstance(payload.get("background_tasks"), list):
            still = [task["id"] for task in payload["background_tasks"]]
            stopped(event_name, lambda agent_id: agent_id not in still)
    # other events: ignore
    if event_name in ("PostToolUse", "PostToolUseFailure", "PostToolBatch", "SubagentStop"):
        import running
        one = event_name.startswith("PostToolUse")
        running.went_on(session, str(payload.get("agent_id") or ""), running.name_of(payload) if one else None, yes=one)


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)
