"""Hook: write one event per tool call / agent stop to the event log.

Control: C16 Event log.  Principle: P5 Everything leaves evidence.
Registered in .claude/settings.json for PostToolUse, SubagentStop and Stop.
Reads the hook JSON on stdin. Never blocks and never crashes: exit 0 always.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))


def main():
    import factory_common as fc
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else {}
    event_name = payload.get("hook_event_name", "")
    tool_input = payload.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    path_hint = target or payload.get("cwd") or os.getcwd()
    project = fc.project_slug(path_hint)
    actor = fc.current_role()
    ticket = os.environ.get("STUDIO_TICKET") or None
    base = {"session_id": payload.get("session_id")}

    if event_name == "PostToolUse":
        tool = payload.get("tool_name", "?")
        data = dict(base, tool_name=tool)
        if target:
            data["file_path"] = target
        if tool == "Bash" and tool_input.get("command"):
            data["command"] = str(tool_input["command"])[:120]
        summary = tool + (" " + Path(target).name if target else "")
        fc.emit("tool.used", summary, project=project, actor=actor, ticket=ticket, data=data)
    elif event_name in ("SubagentStop", "Stop"):
        fc.emit("agent.stopped", event_name, project=project, actor=actor, ticket=ticket,
                data=dict(base, hook_event=event_name))
    # other events: ignore


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
