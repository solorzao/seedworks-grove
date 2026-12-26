# Seedworks Grove: plan for the first Pong slice

Status: approved by the owner on 2026-12-24, with the `.csproj` exception below. It follows the approved one-page design and does not replace it.
Written without Godot at hand: every line marked **(try)** is a claim to confirm by running it.

Copy source: Seedworks Studio `main` at `a06a65b` (2026-12-24). It contains all of
`claude/verify-template-83a9aa`, so the three fixes of that day need no separate copying.
Baseline on Linux, Python 3.13: 1,869 tests run, 0 failed, 45 skipped.

## Done when

1. The owner has played Pong in a window.
2. C7, C8 and C9 pass, and C8 with `--godot` really started Godot 4.8.0.
3. Each deliberate break in step 6 is caught by the check named beside it.

## What the template looks like

| Path | From | What changes |
|------|------|--------------|
| `Assets/Sim/` | copied | no code change; the Unity `.meta` and `.asmdef` files stay behind |
| `SimTests/` | copied | target becomes .NET 10 |
| `tests/tapes/sample.json`, `tests/expected.json` | copied | unchanged: the same final state is the proof that nothing moved |
| `Assets/Game/` | rewritten for Godot | start, fixed 60 steps, keys, drawing, boot test |
| `project.godot`, `Assets/Scenes/Boot.tscn` | written by Godot | made by a setup script run without a window |
| game `.csproj` | see "One gap" | names Godot 4.8.0 and leaves `SimTests/` out |

Keeping the name `Assets/` means the copied tools and tests that use `Assets/Sim` and
`Assets/StreamingAssets/tuning.json` still work as they are.

## Steps

**1. Repository.** Make `seedworks-grove` with branch `main`. Commit the design, this plan and
`docs/engine-seams.md` naming `a06a65b`. Text files are UTF-8 with LF.

**2. The game without Godot.** Copy the simulation, `SimTests`, the tape and its expected result.
Copy `tools/checks.py` and what it imports. Done when C7, C8 and C9 pass without Godot.

**3. Crash test, before building on Godot.** Needs the owner's yes to the 101 MB download. On the
Windows PC, run 30 imports and 30 builds without a window and count the crashes. No crash: go on.
Any crash: show the owner the numbers and choose between retrying, 4.7.2, or waiting for a fix.

**4. The Godot layer.** Small files, each with one job:
- `Boot`: builds everything in code from an almost empty scene.
- `SimRunner`: 60 steps per second, at most 8 per drawn frame, and records the tape.
- `InputSource`: W/S and the arrow keys become commands. No other file reads a key.
- `PongView`: draws the field, paddles, ball and score. It only reads the game.

The debug overlay, bug reporter and tuning loader come in the next step of the project, not here.

**5. `--godot` for C8.** Copy the game to a new folder without `.godot/`, import, build, then
start it with the boot test. `GODOT_BIN` says where Godot is. It passes only if all of these hold:
- Godot ended by itself within the time limit;
- a results file exists that carries this run's own random code, so an old file cannot count;
- at least one test ran, and every test passed;
- the output holds no error line, whatever the exit code says.

The boot test itself checks that the game ticks, never faster than 60 per second, and that its
state is valid. No Godot on the machine reads INCOMPLETE, never PASS.

**6. Break it on purpose.** One at a time, each on a throwaway copy:

| Break | Must be caught by |
|-------|-------------------|
| A Godot call inside `Assets/Sim` | C7 |
| A changed ball speed | C9 |
| A simulation that uses the clock | C7 |
| A compile error in `Assets/Game` | C8 `--godot` |
| Boot scene missing | C8 `--godot` |
| The game never ticks | C8 `--godot` |
| The game hangs | C8 `--godot`, by its time limit |
| An error logged while the tests pass | C8 `--godot` |
| Zero boot tests | C8 `--godot` |
| An old results file left in place | C8 `--godot` |

**7. The owner plays it.** Then a longer run of Pong, because of the open memory-fault report.

Steps 2 and 4 can be written side by side. Step 3 decides whether 5 to 7 go ahead on 4.8.0.

## One gap in "only Godot writes its own files"

Godot makes the game's `.csproj` only when someone creates a first C# script in the editor. We
found no windowless command for it. Decided: treat `.csproj` as a .NET build file, like
`SimTests.csproj`. It is written once in the template, and the copied hook already stops the
builder from editing any `.csproj`. Scenes, resources, import settings, ids and `project.godot`
stay Godot's alone.

## To confirm by running (try)

- The setup script can write `project.godot` and `Boot.tscn` without a window.
- The game's `.csproj` really leaves `SimTests/` out; otherwise it is compiled into the game.
- Which exit code Godot gives after a failed script, import or build.
- Whether `.uid` files belong in git.

## Not in this slice

Tickets, event log, agents, gates, worktrees, requests, experiments, game map, dashboard, export.
The hook for Godot's file types comes with the hooks, in the next piece. Until then the rule about
Godot's own files is only a written rule, not an enforced one.

## What came of it (2026-12-25)

Built and checked on a Linux machine in the cloud, because the owner asked for as little work on their
side as possible. The text above is the plan as approved; this is what differs.

| Step | Result |
|------|--------|
| 1, 2, 4, 5 | Done. C7, C8 with `--godot` and C9 pass on Godot 4.8.0. |
| 3, crash test | Done on Linux, not yet on Windows. The checks now avoid the reported crash (`docs/engine-seams.md`, fault 1). |
| 6, breaks | All ten are caught by the check named beside them, and so are eight more. They are in `tests/test_godot.py`. |
| 7, long run | Done, and it found a second fault of Godot that Pong does not touch (`docs/engine-seams.md`, fault 2). |
| 7, the owner plays | Open. |

The four claims marked (try):

- A setup script can write `project.godot` and `Boot.tscn` without a window: yes. It became a tool of
  the studio, `tools/godot_run.py setup`, and not a part of the game.
- `Game.csproj` leaves `SimTests/` out: yes, with one line for it. Without that line it does not.
- Exit codes: a failed build gives 1. A failed script or a scene without its script can give 0, so
  the checks read what Godot prints.
- `.uid` files belong in git: yes.

One change to step 5: `dotnet` builds the game, not Godot, because only `dotnet` says what is wrong.
