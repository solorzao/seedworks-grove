"""Hook: per-ticket tool-call budget (circuit breaker).

Control: C14 Budgets / circuit breakers.  Principles: P4 small reversible steps,
P3 enforce don't ask.

PreToolUse for Edit|Write|NotebookEdit and Bash|PowerShell|Monitor. Counts the `tool.used` events that builders left in
the trace for the ticket of the builder that asks; tools/factory_common.py `asker` knows who that is. If the count
has reached studio.json budgets.tool_calls_per_ticket, emit control.blocked and block (exit 2). A count that cannot be
read lets everything go on (exit 0). When this file itself is broken, every edit and every command is stopped until it is
mended, whoever asks: .claude/settings.json says `onFailure: block`, as for every guard.

- All builders of a ticket count together, in every session on this machine. The trace is not in git: on another
  machine the count begins at 0.
- QA, the reviewer and the person are not stopped: the ticket can still be looked at, landed or taken back.
- Nothing from before the game's last project.created counts: a new game can have the name of an old one.
- LAST_CALLS more go through when their command names `worktree.py ... save` or `ticket.py ... blocked`, or the work
  would be lost.

A cap that is missing or not a whole number is the default (150), not "no cap".
A game.json that is malformed does not stop the count: the project is then "studio",
which counts every event of the ticket, and events logged under "studio" count for
the ticket in any game. To continue after a block, a human raises the budget in
studio.json or splits the ticket (P4). What is done after the block counts as well,
so the new number has to be above the one in the last message, not in the first.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

DEFAULT_BUDGET = 150
LAST_CALLS = 10  # after the cap, for the commands with which a builder ends
ENDS = re.compile(r"\bworktree\.py\b.*\bsave\b|\bticket\.py\b.*\bblocked\b", re.S)


def budget_cap(studio):
    """budgets.tool_calls_per_ticket as an int. A cap that is missing or cannot be read as a
    whole number is the default cap, never "no cap": a broken studio.json must not lift it."""
    budgets = studio.get("budgets")
    cap = budgets.get("tool_calls_per_ticket") if isinstance(budgets, dict) else None
    if isinstance(cap, bool):
        return DEFAULT_BUDGET
    try:
        return int(cap)
    except (TypeError, ValueError, OverflowError):  # None or a list; a word or NaN; infinity
        return DEFAULT_BUDGET


def events_about(path, *words):
    """The events of one log whose line holds one of these words. No other line is parsed.

    This runs before every call, and a ticket has some hundred lines among all those that the trace ever gets.
    """
    words = [json.dumps(word, ensure_ascii=False)[1:-1].encode("utf-8") for word in words]  # as they stand in a line
    events = []
    try:
        with open(path, "rb") as fh:
            for line in fh:
                if any(word in line for word in words):
                    try:
                        events.append(json.loads(line.decode("utf-8-sig", "replace")))
                    except (ValueError, RecursionError):  # a line that was cut off
                        pass
    except OSError:  # there is no such log yet
        pass
    return [event for event in events if isinstance(event, dict)]


def calls_used(ticket, project):
    """How many calls builders have made for this ticket since its game was made."""
    import factory_common as fc
    used = 0
    for ev in fc.in_order(*[events_about(log, ticket, "project.created") for log in fc.log_files() if log]):
        if ev.get("type") == "project.created" and ev.get("project") == project:
            used = 0
        elif (ev.get("type") == "tool.used" and ev.get("ticket") == ticket and ev.get("actor") == "builder"
              and (project == "studio" or ev.get("project") in (project, None, "studio"))):
            used += 1
    return used


def main():
    import factory_common as fc
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")  # as text, Windows would read it in its own code page
    payload = json.loads(raw) if raw.strip() else {}
    who = fc.asker(payload)
    if not who.ticket and who.role in ("builder", "system"):  # nothing but its command can say what it is at work on
        from emit_event import with_writes
        who = fc.asker(with_writes(payload))
    if who.role != "builder" or not who.ticket:
        return 0
    cap, used = budget_cap(fc.load_studio_json()), calls_used(who.ticket, who.project)
    if used < cap or used < cap + LAST_CALLS and ENDS.search(str((payload.get("tool_input") or {}).get("command"))[:2000]):
        return 0
    fact = "C14 budget (P4): ticket %s has used %d tool calls (cap %d)" % (who.ticket, used, cap)
    # The block is decided. Nothing below may undo it.
    try:
        sys.stderr.write("BLOCKED [C14] %s. %s\n" % (fact, (
            "Stop here. Two commands still work: `python tools/worktree.py save` keeps what is good, and `python tools/ticket.py move` to "
            "`blocked` hands the ticket back. Then report status, and ask the human to split the ticket or raise "
            "budgets.tool_calls_per_ticket in studio.json. What you still do counts too, so the new number has to be well above this one."
        ) if used < cap + LAST_CALLS else (
            "No command and no edit of yours goes through any more. End your work: say what is open and what is not saved. The conversation "
            "with the human moves the ticket to `blocked`, and the human splits it or raises budgets.tool_calls_per_ticket in studio.json "
            "well above this number.")))
    except Exception:
        pass
    try:
        data = {"used": used, "cap": cap}
        data.update((k, v) for k, v in (("agent_id", who.agent_id), ("agent_type", who.agent_type)) if v)
        fc.emit("control.blocked", fact, project=who.project, actor=who.role, ticket=who.ticket, control="C14", status="blocked", data=data)
    except BaseException:
        pass
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        code = 0
    sys.exit(code)
