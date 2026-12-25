"""Hook: per-ticket tool-call budget (circuit breaker).

Control: C14 Budgets / circuit breakers.  Principles: P4 small reversible steps,
P3 enforce don't ask.

PreToolUse for Edit|Write|NotebookEdit and Bash|PowerShell. Counts `tool.used` events in the trace
for the ticket (and project, when known) of whoever asks; tools/factory_common.py `asker` knows who
that is. If the count has reached studio.json budgets.tool_calls_per_ticket, emit an event and block
(exit 2). No ticket = allow. Any internal error = allow (exit 0).

- The builder is held to what builders did for the ticket, in every session and as every agent.
- A session with STUDIO_TICKET is held to everything that was done for it, whatever the role. It says a
  number and no game, and every game has a T-0001: its game is the one for which hooks/emit_event.py
  first saw it do something (`game_of` there). As long as nobody can tell, only its own calls count.
- QA, the reviewer and the person are not stopped: the ticket can still be looked at, landed or taken back.
- Nothing from before the game's last project.created counts: a new game can have the name of an old one.

The trace lies on this machine alone. So the first stop at a cap is a `budget.exceeded`, which goes to the
log that is kept in git: on every other machine the count goes on from its data.used, and the ticket
stays stopped until the cap is higher. Every later stop at that cap is a `control.blocked`. data.since is
the time of the project.created from which was counted: one that was counted while that line was out of
sight (git stash) holds no longer when the line is back.

Two commands go through after the cap, or the work would be lost: `python tools/worktree.py save` and
`python tools/ticket.py move ... blocked`, one or both, for this ticket of this game and with nothing
else in the call. Only a plain command line is read (SHELLS says what that is). Any other is refused, and
the message shows how the two are typed.

A cap that is missing or not a whole number is the default (150), not "no cap".
A game.json that is malformed does not stop the count: the project is then "studio",
which counts every event of the ticket, whatever the game, and is never kept. A call
logged under "studio" counts for the game that its session names in another call, and
for any game when it has no session. To continue after a block, a human raises the
budget in studio.json or splits the ticket (P4). What is done after the block counts as
well, so the new number has to be above the one in the last message, not in the first.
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


def whole(text):
    """text with a ? for every half character. Copy of hooks/emit_event.py whole: the two have to name a game alike."""
    return str(text).encode("utf-8", "replace").decode("utf-8")


def events_about(path, *words):
    """The events of one log whose line holds one of these words. No other line is parsed.

    This runs before every call, and a ticket has some hundred lines among all those that the trace ever gets.
    """
    words = [json.dumps(word, ensure_ascii=False)[1:-1].encode("utf-8") for word in words]  # as they stand in a line
    events = []
    try:
        with open(path, "rb") as fh:
            for line in fh:
                for word in words:
                    if word in line:
                        break
                else:
                    continue
                try:
                    events.append(json.loads(line.decode("utf-8-sig", "replace")))
                except (ValueError, RecursionError):  # a line that was cut off
                    pass
    except OSError:  # there is no such log yet
        pass
    return [event for event in events if isinstance(event, dict)]


def calls_used(ticket, project, builders_only, session="", all_games=False):
    """(how many calls the ticket has used, the caps at which it was stopped before, the time of the project.created from
    which this counts), from both logs.

    project "studio": nobody can say which game it is. Then only this session's calls that name none count, or with
    all_games every call for a ticket of this number.
    """
    import factory_common as fc
    kept, copy, trace = fc.log_files()  # git can take lines out of the kept log for a while: the second copy still has them
    events = fc.in_order(*[events_about(log, ticket, "project.created") for log in (kept, copy) if log],
                         events_about(trace, ticket) if trace else [])  # tests have one file for both

    def of(ev):  # (the game it names, the session that made the call)
        data = ev.get("data")
        return str(ev.get("project") or "studio"), str(isinstance(data, dict) and data.get("session_id") or "")
    # "studio" is the fallback slug: the game could not be named when the event was written (game.json missing or malformed,
    # or a session with STUDIO_TICKET that had done nothing for its ticket yet). Another call of the same session says which
    # game it was, so breaking game.json for a while does not hide calls. These are the sessions whose nameless calls count:
    sessions = {session} if project == "studio" else {""} | {by for game, by in (of(ev) for ev in events if ev.get("ticket") == ticket)
                                                             if game == project}
    if not builders_only:
        sessions.add(session)
    used, stopped_at, begun = 0, [], {}
    for ev in events:
        game, by = of(ev)
        if ev.get("type") == "project.created":
            begun[game] = ev.get("ts")
            if game == project:
                used, stopped_at = 0, []
        if ev.get("ticket") != ticket:
            continue
        if ev.get("type") == "budget.exceeded":
            data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
            # It holds for the game that it names and for no other, and when it was counted from where that game begins.
            if (all_games or game == project != "studio") and data.get("since") == begun.get(game):
                stopped_at.append(data.get("cap"))
                if isinstance(data.get("used"), int):  # another machine may have counted more than this one knows of
                    used = max(used, data["used"])
        # What QA, the reviewer or the person did for the ticket is not the builder's.
        elif ev.get("type") == "tool.used" and (ev.get("actor") == "builder" or not builders_only):
            if all_games or (by in sessions if game == "studio" else game == project):
                used += 1
    return used, stopped_at, begun.get(project)


def first_to_say_so(project, ticket, cap):
    """True for one of the calls that are stopped in the same moment: the one that gets to make this file.

    None of them finds the line of another in the log yet. After a minute the file means nothing: the log alone counts,
    and git can have taken a line away from it, or a new game has the name of an old one. Then one of them makes the next.
    """
    import factory_common as fc
    first = mark = fc.trace_path().parent / "stops" / re.sub(r"[^\w.-]", "_", "%s-%s-%d" % (project, ticket, cap))
    for n in range(2, 1000):
        try:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.touch(exist_ok=False)
            return True
        except OSError:  # it is there already, or it cannot be made at all
            try:
                if abs(time.time() - os.path.getmtime(mark)) <= 60:
                    return False
            except OSError:
                return True
        mark = first.with_name("%s.%d" % (first.name, n))
    return True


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


def meant_by(folder, path):
    """What a path can mean in this folder, each without a link in its name.

    It is more than one when a .. comes behind a link: `cd link/..` goes up by name in both shells, back to where the link
    lies, and so does every program on Windows. Elsewhere a program follows the link first.
    """
    by_name, by_link = os.path.normpath(os.path.join(folder, path)), os.path.join(os.path.realpath(folder), path)
    return {os.path.normcase(os.path.realpath(there)) for there in (by_name, by_link)}


def is_tool(folder, path, name):
    """True if path is this studio's own tools/<name>. Another file of that name could do anything."""
    try:
        return meant_by(folder, path) == meant_by(STUDIO_HOME, os.path.join("tools", name))
    except Exception:  # ValueError: UNKNOWN is in it
        return False


def is_game(folder, path, project):
    """True if path is the folder of this game. Without a slug in game.json its name counts, as in the two tools."""
    import factory_common as fc
    names = {fc.game_slug(game) or os.path.basename(game) for game in meant_by(folder, path)}
    return {whole(name).lower() for name in names} == {project.lower()}


def ends_the_work(words, folder, ticket, project):
    """True for `python tools/worktree.py save ... T-0001 ...` and for `python tools/ticket.py move ... T-0001 blocked`."""
    if words[0] not in ("python", "python3", "py"):
        return False
    words = words[2:] if words[:2] == ["py", "-3"] else words[1:]
    script = words[0] if words else ""
    words = words[3:] if words[1:2] == ["--as"] else words[1:]  # hooks/shell_guard.py writes there who asks
    said, games = [], []
    while words:
        word = words.pop(0)
        if word in ("--project-dir", "-m", "--message"):
            games += words[:1] if word == "--project-dir" else []
            words = words[1:]
        elif word.startswith("--project-dir="):
            games.append(word[14:])
        else:
            said.append(word)
    if project != "studio" and not (games and all(is_game(folder, game, project) for game in games)):
        return False  # another game has a ticket of this number too, and another builder is at work on it
    if said[:1] == ["save"] and "--put-back" in said:  # `save` asks for it when the builder changed what it may not change
        said.remove("--put-back")
    return (said == ["save", ticket] and is_tool(folder, script, "worktree.py")
            or said == ["move", ticket, "blocked"] and is_tool(folder, script, "ticket.py"))


def only_ends_the_work(payload, ticket, project="studio"):
    """True when the call is one of the two commands that the work on a ticket ends with, or both, and nothing else.

    project: the ticket's game, "studio" when nobody can say which it is.
    """
    try:
        shell, folder, found = payload["tool_name"], payload["cwd"], False
        if shell not in SHELLS:
            return False
        for words in commands_in(payload["tool_input"]["command"].replace("\r\n", "\n"), shell) or ():
            if os.name == "nt" and shell == "Bash":  # Git Bash writes C:\ as /c/
                words = [re.sub(r"^/([A-Za-z])(?=/)", r"\1:", word) for word in words]
            if words[0] == "cd" and len(words) == 2:
                certain = len(meant_by(folder, words[1])) == 1
                folder = os.path.normpath(os.path.join(folder, words[1]))
                if not certain or not os.path.isdir(folder):
                    return False
            elif ends_the_work(words, folder, ticket, project):
                found = True
            else:
                return False
        return found
    except Exception:  # what cannot be read is neither of the two
        return False


def as_typed(studio, project):
    """The game's folder as studio.json lists it, to be typed in the studio's folder, or <game> when it is not to be had."""
    projects = studio.get("projects")
    for one in projects if isinstance(projects, list) else ():
        path = one.get("path") if isinstance(one, dict) and one.get("slug") == project else None
        if isinstance(path, str) and re.fullmatch(r"[\w ./\\:()~-]+", path):  # no sign that a shell reads inside of quotes
            path = path.replace("\\", "/")
            return '"%s"' % path if re.search(r"[^\w./:-]", path) else path
    return "<game>"


def main():
    import factory_common as fc
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")  # as text, Windows would read it in its own code page
    payload = json.loads(raw) if raw.strip() else {}
    who = fc.asker(payload)
    ticket, project, session = who.ticket, who.project, who.session_id or ""
    a_session = ticket == (os.environ.get("STUDIO_TICKET") or "").strip().upper()
    if not ticket or not (a_session or who.role == "builder"):
        return 0
    if a_session and session:  # what it was seen to work on comes before what this one call names
        game = fc.asker({"agent_id": session, "cwd": payload.get("cwd")}).project
        project = project if game == "studio" else game
    project = whole(project)
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    places = tool_input.get("file_path"), tool_input.get("notebook_path"), payload.get("cwd")
    malformed = project == "studio" and any(map(fc.find_game_root, places))  # a game.json is there, and it does not say which game
    studio = fc.load_studio_json()
    cap = budget_cap(studio)
    used, stopped_at, since = calls_used(ticket, project, not a_session, session, malformed or project == "studio" and not session)
    if used < cap or only_ends_the_work(payload, ticket, project):
        return 0
    fact = "C14 budget (P4): ticket %s has used %d tool calls (cap %d)" % (ticket, used, cap)
    # The message shows the two commands as they have to be typed where this call was made.
    go = "" if is_tool(str(payload.get("cwd")), os.path.join("tools", "ticket.py"), "ticket.py") else (
        'cd "%s"%s ' % (STUDIO_HOME, ";" if payload.get("tool_name") == "PowerShell" else " &&"))
    typed = {"go": go, "game": as_typed(studio, project), "ticket": ticket, "fact": fact}
    msg = ("%(fact)s. Stop here. Two commands still work, with nothing else in the call: `%(go)spython tools/worktree.py save "
           "--project-dir %(game)s %(ticket)s -m \"<what is done and what is not>\"` keeps what is good, and `%(go)spython "
           "tools/ticket.py move --project-dir %(game)s %(ticket)s blocked` hands the ticket back. Then report status, and ask the "
           "human to split the ticket or raise budgets.tool_calls_per_ticket in studio.json. What you still do counts too, so the "
           "new number has to be well above this one." % typed)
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
        data.update((k, v) for k, v in (("since", since), ("agent_id", who.agent_id), ("agent_type", who.agent_type)) if v)
        # What was counted without knowing the game is not kept: no new game would ever take it back.
        first = project != "studio" and cap not in stopped_at and first_to_say_so(project, ticket, cap)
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
