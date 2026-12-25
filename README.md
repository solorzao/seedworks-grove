# Seedworks Grove

A studio of Claude Code agents that builds small Godot games in C#, for the desktop.
It is the sibling of Seedworks Studio, which does the same with Unity.

**Where it stands.** The first piece is here: a thin Pong that runs in Godot 4.8.0, and the checks
that prove it (`docs/plans/2026-12-24-pong-slice-plan.md`). Tickets, agents, gates and the
dashboard are not here yet.

## What you need

- The .NET 10 SDK
- Godot 4.8.0, the **.NET** build, and `GODOT_BIN` set to its path. On Windows that is the file
  whose name ends in `_console.exe`.
- Python 3

## Play

```
python tools/godot_run.py play templates/godot-game
```

W and S or the arrow keys move the left paddle. Close the window when you are done.

## Check

```
python tools/checks.py templates/godot-game --godot      # C7, C8 and C9; starts the game in Godot
python tools/godot_run.py crashes templates/godot-game   # counts Godot's own crashes; about 10 minutes
python -m unittest discover -s tests                     # the tests of the tools
```

Without .NET, or with `--godot` and no `GODOT_BIN`, the checks say INCOMPLETE, never PASS.

`PRINCIPLES.md` says what the studio holds to. `docs/engine-seams.md` says what was copied from
Seedworks Studio, what differs, and which faults of Godot 4.8.0 we stay clear of.
