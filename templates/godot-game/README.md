# __TITLE__

A Godot 4.8 game in C#, made in Seedworks Grove. Studio version `__STUDIO_VERSION__`, slug `__SLUG__`.

> **Honest status.** The simulation (`Assets/Sim`) and its tests (`SimTests`) are compiled and run with `dotnet`
> on every check. The Godot layer (`Assets/Game`, `Assets/Tests`) compiles and passes an automated boot test in
> Godot (`checks.py --godot`): the game builds itself, the simulation ticks at no more than 60 Hz, the test presses
> the keys and buttons of this page and looks at what comes of it, a bug report replays to the state it was made in,
> and Godot prints no error from its start to its end. That test has no window: it knows where something is drawn,
> but sees no colour, no word and no picture of a bug report. The studio's own tests run it once more in a window on
> Linux, where a bug report's picture is looked at too. A program has also played the template in a window on
> Linux, and its pictures were looked at: large, small and very wide, with the debug line, a bug report, a variant
> and values that cannot be used. Since then its ball and paddles have become pictures, seen in a window on Linux. On Windows a machine of GitHub's has drawn one picture of it, which looks the same. It
> has **not yet been played by a person**.

## How the Sim / Game split works

```
Assets/Sim/      pure C#, nothing of Godot. The whole game: rules, state, RNG, replay tapes.
Assets/Game/     thin Godot layer: input -> Commands, a 60 Hz loop, views that draw state.
Assets/Game/Kit/ what every game needs to look and sound like one (see "The kit").
Assets/Art/      the pictures, as SVG. They become a part of the program, and Art.cs draws them. Godot imports none.
Assets/Scenes/   the boot scene: one node with Boot.cs on it, which builds everything else.
Assets/Editor/   scripts that let Godot change its own files (see "Written by Godot").
Assets/Tests/    the boot test, run only in the Godot tier of the checks: BootTest.cs is this game's own, with
                 a file for each place or part (ForestTest.cs), EveryGame.cs holds for every game.
SimTests/        dotnet console project that compiles Assets/Sim directly and tests it. This game's own are Tests.cs, a file for each
                 place or part (ForestTests.cs), and Measure.cs (who plays when nobody is at the keys); EveryGame.cs, Program.cs and Walk.cs hold for every game and never need a change.
tests/           tapes/*.json (recorded command tapes) and expected.json (their state hashes). walks/*.txt, when there are any: ways
                 through the game in words, and every run of the tests walks them.
experiments/     one record per experiment on the game's numbers (see "Finding the right numbers").
bugs/            bug reports from F9 (see "Replaying a bug bundle").
```

Folders that are not the game hold an empty file `.gdignore`, and so does `Assets/Art`. Leave it there: without it Godot
imports the pictures in them.

Data only flows one way:

```
keyboard / voice / network  ->  Command  ->  World.Step(commands)  ->  state  ->  view draws it
```

* **Everything is a `Command`** (`Player`, `Action`, `Value`). A key press, a spoken "advance the 3rd
  division", a network packet and an AI decision all become the same struct. `InputSource.cs` is the
  only file that knows what a keyboard is.
* `World.Step` is the *only* way state changes. Same seed + same commands on the same ticks gives the
  same state hash on any machine. That makes every bug replayable.
* `ISimulation` is the seam. `Pong/` is a sample game; to make your own, add a folder beside it, implement
  `ISimulation`, and change what names Pong in `GameFactory.cs`. `World`, `Rng`, `Tape` and `StateWriter` stay. Pong's pictures in
  `Assets/Art/` go with it.

## Rules for code in `Assets/Sim` (check C7 enforces all but 4 and 5)

1. No `Godot`. The Sim must compile with plain `dotnet`.
2. No `float` / `double`. Use integer fixed-point (Pong uses 1000 units = 1 pixel). A plain `0.5` is a `double` too, and
   so is what `Math.Sqrt`, `Math.Sin` and the like give back. The vectors of `System.Numerics` are made of `float`.
3. No `System.Random`, `DateTime`, `Environment`, threads, `Task`, timers, `DllImport`, `AppDomain`, nothing of
   `System.Diagnostics` (`Stopwatch`, `Process`, `Debug.Assert`) and nothing of a `Microsoft` namespace. Randomness comes
   from the `Rng` you are handed; time is the tick counter. No `Console` either: the checks go by what the test program
   prints.
4. No static mutable state; no iterating a `Dictionary`/`HashSet` into state or hash without sorting first.
5. Anything that influences future ticks must be written in `ISimulation.Write`. If it is not hashed, a
   replay cannot prove it is identical. (No check looks for a slip against 4 or 5 by itself. C9 fails when a tape comes by
   one, so record tapes that reach the new code.)
6. C# 9 only: no file-scoped namespaces, `global using`, `record struct`, raw string literals. Godot would take newer C#;
   the lint was written and tested for C# 9. It covers all of `Assets/`.
7. Every type stands inside a `namespace` (here `Game.Sim`), and no code names `SimTests`. A type outside any
   namespace would take the place of one of the same name that the tests use.
8. No `#if`, `#else` or `#define`, and no `[Conditional]`. The tests are built without Godot, so they would check other
   code than the game runs. `#region` and `#pragma` are fine. In the rest of `Assets/` an `#if` is fine too.
9. Every file is saved as UTF-8. `Set-Content` of Windows PowerShell 5.1 writes something else, and what such a file says
   is up to the computer it is built on.

## Rules for code in `Assets/Game` and `Assets/Tests`

1. **Names for Godot live in `static readonly` fields** of type `StringName` or `NodePath`, never in the middle of the
   code. `node.Name = "Ball"`, `GetNode("Ball")` and `Input.IsActionPressed("jump")` each make such a name without
   saying so, and in Godot 4.8.0 a name that is made while the game runs can crash or freeze it, rarely and at random.
   `Boot.cs` shows how it is done. The checks with `--godot` read the built game and fail at a place that still does it.
2. A view only reads the world. Devices live only in `InputSource.cs`.
3. The boot scene holds one node. What the game needs is made in code, beginning in `Boot.cs`.
4. Nothing is given to Godot before `Boot` runs. A `[ModuleInitializer]` that calls Godot stops the start for good.

## The kit: words, dots, sounds and a tune

A view stands on `Assets/Game/Kit/Stage.cs`. The head of that file is one page that names every helper: words and numbers, dots that fly,
springs, night and lamps, hills that lie far away, snow and rain, a scene in three dimensions, sounds. `PongView.cs` shows how little is left to write, and the view of the first sketch goes on in the
game as it is, under a name of its own in `Boot.cs`, with its pictures and its `Assets/ABOUT.txt`. Sounds and music are made of a formula, without a file:

```csharp
private static readonly float[] Pick = Waves.Chime(880f);
private static readonly Tune Song = new Tune(Mood.Calm, 7);    // in Begin: Sounds.Sing(Song);
```

A game with a story has a melody of its own, which comes back in each place in another mood, with another instrument:

```csharp
private static readonly Melody Fox = new Melody(4);             // or written out: new Melody("1:2 5:2 4 3 4:2 | ...")
private static readonly Tune Lake = new Tune(Mood.Sad, 2, theme: Fox);
Sounds.Moment(Fox);                                            // once, whole and bright: a lamp burns again, the end
```

Or single instruments play it, and come in one by one (`Kit/Band.cs`; in three dimensions a figure plays each of them):

```csharp
private static readonly Band Song = new Band(Mood.Merry, 7, Fox, Plays.Accordion, Plays.Tuba, Plays.Fiddle);
Song.Now(Plays.Fiddle, g.Friends > 2);                         // in Live: comes in with the next bar. Song.Wrong(Plays.Tuba, 1f): it is late and flat
```

Nobody who builds here can hear, so this lists every sound, draws it (in a tune the theme is gold), and says what somebody would hear as a fault, such as a click:

```powershell
python tools/godot_run.py sounds <this game dir>
```

The boot test fails at a fault that is certain. A game's own test asks in one line whether something was heard: `Played("Pick")`.
How a tune feels, only a person can say: no one has listened to them yet.

In a game that tells a story all that is said stands in `Assets/Talk.txt`, and no line of it in the code: the head of `Assets/Sim/Talk.cs` shows how
that file looks and how the rules turn its pages, and `Words.Talk(...)` is the board. Where somebody asks, two to four answers stand below the
line, and the rules and the file itself know later which one was chosen. Without that file there is nothing of it.

A journal with a map (`Assets/Sim/Journal.cs` for the rules, `Kit/Book.cs` for the view) is there in a game that calls it, and J opens it.
Who lives in a game can have a day of their own and remember what was done and said: the head of `Assets/Sim/Lives.cs` is such a page.

## Running the checks

In the studio's folder:

```powershell
python tools/checks.py <this game dir>            # C7 static gate, C8 boot smoke, C9 determinism, C25 request contract, C27 experiment contract, C28 map contract
python tools/checks.py <this game dir> --godot    # also starts the game in Godot and runs the boot test
```

In this game's folder:

```powershell
dotnet run --project SimTests                     # unit tests only
dotnet run --project SimTests -- --smoke --ticks=600
dotnet run --project SimTests -- --replay=tests/tapes/sample.json
```

The tools find Godot by themselves; `python tools/setup_computer.py` in the studio's folder says how to get it. The Godot tier
passes only if the results file of the boot test shows that tests ran and every one passed, and Godot printed no error
(`godot 4.8.0: 16/16 boot tests`). Before that it looks whether the files that only Godot writes are all there and were
written by it (see "Written by Godot"). `SimTests` with an empty test list exits non-zero, and a run that ends without
saying how many tests passed is a fail. The checks build `SimTests` anew each time and from
`SimTests/SimTests.csproj` alone: a `Directory.Build.props`, an `.editorconfig` or the like beside it is not read. A
check that could not run (no `dotnet`, or `--godot` without Godot) is reported as SKIPPED and the last line is
`RESULT: INCOMPLETE (skipped: ...)` with exit code 1, never `RESULT: PASS`. Add `--allow-skips` to get exit code 0 for
an incomplete run; the line still says INCOMPLETE.

## Playing

```powershell
python tools/godot_run.py play <this game dir>
```

`W`/`S` or arrow keys move paddle 1. `F3` shows the debug line (fps, tick, seed, hash prefix, the experiment
variant when one is being played, and the keys) and hides it again; the yellow variant tag in the corner is always there. `F4` slow motion. `F1` shows how the
game runs: pictures a second, the processor, the graphics card, the memory and what is drawn (`Assets/Game/Pulse.cs`).
`F9` **report a bug** (see next section).

## What every game has around it

Nothing of this needs a ticket. `Assets/Game/Frame.cs` says at its head what a game can change about it, each in one line.

* **Escape**, or Start on a gamepad, pauses: a panel in the game's own colours with Go on, Begin again, the loudness of the sounds and of the music,
  the whole screen and Close the game. Below are the keys of this game, the maker and the version. The game goes on from the same
  tick. It also pauses by itself when its window loses the keyboard or the gamepad is pulled out, but only while a person plays.
* **M** turns the sound off and on, **F11** is the whole screen and back.
* Until the first picture is drawn, the name of the game stands in the window (`Curtain.cs`). The first time on a computer, and with a new version of
  the game, that takes longer, and a sentence says so.
* What was set is there the next time (`Settings.cs`), and so is the best score: `Best.Take(points)` at the end of a round (`Best.cs`). No test,
  picture, recorded game or variant reads or writes either.
* A game that takes longer than a few minutes goes on where somebody has closed it: `Kept.On();` in the `Begin` of its view (`Kept.cs`), and
  nothing in its rules. It is written at the pause, when the game is closed and every half a minute, and the next time the game stands there
  in the pause. Until a new game is two minutes old, "Begin again" reads "Back to where you were". When the rules or the numbers have
  changed since, it begins anew and says so.
* A gamepad is as good as the arrow keys, Space and Enter. `InputSource.cs` tells the rules of it as of keys, so it is on the tape.
* `Assets/ABOUT.txt` tells somebody who plays what the game is, its keys and who made it. The pause reads it (`About.cs`).

The panel wears the colours that the view has given its own boards (`Words.Board`, `Ink` and `Gold`).

## Giving the game away

`python tools/program.py make <this game dir>` makes a program for somebody who has nothing of all this. In its `.zip` lies `READ ME.txt`. What
stands in it about the game comes from `Assets/ABOUT.txt`: one or two sentences, then the headings `Keys`, `Made by` and `Known problems`, each on a
line of its own, and what is missing is left out. Nobody is named who does not stand under `Made by`, so write a name there only when the person
has said it. The icon is made from the figure in `Assets/Art` that is called like the game. Draw `Assets/Art/icon.svg` if it should be another one.

## Replaying a bug bundle (C21)

1. Play, hit **F9**, type a one-line note of at most 200 characters, press Enter (Escape leaves nothing behind). The game
   stands still meanwhile. It writes `bugs/<utc-timestamp>/`: `screenshot.png`, `tape.json`, `state.json`, `log.txt` (the
   last 500 messages that Godot printed before F9, an error with its stack trace, but not the first lines of all, in
   which Godot names itself and the graphics card), `meta.json` (note, seed, tick, state hash, Godot version, UTC time,
   git commit, and whether there is a picture: without a window there is none).
2. Replay it without Godot:
   ```powershell
   dotnet run --project SimTests -- --replay=bugs/<id>/tape.json
   ```
   It prints `STATE_HASH=...` and `TICKS=...`. When the hash equals `stateHash` in `meta.json`, the replay ends exactly
   where you were when you pressed F9. When it does not, the rules have changed since (`gitCommit` says which state of
   the game was played), or something breaks the game's own replay, which is a fault too. When it prints `ERROR: ...`
   and no hash, a step of the rules fails; there the game stood still, and the replay stops at the same place.

   A tape holds what the rules did. A fault in the picture or the keys is not in it: the hash is the same, and only the
   note, `screenshot.png` and `log.txt` show the fault.
3. Write a failing regression test **before** fixing: copy the tape to `tests/tapes/<name>.json`, add a unit
   test asserting the *correct* behaviour (state or invariant) after replaying it, and see it fail. For a fault in the
   picture or the keys it is a test in `Assets/Tests/BootTest.cs`.
4. Fix it, see it pass. After a fix in the Sim record the now-correct hash in `tests/expected.json` so C9 guards it forever.

Git leaves the bundles out, because `log.txt` can name folders of your computer. What is kept for good is the tape, once it
is copied to `tests/tapes/`.

The one who starts the game can say where bundles go and which commit it is, behind the `--` that ends Godot's own
arguments: `--bugs=<folder> --commit=<text>`. `godot_run.py play` does, because it plays a copy of the game. Without
them it is the folder `bugs` of the project and `"gitCommit": "unknown"`.

## Adding a mechanic end to end

1. **Command**: pick an action name and value range (e.g. `"serve"`, 0/1). Handle it in your
   `ISimulation.Step`; ignore unknown actions.
2. **State**: add integer fields and write each in `Write` (fixed names, fixed order).
3. **Rule**: implement it in `Step` using the given `Rng` only. Extend `Validate` with any new invariant.
4. **Test**: add a test in `SimTests/Tests.cs` or a file of its own (its head shows both). Re-record the sample tape
   if behaviour change is intended: `dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json`, then
   update `tests/expected.json` with the new `STATE_HASH` and say why in the commit. If the game has
   `Assets/tuning.json`, add `--tuning=Assets/tuning.json` to that command, so the sample is recorded with the
   game's own values.
5. **Input**: map a key (or voice phrase) to the new Command in `InputSource.cs`.
6. **View**: draw the new state in the view; read only. A new picture is an SVG in `Assets/Art/`; the head of `Assets/Game/Art.cs` says what it needs.
7. Run `python tools/checks.py <this game dir> --godot` from the studio folder.

## Asking for a change: `requests/`

You do not need to know Godot's word for what you want. In Claude Code, from the studio folder:

```
/request the ball looks like a sticker, can the lighting be better
```

You are asked a few questions in plain words, one at a time. The answer is checked against what this
project actually is (its renderer, its version of Godot, and that the level is built in code), and a
record is written to `requests/R-0001.json`: the Godot feature chosen, what was ruled out and why,
what it costs, and how you will know it worked. Nothing is built until you approve it. Approval
creates the tickets. Your notes on the look, feel and sound you are after go in `docs/direction.md`;
that file is yours, and requests read it so they can ask fewer questions.

```powershell
python tools/request.py list --project-dir <this game dir>     # every request and its status
python tools/request.py check --project-dir <this game dir>    # what check C25 reports
```

Do not edit an approved request. To change your mind, make a new request that replaces it.

## What the game still needs: `game-map.json`

You do not have to know what a game needs or what comes next. In Claude Code, from the studio folder:

```
/map
```

You get the studio's list of the parts a small game needs, in four stages, with the state of each part
for this game and one suggested next step. You say which parts this game needs, which it does not (with
your reason), and when a part is good enough for now. Nobody else marks a part. Your answers are kept
in `game-map.json`; do not edit it by hand. There is one exception. If the studio's list loses or renames a
part, the map tool tells you that an entry here is no longer a part of it. Nothing mends that for you: you
delete that entry yourself, or rename it to the part's new id (the short word in brackets at the end of
each line that `python tools/game_map.py show` prints).

```powershell
python tools/game_map.py show --project-dir <this game dir>     # the whole map and the suggested next part
python tools/game_map.py check --project-dir <this game dir>    # what check C28 reports
```

## Finding the right numbers: `experiments/`

A ticket builds something already decided. An experiment answers a question when nobody knows the right
value yet: how fast the ball should start, how much it speeds up per hit. In Claude Code, from the studio
folder:

```
/experiment rallies end too fast
```

The trip, and who does each step:

1. **Propose.** The studio reads the game's adjustable numbers and writes a draft, `experiments/E-0001.json`:
   your question, the current values, a few variants (six at most) that each change one or two values, and
   what will be measured.
2. **Approve.** You see the variants in plain words and say yes, change or abandon. Nothing runs before your yes.
3. **Run.** The tool plays the current values and every variant over the same seeds for the same number of
   game steps (20 seeds and 18000 steps, five minutes of play, unless the record says otherwise), and prints a table of
   averages.
4. **Play up to three.** You name the ones worth playing and play each (see "Playing a variant" below).
5. **Decide.** You pick one, or none. A pick creates one ticket of kind `tuning`. The game has not changed yet.
6. **QA applies.** QA or the tech lead moves that ticket to building and runs `experiment.py apply`. The
   builder is refused every step that writes (C3).

This is the table from one run on this template (`experiment.py run`):

```
variant  ball_speed_per_hit  ball_start_speed  paddle_speed  hits_per_point  steps_per_point  score_gap
current                  60              1000          1200            9.57          1130.43       2.80
a                        30              1000          1200           16.68          2022.50       2.45
b                        60               800          1200           13.67          1764.55       2.45
c                        30              1000          1500           28.63          3090.00       1.65
E-0001: ran 3 variants over 20 seeds
```

**Where the numbers come from.** Not from people. Player 1 is a fixed scripted stand-in for you
(`SimTests/Measure.cs`); it is the same for every variant and never reads the variant's values. Player 2 is
the game's own computer opponent, which does use them. The same record gives the same table every time. The
table can show that a variant makes rallies longer. It cannot show that the game feels better; that is what
playing is for. Each number is an average over the seeds. A run in which nobody scored has no hits per point: it is
left out of that average, and a line below the table says so. There is no test of whether two rows really differ.

**Where the values live.** In `Assets/tuning.json`, one whole number per name. A new game has
no such file and plays the defaults in the rules code. `experiment.py apply` is the only thing that writes
it; the same command records `tests/tapes/sample.json` again with the new values and puts the new hash in
`tests/expected.json`. Check C27 fails if the file is edited by hand:

```
C27  experiment contract FAIL     tuning.json differs from E-0001's applied values (paddle_speed); only `experiment.py apply` writes this file, so restore it from version control
```

The game asks Godot for that file (`res://Assets/tuning.json`), so that a finished program has it too
(`python tools/program.py make <game>`). It was seen there.

**The game refuses values it cannot run with.** Every value has a lowest and a highest allowed number in
`Assets/Sim/Pong/PongGame.cs`, and a name the game does not have is refused too. `approve` asks the game
before anything is approved; a variant with `paddle_speed` 0 gives:

```
PROBLEM E-0003: variant b: tuning: paddle_speed must be from 1 to 90000
```

**A round of the stand-in, to look at.** The same stand-in plays a whole round for the picture and the film of the game
(from the studio's folder). What it did lies in `.studio/round.json`, which is none of the game's own tapes:

```powershell
python tools/godot_run.py picture <game> --played
```

**A walk in words.** What somebody does, in a few lines such as `x to 560000`, `go to lamp`, `again each 50 until talk = 0` and
`mark the lamp burns`. The rules walk it, so it holds when a speed changes. `SimTests/Walk.cs` begins with all such lines:

```powershell
python tools/godot_run.py picture <game> --walk <file.txt>
```

The line `mark film` in it says where the ten seconds begin that the studio's page shows as the film of the game.

**The runner.** From this folder:

```powershell
dotnet run --project SimTests -- --tuning-defaults
dotnet run --project SimTests -- --measure --seeds=1,2,3 --ticks=3600
dotnet run --project SimTests -- --measure --seeds=1,2,3 --ticks=3600 --tuning=Assets/tuning.json
```

`--tuning-defaults` prints one line: the game's adjustable names with their defaults, and the counters a
measure can read.

```
{"defaults": {"ai_dead_zone": 1500, "ball_max_speed": 2200, "ball_speed_per_hit": 60, "ball_start_speed": 1000, "paddle_speed": 1200}, "counters": ["points", "score1", "score2", "ticks", "total_hits"]}
```

`--measure` plays the stand-in against the computer opponent and prints one line of counters per seed
(`MEASURE seed=1 points=3 score1=1 score2=2 ticks=3600 total_hits=29`). `--tuning=<file>` gives `--measure`,
`--smoke` and `--record-sample` a set of values; without it they use the defaults. A replay takes no
`--tuning`: a tape carries the values it was recorded with. A misspelt argument is an error, not a silent
run of something else (`ERROR: unknown argument '--mesure'`, exit code 1).

**Playing a variant.** `/playtest <this game dir> experiment E-0001 a` runs
`python tools/experiment.py play-file --project-dir <this game dir> E-0001 a`, which writes that variant's
values to `.studio/play/E-0001-a.json` (outside version control) and prints the path and the line that starts the
game with it: `python tools/godot_run.py play <this game dir> --tuning <that path> --variant E-0001/a`. None of the
game's tracked files change.

What you see on screen tells you what is being played:

- A small yellow tag in the top-right corner reads `variant E-0001/a`. It is there whether or not F3 shows the debug line.
- No tag: the game is playing its usual values.
- The whole window dark red with large text: the game is not playing at all. Close it and say so.

The dark red window starts `THIS IS NOT THE VARIANT` when the values asked for could not be used (the file
is missing or broken, it holds a number the game refuses, or the two flags were not written exactly as
below), or `This game's tuning file cannot be used` when the game's own `Assets/tuning.json`
is the broken one (check C27 would report the same file). Nothing moves; judge nothing from that run.

The game itself is told by two arguments behind the `--` that ends Godot's own: `--tuning=<file> --variant=<E-0001/a>`.
They are read strictly: in exactly that case, each once, each value behind its `=`. Another case (`--Tuning=`), a slip
(`--tunning=`), the value as the next argument (`--tuning <file>`), a flag given twice, or a value that starts with `-`
stops the game with the reason. A file that is named without its whole path is looked for in the game's folder.

The game never falls back to other values on its own. It prints the same in one line:
`tuning: E-0001/a {"paddle_speed": 900}` when the variant is playing,
`tuning: NOT E-0001/a (not playing): <reason>` when it is not, and `tuning:  (defaults)` (no label) for the
usual values. The boot test covers every refusal, that a refused game does not advance, and that the tag and the filled
window are drawn where they belong. It sees no colour and no word, so look at both in a window after a change to
`DebugOverlay.cs`.

```powershell
python tools/experiment.py list --project-dir <this game dir>     # every experiment and its status
python tools/experiment.py check --project-dir <this game dir>    # what check C27 reports
```

Do not edit a record after it is approved: the tool and C27 hold it to what was approved and run. Not
covered: experiments that change code or art, any statistics beyond averages, a screen in the game for
switching variants, and an automatic choice of winner.

## `game.json`: the game's identity

`game.json` is the one small file that says what this game is. Read it first. It is required, and check C7
fails if a field is missing or empty (the shape is defined in the studio's `tools/game_schema.py`).

| Field | Meaning |
|---|---|
| `slug` | project id: lowercase letters, digits and dashes |
| `title` | display name; Godot puts it on the window |
| `studio_version` | studio version the game was scaffolded with |
| `engine` | `godot` |
| `godot_version` | exact version of Godot, three numbers; check C7 fails if the project or `Game.csproj` says otherwise |
| `renderer` | optional: `forward_plus`, `mobile` or `gl_compatibility`; when present, check C7 fails if the project says otherwise |

To rename the game, edit `title` here and run `python tools/godot_run.py setup <this game dir>`: Godot writes it into
`project.godot`. Keep design intent in `docs/`, not here.

## Written by Godot

`project.godot`, `Assets/Scenes/Boot.tscn`, every `*.uid` and every `*.import` were written by Godot and are committed.
Change them through Godot, never by hand (controls C24 / P3):

```powershell
python tools/godot_run.py setup <this game dir>              # the title, after game.json was changed
python tools/godot_run.py sync <this game dir>               # the .uid and .import files, after a script or a picture was added or taken away
python tools/godot_run.py edit <this game dir> <script.gd>   # anything else: see Assets/Editor/README.md
```

`Game.csproj` was written once by hand; it belongs to the build, and the builder may not edit it (C5).
