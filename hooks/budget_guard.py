"""Hook: per-ticket tool-call budget (circuit breaker).

Control: C14 Budgets / circuit breakers.  Principles: P4 small reversible steps,
P3 enforce don't ask.

PreToolUse. Counts `tool.used` events in the event log for the current
STUDIO_TICKET (and project, when known). If the count has reached
studio.json budgets.tool_calls_per_ticket, emit budget.exceeded and block
(exit 2). No STUDIO_TICKET = allow. Any internal error = allow (exit 0).
A cap that is missing or not a whole number is the default (150), not "no cap".
A game.json that is malformed does not stop the count: the project is then "studio",
which counts every event of the ticket, and events logged under "studio" count for
the ticket in any game.
To continue after a block, a human raises the budget in studio.json or
splits the ticket (P4).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

DEFAULT_BUDGET = 150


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


def main():
    import factory_common as fc
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else {}
    ticket = os.environ.get("STUDIO_TICKET")
    if not ticket:
        return 0
    cap = budget_cap(fc.load_studio_json())
    project = fc.project_slug(payload.get("cwd"))
    used = 0
    for ev in fc.read_events_raw():
        if ev.get("type") != "tool.used" or ev.get("ticket") != ticket:
            continue
        # "studio" is the fallback slug: the event was written when the game could not be
        # named (game.json missing or malformed at the time). Like an event with no project,
        # it counts for the ticket, so breaking game.json for a while does not hide calls.
        if project != "studio" and ev.get("project") not in (project, None, "studio"):
            continue
        used += 1
    if used < cap:
        return 0
    msg = ("C14 budget (P4): ticket %s has used %d tool calls (cap %d). Stop, report status, "
           "and ask the human to split the ticket or raise budgets.tool_calls_per_ticket "
           "in studio.json." % (ticket, used, cap))
    # The block is decided. Nothing below may undo it.
    try:
        sys.stderr.write("BLOCKED [C14] %s\n" % msg)
    except Exception:
        pass
    try:
        fc.emit("budget.exceeded", msg, project=project, actor=fc.current_role(), ticket=ticket,
                control="C14", status="blocked", data={"used": used, "cap": cap})
    except BaseException:
        pass
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        code = 0
    sys.exit(code)
