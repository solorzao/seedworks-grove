"""Hook: per-ticket tool-call budget (circuit breaker).

Control: C14 Budgets / circuit breakers.  Principles: P4 small reversible steps,
P3 enforce don't ask.

PreToolUse for Edit|Write|NotebookEdit and Bash|PowerShell. Counts `tool.used` events in the trace
for the ticket (and project, when known) of whoever asks; tools/factory_common.py `asker` knows who
that is. If the count has reached studio.json budgets.tool_calls_per_ticket, emit an event and block
(exit 2). No ticket = allow. Any internal error = allow (exit 0).

- The builder is held to what builders did for the ticket, in every session and as every agent.
- A session with STUDIO_TICKET is held to everything that was done for it, whatever the role.
- QA, the reviewer and the person are not stopped: the ticket can still be looked at, landed or taken back.
- Nothing from before the game's last project.created counts: a new game can have the name of an old one.

The trace lies on this machine alone. So the first stop at a cap is a `budget.exceeded`, which goes to the
log that is kept in git: on every other machine the count goes on from its data.used, and the ticket
stays stopped until the cap is higher. Every later stop at that cap is a `control.blocked`.

Two commands go through after the cap, or the work would be lost: `python tools/worktree.py save` and
`python tools/ticket.py move ... blocked`, one or both, for this ticket and with nothing else in the
call. Only a plain command line is read (SHELLS says what that is). Any other is refused, and the
message shows how the two are typed.

A cap that is missing or not a whole number is the default (150), not "no cap".
A game.json that is malformed does not stop the count: the project is then "studio",
which counts every event of the ticket, and calls logged under "studio" count for
the ticket in any game. To continue after a block, a human raises the budget in
studio.json or splits the ticket (P4).
"""
import json
import os
import re
import sys
import time
from pathlib import Path

STUDIO_HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDIO_HOME / "tools"))

DEFAULT_BUDGET = 150
UNKNOWN = "\0"  # stands in a word for what only the shell knows, such as $NAME. No path and no ticket has this sign

# A plain command line, for each shell: what may stand between two words, the pieces a word is made of, and what double
# quotes leave to the shell. A pipe, a redirect (but for 2>&1), a wildcard, a bracket, a variable outside of quotes and
# anything that the shell would run inside of them ($(...), `...`) is not in here, so a line with one of these is not
# read. The one exception is a text of several lines, as agents hand it over: the here-document that `cat` reads, and
# PowerShell's here-string. No line of the text may begin with the word that ends it: Bash ends it there too when a )
# comes behind.
SHELLS = {
    "Bash": (r"(?:[ \t]|\\\n)+|\#[^\r\n]*|2>&1(?=[ \t\n;&]|\Z)", r"""
        (?P<bare>[\w.,:=+@%/^-]+) | \\(?P<sign>[^\r\n]) | '(?P<single>[^']*)'
      | "\$\(cat[ ]?<<[ ]?'(?P<end>\w+)'\n(?P<here>(?:(?!(?P=end)).*\n)*)(?P=end)\n[ \t\n]*\)"
      | "(?P<double>(?:[^"\\`$]|\\[\s\S]|\$(?![({\[]))*)" """, r'\\([$`"\\])|\\\n|\$'),
    "PowerShell": (r"(?:[ \t]|`\n)+|\#[^\r\n]*|2>&1(?=[ \t\n;&]|\Z)", r"""
        (?P<bare>(?!~)[\w.:=+/\\~^-]+) | '(?P<single>(?:[^'\u2018-\u201b]|'')*)'
      | @'[ \t]*\n(?P<here>(?:(?!['\u2018-\u201b]@).*\n)*)'@
      | "(?P<double>(?:[^"`$\u201c-\u201e]|""|`[\s\S]|\$(?![({]))*)" """, r'"(")|`[\s\S]|\$'),
}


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


def events_about(path, word):
    """The events of one log whose line holds this word. No other line is parsed.

    This runs before every call, and a ticket has some hundred lines among all those that the trace ever gets.
    """
    word = json.dumps(word, ensure_ascii=False)[1:-1].encode("utf-8")  # as it stands in a line
    events = []
    try:
        with open(path, "rb") as fh:
            for line in fh:
                if word in line:
                    try:
                        events.append(json.loads(line.decode("utf-8-sig", "replace")))
                    except (ValueError, RecursionError):  # a line that was cut off
                        pass
    except OSError:  # there is no such log yet
        pass
    return [event for event in events if isinstance(event, dict)]


def calls_used(ticket, project, builders_only):
    """(how many calls the ticket has used, the caps at which it was stopped before), from both logs."""
    import factory_common as fc
    kept = fc.events_path()
    logs = [events_about(log, ticket) for log in dict.fromkeys((kept, fc.trace_path()))]  # tests have one file for both
    used, stopped_at = 0, []
    for ev in fc.in_order(events_about(kept, "project.created"), *logs):
        if ev.get("type") == "project.created" and ev.get("project") == project:
            used, stopped_at = 0, []
        if ev.get("ticket") != ticket:
            continue
        if ev.get("type") == "budget.exceeded":
            # It holds for the game that it names and for no other. One under "studio" has the calls of all games in it.
            if project in ("studio", ev.get("project")):
                data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
                stopped_at.append(data.get("cap"))
                if isinstance(data.get("used"), int):  # another machine may have counted more than this one knows of
                    used = max(used, data["used"])
            continue
        # "studio" is the fallback slug: the event was written when the game could not be
        # named (game.json missing or malformed at the time). Like an event with no project,
        # it counts for the ticket, so breaking game.json for a while does not hide calls.
        if project != "studio" and ev.get("project") not in (project, None, "studio"):
            continue
        # What QA, the reviewer or the person did for the ticket is not the builder's.
        if ev.get("type") == "tool.used" and (ev.get("actor") == "builder" or not builders_only):
            used += 1
    return used, stopped_at


def first_to_say_so(project, ticket, cap):
    """True for one of the calls that are stopped in the same moment: the one that gets to make this file.

    None of them finds the line of another in the log yet. After a minute the file means nothing: the log alone counts,
    and git can have taken a line away from it.
    """
    import factory_common as fc
    mark = fc.trace_path().parent / "stops" / re.sub(r"[^\w.-]", "_", "%s-%s-%d" % (project, ticket, cap))
    try:
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.touch(exist_ok=False)
        return True
    except OSError:  # it is there already, or it cannot be made at all
        return not os.path.exists(mark) or time.time() - os.path.getmtime(mark) > 60


def text_of(piece, in_quotes):
    """What the shell makes of one piece of a word."""
    kind, text = piece.lastgroup, piece.group(piece.lastgroup)
    if kind == "single":
        return text.replace("''", "'")  # PowerShell's way to write a quote inside of quotes. Bash has none
    if kind == "double":
        return re.sub(in_quotes, lambda m: m.group(1) or ("" if m.group() == "\\\n" else UNKNOWN), text)
    return text


def commands_in(line, shell):
    """[[word, ...], ...] for a plain command line: its commands, one behind the other. None for any other line."""
    between, pieces, in_quotes = SHELLS[shell]
    between, pieces = re.compile(between), re.compile(pieces, re.VERBOSE)
    commands, at = [[]], 0
    while at < len(line):
        gap = between.match(line, at)
        if gap and (commands[-1] or gap.group() != "2>&1"):  # in front, PowerShell takes that for the name of a program
            at = gap.end()
            continue
        if line.startswith(("&&", ";", "\n"), at):
            commands.append([])
            at += 2 if line[at] == "&" else 1
            continue
        word, piece = [], pieces.match(line, at)
        while piece:
            word.append(text_of(piece, in_quotes))
            at = piece.end()
            piece = pieces.match(line, at) if shell == "Bash" else None  # PowerShell begins a new word behind a quote
        if not word or line[at:at + 1] not in " \t\n;&":
            return None
        commands[-1].append("".join(word))
    return [words for words in commands if words]


def is_tool(path, name):
    """True if path is this studio's own tools/<name>. Another file of that name could do anything."""
    try:
        same = {os.path.normcase(os.path.realpath(p)) for p in (path, STUDIO_HOME / "tools" / name)}
    except Exception:  # ValueError: UNKNOWN is in it
        return False
    return len(same) == 1


def ends_the_work(words, folder, ticket):
    """True for `python tools/worktree.py save ... T-0001 ...` and for `python tools/ticket.py move ... T-0001 blocked`."""
    if words[0] not in ("python", "python3", "py"):
        return False
    words = words[2:] if words[:2] == ["py", "-3"] else words[1:]
    script = os.path.join(folder, *words[:1])
    words = words[3:] if words[1:2] == ["--as"] else words[1:]  # hooks/shell_guard.py writes there who asks
    said = []
    while words:
        word = words.pop(0)
        if word in ("--project-dir", "-m", "--message"):
            words = words[1:]
        elif not word.startswith("--project-dir="):
            said.append(word)
    if said[:1] == ["save"] and "--put-back" in said:  # `save` asks for it when the builder changed what it may not change
        said.remove("--put-back")
    return (said == ["save", ticket] and is_tool(script, "worktree.py")
            or said == ["move", ticket, "blocked"] and is_tool(script, "ticket.py"))


def only_ends_the_work(payload, ticket):
    """True when the call is one of the two commands that the work on a ticket ends with, or both, and nothing else."""
    try:
        shell, folder, found = payload["tool_name"], payload["cwd"], False
        if shell not in SHELLS:
            return False
        for words in commands_in(payload["tool_input"]["command"].replace("\r\n", "\n"), shell) or ():
            if os.name == "nt" and shell == "Bash":  # Git Bash writes C:\ as /c/
                words = [re.sub(r"^/([A-Za-z])(?=/)", r"\1:", word) for word in words]
            if words[0] == "cd" and len(words) == 2 and os.path.isdir(os.path.join(folder, words[1])):
                folder = os.path.join(folder, words[1])
            elif ends_the_work(words, folder, ticket):
                found = True
            else:
                return False
        return found
    except Exception:  # what cannot be read is neither of the two
        return False


def main():
    import factory_common as fc
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")  # as text, Windows would read it in its own code page
    payload = json.loads(raw) if raw.strip() else {}
    who = fc.asker(payload)
    ticket, project = who.ticket, who.project
    a_session = bool((os.environ.get("STUDIO_TICKET") or "").strip())
    if not ticket or not (a_session or who.role == "builder"):
        return 0
    cap = budget_cap(fc.load_studio_json())
    used, stopped_at = calls_used(ticket, project, builders_only=not a_session)
    if used < cap or only_ends_the_work(payload, ticket):
        return 0
    fact = "C14 budget (P4): ticket %s has used %d tool calls (cap %d)" % (ticket, used, cap)
    # The message shows the two commands as they have to be typed where this call was made.
    go = "" if is_tool(os.path.join(str(payload.get("cwd")), "tools", "ticket.py"), "ticket.py") else (
        'cd "%s"%s ' % (STUDIO_HOME, ";" if payload.get("tool_name") == "PowerShell" else " &&"))
    msg = ("%s. Stop here. Two commands still work, with nothing else in the call: `%spython tools/worktree.py save "
           "--project-dir <game> %s -m \"<what is done and what is not>\"` keeps what is good, and `%spython tools/ticket.py "
           "move --project-dir <game> %s blocked` hands the ticket back. Then report status, and ask the human to split the "
           "ticket or raise budgets.tool_calls_per_ticket in studio.json." % (fact, go, ticket, go, ticket))
    # The block is decided. Nothing below may undo it.
    try:  # the message may name a folder that Windows' own code page cannot write
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        pass
    try:
        sys.stderr.write("BLOCKED [C14] %s\n" % msg)
    except Exception:
        pass
    try:  # the event has the fact alone: the message can name a folder of this machine, and one of the two logs is in git
        data = {"used": used, "cap": cap}
        data.update((k, v) for k, v in (("agent_id", who.agent_id), ("agent_type", who.agent_type)) if v)
        first = cap not in stopped_at and first_to_say_so(project, ticket, cap)
        fc.emit("budget.exceeded" if first else "control.blocked", fact, project=project, actor=who.role,
                ticket=ticket, control="C14", status="blocked", data=data)
    except BaseException:
        pass
    return 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        code = 0
    sys.exit(code)
