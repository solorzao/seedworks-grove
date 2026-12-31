"""SessionStart and UserPromptSubmit hook: tells Claude what it would otherwise have to look up, or forget to.

- When a session begins: where it runs, and whether .NET and Godot are there. Several texts of the studio depend on the
  answers, and a command that looks at a variable of the environment makes Claude Code ask the person first. And when it
  works in a second folder of Claude Code's: no game that is made there arrives in the studio (C12).
- With each message of the person's: what they have decided and no commit holds yet. A click on the dashboard writes a
  decision down, but it commits nothing and tells no conversation.
- In a conversation that runs the studio by itself (tools/running.py) the first one says so: after a compaction it knows nothing of
  that. The second one notes whether the person has typed the message themselves. And it says what a run needs from its window. Every other
  conversation hears that a run is on.

Principle: P3 Enforce, don't ask. What a hook of these two events prints, Claude reads.
Never stops a session or a message: exit 0 always.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
# Decisions; characters of one that is cut; characters of all. A note at a gate can have 5,000 (dashboard/server.py), and
# Claude Code keeps 10,000 of what such a hook prints. So the newest one comes whole, and every other one while there is room.
SHOWN, SHORT, ROOM = 8, 400, 8600
DO_NOT_WAIT = ("auto", "bypassPermissions", "dontAsk")  # the modes of Claude Code that ask nothing in the window
CUT = " ... (cut here; the whole of it stands in log/events.jsonl)"


def runs_the_studio(session):
    import running
    if running.mine(who=session):
        yield ("This conversation runs the studio by itself. Before anything else read .claude/skills/run-studio/SKILL.md again. Then start "
               "`python tools/whats_next.py --bell` in the background (run_in_background) unless one waits already, and go on with "
               "what `python tools/whats_next.py` names.")


def prompted(asked):
    """What Claude Code sends by itself, such as <task-notification>, and the messages of other sessions begin with <. An empty message
    is no word of the person's either. What it sends at a set time looks typed, so that is noted (running.came_by_itself)."""
    import running
    prompt = asked.get("prompt") if isinstance(asked.get("prompt"), str) else ""
    typed = bool(prompt.strip()) and not prompt.lstrip().startswith("<") and not running.came_by_itself(prompt)
    running.prompted(asked.get("session_id"), typed)
    if typed and running.status()["state"] in ("working", "resting", "asking") and not running.mine(who=asked.get("session_id")):
        yield ("Another conversation runs the studio by itself just now. Do here what the person asks for, and nothing else of the studio's work. "
               "Before you start an agent or change a file of a game, see who is at work on it: python tools/whats_next.py. "
               "Two at once would write over each other.")
    mode = asked.get("permission_mode")
    if re.match(r"\s*/run-studio(?![\w-])", prompt) and isinstance(mode, str) and mode not in DO_NOT_WAIT:
        yield ("Say this to the person before anything else: this window is in the mode `%s`, in which Claude Code asks here before many "
               "commands and waits for the answer, so the studio would soon stand still. Switch it to the mode `auto` first: in a terminal with "
               "Shift+Tab, in the app beside the box for the message." % mode)


def facts(cwd):
    import factory_common
    second = factory_common.second_folder(cwd)
    if second:
        yield "Say this to the person before anything else: %s." % second
    cloud = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
    yield ("This session runs in the cloud (CLAUDE_CODE_REMOTE is true): there is no screen, the person cannot open a file "
           "here, and what is not pushed is lost with this computer." if cloud else
           "This session does not run in the cloud (CLAUDE_CODE_REMOTE is not set): it is a computer the person has at hand.")
    godot = factory_common.godot_bin()
    if godot and os.path.isfile(godot):
        yield "Godot is %s." % godot
    else:
        yield "Godot is %s, so no check can start a game in it. `python tools/setup_computer.py` says how to get it." % (
            "not at %s" % godot if godot else "not here")
    if (Path(factory_common.studio_root()) / ".git" / "shallow").is_file():
        yield ("Git has only the newest part of the history here, so it does not find why an older ticket is blocked. `python tools/carry.py "
               "fetch` brings the rest, and what was pushed meanwhile.")
    if not shutil.which("dotnet"):
        yield "There is no `dotnet` here, so no game can be built or tested. `python tools/setup_computer.py` says how to get it."


def decided():
    import factory_common
    import studio_view
    new = studio_view.not_committed(factory_common.log_files()[0])
    if new:
        yield "The person has decided or said this, on the dashboard or in a conversation, and no commit holds it yet:"
        room, lines = ROOM, []
        for left, (when, game, _, what) in reversed(list(enumerate(new[-SHOWN:]))):  # the newest first; left: so many are to come
            most = room - SHORT * left
            what = what if len(what) <= most else what[:most - len(CUT)] + CUT
            room -= len(what)
            lines.insert(0, "- %s, %s UTC: %s" % (game, when[:16].replace("T", " "), what))
        yield from lines
        if len(new) > SHOWN:
            yield "- and %d older ones" % (len(new) - SHOWN)
        yield ("Before anything else commit log/events.jsonl together with exactly the files that were decided on (`git status --short` "
               "shows them). Words in brackets are the person's own, and are meant for you too.")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        asked = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace"))  # as text, Windows would read it in its own code page
        told = (prompted(asked), decided()) if asked.get("hook_event_name") == "UserPromptSubmit" else (
            # An agent whose own window was compacted comes here too, with the conversation's id
            () if asked.get("agent_id") else runs_the_studio(asked.get("session_id")), facts(asked.get("cwd")))
    except Exception:
        told = ()
    for lines in told:  # when one of them fails, the other still speaks
        try:
            for line in lines:
                print(line)
        except Exception:
            pass
    sys.exit(0)
