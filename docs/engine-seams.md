# Engine seams

Where Seedworks Grove (Godot) and Seedworks Studio (Unity) meet and part.
Update this file whenever something is copied over or made different.

Copied from Seedworks Studio `main`, commit `a06a65b37d41c066fded8ea4a228e30cf46711e8` (2026-12-24).

## Copied without a change

- `PRINCIPLES.md`
- `templates/docs/`, the blank documents of a new game: `direction.md`, `kill-criteria.md`
- `templates/godot-game/`: the sample tape `tests/tapes/sample.json` with its result `tests/expected.json`, and the
  rules `Assets/Sim/Command.cs`, `Assets/Sim/GameFactory.cs`, `Assets/Sim/ISimulation.cs`,
  `Assets/Sim/Rng.cs`, `Assets/Sim/StateWriter.cs`, `Assets/Sim/Tape.cs`, `Assets/Sim/Tuning.cs`,
  `Assets/Sim/World.cs`, but for a comment in `GameFactory.cs` and one in `Rng.cs` that named
  Unity. The same final state is the proof that the rules did not change.
- `tests/`: `test_d_fallback_append.py`, `test_m_ready_and_runs.py`

## Copied and changed

| File | What differs |
|------|--------------|
| `templates/docs/concept.md` | When the person would stop may stand in one line under Scope; Studio sends them to `kill-criteria.md`. |
| `templates/docs/design.md` | It has a heading for the story of a game that tells one. |
| `templates/docs/ticket.md` | It says how much one ticket holds, for `tools/ticket.py` lets none go on that promises too much (C1): a game grows by small pieces here, and the person plays it after each. |
| `templates/docs/spec.md`, `tools/records.py` | The one picture that everything in a story leads to has a line of its own, and `records.great_moment` reads it. |
| `templates/godot-game/Assets/Sim/Pong/PongGame.cs` | Its numbers stand in one list, each with its limits and with what it does in words for the person, who moves them while they play (`Assets/Sim/Numbers.cs`). The rules are the same: so is the final state. |
| `templates/godot-game/SimTests` | It targets .NET 10, not 8, and on Windows writes UTF-8. The Unity `.meta` and `.asmdef` files stayed behind. What holds for every game lies in `EveryGame.cs`, apart from the game's own tests. |
| `templates/godot-game/README.md`, `.gitignore` | Commands, folders and rules are Godot's. What F9 saves stays out of git: no ticket gets a copy while something in the game is not committed, and the log in it can name folders of the person's computer. |
| `tools/checks.py` | C7 forbids `Godot` in the simulation instead of `UnityEngine`. `--godot` takes the place of `--unity` and does more, see `tools/godot_run.py` and `tools/godot_names.py` below. The lint for the names of Unity's test types is gone. |
| `studio.json`, `tools/game_schema.py`, `tools/project_facts.py` | The engine is `godot`, and `godot_version` must be exact, such as `4.8.0`. The fact on which techniques depend is the renderer, not Unity's render pipeline. C7 compares title, version and renderer with what stands in Godot's own files. There is no list of packages: Godot has none. |
| `tools/ticket.py`, `tools/catalog_schema.py`, `tools/request.py` | The kind of check called `unity-test` is `godot-test` here. What can change under a draft request is the renderer or the version of Godot, not a package. A request needs an outcome that a test can see before the person can say yes to it, and every technique of the catalog names one, whatever it costs. In Studio only a technique with a cost needs more than the person's own look, and a measured number is enough. |
| `tools/ticket.py` | C1 is asked for every stage but `backlog` and `blocked`, not only on the way to `ready`. The builder moves a ticket to `building`, `review` and `blocked` only. The tool works in the game itself, never in a ticket's copy. The person can give a ticket up, and from then on the map no longer counts it as open work. |
| `tools/request.py`, `tools/experiment.py`, `tools/game_map.py` | They refuse a decision that is not the person's own, whoever asks. In Studio they refuse only the builder. |
| `tools/request.py`, `tools/request_schema.py` | An approval keeps the digest of what was approved. Without it, or when the request was changed afterwards, C25 reports the request and no tickets are made. `check R-0001 --fingerprint` prints what `approve --expect` is held to, so that a yes counts for what was shown. |
| `tools/game_map.py`, `tools/map_schema.py` | A request or a ticket that nobody can read is named wherever the map is shown, and no part is marked done until it can be read. In a ticket's copy nothing is marked. |
| `tools/experiment.py`, `tools/experiment_schema.py` | A game's numbers are in `Assets/tuning.json`. A variant to play lies in `.studio/play/`, and the tool prints the line that plays it. When a ticket takes a number out of the game, `apply` takes it out of the last pick too. `abandon` gives the experiment's ticket up. |
| `tools/new_game.py` | A game lies in `games/<slug>/` and belongs to the studio's own repository. In the cloud the hooks run only in a session with one repository, so a game with a repository of its own would be built without guards. `--dest` still puts one elsewhere, where it needs a repository of its own. Godot writes the title at the end; without Godot the game is made all the same, and the last lines say what is left to do. Every folder that is not the game holds an empty `.gdignore`. A short name is refused while branches such as `ticket/<slug>-T-0001` are left from an older game. |
| `tools/worktree.py` | Studio's makes a copy for a ticket and takes it away. Here it also saves, records QA's yes and brings the work into the game. It stops while the studio or the game holds a change that nobody committed, and when a ticket would bring something into the tests that nobody but the builder has written. A copy of a game in `games/` holds that game's folder and `.gitattributes`, nothing else. |
| `tools/factory_common.py`, `tools/studio_events.py` | Two log files, of which one is kept in git, read as one in the order of time. That one lies a second time in `.studio/`, because git can put a file back. `asker` tells a hook which agent makes a call, and for which ticket; `--as` tells a tool. `guards_seen` says whether the hooks run in this session, and `not_the_person` stops a decision that is not the person's own. |
| `hooks/protect_tests.py` | Godot's own files instead of Unity's. The builder may be an ordinary agent, and then writes only in the copy of its ticket. No agent writes the files that hold a decision of the person's, or their own pages in a game's `docs/`, none of the studio's agents the studio's own files, and nobody the event log. Also closed are `.git`, what agents are told (`AGENTS.md`, `.mcp.json` and the like) and a path that names no certain folder. |
| `hooks/budget_guard.py`, `hooks/emit_event.py` | Both know an ordinary agent when they see one. The budget is counted over all sessions, and a call that failed or was refused counts too. It is also asked before shell commands, and stops the builder alone. Ten calls more go through after that, for saving the work and reporting. What a command said is not kept: it can hold a password. |
| `.claude/settings.json` | Guards also stand before shell commands. They go to the studio's folder first, block when they cannot start (`onFailure`), and have a time limit. The settings deny the edit tools the event log and, in the studio's own folder, Godot's files as well, which holds when a hook is broken, but not in a session that was started somewhere else: there Claude Code does not read these settings at all, until somebody types `/cd` with the studio's folder into it. |
| `.claude/agents/`, and what is typed with a slash | In Studio the builder is a second terminal that the person starts with `STUDIO_ROLE`. Here every agent is an ordinary one, which `/build` starts, so the person starts nothing. `/build` is new. |
| `.claude/skills/` | What is typed with a slash lies here too: with `/cd` a session takes the skills of the new folder along, but not what lies in `.claude/commands/` (tried with Claude Code 2.1.358). Method, questions and tone are Studio's. A game may lie in the studio's folder, and a session in the cloud has no screen for the person. For a request the agent also reads from the game's view whether it is drawn in 2D or made of 3D objects: no fact says so, and many techniques reach only one of the two. The commands and what they print in the examples come from real runs here. |
| `catalog/godot/` | The same three topics and the same questions; the techniques are Godot's. Many of them reach only a game drawn in 2D, or only one made of 3D objects. |
| `catalog/game-map.json` | The same parts. Games are for Windows, Mac and Linux, not for phones or web pages. Each kind of computer needs a build of its own, and every build must carry the licence texts of the free programs in it. |
| `dashboard/`, `tools/studio_view.py`, `tools/demo_studio.py` | The page is another one: what waits for the person lies on a path, one thing open at a time, and the rest of a game is one click away. Several builders can be at work, so it lists each agent with its ticket. What was checked, and who is at work, is known on one computer only, and the page says so. It has a port of its own, 8788, so that both studios can be open at once. |
| `tests/` | Follow those changes. Studio's `test_a_factory.py` is cut up here, one file for each tool or hook, and `tests/studio_case.py` is the small studio that they work in. |

The simulation is held to C# 9, as in Seedworks Studio. Godot allows newer C#, but the lint in C7
was written and tested for C# 9.

## Written anew for Godot

| Here | In Seedworks Studio | What differs |
|------|---------------------|--------------|
| `Assets/Game/` | the same names, with `Boot` for `Bootstrap` | The same jobs in Godot's way. Pictures and texts are made in code. |
| `Assets/Tests/BootTest.cs`, `EveryGame.cs` | `BootPlayModeTests.cs`, `TuningSourceTests.cs` | Godot has no test runner of its own. This is a small program that Godot runs with `--script`. It starts the game from outside, so the game holds no switch for tests. |
| `Game.csproj` | none; Unity makes its own | Written once by hand, treated as a .NET build file (decided by the owner on 2026-12-24). It leaves `SimTests/` out; without that line the test program is compiled into the game. |
| `tools/godot_run.py` | part of `checks.py` | Every start of Godot goes through here, with a time limit, and what it printed is read. |
| `tools/godot_setup.gd` | `Assets/Editor/StudioSetup.cs` | Lets Godot write `project.godot` and the boot scene. GDScript, because C# has to be built first and the build needs `project.godot`. |
| `tools/godot_names.py`, `tools/godot_names.cs` | none | Reads the built game and finds nearly every place that makes one of Godot's names while it runs (fault 2 below). |
| `tools/program.py`, `tools/godot_program.gd` | none | Make a finished program out of a game, for somebody who has neither Godot nor .NET, and start it once. |
| `tools/godot_picture.gd`, `tools/godot_tape.cs` | none | Play the game for a while with nobody at the keys, or a recorded game, and save a picture of it. So an agent can look at what it has built. With `--played` the game's own stand-in makes the recording first, without Godot. The recording comes in where `World.Step` and `GameFactory.CreateWorld` begin, in a copy of the game, so every game can do it and none holds anything for it. |
| `hooks/shell_guard.py`, `hooks/shell_words.py` | none | Read a shell command before it runs: which files it writes and which of the studio's tools it starts. In Studio what an agent writes in the shell goes past the guards. |
| `tests/side_by_side.py`, `.github/workflows/tests.yml` | none | Runs every test, several at the same time, and names what was left out. GitHub does it on Windows, on a Mac and on Linux, on ten machines that share the tests, after a push to `main` that changes more than words, with every check of the template, a picture of it and a finished program, which is started there. That costs nothing as long as the repository is public. |
| `tools/carry.py` | none | Carries the work between home and the cloud through the person's repository on GitHub, also a ticket that is half built. In Studio that is done with git by hand. |
| `docs/layout.md` | part of `PLAN.md` | Every folder, event, stage and environment variable. A test compares its names, lists and commands with the code. |
| `CLAUDE.md` | none | What the conversation with the person has to know. |
| `tools/setup_computer.py`, `AGENTS.md` | none | One line gets the studio running: it says what this computer lacks and how to get it, and fetches Godot, which no other program has to be told of. An agent that was given the address of the repository can do it alone. |
| `tools/cloud_setup.sh` | none | Gives a computer in the cloud .NET and Godot. |
| `.gdignore` in `SimTests/`, `tests/`, `docs/`, `bugs/` and the other folders that are not the game | none | Empty files. They keep Godot out. |

## How Godot behaves (4.8.0, seen on Linux)

- The release is called `4.8-stable`, NuGet calls it `4.8.0`, and `--version` prints `4.8.stable.mono…`.
- **The exit code proves little.** It is 0 when every frame throws an exception, when a scene was
  saved without its script, and when a build found nothing to build. A healthy run without a window
  prints nothing on the error stream, so any line there counts as a failure.
- `godot --build-solutions` says that a build failed but not why. `dotnet build` says why.
- With the boot scene missing, `--build-solutions` crashed 6 times out of 6. We do not use it.
- Godot gives every script a `.cs.uid` file and every picture and sound an `.import` file. They belong in
  git. `python tools/godot_run.py sync <game>` brings them, and takes those away whose own file is gone. Nobody
  moves one by hand. C8 `--godot` fails when one is missing or left over.
- When Godot cannot import a picture or a sound, it says so once, writes `valid=false` into the `.import` file
  and is silent from then on. So the tools take such a file away and let Godot try again.
- Opening the project in the editor and closing it changes no file that is in git.
- A scene that Godot has written does not always come out the same when Godot loads and saves it once more: ids, the
  last digits of a long number, and values that depend on the computer or the code can change. So nothing tells who
  has written one, and C8 `--godot` looks only for one that is broken. `python tools/godot_run.py edit` is the way to
  change one.
- A script that changes a scene opens it with `PackedScene.GEN_EDIT_STATE_MAIN`. Otherwise the scenes inside it
  are copied into it and no longer follow their own files.
- Where an `override.cfg` lies, it wins over `project.godot`, and Godot writes its settings into that file at the next
  save. Where a `project.binary` lies, Godot reads that one and not `project.godot`. The studio makes neither, and C7
  fails on both.
- One word without quotes in `project.godot`, such as `config/name=Pong`, makes Godot give up on the whole file. The
  game then runs without its name and its settings, and the exit code is 0. C7 refuses the same files.
- An error in GDScript ends the function it happens in and not the program. When `quit()` stands further down,
  Godot runs on for ever. So `edit` ends a script soon after its first error.
- When `project.godot` names no renderer, it is Forward+.
- A game that is drawn in one `_Draw` can have shadows too: a `PointLight2D` with `ShadowEnabled`, a
  `LightOccluder2D` for each thing that casts one, and a `CanvasModulate` that darkens the rest. On a field
  that is almost black they hardly show. A thing whose outline runs clockwise from the top left lies in its
  own shadow, unless `OccluderPolygon2D.CullMode` is `CounterClockwise` for a lamp, or `Clockwise` for a sun
  (`DirectionalLight2D`). A lamp's shadow is a strip that gets wider up to the edge of the light, as behind a tall post.
  The light's `Height` does not change it.
- What each technique needs before anything can be seen, and in which renderer it works, stands with the technique in
  `catalog/godot/`. Each was tried on Linux, those with light in all three renderers, but without a graphics card.
- A `Tween` wants the name of a property in Godot's own spelling, `offset_transform_scale`. With the name as C# writes
  it, it prints an error and changes nothing.
- Baked light lies in three files, `.lmbake`, `.exr` and `.exr.import`. When the last one is lost, `sync` makes an ordinary
  picture of the second, and the light is gone. So get it back from git, or bake again.
- A window that stretches its content shows what lies within `ContentScaleSize`, larger or smaller, whatever size the
  window has. So that size has to hold the whole picture and a margin. What is drawn outside it stays cut off.
- Without a window Godot sleeps about 7 ms in each frame. The boot test sets `OS.LowProcessorUsageModeSleepUsec` to 1000
  while it runs, for most of its tests wait for frames. A few frames can then pass without a step of the rules, so a
  test that waits for the rules waits for `Ticks`.
- So nearly all the time of a boot test is waiting, and several Godots share it (`boot_test` in `tools/godot_run.py`), each with its
  own copy of what was imported and built once, and with folders of its own in place of the person's: a check never writes over a best
  score. In the copy, and only there, the list `All` of the boot test becomes every n-th of its tests. So a test may not count on one
  that stands before it in the list. A file in which the list or the loop over it is written in another way than in the template, or in
  which a test looks at `All` itself, runs in one go.
  Two for each processor, and at most 8: on 2026-12-31 the 52 tests of a frog game took 97 seconds in one go and 18 with 8 Godots on
  four processors, and all of them passed each time, also while other programs kept these processors more than busy.
- The first frame can be long: up to 8 steps of the simulation run in it.
- A program that is told to end (SIGTERM, as a Linux computer sends it when it is shut down) says nothing to the game: no close request, no
  `_ExitTree`. So `Kept.cs` also writes every half a minute, and at most that much is lost. The cross of the window and `Quit` do reach the game.
- Without a graphics card nearly all the time of a picture went into frames that nobody sees. `render_loop_enabled` does
  not keep Godot from drawing them when a game makes a polygon in each frame, and it stops the clock of the shaders. So
  `picture` puts only the window's viewport to sleep, until the last 5 frames: 2400 ticks of such a game took 6 seconds and
  not 155, and the picture was the same to the byte. GPU particles, a `VisibleOnScreenNotifier` and a `SubViewport` live off
  the drawing. Where there is one, every frame is drawn.
- A frame in which nothing is drawn still costs: Godot asks the view to paint, and the picture is thrown away. Of a recorded game `picture`
  therefore takes up to 300 ticks in one frame, where nobody looks: the rules make a step, and everything that the game has written itself gets its
  `_Process` as in a frame of its own, so the view knows afterwards what it would know. The fox of a test game stood at tick 10300 after 338 frames
  and 12 seconds of the processor, and after 10301 frames and 92 seconds before. Figures, camera, light, snow and letters stood where they had stood. Only
  the soft edge of one drawing was up to 20 of 255 different: `Art` keeps a drawing as large as it was asked for on the way,
  and a way with fewer frames asks for fewer sizes. With one size for all, both ways gave the same file.
  What Godot moves itself (a `Tween`, a `Timer`, particles, a shader's `TIME`) stands still meanwhile. So the last 300 ticks before a moment have a
  frame each where the code of a game names one of these, and the last 60 where it does not, as the whole kit does not.
  While a game rests or goes slowly nothing is skipped, nor after it has begun anew. And where a node of the game has a `_PhysicsProcess`, or a
  `Camera2D` a margin (`DragHorizontalEnabled`), every tick has its frame, for what they show depends on each of them. What a view counts while it
  draws (`Paint`, `Write`, `_Draw`) is not seen in between: it belongs into `Live`.
- In three dimensions such a frame of 1152 by 648 takes the processor 0.6 to 0.8 seconds, and the flat part of it 0.15. Smoother edges
  (MSAA) are 0.3 of it. So without a graphics card `picture` draws one frame before each moment and not 5, unless a light needs several
  until it is right, and the three dimensions of the film at half the width and height and without MSAA. The moments were the same to the
  byte in two games. In the film thin lines are a little broken, and a frame of it takes 0.2 to 0.25 seconds.
  Another size lets a light that grows, such as fog or automatic exposure, begin anew, so with one the film stays fine.
- A sky that lights the scene (`AmbientSource.Sky`) takes the processor 38 seconds in the first frame that is drawn. A colour takes none.
- An import and a build take longer than the boot test or the picture itself. So while an agent works (`checks.py` in a ticket's copy,
  `boot`, `picture`) what they made stays in the game's `.studio/prepared/`, and each is taken again as long as nothing that it goes by has
  changed: every file that Godot sees or that a 3D model may name for the import, but of a script only its name; the code and the project
  file for the build. Another Godot, another .NET and a changed tool of the studio count too. `verify`, `land` and GitHub begin from nothing.
  What has changed is made from nothing as well, and neither goes on from its older work. On 2027-01-01 a frog game took .NET 16.4 seconds
  of the processor from nothing and 15.0 with its `obj` there, after one line of code: it compiles all of the game either way. Godot took
  5.6 from nothing and 5.2 with its `.godot` there. That is too little for the questions that a renamed or deleted file brings.
  Before the first test is played, a check of that game took 32 seconds of the processor from nothing, 1 when nothing had changed, 16
  after a line of its view, 18 after one of its rules and 6 after one picture. What is kept is 7.3 MB, nearly all of it Godot's own
  library, and 15 MB once `picture` has made its own build, which can play a recorded game.
- Godot names the folder for a player's data after the game's title, so every run of a game leaves such a
  folder on that computer. On Linux a title of more than 255 bytes cannot be started.
- Without a graphics card, as in the cloud, Mesa draws with the processor (`llvmpipe`) and keeps the machine code that it
  makes for that in `~/.cache/mesa_shader_cache`. Mesa 25.2.8 does not notice when this folder comes from a computer with another
  processor, as it can when a cloud machine is made from a saved one: on 2026-12-31 Godot crashed there at an instruction that
  only the earlier processor knew (exit code 132). So after such a crash `picture` tries once more with
  `MESA_SHADER_CACHE_DISABLE=true`, and the picture is the same to the byte. Each picture there takes one crash longer until that
  folder is deleted, and nothing is lost by that. No other renderer is needed.
- The window is called `Godot` until the game has begun, and then by its title.

## Faults of Godot 4.8.0 and how we stay clear of them

Moving to another version means: change it

- in `studio.json`, and in `GODOT_VERSION` of `tools/new_game.py`,
- in the three files of `templates/godot-game` that C7 compares: `game.json`, `Game.csproj` and
  `project.godot`. Only Godot writes the last one (C24),
- in `tools/setup_computer.py` and `tools/cloud_setup.sh`: the version, the names of the downloads and their checksums,
- in the texts for people and agents: `README.md`, `CLAUDE.md` and the template's own `README.md`.

Then get the new one (`python tools/setup_computer.py --godot`) and run every check of the template with `--godot`, and
every test (`python tests/side_by_side.py`).

On 2026-12-25 Godot 4.8.0 was started 120 times on Linux and 40 times on a Windows machine of GitHub's (Windows
Server 2025, of the same generation as Windows 11, which both open reports below name): the boot test, a long run
while .NET cleans up its memory, an import as the checks do it, and one with the C# project in place, which the
studio does only to make a finished program (fault 1). All were sound. The program that counted them (`godot_run.py crashes`) was taken
away after that; git has it. A start that crashes is named by the check that made it.

**1. The editor mode can crash on Windows when it finds a C# project**
([126525](https://github.com/godotengine/godot/issues/126525), open). An import uses the editor mode.
The checks put `Game.csproj` aside while they import, and build with `dotnet`. Nothing is lost by
that: a test picture was imported and every script got its id. We never saw this crash, not in 30 imports
with the C# project in place on Linux, nor in 10 on that Windows machine.
What is left: opening the editor on Windows, which a person may do and the studio never does, and making a finished
program there (`tools/program.py`), which needs that project.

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
time limit catches it.

In ordinary running .NET cleans up rarely, and we never saw the fault: not in 10 hours of play with
the names, and not in 150 hours of play without them. So it would be rare, and very hard to find.
Pong makes no such names once it has started. Every game keeps its names in `static readonly` fields, and C8 with
`--godot` fails when one does not (`tools/godot_names.py`). It lets pass what Godot's own generated code makes: one
name for each parameter of a class's methods when Godot loads the class, at the start and at every `new Enemy()` while
no other Enemy is there. That is a handful now and then, not 60 in every frame.

**3. Now and then Godot itself ends in the middle of a boot test**

Rarely, seen on a computer that was very busy, and the same game passed each time after that. So a part of
the boot test in which Godot crashed by itself is played once more (`_Part.play` in `tools/godot_run.py`), and C8 says so, also when it
passes. Not when a test was red or an error was printed before: then it is the game's. A crash that comes each time stays red.
What Godot printed lies in the game's `.studio/crashes/`, the newest eight.
A fault of the game's that ends Godot only now and then passes that way too. So the line counts the crashes of the same game within a day,
and from the second on it says to look for a fault of the game's.
As long as a test ends now and then in any of the Godots, none of them is ended: on 2027-01-01 five of eight were only slow. Nor is one whose
game goes on: the copy that is played writes down the game's tick once a second. Before that counted, a long way through a game cost the fox four
whole runs. One test has 15 minutes then. When nothing has ended and no game has gone on for two minutes, or for four times as long as the slowest
test until then, those still at work stand still. Such a part, with no red test and
no error, is played once more too, alone. If it stands still again it is red and names the test, and the rest that stood still is not tried again.
A game that hangs only now and then passes that way too. So the line names the test that each stood at: when it is the same one another time, look for a fault of the game's.

All conversations of the trials up to 2027-01-01 hold two such ends, both of the same frog game, one minute apart, in the
middle of two tests that have nothing in common, and not at the end of Godot. Nine runs after them passed. Their traces were not kept, so
where Godot crashed is not known, and nothing was mended for it:

- Exit code -11, with no more than the first lines of Godot's crash handler, so by all signs that crashed too. This one is played once more now.
- Exit code -6 after `ERROR: Unhandled exception`. Made on purpose, an exception on a thread of C#'s own that nobody catches ends just so. One
  in the main thread does not. It is no crash of Godot's, and stays red at once.

What was seen of crashes that were made on purpose, on Linux:

- `Root.Free()` in a test ends with -11, and Godot says nothing at all. So the line names what was printed, not a trace. On GitHub's other
  machines it was tried twice. On Windows it was an access violation, and once it never ended, so that the time limit had to end it. On a Mac
  it ended with -6, and once after `ERROR: Unhandled exception`, which is not played again.
- `raise(11)`, which C# can call in `libc`, looks like a fault in Godot's own code. 24 times out of 24 it ended with -11: Godot's crash handler
  prints its first lines, and then it crashes too. Just so ended the first of the two above. On GitHub's Linux machine it crashes before
  those lines, so a crash may say nothing at all. The test of all this does it that way, on Linux alone.
- C# that writes past its memory, with `unsafe` or `Marshal.Copy`, ends with -6 and .NET's own `Fatal error.` with the C# lines. That is an error
  before the crash, so it is not played again.
- Godot's crash handler ends with -6 when it comes to its end, whatever signal it was called for. The signal stands in its first line.

**4. A Mac calls a slow frame an error**

`ERROR: timeout waiting for fence`: one frame took the graphics processor more than a second. Only there does Godot wait no longer than that, and only
the Godot of the studio says it, not a finished program. Then it goes on with the next frame (`Fence::wait` in its driver for Metal). On 2027-01-01
GitHub's Mac, whose graphics processor is a shared one, said it at the first frame of each scene in three dimensions, and every picture was whole. So
the studio does not count it as a fault of the game (`_THE_MACS` in `tools/godot_run.py`). How quick a game is, `tools/pulse.py` says.

## A finished program

`python tools/program.py make <game>` makes it. On 2026-12-31 it was tried on Linux with the template and with a finished
frog game: for Linux, Windows and a Mac in 45 seconds to a minute and a half each, once all parts were there.

- **Started in a window: the ones for Linux and for Windows.** The one for Linux ran in an empty folder, without Godot, .NET and the
  studio's folder in its environment, first without a window, then in one, where it drew the frog game. Without a window all three have run:
  since 2026-12-31 GitHub's machines make one of the template after each change, for Windows, for a Mac and for Linux, and start it (6, 11 and
  5 seconds long, without an error). At the first go all three failed, over two faults of the studio's own.
- **On a real Windows** (GitHub's Windows Server 2025, 2027-01-01) the program of the template had its window after 0.8 seconds, W moved the
  paddle, and a click on the cross ended it with 0. `tests/seen_program.py` does it after each change and takes pictures. That machine has
  neither a graphics card nor sound: Godot found no Vulkan, took Direct3D 12 and Microsoft's Basic Render Driver, and went on without sound.
- **On a real Mac** (GitHub's, macOS 26, 2027-01-01) it had its window after 45 seconds, for a Mac looks through a new program before it opens it
  the first time. Two pictures half a second apart show the ball at two places. Nobody has pressed a key there, and it came from no download:
  what a Mac says about a program from the internet has not been seen.
- **The one for Windows runs under Wine 10.0**, seen on 2027-01-01 with the frog game on Linux: a window, the keys, a round to its end, and a
  clean end when the window was closed. No sound there, and that is no proof for a real Windows. Under Wine 9.0 it crashes at once
  ("page fault on read access to 0000000000000000"), for its `VirtualProtect` wants a place for the old protection, and Godot gives none. And
  `WINEDLLOVERRIDES` with `mscoree` in it, which keeps Wine from asking about Mono, keeps .NET out too: "Failed to get GodotPlugins
  initialization function pointer".
- Godot 4.8.0 exports no C# game for the web. C# on phones and tablets it calls experimental.
- Each kind of computer needs its own export template from Godot. Its makers publish all of them in one archive of 1185 MB. GitHub gives
  out a piece of a file, so `tools/setup_computer.py --program` fetches the 30 to 119 MB of the one that is needed. A preset
  names it with `custom_template/release`, wherever it lies, so nothing goes into Godot's own folders.
- For each kind of computer .NET fetches two packages, `Microsoft.NETCore.App.Runtime` and
  `Microsoft.AspNetCore.App.Runtime`, with the name of that computer behind them: 53 MB. A program for a Mac is for both of its
  processors and needs four.
- A C# game needs a solution file beside `project.godot`. Without one, and also when
  .NET cannot build the game, the export prints an ERROR and still ends with exit code 0. The package then
  lacks the game's code and crashes when it starts. So what was printed is read, and the package is started. Why the build failed
  Godot does not say, also when only the internet was missing. So `tools/program.py` lets .NET build it once more and passes on its words.
- That file has to be called `Game.sln`. Godot searches every `.sln` and `.slnx` there for the project by its whole path, and does not
  find it on Windows when the folder for temporary files is written short, as in `C:/Users/SOMEON~1/`. That is so when the account has a long
  name, and on GitHub's machines. Then it takes `Game.sln`, whatever stands in it.
- With `export_filter` at `all_resources` every `.json` goes along, `game.json` and the boot test too. So the tool takes out of the
  copy what does not belong in it. A text file that the game reads goes along only with an `include_filter`.
- With `dotnet/include_debug_symbols` on, as Godot has it by itself, `Game.dll` names the whole path of the folder that it was
  built in. On Windows the person's name stands in that.
- A program is a `.zip` of 68 MB for Linux, 75 MB for Windows and 130 MB for a Mac. Most of it is Godot and .NET.
- Until the game draws, its window shows its own icon: for one to four seconds on a slow Linux, seen there on 2027-01-01. Else it is Godot's sign.
  `application/boot_splash/image` takes nothing but a `.png`, and any other file is an error at every start, also of the editor.
- Godot's and .NET's licences ask that their text goes with every copy, and so does the studio's own (`LICENSE`), for every
  game has parts of the template in it. All three stand in `LICENSES.txt` beside the program. .NET's come out of the package.
  Godot's own list (`Engine.get_copyright_info`) leaves out two that lie in its parts: MoltenVK on a Mac and a piece of Mesa on Windows.
  `tools/program.py` names them. Another version of Godot has to be looked through anew. Where the game's own pictures, sounds and
  fonts come from Godot cannot know: that stands in the game's `Assets/ORIGINS.txt`, and what lacks there is named to the person.
- `OS.HasFeature("template")` is true in a finished program and nowhere else. There F9 writes into the player's data of the game,
  because `res://` is no folder any more. A game that was made before 2026-12-31 still writes into `bugs` in whatever folder
  it was started from.
- **The icon.** Godot 4.8.0 writes it into a program for Windows by itself, on Linux too, with no other program: an `.ico` of
  the sizes 16, 32, 48, 64, 128 and 256, and the version and the maker beside it. It takes over the pictures of those sizes byte for byte and leaves
  out any other. So `tools/program.py` makes the `.ico` itself, each size drawn anew, and finds the same bytes in the `.exe` again. For a Mac it hands
  over an `.icns`. That was not seen here yet, for Godot's part for a Mac was not there. The window of a program shows `application/config/icon`.
- The export starts Godot's editor mode with the C# project in place, and on Windows that can crash (fault 1). The tool says so then,
  and a second try may do.

## Pictures that are SVG

- `Image.LoadSvgFromString(text, scale)` draws one at any size, in the game and without Godot's import. Without `width` and `height` it takes
  the size of the `viewBox`. Words and filters are left out, and nobody says so: of a draft with `feDropShadow` everything came but the shadows.
  Only `feGaussianBlur` is drawn.
- So the pictures of a game are `EmbeddedResource`s of `Game.csproj` and lie in `Game.dll`. `Assets/Art/.gdignore` keeps Godot's import away,
  and `tools/program.py`, which takes every other folder with a `.gdignore` out of a program, leaves that one in for .NET. A finished program
  was seen to draw them, on Linux.
- `DrawString` under a scaled canvas is blurred unless it is told how large it is shown (`oversampling`). `Assets/Game/Art.cs` does that.
- A private field of a C# node can be set from GDScript by its name. So `tools/godot_picture.gd` hides the technical line of a game
  that shows it from the start.

## A scene in three dimensions, with pictures behind it and words above it

- A 2D node draws above the 3D scene of the same window without a `CanvasLayer`, and a `Node2D` needs no size for that. A `Control`
  that calls `SetAnchorsPreset(FullRect)` in its own `_Ready` keeps the size 0, and there is no error (measured in 4.8). With
  `SetAnchorsAndOffsetsPreset` there, or with the anchors given from outside, before or after `AddChild`, it is as large as the window.
- Pictures behind the scene: a `CanvasLayer` with a number below 0 and an `Environment` with `BGMode.Canvas`. Godot draws the scene after the
  first layer whose number is at least `BackgroundCanvasMaxLayer`. So that has to be the number of the layer with the pictures itself. With
  the layer at -10 and the limit at -5 the words of layer 0 were still drawn before the scene, and lay behind it (seen in a picture).
- A key or a click that is down and up again between two ticks is not seen by `Input.IsPhysicalKeyPressed`. `_Input` gets each of them
  (`InputSource.Hear`). `Viewport.GetMousePosition` follows `Input.ParseInputEvent` without a window, too.
- Sounds need no file: `AudioStreamWav` takes 16-bit numbers that a formula makes. A tone that ends anywhere but at 0 clicks, and a loop
  clicks unless whole waves fit into it. A loop of two seconds out of 48 tones took 50 ms to make on a busy computer.
- Eight of these at once added up to 1.5 times what can be played, and crackled. An `AudioEffectHardLimiter` on the master bus held them
  at 0.5. `StreamPaused` of a player that plays nothing stays false, whatever is set.
- `Camera3D` keeps its angle from top to bottom, so a window of 400 by 900 cuts the scene off at both sides.
- Emoji in `DrawString` lay over each other or were missing (4.8 on Linux).

## Not here yet

- A whole game made on a person's computer. The first one has begun, on Windows. On GitHub's machines the template
  passes every check on Windows and on a Mac too, and a picture of its window looks there as it does on Linux; on
  Windows Godot drew it with Direct3D 12. All eleven looks of the games come out alike on both, three views of each (2 January 2027): on
  the Mac its graphics processor drew them, on Windows the processor. Where nothing else is said, everything above was seen on Linux.
- A finished program with sound on Windows, and one on a Mac with somebody at the keys (see above).
- The approved one-page design. It is on the owner's computer and has to be added from there.
