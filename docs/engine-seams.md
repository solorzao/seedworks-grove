# Engine seams

Where Seedworks Grove (Godot) and Seedworks Studio (Unity) meet and part.
Update this file whenever something is copied over or made different.

Copied from Seedworks Studio `main`, commit `a06a65b37d41c066fded8ea4a228e30cf46711e8` (2026-12-24).

## Copied without a change

- `PRINCIPLES.md`
- `tools/`: `experiment_schema.py`, `map_schema.py`, `records.py`, `request_schema.py`. `checks.py`
  imports them.
- `templates/docs/`: the blank documents of a new game.
- `tests/`: `test_d_fallback_append.py`, `test_k_experiment_schema.py`
- The sample tape and its expected result. The same final state is the proof that the rules did not change.

## Copied and changed

| File | What differs |
|------|--------------|
| `templates/godot-game/Assets/Sim`, `SimTests` | Comments that named Unity; `SimTests` targets .NET 10, not 8. No rule of the game changed. The Unity `.meta` and `.asmdef` files stayed behind. |
| `tools/checks.py` | C7 forbids `Godot` in the simulation instead of `UnityEngine`. `--godot` takes the place of `--unity`. The lint for the names of Unity's test types is gone. C25, C27 and C28 run only when named, until their tools are here. |
| `tools/game_schema.py` | The engine is `godot`, and `godot_version` must be exact, such as `4.8.0`. The Unity version and render pipeline are gone. |
| `tests/test_c_checks.py` | Follows those changes. |
| `tools/ticket.py`, `tools/catalog_schema.py` | The kind of check called `unity-test` is `godot-test` here. |
| `tools/factory_common.py`, `tools/studio_events.py`, `tests/test_b_events.py` | Two log files, of which one is kept in git, read as one in the order of time. `asker` tells a hook which agent makes a call; `--as` tells a tool. `guards_seen` says whether the hooks run in this session. |
| `hooks/protect_tests.py` | Godot's own files instead of Unity's. The builder may be an ordinary agent, and then writes only in the copy of its ticket. Nobody edits the event log. `StudioPlay` is gone: those files lie in `.studio/play/`. |
| `tests/studio_case.py`, `tests/test_a_tickets.py` | The first parts of `test_a_factory.py`: the small studio that tests work in, and the tests of tickets. |

The simulation is held to C# 9, as in Seedworks Studio. Godot allows newer C#, but the lint in C7
was written and tested for C# 9.

## Written anew for Godot

| Here | In Seedworks Studio | What differs |
|------|---------------------|--------------|
| `Assets/Game/`: `Boot`, `SimRunner`, `InputSource`, `PongView` | `Bootstrap` and the other three | The same four jobs. The debug overlay, bug reporter and tuning loader are not here yet. |
| `Assets/Tests/BootTest.cs` | `BootPlayModeTests.cs` | Godot has no test runner of its own. This is a small program that Godot runs with `--script`. It starts the game from outside, so the game holds no switch for tests. |
| `Game.csproj` | none; Unity makes its own | Written once by hand, treated as a .NET build file (Oliver, 2026-12-24). It leaves `SimTests/` out; without that line the test program is compiled into the game. |
| `tools/godot_run.py` | part of `checks.py` | Every start of Godot goes through here: the time limit, reading what it printed, `setup`, `play`, `crashes`. |
| `tools/godot_setup.gd` | `Assets/Editor/StudioSetup.cs` | Lets Godot write `project.godot` and the boot scene. GDScript, because C# has to be built first and the build needs `project.godot`. |
| `tools/godot_long_run.cs` | none | Plays the game while .NET cleans up its memory without pause. Used by `crashes`. |
| `tools/project_facts.py` | the same name | Compares only the version of Godot, in the three places that name it. |
| `SimTests/.gdignore`, `tests/.gdignore` | none | Empty files. They keep Godot out of the folders that are not the game. |

## How Godot behaves (4.8.0, seen on Linux)

- The release is called `4.8-stable`, NuGet calls it `4.8.0`, and `--version` prints `4.8.stable.mono…`.
- **The exit code proves little.** It is 0 when every frame throws an exception, when a scene was
  saved without its script, and when a build found nothing to build. A healthy run without a window
  prints nothing on the error stream, so any line there counts as a failure.
- `godot --build-solutions` says that a build failed but not why. `dotnet build` says why.
- With the boot scene missing, `--build-solutions` crashed 6 times out of 6. We do not use it.
- Godot gives every script a `.cs.uid` file. They belong in git.
- Opening the project in the editor and closing it changes no file that is in git.
- The first frame can be long: up to 8 steps of the simulation run in it.

## Faults of Godot 4.8.0 and how we stay clear of them

Moving to another version means: change it in `studio.json` and in the three places that C7
compares, run every check, and run `python tools/godot_run.py crashes templates/godot-game`.

`crashes` starts Godot 30 times in each of four ways. On Linux, on 2026-12-25, all 120 starts were
sound. On Windows it has not been run yet, and both open reports below name Windows 11.

**1. The editor mode can crash on Windows when it finds a C# project**
([126525](https://github.com/godotengine/godot/issues/126525), open). An import uses the editor mode.
The checks put `Game.csproj` aside while they import, and build with `dotnet`. Nothing is lost by
that: a test picture was imported and every script got its id. On Linux we never saw this crash.
What is left: opening the editor on Windows, which a person may do and the studio never does.

**2. A game that makes Godot names while it runs can crash or freeze**
(fits [124016](https://github.com/godotengine/godot/issues/124016), open). "Names" are `StringName`
and `NodePath`. C# makes one without saying so whenever a text is given where Godot wants a name,
such as `Input.IsActionPressed("jump")` or `GetNode("a/b")`.

| 12 runs of 8 seconds each, .NET made to clean up its memory all the time | Froze |
|---|---|
| Pong as it is | 0 |
| Pong that also makes 60 names in every frame | 8 |

A debugger on two frozen runs showed the same picture. .NET's clean-up thread had crashed inside
Godot while it held a lock, by all signs the one on Godot's table of names. Godot's crash handler
then waited for that same lock, and so did the game. So this crash looks like a freeze, and only a
time limit catches it. `crashes` can see this fault: a copy of Pong with the names froze in 2 of 6
of its long runs.

In ordinary running .NET cleans up rarely, and we never saw the fault: not in 10 hours of play with
the names, and not in 150 hours of play without them. So it would be rare, and very hard to find.
Pong makes no names while it runs. Every later game should keep its names in `static readonly`
fields. Nothing enforces that yet (see below).

## Not here yet

- The hook that keeps everyone but Godot from writing Godot's own files. Until it is here, that is
  a written rule and nothing enforces it.
- A check that `Assets/Game` makes no Godot names while the game runs (fault 2).
- A run on Windows. Everything above was seen on Linux only.
- The approved one-page design. It is on Oliver's PC and has to be added from there.
