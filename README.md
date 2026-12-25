# Seedworks Grove

A studio of Claude Code agents that builds small Godot games in C#, for the desktop.
It is the sibling of Seedworks Studio, which does the same with Unity.

**Where it stands.** This is the first part of the first piece, a thin Pong
(`docs/plans/2026-12-24-pong-slice-plan.md`). The rules of the game are here and are tested without
Godot. There is no Godot project yet, so there is nothing to play.

```
python tools/checks.py templates/godot-game     # C7, C8 and C9; needs the .NET 10 SDK
python -m unittest discover -s tests            # the tests of the tools
```

Without .NET the checks say INCOMPLETE, never PASS.

`PRINCIPLES.md` says what the studio holds to. `docs/engine-seams.md` says what was copied from
Seedworks Studio and what differs.
