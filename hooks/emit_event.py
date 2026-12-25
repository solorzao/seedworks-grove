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
`asker`; of a session with STUDIO_TICKET see `game_of`). data.agent_id and data.agent_type tell the
agents apart; the conversation has neither.

A command is kept to 120 characters. What is cut out of it: the value behind a name such as DB_PASSWORD
or API_TOKEN, however it is set in Bash, PowerShell or cmd; what stands behind such an option; who signs
in with curl or in an address; and the tokens that are known by how they begin (SECRET has the list).
What stays: a password behind a short option or none (-p x, -px, /p x), and one behind a name that does
not say so (KEY=x). The trace stays on this machine; nothing of a command goes to the log that is kept
in git.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

COMMAND_SHOWN = 120  # characters
COMMAND_READ = 2000  # characters that are looked through for secrets, so that a long command costs no time
BATCH_READ = 4 * 1024 * 1024  # bytes at the end of the trace in which the lines of a batch are looked for: some 10,000 calls

# What is cut out. Each line of SECRET is one place where a secret is typed: what stands in front of it is kept, and it
# becomes ***. _NAME: the words that say so. _VALUE: the secret with its quotes, and with the blanks inside of them, also
# when these quotes stand in quotes themselves: \" for Bash, `" or "" for PowerShell. \1 and \2: see without_secrets.
_NAME = r"""(?: token | secret | passwor[dt] | passwd | passphrase | pwd | credential (?!s?\.helper) | \b p(?:ass|w) \b
                | (?: db | ssh | store | key | user | root | admin ) pass \b
                | (?: api | access | account | private | encryption | shared | signing ) [_-]? key | [_-] (?: key | auth | pass | pat | pw ) \b )"""
_QUOTES = r"""["'\]\\`\1\2]*"""  # what may stand between a name and its = or :
_QUOTED = r"""(?> ' [^'\1]+ ['\1]? | " (?: [^"\\`\2] | [\\`][\s\S] | "" )+ ["\2]? )"""
_BARE = r"""(?: [^\s"'&;|<>\\(),\]}\1\2] | \\[\s\S] | (?<!["'\1\2]) [,)\]}] | \$?\( (?: [^()] | \([^()]*\) ){0,200} \)? )"""
_VALUE = r"""(?> \\" (?:(?!\\")[\s\S])+ (?:\\")? | `" (?:(?!`")[\s\S])+ (?:`")? | "" (?=[^\s"]) (?:(?!"")[\s\S])+ (?:"")?
                 | (?: %s | %s )+ )""" % (_QUOTED, _BARE)
SECRET = r"""
    ( (?: authorization | cookie ) %(quotes)s \s* (?: : | =(?!=) ) \s* (?: [\\`]? ["'] )? ) (?: [^"'\\`\r\n\1\2] | \\[^"'] )+  # to the end of the line
  | ( %(name)s [\w.-]{0,40} (?<!file)(?<!path) %(quotes)s \s* (?: :{1,2}=? | =(?!=) ) \s* ) (?! ConvertTo-SecureString ) %(value)s  # DB_PASSWORD=x, "password": "x"
  | ( (?<![\w-]) --? [\w-]{0,40} %(name)s [\w-]{0,40} (?<!file)(?<!path)(?<!stdin) \s+ (?: <<< \s* | (?! [-<>|&;] ) ) ) %(value)s  # --password x, -Token x
  | ( %(name)s [\w.-]{0,40} ["'\1\2] \s* , \s* ) %(quoted)s  # SetEnvironmentVariable("API_TOKEN", "x")
  | ( \b (?: setx | setenv | (?: git | npm | pnpm | yarn | nuget | aws | gcloud ) \s+ config (?:ure)? | user-secrets ) \b (?: \s+ (?: set | [-/]{1,2}\w+ ) ){0,4} \s+
      (?: ["']? [^\s"'=\1\2]{0,80} %(name)s | (?<= user-secrets\ set\ ) ) [^\s=]{0,80} \s+ (?! [-/=|&;<>] ) ) %(value)s  # setx API_TOKEN x
  | ( (?<!\$) \b env: \w{0,40} %(name)s \w{0,40} ["'\1\2]? \s+ (?: -Value \s+ )? (?! [-=|&;<>)] ) ) %(value)s  # Set-Item Env:API_TOKEN x
  | ( \b ConvertTo-SecureString \s+ (?: -\w+ \s+ ){0,4} (?! [-|] ) ) %(value)s
  | ( ) (?: ' [^'\1]{1,200} ['\1] | " [^"\2]{1,200} ["\2] ) (?= \s* \| \s* ConvertTo-SecureString )
  | ( \b (?: echo | printf | Write-Output ) \s+ (?: -\w+ \s+ )? ) %(value)s
      (?= \s* \| [^;&\r\n]{0,200}? (?: --password-stdin | --with-token | \b sudo \s+ -S | ConvertTo-SecureString ) )  # echo x | docker login --password-stdin
  | ( \b secret \s+ set \s [^;|&\r\n]{0,200}? \s (?: --body | --value | -b ) [\s=]+ ) %(value)s  # gh secret set API_TOKEN --body x
  | ( \b bearer \s+ ) %(value)s
  | ( (?<!\S) (?: --cookie | -b (?= \s+ ["']? [^\s="'/]+ = ) ) [\s=]+ ) %(value)s  # curl -b sid=x
  | ( (?<!\S) (?: (?: --user | (?-i: -[a-zA-Z]{0,8}u ) ) [\s=]+ | (?-i: -u (?! ri|pd|se|ns ) ) ) (?= ["']? [^\s:"'/]+ : [^\s/"'] ) (?! \d+:\d+\b ) ) %(value)s  # -u me:x
  | ( :// ) [^/?\#\s"'\1\2]+ (?=@)  # https://me:x@host
  | ( [?&] (?: key | sig | signature | auth | pass ) = ) [^&\#\s"'\1\2]+  # https://host/?key=x
  | ( < [\w:.-]{0,40} %(name)s [\w:.-]{0,40} > ) [^<]+  # <password>x</password>
  | ( %(name)s ["'\1\2] \s+ value \s* = \s* ) %(value)s  # <add key="ClearTextPassword" value="x" />
  | ( -----BEGIN [ A-Z]{0,30} PRIVATE\ KEY----- ) [\s\S]+? (?= -----END | \Z )
  | ( ) \b (?: gh[pousr]_ | github_pat_ | glpat- | xox[abeoprs]- | sk- | sk_live_ | dckr_pat_ | pypi- | hf_ | npm_ (?=[a-z\d]{30}) | AKIA | AIza
      | eyJ (?=[\w-]+\.[\w-]+\.) ) [\w.-]{10,}  # known by how they begin
""" % {"name": _NAME, "quotes": _QUOTES, "quoted": _QUOTED, "value": _VALUE}
IN_QUOTES = r"""\\[\s\S] | ' [^']* ' | " (?: [^"\\`] | [\\`][\s\S] )* " """


def _closed(found):
    """A piece in quotes, with another sign in the place of the last one when the end of a word is behind it."""
    piece, behind = found.group(), found.string[found.end():][:1]
    return piece[:-1] + {"'": "\1", '"': "\2"}[piece[-1]] if piece[0] in "'\"" and behind in " \t\r\n;|&<>,)]}" else piece


def without_secrets(command):
    """The first COMMAND_SHOWN characters of a command, with *** in place of a password, a key or a token.

    In `rg 'token:' Assets` the quote behind the colon closes one that was opened before, and nothing begins with it. So
    SECRET is shown other signs for such quotes, and the name of the file stays.
    """
    text = re.sub(IN_QUOTES, _closed, command[:COMMAND_READ], flags=re.VERBOSE)
    # Python needs 8 ms to read SECRET, so it does that here and not at every start.
    text = re.sub(SECRET, lambda found: found.group(found.lastindex) + "***", text, flags=re.IGNORECASE | re.VERBOSE)
    return text.replace("\1", "'").replace("\2", '"')[:COMMAND_SHOWN]


def whole(text):
    """text with a ? for every half character, as a text has it that was cut: no file can hold one."""
    return str(text).encode("utf-8", "replace").decode("utf-8")


def with_writes(call):
    """The call with the files that its command has written, for `asker`: an agent keeps the ticket in whose copy it first
    wrote something. Only hooks/shell_guard.py can read that out of a command, and this hook goes on without it."""
    try:
        from shell_guard import told
        return told(call)
    except BaseException:
        return call


def game_of(fc, payload, who):
    """The game that the line of a call names: who.project, but for a session with STUDIO_TICKET.

    Such a session says which ticket it works on and not in which game, and every game has a T-0001. So it keeps its game as
    an agent keeps its ticket: from the first call that has done something for the ticket, written down under the session's
    id. Before that only the folder it runs in can say it, else it is "studio". A look at a file of another game names that
    game, but the call goes on nobody else's budget (C14).
    """
    ticket = (os.environ.get("STUDIO_TICKET") or "").strip().upper()
    if who.ticket != ticket or (os.environ.get("STUDIO_PROJECT") or "").strip() or not who.session_id:
        return who.project
    session = {"agent_id": who.session_id, "cwd": payload.get("cwd")}
    tool_input = payload.get("tool_input") or {}
    names = " ".join(str(tool_input.get(key)) for key in ("file_path", "notebook_path", "command")).upper()
    if set(re.findall(r"T-[0-9]{4,}", names)) == {ticket}:  # what is done for another ticket must not take its place
        fc.asker(dict(payload, **session))
    return fc.asker(session).project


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
        fc.emit(type, summary, project=whole(game_of(fc, call, who)), actor=who.role, ticket=who.ticket, data=dict(data, **more))

    def tool_used(call, failed):
        tool, tool_input = call.get("tool_name", "?"), call.get("tool_input") or {}
        target = whole(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        more = {"tool_name": tool}
        if target:
            more["file_path"] = target
        if tool in ("Bash", "PowerShell") and tool_input.get("command"):
            more["command"] = without_secrets(whole(tool_input["command"]))
        if failed:
            more["failed"] = True
        if call.get("tool_use_id"):
            more["tool_use_id"] = call["tool_use_id"]
        tell("tool.used", tool + (" " + Path(target).name if target else ""), with_writes(call) if tool_input.get("command") else call, **more)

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
    elif event_name == "PostToolBatch":
        for call in without_a_line(fc, payload["tool_calls"]):
            said = call.get("tool_response")
            if not (isinstance(said, str) and said.startswith("PreToolUse:") and "BLOCKED [C14]" in said):
                tool_used(dict(payload, **call), True)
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


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)
