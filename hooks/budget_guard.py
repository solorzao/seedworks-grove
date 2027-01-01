"""Hook: a limit for the tool calls of a ticket, and one for the time of an agent (circuit breaker).

Control: C14 Budgets / circuit breakers.  Principles: P4 small reversible steps,
P3 enforce don't ask.

PreToolUse for Edit|Write|NotebookEdit and Bash|PowerShell|Monitor. At a limit it emits control.blocked and blocks (exit 2).
What cannot be read lets everything go on (exit 0). When this file itself is broken, every edit and every command is stopped
until it is mended, whoever asks: .claude/settings.json says `onFailure: block`, as for every guard.

The calls. Counts the `tool.used` events that builders left in the trace for the ticket of the builder that asks;
tools/factory_common.py `asker` knows who that is. The limit is budgets.tool_calls_per_ticket in studio.json.

- All builders of a ticket count together, in every session on this machine. The trace is not in git: on another
  machine the count begins at 0.
- QA, the reviewer and the person are not stopped by it: the ticket can still be looked at, landed or taken back.
- Nothing from before the game's last project.created counts: a new game can have the name of an old one.
- Each `ticket.more_steps` of the person gives this one ticket the whole limit once more. Only tools/ticket.py `more-steps` writes it, which
  a click on the dashboard calls too (tools/question.py), so that nobody has to change studio.json for one ticket.
- LAST_CALLS more go through when their command names `worktree.py ... save` or `ticket.py ... blocked`, or the work
  would be lost.

A cap that is missing or not a whole number is the default (250), not "no cap".
A game.json that is malformed does not stop the count: the project is then "studio",
which counts every event of the ticket, and events logged under "studio" count for
the ticket in any game. To continue after a block, a human gives the ticket as many
calls again, or splits it (P4). What is done after the block counts as well.

The clock. Every agent of the studio, and never the conversation with the person. After budgets.minutes_until_told of work
each call goes through with a word beside it that says how long it has been and that it is time to end. After
budgets.minutes_until_stopped only the commands that END_IN_TIME names go through, LAST_CALLS of them. What it has sent at
the same moment counts as one: it could not know yet that its time was over.
- The time is the agent's own, from its first line in the trace to now. Between two lines LONGEST_TOOL counts at most: behind
  a longer gap the computer slept, or Claude Code waited for the limit of the account or for the person. Before a line that
  it was begun again nothing counts: it had ended, and the conversation goes on with the same one hours later.
- No time passes while the trace holds lines from a clock that was ahead: whatever is written then stands close behind them.
"""
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

DEFAULT_BUDGET = 250
# Minutes. Of 337 agents, most of them on a computer with ten times too much to do, half were done after 4 and the longest good one after 43
UNTIL_TOLD, UNTIL_STOPPED = 45, 90
LONGEST_TOOL = 10 * 60  # seconds: Claude Code gives no command more
ASKED_BEFORE = ("Edit", "Write", "NotebookEdit", "Bash", "PowerShell", "Monitor")  # as .claude/settings.json has it
LAST_CALLS = 10  # after a limit, for the commands with which an agent ends
AT_ONCE = 2  # seconds between two calls that were sent together. For a call that comes after an answer an agent takes longer
ENDS = re.compile(r"\bworktree\.py\b.*\bsave\b|\bticket\.py\b.*\bblocked\b", re.S)
END_IN_TIME = re.compile(r"\bworktree\.py\b.*\b(save|verify)\b|\bticket\.py\b.*\bmove\b|\bstudio_events\.py\b.*\bemit\b", re.S)


def budget_cap(studio, name="tool_calls_per_ticket", default=DEFAULT_BUDGET):
    """A number of `budgets` as an int. A cap that is missing or cannot be read as a
    whole number is the default cap, never "no cap": a broken studio.json must not lift it."""
    budgets = studio.get("budgets")
    cap = budgets.get(name) if isinstance(budgets, dict) else None
    if isinstance(cap, bool):
        return default
    try:
        return int(cap)
    except (TypeError, ValueError, OverflowError):  # None or a list; a word or NaN; infinity
        return default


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
    """(how many calls builders have made for this ticket since its game was made, how often the person gave it the whole limit once more)."""
    import factory_common as fc
    used = more = 0
    for ev in fc.in_order(*[events_about(log, ticket, "project.created") for log in fc.log_files() if log]):
        if ev.get("type") == "project.created" and ev.get("project") == project:
            used = more = 0
        elif ev.get("type") == "ticket.more_steps" and (ev.get("ticket"), ev.get("project"), ev.get("actor")) == (ticket, project, "human"):
            more += 1
        elif (ev.get("type") == "tool.used" and ev.get("ticket") == ticket and ev.get("actor") == "builder"
              and (project == "studio" or ev.get("project") in (project, None, "studio"))):
            used += 1
    return used, more


def at_work(agent_id, cap):
    """(the seconds that this agent has been at work, the calls that it has made since they were `cap`, without those that only read. Those of
    one moment are one."""
    import factory_common as fc
    worked, late, before, last = 0, 0, None, None
    own = [(fc._time_of(event), event.get("type"), event["data"].get("tool_name")) for event in events_about(fc.trace_path(), agent_id)
           if isinstance(event.get("data"), dict) and event["data"].get("agent_id") == agent_id]
    for when, type, tool in [*sorted(own, key=lambda one: one[0]), (fc._now()[:-1], None, None)]:
        try:
            when = datetime.datetime.fromisoformat(when)
        except ValueError:  # no time, or no day of any calendar
            continue
        if type != "agent.started":
            worked += min(max((when - (before or when)).total_seconds(), 0), LONGEST_TOOL)
        before = when
        if type == "tool.used" and tool in ASKED_BEFORE and worked >= cap:
            late += last is None or (when - last).total_seconds() > AT_ONCE
            last = when
    return worked, late


def over_the_calls(who, studio, command):
    """None, or (what is the case, what to do, the numbers) for a builder whose ticket has no calls left."""
    used, more = calls_used(who.ticket, who.project)
    cap = budget_cap(studio) * (1 + more)
    if used < cap or used < cap + LAST_CALLS and ENDS.search(command):
        return None
    return "C14 budget (P4): ticket %s has used %d tool calls (cap %d)" % (who.ticket, used, cap), (
        "Stop here. Two commands still work: `python tools/worktree.py save` keeps what is good, and `python tools/ticket.py move` to "
        "`blocked` hands the ticket back. Then report status: what is done, what is not, and how much of it is left. The human gives the "
        "ticket as many calls again, or splits it."
    ) if used < cap + LAST_CALLS else (
        "No command and no edit of yours goes through any more. End your work: say what is open and what is not saved. The conversation "
        "with the human moves the ticket to `blocked`, and the human gives it as many calls again, or splits it."), {"used": used, "cap": cap}


def over_the_time(who, studio, command):
    """The same for an agent that has been at work for too long. One that soon will be is told so, and its call goes through."""
    told = budget_cap(studio, "minutes_until_told", UNTIL_TOLD)
    cap = budget_cap(studio, "minutes_until_stopped", UNTIL_STOPPED)
    worked, late = at_work(who.agent_id, cap * 60)
    minutes = int(worked // 60)
    if minutes < cap:
        if minutes >= told:
            sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": (
                "C14: you have been at work for %d minutes, and after %d you are stopped. Come to an end now: save what is good, and answer "
                "what is known and what is not, with your yes or no where your checks say it, else with \"I could not find out\"."
                % (minutes, cap))}}))
        return None
    if late < LAST_CALLS and END_IN_TIME.search(command):
        return None
    return "C14 clock (P4): this %s agent has been at work for %d minutes (limit %d)" % (who.role, minutes, cap), (
        "Stop here. What ends your work still goes through, each in a call of its own: `python tools/worktree.py save`, its `verify` when "
        "only your yes is missing, `python tools/ticket.py move`, and `python tools/studio_events.py emit`. Then answer that your time was "
        "over: what is known, what is not, and what is not saved or only half done. A fresh agent goes on from there."
    ) if late < LAST_CALLS else (
        "No command and no edit of yours goes through any more. Answer now that your time was over: what is known, what is not, and what is "
        "not saved or only half done. A fresh agent goes on from there."), {"minutes": minutes, "cap": cap}


def main():
    import factory_common as fc
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")  # as text, Windows would read it in its own code page
    payload = json.loads(raw) if raw.strip() else {}
    who = fc.asker(payload)
    if not who.ticket and who.role in ("builder", "system"):  # nothing but its command can say what it is at work on
        from emit_event import with_writes
        who = fc.asker(with_writes(payload))
    if who.role in ("human", "system"):
        return 0
    studio, command = fc.load_studio_json(), str((payload.get("tool_input") or {}).get("command"))[:2000]
    stop = over_the_calls(who, studio, command) if who.role == "builder" and who.ticket else None
    if not stop and who.agent_id:
        stop = over_the_time(who, studio, command)
    if not stop:
        return 0
    fact, advice, data = stop
    # The block is decided. Nothing below may undo it.
    try:
        sys.stderr.write("BLOCKED [C14] %s. %s\n" % (fact, advice))
    except Exception:
        pass
    try:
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
