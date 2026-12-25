"""Hook: write one event per tool call / agent start / agent stop to the trace.

Control: C16 Event log.  Principle: P5 Everything leaves evidence.
Registered in .claude/settings.json for PostToolUse, PostToolUseFailure, SubagentStart, SubagentStop
and Stop. Reads the hook JSON on stdin. Never blocks, never prints and never crashes: exit 0 always.

- PostToolUse gives `tool.used`; C14 (hooks/budget_guard.py) counts these. PostToolUseFailure gives the
  same with data.failed. Claude Code starts that one instead when a call failed, also for a command
  that ended with an error, and a builder that goes in circles makes many of those.
- SubagentStart gives `agent.started`, SubagentStop `agent.stopped`, each for that very agent.
- Stop gives `agent.stopped` for the conversation itself: it came to the end of a turn.

The actor, the ticket and the project are those of whoever made the call (tools/factory_common.py
`asker`). data.agent_id and data.agent_type tell the agents apart; the conversation has neither.

A command is kept to 120 characters, and what stands behind a word such as password or token is cut
out of it. A password with no such word in front is not known as one. The trace stays on this
machine; nothing of a command goes to the log that is kept in git.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

COMMAND_SHOWN = 120  # characters
COMMAND_READ = 2000  # characters that are looked through for secrets, so that a long command costs no time

# What is cut out, in this order: a header up to the end of its quotes or its line; the value that = or : gives to a name
# such as DB_PASSWORD; the value of an option such as --password x; the word behind Bearer; the whole of -u name:password;
# and who signs in to an address, as in https://name:password@host.
_NAME = (r"(?: token | secret | passwor[dt] | passwd | passphrase | pwd | credential | (?:api|access|private)[_-]?key"
         r" | [_-](?:key|auth|pass)\b | \bpass\b )")
_VALUE = r"""(?: \\" (?:(?!\\")[\s\S])+ (?:\\")? | " (?:[^"\\]|\\[\s\S])+ "? | ' [^']+ '? | (?:[^\s"'&;|\\]|\\[\s\S])+ )"""
SECRET = re.compile(r"""
    ( (?: authorization | cookie ) ["'\]\\]* \s* [:=] \s* (?:\\?["'])? ) [^"'\\\r\n]+
  | ( %(name)s [\w.-]{0,40} ["'\]\\]* \s* [:=]+ \s* ) %(value)s
  | ( (?<![\w-]) --? [\w-]{0,40} %(name)s [\w-]{0,40} \s+ (?!-) ) %(value)s
  | ( \b bearer \s+ ) %(value)s
  | ( (?<!\S) (?: -u | --user ) [\s=]+ ) (?= ["']? [^\s:"']+ : ) %(value)s
  | ( :// ) [^/\s@"']+ (?=@)
""" % {"name": _NAME, "value": _VALUE}, re.IGNORECASE | re.VERBOSE)


def without_secrets(command):
    """The first COMMAND_SHOWN characters of a command, with *** in place of a password, a key or a token."""
    return SECRET.sub(lambda found: found.group(found.lastindex) + "***", command[:COMMAND_READ])[:COMMAND_SHOWN]


def whole(text):
    """text with a ? for every half character. One of them, and the event could not be written."""
    return str(text).encode("utf-8", "replace").decode("utf-8")


def main():
    import factory_common as fc
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")  # as text, Windows would read it in its own code page
    payload = json.loads(raw) if raw.strip() else {}
    event_name = payload.get("hook_event_name", "")
    tool_input = payload.get("tool_input") or {}
    target = whole(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    who = fc.asker(payload)
    about = {"project": who.project, "actor": who.role, "ticket": who.ticket}
    base = {"session_id": who.session_id}
    base.update((k, v) for k, v in (("agent_id", who.agent_id), ("agent_type", who.agent_type)) if v)

    if event_name in ("PostToolUse", "PostToolUseFailure"):
        tool = payload.get("tool_name", "?")
        data = dict(base, tool_name=tool)
        if target:
            data["file_path"] = target
        if tool in ("Bash", "PowerShell") and tool_input.get("command"):
            data["command"] = without_secrets(whole(tool_input["command"]))
        if event_name == "PostToolUseFailure":
            data["failed"] = True
        summary = tool + (" " + Path(target).name if target else "")
        fc.emit("tool.used", summary, data=data, **about)
    elif event_name == "SubagentStart":
        fc.emit("agent.started", event_name, data=dict(base, hook_event=event_name), **about)
    elif event_name in ("SubagentStop", "Stop"):
        fc.emit("agent.stopped", event_name, data=dict(base, hook_event=event_name), **about)
    # other events: ignore


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)
