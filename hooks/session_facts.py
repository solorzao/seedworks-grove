"""SessionStart and UserPromptSubmit hook: tells Claude what it would otherwise have to look up, or forget to.

- When a session begins: where it runs, and whether .NET and Godot are there. Several texts of the studio depend on the
  answers, and a command that looks at a variable of the environment makes Claude Code ask the person first.
- With each message of the person's: what they have decided and no commit holds yet. A click on the dashboard writes a
  decision down, but it commits nothing and tells no conversation.

Principle: P3 Enforce, don't ask. What a hook of these two events prints, Claude reads.
Never stops a session or a message: exit 0 always.
"""
import json
import os
import shutil
import sys
from pathlib import Path

SHOWN, LONGEST = 8, 600  # decisions, and characters of one: a note can be long


def facts():
    cloud = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
    yield ("This session runs in the cloud (CLAUDE_CODE_REMOTE is true): there is no screen, the person cannot open a file "
           "here, and what is not pushed is lost with this computer." if cloud else
           "This session does not run in the cloud (CLAUDE_CODE_REMOTE is not set): it is a computer the person has at hand.")
    godot = os.environ.get("GODOT_BIN")
    yield ("GODOT_BIN is not set, so no check can start a game in Godot. README.md says how to set it." if not godot else
           "GODOT_BIN is %s%s." % (godot, "" if os.path.isfile(godot) else ", and there is no such file. README.md says how to set it"))
    if not shutil.which("dotnet"):
        yield "There is no `dotnet` here, so no game can be built or tested. README.md says how to get it."


def decided():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import factory_common
    import studio_view
    new = studio_view.not_committed(factory_common.log_files()[0])
    if new:
        yield "The person has decided this, on the dashboard or in a conversation, and no commit holds it yet:"
        for when, game, _, what in new[-SHOWN:]:
            yield "- %s, %s UTC: %s" % (game, when[:16].replace("T", " "), what if len(what) <= LONGEST else what[:LONGEST] + " ...")
        if len(new) > SHOWN:
            yield "- and %d older ones" % (len(new) - SHOWN)
        yield ("Before anything else commit log/events.jsonl together with exactly the files that were decided on (`git status --short` "
               "shows them). Words in brackets are the person's own, and are meant for you too.")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        asked = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace"))  # as text, Windows would read it in its own code page
        for line in decided() if asked.get("hook_event_name") == "UserPromptSubmit" else facts():
            print(line)
    except Exception:
        pass
    sys.exit(0)
