"""SessionStart hook: tells Claude where this session runs, and whether .NET and Godot are there.

Principle: P3 Enforce, don't ask. Several texts of the studio depend on the answers, and a command that looks at a
variable of the environment makes Claude Code ask the person first. What a hook of this event prints, Claude reads.
Never stops a session: exit 0 always.
"""
import os
import shutil
import sys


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


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print("\n".join(facts()))
    except Exception:
        pass
    sys.exit(0)
