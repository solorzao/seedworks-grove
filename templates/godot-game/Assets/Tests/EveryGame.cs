// Controls: C8 (boot smoke, Godot tier).
// What holds for every game, whatever it is: no ticket has to touch or read this file. A game's own tests lie in BootTest.cs,
// which says in Play how the rules can be made to hear something, and may say in Look what has to be on a picture, and in a file
// for each of its places and parts (ForestTest.cs).
// Those tests use, each with an await where it says so, what stands behind "helpers" below:
//   _runner.World.Sim, _runner.World.Tick, _runner.Tape   the game that runs. Each test begins with a new one
//   await Ticks(10, "what is wrong if they do not come"), await Until(() => game.Lives == 0, "the same"), await Seconds(0.2), await Frames(2)
//   await Step(20): exactly 20 ticks, one in each frame, and then the game stands still, so that no slow computer changes what is seen
//   await Replay(Recorded("sample.json")): it stands at the beginning of a recorded game, and Step, Until and Ticks play it, keys or not
//   await Skip(Recorded("sample.json"), 5400): it stands at this tick of a recorded game, and nearly nothing of the way there was drawn. That is for
//   a long way: the rules and the view live through every tick of it, in a fraction of the time. Step, Until and Ticks go on from there
//   Press(Key.W, true) and false; await Tap(Key.W): down and up at once, which a game that only looks at held keys does not see.
//   Once Step has stopped the game, a Tap is two ticks of it: one with the key down, and one with it up again
//   Press(place, true) and false for the mouse; await Click(control), await Type("text"), await Heard(): Play(true) until the rules know
//   await Restart("--tuning=" + NewFile("a.json", "{...}")); Only<T>(node), Under<T>(node): children; DrawnBy(item): where it has drawn
//   Played("Pick"): how often the game has played the sound or the tune of this field since it began. With Until: a sound at a hit
//   Check(ok, "what is wrong otherwise")
//
// Rule: "it compiles" is not "it boots". This loads the scene the project starts with, lets the
// game build itself and run in real time, and looks at it from outside: the game does not know it
// is being tested. It is given keys and clicks as a person gives them, and at most another command
// line. The results file is written last, so a run that ends early leaves none.
// Without a window nobody sees colours or words. Godot still knows which part of the window a node
// has drawn on, and that is looked at.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Game.Runtime;
using Game.Sim;
using Godot;

namespace Game.Tests
{
    public abstract partial class EveryGame : SceneTree
    {
        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] General =
        {
            Test("the game starts and ticks at its own pace", t => t.StartsAndTicks()),
            Test("the picture is drawn", t => t.IsDrawn()),
            Test("every picture in Assets/Art can be drawn", t => t.PicturesCanBeDrawn()),
            Test("the board has room for every line that somebody says", t => t.TalkHasRoom()),
            Test("the recorded tape ends in the same state", t => t.TapeReplays()),
            Test("F3 shows the debug line and hides it again", t => t.F3ShowsTheLine()),
            Test("F4 is slow motion", t => t.F4IsSlowMotion()),
            Test("F1 shows how the game runs and hides it again", t => t.F1ShowsHowItRuns()),
            Test("the game plays its own numbers when it is told nothing", t => t.PlaysItsOwnNumbers()),
            Test("a variant is played under its name", t => t.PlaysAVariant()),
            Test("numbers that cannot be used are not played", t => t.DoesNotPlayBadNumbers()),
            Test("every way to ask for a variant wrongly is refused", t => t.RefusesWrongFlags()),
            Test("F9 writes a bug report that replays to the same state", t => t.F9WritesABugReport()),
            Test("Escape leaves no bug report behind", t => t.EscapeLeavesNothing()),
            Test("keys used during a bug report do not reach the rules", t => t.KeysDoNotLeak()),
            Test("a bug report that cannot be written keeps its note", t => t.KeepsTheNote()),
            Test("the last 500 messages that Godot printed are kept", t => t.KeepsTheLog()),

            Test("no sound has a fault that somebody would hear", t => t.SoundsAreSound()),
            Test("sounds can be turned down, switched off and held", t => t.SoundsObey()),
            Test("a tune is played round and round", t => t.TuneIsPlayed()),
            Test("the tune makes room for a great moment", t => t.TuneMakesRoom()),
        };

        /// <summary>The game's own: every list of tests in BootTest, whichever file it stands in, and All first. Nobody lists these files.</summary>
        private static KeyValuePair<string, Func<BootTest, Task>>[] Own => typeof(BootTest)
            .GetFields(BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly)
            .Where(list => list.FieldType == typeof(KeyValuePair<string, Func<BootTest, Task>>[]))
            .OrderBy(list => list.Name == "All" ? "" : list.Name, StringComparer.Ordinal)
            .SelectMany(list => (KeyValuePair<string, Func<BootTest, Task>>[])list.GetValue(null)).ToArray();

        private static KeyValuePair<string, Func<BootTest, Task>>[] All => Own.Concat(General).Concat(Framed).ToArray();

        /// <summary>Do something that the rules are told of, such as holding a key, and with false let go of it.</summary>
        protected abstract void Play(bool on);

        /// <summary>Look at a picture of the window, taken a moment ago. A run without a window has none.</summary>
        protected virtual void Look(Image picture)
        {
            Color first = picture.GetPixel(0, 0);
            for (int y = 0; y < picture.GetHeight(); y += 4)
                for (int x = 0; x < picture.GetWidth(); x += 4) if (!picture.GetPixel(x, y).IsEqualApprox(first)) return;
            throw new CheckFailed("the picture has one colour and nothing on it");
        }

        // Values of this game: one that it can play, and two that it must refuse.
        private static readonly string Good = Value(true);
        private static readonly string RefusedValue = Value(false);
        private const string UnknownName = "{\"no_such_number\": 5}";

        private static readonly StringName NoSuchSetting = "no/such/setting";

        private readonly HashSet<Key> _down = new HashSet<Key>();
        protected string _dir; // for what a test writes
        protected SimRunner _runner;
        private Tape _recorded; // what Step plays, or null
        private ILookup<int, Command> _pressed; // its commands, by their tick
        protected DebugOverlay _overlay;
        protected BugReporter _reporter;

        public override void _Initialize()
        {
            OS.LowProcessorUsageModeSleepUsec = 1000; // without a window Godot sleeps 7 ms in each frame, and most tests wait for frames
            RunAll();
        }

        private async void RunAll()
        {
            int code = 1;
            try
            {
                string results = Argument("--results=");
                string run = Argument("--run=");
                // A blank in it on purpose: real paths have them. Its whole name, as the game gives it back: Windows can shorten one (RUNNER~1).
                _dir = Path.GetFullPath(Directory.CreateTempSubdirectory("boot test ").FullName);
                await Frames(1); // before that Godot would set the size once more
                Root.Size = new Vector2I(1280, 720); // without a window it is 64 x 64, and no button has room in that
                if (Own.Length == 0) throw new CheckFailed("the game has no test of its own");
                List<string> lines = new List<string>();
                int passed = 0;
                foreach (KeyValuePair<string, Func<BootTest, Task>> test in All)
                {
                    string message = "";
                    try
                    {
                        await Start();
                        await test.Value((BootTest)this);
                        passed++;
                    }
                    catch (Exception e)
                    {
                        message = e is CheckFailed ? e.Message : e.GetType().Name + ": " + e.Message;
                    }
                    Stop();
                    GD.Print((message == "" ? "  PASS  " : "  FAIL  ") + test.Key + (message == "" ? "" : ": " + message));
                    lines.Add("{\"name\": " + MiniJson.Quote(test.Key) + ", \"passed\": " + (message == "" ? "true" : "false")
                        + ", \"message\": " + MiniJson.Quote(message) + "}");
                }
                File.WriteAllText(results, "{\"run\": " + MiniJson.Quote(run) + ", \"total\": " + All.Length + ", \"passed\": " + passed
                    + ", \"tests\": [" + string.Join(", ", lines) + "]}\n");
                code = passed == All.Length && passed > 0 ? 0 : 1;
            }
            catch (Exception e)
            {
                GD.PushError("BootTest: " + e.Message);
            }
            try { if (_dir != null) Directory.Delete(_dir, true); } catch (Exception) { /* leave it; harmless */ }
            Quit(code);
        }

        // ------------------------------------------------------------ tests
        private async Task StartsAndTicks()
        {
            string[] told = OS.GetCmdlineArgs().Concat(OS.GetCmdlineUserArgs()).ToArray(); // before the `--` and behind it
            Check(_runner.Arguments.SequenceEqual(told) && _reporter.Arguments.SequenceEqual(told),
                "the game was started with " + string.Join(" ", told) + " and knows of " + string.Join(" ", _runner.Arguments) + " / " + string.Join(" ", _reporter.Arguments));

            await Seconds(1.0);
            int tickBefore = _runner.World.Tick;
            Check(tickBefore > 0, "the simulation did not tick in one second");

            // It must keep ticking, and never faster than 60 Hz of real time: the frame rate (over
            // 100 without a window) must not leak into the simulation.
            ulong timeBefore = Time.GetTicksUsec();
            await Seconds(1.0);
            int stepped = _runner.World.Tick - tickBefore;
            double elapsed = (Time.GetTicksUsec() - timeBefore) / 1000000.0;
            Check(stepped > 0, "the simulation stopped ticking");
            // Slack: one frame's delta from before the window can count (at most 8 steps), plus rounding.
            Check(stepped <= elapsed * SimRunner.TicksPerSecond + 9.0, stepped + " ticks in " + elapsed.ToString("0.00") + " seconds is faster than 60 a second");

            string problem = _runner.World.Sim.Validate();
            Check(problem == null, "the simulation state is not valid: " + problem);
        }

        private async Task IsDrawn()
        {
            CanvasItem[] flat = Under<CanvasItem>(CurrentScene).Where(item => !_overlay.IsAncestorOf(item) && !_reporter.IsAncestorOf(item) && !Frame.Now.IsAncestorOf(item)).ToArray();
            int drawn = 0;
            foreach (CanvasItem item in flat) item.Draw += () => drawn++;
            await Seconds(0.3);
            if (Root.GetCamera3D() == null || !Under<GeometryInstance3D>(CurrentScene).Any(item => item.IsVisibleInTree())) // no game in three dimensions
            {
                Check(drawn > 1, "the view was drawn " + drawn + " times in 0.3 seconds");
                Check(flat.Any(item => IsInstanceValid(item) && DrawnBy(item).HasArea()), "the view draws nothing");
            }
            Check(0 < _overlay.Layer && _overlay.Layer < _reporter.Layer, "the debug line does not lie over the game, or the question of a bug report not over both");
        }

        /// <summary>Those that the game shows later or seldom, too. Drawn small and then larger at once, turned, and drawn out.</summary>
        private async Task PicturesCanBeDrawn()
        {
            string[] names = typeof(Art).Assembly.GetManifestResourceNames().Where(name => name.StartsWith("Art/", StringComparison.Ordinal) && name != "Art/words.ttf").Select(name => name.Substring(4)).ToArray(); // those are its letters
            Stop(); // a game that runs makes more objects meanwhile, such as the picture of a ship that comes into sight only now
            await Frames(3);
            double objects = Performance.GetMonitor(Performance.Monitor.ObjectCount);
            List<string> problems = new List<string>();
            foreach (string name in names.Append("not there"))
            {
                Node2D canvas = new Node2D();
                Art art = new Art(canvas);
                string problem = "it was not drawn";
                canvas.Draw += () =>
                {
                    try
                    {
                        art.Begin(new Vector2(960f, 540f));
                        art.Draw(name, new Vector2(480f, 270f), 1f, new Vector2(0.1f, -0.1f));
                        art.Draw(name, new Vector2(480f, 270f));
                        art.DrawLong(name, new Vector2(480f, 270f), 0f, 0f, 20f);
                        problem = "";
                    }
                    catch (Exception e) { problem = e.Message; }
                };
                Root.AddChild(canvas);
                await Frames(3);
                Rect2 drawn = DrawnBy(canvas);
                canvas.Free();
                if (name == "not there") Check(problem == "there is no Assets/Art/not there.svg in the program", "of a file that is not there it says: " + problem);
                else if (problem != "" || !drawn.HasArea()) problems.Add(name + ": " + problem);
            }
            Check(problems.Count == 0, string.Join("; ", problems));
            Check(Performance.GetMonitor(Performance.Monitor.ObjectCount) <= objects, "pictures that are not drawn any more leave objects of Godot's behind");
        }

        private async Task TapeReplays()
        {
            await Heard();
            await Ticks(12, "the game does not go on while it is played"); // in ticks, not seconds: on a slow computer what was moved is at its edge by then, and nothing shows there
            // Now too: a command that is a tick late on the tape can lead to the same place in the end.
            Check(_runner.Tape.Replay().StateHash() == _runner.World.StateHash(), "in the middle of the game the replay of the tape is in another state than the game");
            Play(false);
            await Seconds(0.3);
            Tape tape = Tape.FromJson(_runner.Tape.ToJson());
            Check(tape.Entries.Count > 0, "nothing was recorded although the game was played");
            Check(tape.Ticks == _runner.World.Tick, "the tape has " + tape.Ticks + " ticks, the game " + _runner.World.Tick);
            string hash = _runner.World.StateHash();
            Check(tape.Replay().StateHash() == hash, "the replay of the tape ends in another state than the game");
            await Replay(tape);
            await Until(() => _runner.World.Tick == tape.Ticks, "the end of the tape does not come");
            Check(_runner.World.StateHash() == hash, "the tape ends in another state when the window plays it");
            await Ticks(2, "after Step or Replay the game stands still, and Ticks waits for nothing");
            await Replay(tape);
            await Skip(tape, tape.Ticks);
            Check(_runner.World.StateHash() == hash && _runner.Tape.Replay().StateHash() == hash, "the tape ends in another state when its way is not drawn");

            // A step that fails is the last one, and it is on the tape: so the replay fails at the same place. Its frames are
            // made by hand here, because Godot would print the error, and that counts as a fault of the game.
            _runner.SetProcess(false);
            _runner.Restart(1);
            Faulty rules = new Faulty();
            typeof(SimRunner).GetProperty("World").SetValue(_runner, new World(1, rules));
            for (int frame = 0; frame < 2; frame++)
            {
                try { _runner._Process(0.1); } catch (NotSupportedException) { /* the one from below */ }
            }
            Check(_runner.Tape.Ticks == 1, "after a first step that failed the tape has " + _runner.Tape.Ticks + " ticks");
            Check(rules.Steps == 1, "the game went on after a step that failed");
        }

        /// <summary>Play(true), and wait until the rules were told of it.</summary>
        protected async Task Heard()
        {
            int before = _runner.Tape.Entries.Count;
            ulong late = Time.GetTicksUsec() + 20000000;
            Play(true);
            while (_runner.Tape.Entries.Count == before)
            {
                Check(Time.GetTicksUsec() < late, "the rules are told nothing of what the test does (Play in BootTest.cs)");
                await Next();
            }
        }

        /// <summary>Rules that cannot make a step.</summary>
        private sealed class Faulty : ISimulation
        {
            public int Steps;

            public void Start(Rng rng) { }

            public void Step(IReadOnlyList<Command> commands, Rng rng)
            {
                Steps++;
                throw new NotSupportedException();
            }

            public void Write(StateWriter writer) { }

            public string Validate() { return null; }
        }

        private async Task F3ShowsTheLine()
        {
            Shows(OverlayDraw.Nothing, "at the start");
            await Tap(Key.F3);
            Shows(OverlayDraw.LineOnly, "after F3");
            await Tap(Key.F3);
            Shows(OverlayDraw.Nothing, "after F3 twice");

            for (int frame = 0; frame < 3; frame++)
            {
                Thread.Sleep(400); // a slow game
                await Frames(1);
            }
            await Frames(1);
            Check(_overlay.FramesPerSecond < 15f, "after frames of 0.4 seconds the line says " + _overlay.FramesPerSecond + " frames per second");
            for (int frame = 0; frame < 200; frame++) _overlay._Process(1.0 / 60.0); // as with --fixed-fps: every frame is a tick, however long it takes
            Check(Mathf.RoundToInt(_overlay.FramesPerSecond) == 60, "with 60 frames for each second of the game the line says " + _overlay.FramesPerSecond);
        }

        /// <summary>The overlay says that it has drawn this, and it has drawn in the places where this belongs.</summary>
        private void Shows(OverlayDraw expected, string when)
        {
            Check(_overlay.Drawn == expected, when + " " + _overlay.Drawn + " is drawn");
            Rect2 window = Root.GetVisibleRect();
            Rect2 drawn = DrawnBy(Only<Node2D>(_overlay));
            bool left = drawn.HasArea() && drawn.Position.X < window.Size.X * 0.1f, right = drawn.HasArea() && drawn.End.X > window.Size.X * 0.9f;
            string where = when + " " + expected + " is drawn at " + drawn;
            Check(left == (expected == OverlayDraw.LineOnly || expected == OverlayDraw.TagAndLine || expected == OverlayDraw.Blocked), where + ", so the left side is wrong");
            Check(right == (expected == OverlayDraw.TagOnly || expected == OverlayDraw.TagAndLine || expected == OverlayDraw.Blocked), where + ", so the right side is wrong");
            if (expected == OverlayDraw.Blocked) Check(drawn.Encloses(window), where + ", and that is not the whole window");
        }

        private async Task F1ShowsHowItRuns()
        {
            Pulse pulse = Only<Pulse>(CurrentScene);
            Check(!pulse.Shown && Pulse.Lately() == "", "where nobody asked for it the game measures itself, or shows it");
            await Tap(Key.F1);
            Check(pulse.Shown && DrawnBy(Only<Node2D>(pulse)).HasArea(), "F1 shows nothing");
            await Until(() => Pulse.Lately().Split('\n').Length > 3, "no second is measured");
            string line = Pulse.Lately().Split('\n')[2];
            Check(new[] { "at", "tick", "fps", "slow", "cpu_ms", "gpu_ms", "rules_ms", "cpu", "gpu", "memory", "graphics", "draws", "triangles", "nodes", "garbage" }.All(name => line.Contains("\"" + name + "\": ")), "a second reads " + line);
            Check(!line.Contains("idle"), "the game runs, and a second of it reads " + line);
            _runner.Resting = true;
            await Until(() => Pulse.Lately().Contains("\"idle\": true"), "a second in which the game stands still is not marked");
            _runner.Resting = false;
            await Tap(Key.F1);
            Check(!pulse.Shown && !Only<Node2D>(pulse).Visible, "F1 does not hide it again");

            string bugs = Path.Combine(_dir, "it stutters");
            _reporter.Arguments = new[] { BugReporter.BugsArg + bugs };
            await Tap(Key.F9);
            await Frames(4);
            await Type("it stutters");
            await Tap(Key.Enter);
            string kept = File.ReadAllText(Path.Combine(Directory.GetDirectories(bugs).Single(), "pulse.jsonl"));
            Check(kept.StartsWith("{\"pulse\": 1") && kept.Contains(line), "a bug report does not say how the game ran: " + kept);
        }

        private async Task F4IsSlowMotion()
        {
            // At full speed half a second is 30 ticks. A computer that is busy with something else can lose some of them.
            int normal = 0;
            for (int i = 0; i < 4 && normal <= 15; i++) normal = await TicksIn(0.5);
            Check(normal > 15, normal + " ticks in half a second");
            await Tap(Key.F4);
            int slow = 0;
            for (int i = 0; i < 4 && slow == 0; i++) slow = await TicksIn(0.5);
            Check(slow > 0 && slow <= 15, slow + " ticks in half a second of slow motion");
            await Tap(Key.F4);
            Check(_runner.TimeScale == 1f, "after F4 twice the game runs at " + _runner.TimeScale + " times its speed");
        }

        /// <summary>
        /// The numbers in Assets/tuning.json when the game has one (after `experiment.py apply`),
        /// otherwise nothing set. Never a variant, never an error.
        /// </summary>
        private async Task PlaysItsOwnNumbers()
        {
            string own = ProjectSettings.GlobalizePath(TuningSource.ShippedPath);
            Tuning expected = File.Exists(own) ? Tuning.Load(own) : Tuning.Default;
            Plays(expected, "");
            await Ticks(5, "the game does not tick");

            // The same with files that a test may write.
            Tuning good = TuningSource.Load(new string[0], NewFile("tuning.json", Good));
            Check(!TuningSource.Blocked && TuningSource.Label == "" && good.Equals(Tuning.FromJson(Good)), "a good file of the game's own gives " + good.ToJson().Trim() + ", " + TuningSource.Error);
            Tuning none = TuningSource.Load(new string[0], Path.Combine(_dir, "not there.json"));
            Check(!TuningSource.Blocked && none.Equals(Tuning.Default), "no file of the game's own gives " + none.ToJson().Trim() + ", " + TuningSource.Error);

            string bad = NewFile("bad tuning.json", UnknownName);
            Tuning refused = TuningSource.Load(new string[0], bad);
            Check(TuningSource.Blocked && TuningSource.Asked == "" && refused.Equals(Tuning.Default), "a bad file of the game's own is played");
            Check(TuningSource.ScreenMessage().SequenceEqual(new[] { "This game's tuning file cannot be used", TuningSource.Error, "Close the game and tell Claude." }),
                "the screen says " + string.Join(" / ", TuningSource.ScreenMessage()));
            Printed("tuning: this game's tuning file cannot be used (not playing): " + bad + ": ");
            TuningSource.Load(new string[0], "res://game.json"); // a file of the game that holds no such numbers: it is found and read
            Check(TuningSource.Error.StartsWith("res://game.json: tuning: "), "a file inside the game: " + TuningSource.Error);
        }

        private async Task PlaysAVariant()
        {
            await Restart("--tuning=" + NewFile("good.json", Good), "--variant=E-0001/a");
            Plays(Tuning.FromJson(Good), "E-0001/a");
            Printed("tuning: E-0001/a " + (Tuning.FromJson(Good).Equals(Tuning.Default) ? "(defaults)" : Good)); // a game may have no such number at all
            await Ticks(5, "the game does not tick");
            Shows(OverlayDraw.TagOnly, "with a variant");
            await Tap(Key.F3);
            Shows(OverlayDraw.TagAndLine, "with a variant and after F3");

            await Restart("--tuning=" + NewFile("good.json", Good));
            Plays(Tuning.FromJson(Good), "variant");
        }

        private async Task DoesNotPlayBadNumbers()
        {
            string missing = Path.Combine(_dir, "no such folder", "E-0001-a.json");
            await Restart("--tuning=" + missing, "--variant=E-0001/a", "--bugs=" + _dir);
            Check(_runner.Blocked, "the game would play");
            Printed("tuning: NOT E-0001/a (not playing): file not found: " + missing);
            int ticks = await TicksIn(0.4);
            Check(ticks == 0 && _runner.World.Tick == 0 && _runner.Tape.Ticks == 0, "the game played " + _runner.World.Tick + " ticks");
            Shows(OverlayDraw.Blocked, "without the file");
            await Tap(Key.F3);
            Shows(OverlayDraw.Blocked, "without the file and after F3");
            await Tap(Key.F9);
            Check(Root.GuiGetFocusOwner() == null, "F9 asks for a bug report of a game that is not playing");
        }

        private Task RefusesWrongFlags()
        {
            string good = "--tuning=" + NewFile("good.json", Good);
            string other = "--tuning=" + NewFile("other.json", Good);
            string broken = NewFile("broken.json", Good.Substring(0, Good.Length - 1));
            string unknown = NewFile("unknown.json", UnknownName);
            string refused = NewFile("refused.json", RefusedValue);
            const string label = "--variant=E-0001/a";
            // the label it is refused under, how the reason begins, the command line
            Refused("E-0001/a", "no file path in --tuning=", label, "--tuning=");
            Refused("E-0001/a", "no file path in --tuning=--commit=1", "--tuning=--commit=1", label);
            Refused("E-0001/a", "--variant was given without --tuning=<file>", label);
            Refused("E-0001/a", broken + ": ", "--tuning=" + broken, label);
            Refused("E-0001/a", unknown + ": ", "--tuning=" + unknown, label);
            Refused("variant", refused + ": ", "--tuning=" + refused);
            Refused("variant", "no label in --variant=", good, "--variant=");
            Refused("variant", "no label in --variant=--commit=1", good, "--variant=--commit=1");
            Refused("E-0001/a", "--tuning was given twice", good, label, other);
            Refused("E-0001/a", "--tuning was given 3 times", good, label, other, good);
            Refused("E-0001/a", "--variant was given twice", good, label, "--variant=E-0001/b");
            foreach (string wrong in new[] { "--Tuning=x", "-tuning=x", "\u2013tuning=x", "tuning=x", "/tuning=x", "+tuning=x", "\"--tuning=x\"", "--tuning", "--tuning-file=x",
                "--game-tuning=x", "--tunning=x", "--tuing=x", "--tuninng=x", "--tunign=x", "--tubing=x", "--VARIANT=E-0001/b", "--variants=E-0001/b", "--varient=E-0001/b", "--my_Varaint=E-0001/b",
                "-studioTuning", "-studioVariant", "--studio-tuning=x", "--studio_variant=x" })
            {
                Refused("E-0001/a", "the argument " + wrong + " is not accepted; write exactly --tuning=<file> --variant=<E-0001/a>", good, label, wrong);
                Refused("variant", "the argument " + wrong + " is not accepted; ", wrong, "x.json");
            }
            foreach (string foreign in new[] { "", "--", "x.json", "--bugs=C:/tuning/variant/bugs", "--commit=tuning", "--picture=tuning.png", "--results=x", "--run=1", "--ticks=5", "--timing", "--script", "res://tuning.cs" })
            {
                TuningSource.Load(new[] { foreign }, NewFile("shipped.json", Good));
                Check(!TuningSource.Blocked, foreign + " has nothing to do with a variant and is refused: " + TuningSource.Error);
            }

            // The reason says where a file was looked for, and it is never too long to be drawn.
            Refused("variant", "file not found: " + Path.GetFullPath("nowhere.json"), "--tuning=nowhere.json");
            string endless = NewFile("endless.json", "{\"" + new string('x', 200000) + "\": 5}");
            Refused("variant", endless + ": tuning: unknown value 'xxx", "--tuning=" + endless);
            Check(TuningSource.Error.Length < 600, "the reason has " + TuningSource.Error.Length + " characters");
            return Task.CompletedTask;
        }

        /// <summary>The command line is refused by name, although the file the game ships is good.</summary>
        private void Refused(string asked, string reason, params string[] arguments)
        {
            string what = string.Join(" ", arguments) + ": ";
            Tuning returned = TuningSource.Load(arguments, NewFile("shipped.json", Good));
            Check(TuningSource.Blocked, what + "the game would play");
            Check(TuningSource.Error.StartsWith(reason, StringComparison.Ordinal), what + "the reason is " + TuningSource.Error);
            Check(TuningSource.Label == "" && TuningSource.Asked == asked, what + "asked for " + TuningSource.Asked + ", label " + TuningSource.Label);
            Check(returned.Equals(Tuning.Default), what + "the values of a refused file came back");
            Check(TuningSource.ScreenMessage().SequenceEqual(new[] { "THIS IS NOT THE VARIANT", asked, TuningSource.Error, "Close the game and tell Claude." }),
                what + "the screen says " + string.Join(" / ", TuningSource.ScreenMessage()));
            Printed("tuning: NOT " + asked + " (not playing): " + reason);
        }

        private async Task F9WritesABugReport()
        {
            const string note = "s w \"ball\" \\ h\u00e4ngt";
            bool window = DisplayServer.GetName() != "headless";
            Vector2I size = Root.Size;
            string bugs = Path.Combine(_dir, "bug reports");
            await Restart("--tuning=" + NewFile("good.json", Good), "--variant=E-0001/a", "--bugs=" + bugs, "--commit=0a1b2c3+changes");
            await Heard();
            await Ticks(10, "the game does not tick");
            Play(false);
            await Ticks(5, "the game does not tick");

            GD.Print("printed before the bug report");
            Press(Key.F9, true);
            Press(Key.F9, false);
            await Frames(2); // one until the game sees the key, and the end of that one, which draws the picture
            if (window) Root.Size = size / 2; // right behind F9: the picture has to be the one from before
            await Frames(4);
            int tick = _runner.World.Tick;
            string hash = _runner.World.StateHash();
            LineEdit asked = Root.GuiGetFocusOwner() as LineEdit;
            Check(asked != null, "F9 does not ask for a note");
            await Type(note);
            await Click(asked, MouseButton.Right);
            Check(!asked.IsMenuVisible(), "a right click opens a menu over the note: the Escape that is meant for it would throw the bug report away");
            await Seconds(0.1);
            Check(_runner.World.Tick == tick, "the game went on while the note was written");
            Check(!Directory.Exists(bugs), "something was written before Enter");
            GD.Print("printed during the bug report");
            await Tap(Key.Enter);
            Check(Root.GuiGetFocusOwner() == null, "the question is still there after Enter");
            Printed("Bug bundle written: " + bugs);
            await Ticks(5, "the game does not go on after the report");

            string[] made = Directory.GetDirectories(bugs);
            Check(made.Length == 1, made.Length + " bug reports were written");
            string dir = made[0];
            Check(Regex.IsMatch(Path.GetFileName(dir), "^[0-9]{8}T[0-9]{6}Z$"), "the folder is called " + Path.GetFileName(dir));
            string files = string.Join(" ", Directory.GetFiles(dir).Select(Path.GetFileName).OrderBy(name => name, StringComparer.Ordinal));
            Check(files == "log.txt meta.json " + (window ? "screenshot.png " : "") + "state.json tape.json", "the bug report holds " + files);
            foreach (string json in new[] { "meta.json", "state.json", "tape.json" }) // Python's json refuses a byte order mark
                Check(File.ReadAllBytes(Path.Combine(dir, json))[0] == '{', json + " does not begin with {");

            Dictionary<string, object> meta = Json(dir, "meta.json");
            Is(meta, "note", note);
            Is(meta, "seed", _runner.Seed);
            Is(meta, "tick", tick);
            Is(meta, "stateHash", hash);
            Is(meta, "gitCommit", "0a1b2c3+changes");
            Is(meta, "screenshot", window ? "screenshot.png" : "none, the game had no window");
            Check(Regex.IsMatch(meta["godotVersion"].ToString(), "^4\\.[0-9]+\\.[0-9]+"), "godotVersion is " + meta["godotVersion"]);
            Check(Regex.IsMatch(meta["utc"].ToString(), "^20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"), "utc is " + meta["utc"]);
            Dictionary<string, object> state = Json(dir, "state.json");
            Is(state, "tick", tick);
            Is(state, "seed", _runner.Seed);
            Is(state, "hash", hash);
            if (window)
            {
                Root.Size = size;
                using (Image picture = Image.LoadFromFile(Path.Combine(dir, "screenshot.png")))
                {
                    Check(picture.GetSize() == size, "the picture is of " + picture.GetSize() + " and the window was " + size);
                    Look(picture);
                }
            }
            string log = File.ReadAllText(Path.Combine(dir, "log.txt"));
            Check(log.Contains("printed before the bug report"), "log.txt does not hold what was printed before F9");
            Check(!log.Contains("printed during the bug report"), "log.txt goes on after F9");

            Tape tape = Tape.Load(Path.Combine(dir, "tape.json"));
            Check(tape.Entries.Count > 0, "the tape of the bug report is empty although the game was played");
            Check(tape.Tuning.Equals(Tuning.FromJson(Good)), "the tape carries " + tape.Tuning.ToJson().Trim() + " and not the values that were played");
            World replay = tape.Replay();
            Check(replay.StateHash() == hash, "the replay of the bug report ends in another state than the game");
            Is(state, "canonical", replay.CanonicalState());

            // A second one at once, saved with the mouse: it does not write over the first.
            await Tap(Key.F9);
            await Click(Under<Button>(_reporter).Single(button => button.Text == "Save bundle"));
            Check(Directory.GetDirectories(bugs).Length == 2, "a second bug report at once was not written beside the first");
            Check(Json(dir, "meta.json")["note"].Equals(note), "the second bug report was written over the first");

            // The X of the window, when a note is typed and when none is.
            await Tap(Key.F9);
            Root.PropagateNotification((int)Node.NotificationWMCloseRequest);
            Check(Directory.GetDirectories(bugs).Length == 2, "a question that nobody answered was saved when the window was closed");
            await Type(note);
            Root.PropagateNotification((int)Node.NotificationWMCloseRequest);
            made = Directory.GetDirectories(bugs);
            Check(made.Length == 3 && made.All(one => one == dir || Json(one, "meta.json")["note"].Equals(note) || Json(one, "meta.json")["note"].Equals("")),
                "the note was lost when the window was closed");
        }

        private async Task EscapeLeavesNothing()
        {
            Check(BugReporter.BugsFolder(new string[0]) == ProjectSettings.GlobalizePath("res://") + "bugs", "without --bugs the folder is " + BugReporter.BugsFolder(new string[0]));
            Check(BugReporter.Commit(new string[0]) == "unknown", "without --commit the commit is " + BugReporter.Commit(new string[0]));
            string bugs = Path.Combine(_dir, "cancelled");
            await Restart("--bugs=" + bugs);
            await Tap(Key.F9);
            await Type("no");
            await Tap(Key.Escape);
            Check(Root.GuiGetFocusOwner() == null, "the question is still there after Escape");
            await Ticks(5, "the game does not go on after Escape");
            Check(!Directory.Exists(bugs), "Escape left something behind");
            await Tap(Key.F9);
            Check(Root.GuiGetFocusOwner() is LineEdit asked && asked.Text == "", "after Escape the next question is not an empty one");
            await Click(Under<Button>(_reporter).Single(button => button.Text == "Cancel"));
            Check(Root.GuiGetFocusOwner() == null, "the question is still there after a click on Cancel");
            await Ticks(5, "the game does not go on after a click on Cancel");
            Check(!Directory.Exists(bugs), "a click on Cancel left something behind");
        }

        private async Task KeysDoNotLeak()
        {
            const string letters = "abcdefghijklmnopqrstuvwxyz"; // some of them are keys of the game
            await Restart("--bugs=" + Path.Combine(_dir, "held"));
            await Heard();
            await Ticks(5, "the game does not tick");
            await Tap(Key.F9);
            int before = _runner.Tape.Entries.Count;
            await Type(letters);
            await Seconds(0.1);
            Check(((LineEdit)Root.GuiGetFocusOwner()).Text == letters, "in the middle of the game the note reads " + ((LineEdit)Root.GuiGetFocusOwner()).Text);
            await Tap(Key.Enter);
            await Ticks(10, "the game does not go on");
            Check(_runner.Tape.Entries.Count == before, "what was done before the bug report or during it reaches the rules behind it: "
                + string.Join(", ", _runner.Tape.Entries.Skip(before).Select(entry => entry.Command.ToString())));
            Play(false);
            await Frames(1); // only now is the key up for the game: before that a slow frame can make its ticks with the key down
            await Ticks(2, "the game does not go on");
            await Heard();
        }

        private async Task KeepsTheNote()
        {
            string file = NewFile("a file and no folder", "");
            await Restart("--bugs=" + file);
            await Tap(Key.F9);
            await Type("keep me");
            await Tap(Key.Enter);
            Check(Root.GuiGetFocusOwner() is LineEdit note && note.Text == "keep me", "the note is gone although the bug report could not be written");
            Printed("Bug bundle NOT written: ");
            Check(Asks("Not saved: "), "the question does not say that the bug report could not be written");
            await Tap(Key.Escape);
            await Ticks(5, "the game does not go on after Escape");

            await Tap(Key.F9);
            LineEdit full = (LineEdit)Root.GuiGetFocusOwner();
            full.Text = new string('x', 199);
            full.CaretColumn = 199;
            await Type("y");
            Check(!Asks("Only 200 characters fit."), "the note is called too long while it still fits");
            await Type("z");
            Check(full.Text.Length == 200 && full.Text.EndsWith("xy", StringComparison.Ordinal), "of a note with 201 characters are left " + full.Text.Length);
            Check(Asks("Only 200 characters fit."), "nothing says that a note is cut off");
        }

        /// <summary>The question of a bug report shows a line that begins like this.</summary>
        private bool Asks(string start)
        {
            return Under<Label>(_reporter).Any(label => label.IsVisibleInTree() && label.Text.StartsWith(start, StringComparison.Ordinal));
        }

        private async Task KeepsTheLog()
        {
            GD.Print("printed by the game\nin two lines");
            Printed("printed by the game\nin two lines");
            ProjectSettings.GetSettingWithOverride(NoSuchSetting); // Godot warns about it
            Printed("WARNING: ");
            Check(LogBuffer.Snapshot().Any(message => message.Contains("no/such/setting") && message.Contains("\n   at: ")), "a warning of Godot itself is not in the log with its place");
            await Task.Run(() => GD.Print("printed by another thread"));
            Printed("printed by another thread");

            // Errors and exceptions come the same way as that warning. Printed, they would count as faults of the game, so the
            // log is told of them as Godot does it: the text of an exception that nobody caught is in `code`, its lines end as on Windows.
            double objects = Performance.GetMonitor(Performance.Monitor.ObjectCount);
            using (LogBuffer.Listener listener = new LogBuffer.Listener())
            {
                listener._LogError("Somewhere", "Some.cs", 7, "System.Exception: nobody caught this\r\n   at Game.Some.Where()", "", false, (int)Logger.ErrorType.Error, Engine.CaptureScriptBacktraces());
                listener._LogError("somewhere", "some.cpp", 7, "the condition", "the reason", false, (int)Logger.ErrorType.Error, Engine.CaptureScriptBacktraces());
            }
            Printed("ERROR: System.Exception: nobody caught this\n   at Game.Some.Where()\n   at: Somewhere (Some.cs:7)\n   C# backtrace (most recent call first):");
            Printed("ERROR: the reason\n   at: somewhere (some.cpp:7)");
            // What is left to .NET's clean-up is freed on another thread, and that can crash the game.
            Check(Performance.GetMonitor(Performance.Monitor.ObjectCount) <= objects, "an error leaves objects of Godot's behind");

            const int each = 20000; // enough for the threads to get in each other's way
            Thread[] threads = Enumerable.Range(0, 4).Select(t => new Thread(() => { for (int i = 0; i < each; i++) LogBuffer.Add(t + ":" + i + ":\nand a second line"); })).ToArray();
            foreach (Thread thread in threads) thread.Start();
            foreach (Thread thread in threads) thread.Join();
            string[] kept = LogBuffer.Snapshot().Where(message => message.EndsWith(":\nand a second line", StringComparison.Ordinal)).ToArray();
            Check(kept.Length == 500, "the log holds " + kept.Length + " messages");
            for (int t = 0; t < 4; t++)
            {
                int[] seen = kept.Where(message => message.StartsWith(t + ":", StringComparison.Ordinal)).Select(message => int.Parse(message.Split(':')[1])).ToArray();
                Check(seen.SequenceEqual(Enumerable.Range(each - seen.Length, seen.Length)), "messages of one thread are missing or in another order");
            }
        }

        // ------------------------------------------------------------ sounds
        private Task SoundsAreSound()
        {
            List<string> problems = new List<string>();
            foreach (Ear sound in Ear.All()) problems.AddRange(sound.Listen().Faults.Select(what => sound.Name + ": " + what));
            Check(problems.Count == 0, string.Join("; ", problems) + " (python tools/godot_run.py sounds <game> shows all of them)");
            string Of(float[] wave, bool loops) { return string.Join("; ", new Ear { Name = "", Sound = wave, Wave = wave, Loops = loops }.Listen().Faults); }
            float[] good = Waves.Hum(), cut = good.Skip(30).Take(good.Length / 2 - 37).ToArray();
            Check(Of(Waves.Knock(), false) == "" && Of(good, true) == "", "a good sound is called a bad one");
            Check(Of(cut, false).Contains("begins with a click") && Of(cut, false).Contains("ends with a click") && Of(cut, true).Contains("seam"), "of a sound that is cut off it says: " + Of(cut, true));
            Check(Of(new float[5000], false).Contains("nobody can hear it") && Of(good.Select(one => one * 2f).ToArray(), true).Contains("cut off at 1"), "silence, or what is too loud, is not found");
            return Task.CompletedTask;
        }

        private async Task SoundsObey()
        {
            Stop();
            (float effects, float music, bool off) = (Sounds.Effects, Sounds.Music, Sounds.Off);
            Sounds sounds = new Sounds();
            Root.AddChild(sounds);
            try
            {
                float[] hum = Waves.Hum(440f);
                float Volume() { return Mathf.Max(AudioServer.GetBusPeakVolumeLeftDb(0, 0), AudioServer.GetBusPeakVolumeRightDb(0, 0)); } // what comes out of the computer
                async Task<bool> Becomes(bool loud)
                {
                    for (int i = 0; i < 300 && Volume() > -40f != loud; i++) { sounds.Loop(hum, 1f); sounds.Step(); await Seconds(0.01); }
                    return Volume() > -40f == loud;
                }
                (Sounds.Effects, Sounds.Music, Sounds.Off) = (1f, 0f, false);
                Check(await Becomes(true), "a sound is played and nothing comes out");
                Check(Sounds.Heard(hum) > 0 && Sounds.Heard(new float[5]) == 0, "Heard does not count what was played");
                Sounds.Off = true;
                Check(await Becomes(false), "Off is on, and something is heard");
                AudioStreamPlayer voice = (AudioStreamPlayer)sounds.GetChild(0);
                Check(voice.Playing && !voice.StreamPaused, "what is off does not go on");
                Sounds.Off = false;
                Check(await Becomes(true), "after Off nothing comes back");
                Sounds.Effects = 0f;
                Check(await Becomes(false), "at Effects 0 something is heard");
                Sounds.Effects = 1f;
                Check(await Becomes(true), "at Effects 1 nothing is heard");
                Sounds.Held = true;
                await Frames(2);
                Check(voice.StreamPaused && await Becomes(false), "the game is held, and its sounds go on");
                for (int i = 0; i < 2; i++) sounds.Play(hum);
                Check(await Becomes(true), "what a menu plays while the game is held is not heard");
                Check(((AudioStreamPlayer)sounds.GetChild(1)).PitchScale != ((AudioStreamPlayer)sounds.GetChild(2)).PitchScale, "the same sound twice is exactly the same");
                Sounds.Held = false;
                await Frames(2);
                Check(voice.Playing && !voice.StreamPaused, "a sound does not go on when the game does");
            }
            finally
            {
                (Sounds.Effects, Sounds.Music, Sounds.Off, Sounds.Held) = (effects, music, off, false);
                sounds.Free();
            }
        }

        private async Task TuneIsPlayed()
        {
            Stop();
            Sounds sounds = new Sounds();
            Root.AddChild(sounds);
            Tune tune = new Tune(Mood.Calm, 3), other = new Tune(Mood.Tense, 3);
            sounds.Sing(tune, 0.5f, 1f);
            for (int i = 0; i < 1000 && sounds.GetChildCount() == 0; i++) { sounds.Step(); await Seconds(0.01); }
            Check(sounds.GetChildCount() == 1 && ((AudioStreamPlayer)sounds.GetChild(0)).Playing && Sounds.Heard(tune) == 1, "the tune does not begin");
            AudioStreamPlayer first = (AudioStreamPlayer)sounds.GetChild(0);
            AudioStreamWav loop = (AudioStreamWav)((AudioStreamSynchronized)first.Stream).GetSyncStream(0);
            byte[] data = loop.Data;
            Check(data.Length / 2 == loop.LoopEnd + 1 && data[^2] == data[0] && data[^1] == data[1], "after the end of a loop its beginning has to follow once more, for Godot looks ahead: else it cracks there");
            for (int i = 0; i < 80; i++) { if (i >= 60) sounds.Sing(other); sounds.Step(); }
            for (int i = 0; i < 200; i++) { sounds.Sing(tune, 0.5f, 1f); sounds.Step(); }
            Check(sounds.GetChild(0) == first && first.VolumeDb > -15f, "who turns round at once does not hear the first tune go on");
            for (int i = 0; i < 1000 && (first != null || sounds.GetChildCount() == 0); i++)
            {
                sounds.Sing(other); sounds.Step(); await Seconds(0.01);
                if (!IsInstanceValid(first)) first = null;
                Check(sounds.GetChildCount() <= 1, "two tunes are played at once");
            }
            Check(sounds.GetChildCount() == 1 && first == null && Sounds.Heard(other) == 2, "another tune does not come in the place of the first");
            sounds.Free();
        }

        private async Task TuneMakesRoom()
        {
            Stop();
            Sounds sounds = new Sounds();
            Root.AddChild(sounds);
            Melody theme = new Melody(4);
            Tune tune = new Tune(Mood.Sad, 3, theme: theme), next = new Tune(Mood.Merry, 3, theme: theme);
            Sounds.Silent = true; // a game that goes on comes again through the great moment of an hour ago
            sounds.Moment(theme);
            for (int i = 0; i < 60; i++) sounds.Step();
            Sounds.Silent = false;
            for (int i = 0; i < 1000 && sounds.GetChildCount() == 0; i++) { sounds.Sing(tune); sounds.Step(); await Seconds(0.01); }
            for (int i = 0; i < 60; i++) sounds.Step();
            Check(Sounds.Heard(theme) == 0 && sounds.GetChildCount() == 1, "a game that was closed and goes on plays a great moment that is long over");
            AudioStreamPlayer under = (AudioStreamPlayer)sounds.GetChild(0);
            Check(under.VolumeDb > -15f, "the tune is not there");
            sounds.Moment(theme);
            for (int i = 0; i < 1000 && sounds.GetChildCount() == 1; i++) { sounds.Step(); await Seconds(0.01); }
            for (int i = 0; i < 60; i++) sounds.Step();
            AudioStreamPlayer moment = (AudioStreamPlayer)sounds.GetChild(1);
            Check(moment.VolumeDb > -12f && under.VolumeDb < -70f, "the theme is at " + moment.VolumeDb + " dB, and the tune under it at " + under.VolumeDb);
            for (int i = 0; i < (int)(theme.Seconds * 60f) + 60; i++) { sounds.Moment(theme); sounds.Step(); } // somebody asks in every tick
            await Frames(2);
            Check(Sounds.Heard(theme) == 1 && sounds.GetChildCount() == 1 && under.VolumeDb > -15f, "after the moment the tune is not back, or the moment came twice");
            sounds.Step(); sounds.Step();
            sounds.Moment(theme);
            for (int i = 0; i < 400; i++) { sounds.Sing(next); sounds.Step(); await Seconds(0.001); }
            Check(sounds.GetChildCount() == 1 && !IsInstanceValid(under), "a new tune does not wait until the moment is over");
            for (int i = 0; i < 1500 && (i < (int)(theme.Seconds * 60f) || sounds.GetChildCount() == 0); i++) { sounds.Step(); await Seconds(0.001); }
            Check(sounds.GetChildCount() == 1 && Sounds.Heard(next) == 1, "the new tune does not begin after the moment");
            sounds.Free();
        }

        // ------------------------------------------------------------ helpers
        /// <summary>How often the game has played the sound or the tune that this field holds, such as Pick or Steps[2], since it began.</summary>
        protected static int Played(string name)
        {
            Ear[] all = Ear.All().ToArray(), its = all.Where(one => one.Name == name || one.Name.StartsWith(name + "[", StringComparison.Ordinal)).ToArray();
            Check(its.Length > 0, "the game has no sound " + name + ", but " + string.Join(", ", all.Select(one => one.Name)));
            return its.Sum(one => Sounds.Heard(one.Sound));
        }

        /// <summary>The game again, started with these words on its command line.</summary>
        protected async Task Restart(params string[] arguments)
        {
            Stop();
            await Start(arguments);
        }

        /// <summary>Start the game as Godot does: the scene that project.godot names.</summary>
        private async Task Start(string[] arguments = null)
        {
            string main = ProjectSettings.GetSetting("application/run/main_scene").AsString();
            Check(main != "", "project.godot names no scene to start with");
            PackedScene scene = ResourceLoader.Load<PackedScene>(main);
            Check(scene != null, "cannot load " + main);
            Node game = scene.Instantiate();
            if (arguments != null && game is Boot boot) boot.Arguments = arguments;
            GD.Print("the game starts"); // the log listens from the first node on, or a start that goes wrong would not be in it
            Root.AddChild(game);
            CurrentScene = game;
            await ToSignal(this, SceneTree.SignalName.ProcessFrame);
            _runner = Only<SimRunner>(game);
            _overlay = Only<DebugOverlay>(game);
            _reporter = Only<BugReporter>(game);
            Check(_runner.World != null, "the SimRunner has no World");
            Printed("the game starts");
        }

        private void Stop()
        {
            foreach (Key key in _down.ToArray()) Press(key, false); // a test that failed may have left one down
            if (CurrentScene != null) CurrentScene.Free();
            InputSource.Anew(); // a click that no tick has asked for, or a mouse that has moved, is not the next test's
            _runner = null;
            _recorded = null;
            _overlay = null;
            _reporter = null;
        }

        protected static T Only<T>(Node parent) where T : Node
        {
            T[] found = parent.GetChildren().OfType<T>().ToArray();
            Check(found.Length == 1, "the game has " + found.Length + " " + typeof(T).Name + " and not one");
            return found[0];
        }

        protected static IEnumerable<T> Under<T>(Node parent) where T : Node
        {
            return parent.GetChildren().SelectMany(child => Under<T>(child).Concat(child is T found ? new[] { found } : new T[0]));
        }

        /// <summary>The part of the window that it has drawn on.</summary>
        protected static Rect2 DrawnBy(CanvasItem item)
        {
            return RenderingServer.DebugCanvasItemGetRect(item.GetCanvasItem());
        }

        /// <summary>Let the game go on for so long, and for three frames at least: on a busy computer one alone can take longer.</summary>
        protected async Task Seconds(double seconds)
        {
            ulong end = Time.GetTicksUsec() + (ulong)(seconds * 1000000.0);
            for (int frame = 0; frame < 3 || Time.GetTicksUsec() < end; frame++) await Frames(1);
            await Frames(1); // the game hears only in the next frame how long the last one took, and on a busy computer that can be all of it
        }

        /// <summary>Only for what is drawn. A few frames can pass without a step of the rules: who waits for those takes Ticks.</summary>
        protected async Task Frames(int count)
        {
            for (int i = 0; i < count; i++) await ToSignal(this, SceneTree.SignalName.ProcessFrame);
        }

        protected async Task<int> TicksIn(double seconds)
        {
            int before = _runner.World.Tick;
            await Seconds(seconds);
            return _runner.World.Tick - before;
        }

        /// <summary>Let the game make this many ticks. It has twenty seconds for it: on a busy computer a single picture can take one.</summary>
        protected async Task Ticks(int count, string otherwise)
        {
            int end = _runner.World.Tick + count;
            ulong late = Time.GetTicksUsec() + 20000000;
            while (_runner.World.Tick < end)
            {
                Check(Time.GetTicksUsec() < late, otherwise);
                await Next();
            }
        }

        /// <summary>A frame, in which the game goes on by itself, or a tick of one that Step or Replay has stopped.</summary>
        private async Task Next()
        {
            if (_runner.IsProcessing()) await Frames(1); else await Step();
        }

        /// <summary>Let the game go on until this is so. It has twenty seconds for it, or as long as a recorded game lasts.</summary>
        protected async Task Until(Func<bool> done, string otherwise)
        {
            ulong late = Time.GetTicksUsec() + 20000000;
            while (!done())
            {
                Check(_recorded == null ? Time.GetTicksUsec() < late : _runner.World.Tick < _recorded.Ticks, otherwise);
                await Next();
            }
        }

        /// <summary>Stop the clock, and let the game make exactly this many ticks, one in each frame: the view sees them all.</summary>
        protected async Task Step(int count = 1)
        {
            _runner.SetProcess(false);
            await Frames(1); // a key that was just pressed is down for the game only now
            for (; count > 0; count--)
            {
                Check(!_runner.Paused && !_runner.Blocked, "the game stands still and makes no step");
                await OneTick();
            }
        }

        private async Task OneTick()
        {
            OnlyItsRules();
            await Frames(1);
        }

        private void OnlyItsRules()
        {
            int tick = _runner.World.Tick;
            List<Command> commands = new List<Command>();
            if (_recorded == null) InputSource.Poll(commands);
            else commands.AddRange(_pressed[tick]);
            foreach (Command command in commands) _runner.Tape.Add(tick, command);
            _runner.Tape.Ticks = tick + 1;
            _runner.World.Step(commands);
        }

        /// <summary>To this tick of a recorded game, which begins anew unless it is at work already. The view lives through each tick and plays its
        /// sounds, as in a game that is taken up again (SimRunner.Take), and one in sixty is drawn. To draw each takes minutes on a busy computer.</summary>
        protected async Task Skip(Tape tape, int tick)
        {
            if (_recorded != tape) await Replay(tape);
            Check(_runner.World.Tick <= tick && tick <= tape.Ticks, "the recorded game is at tick " + _runner.World.Tick + " of " + tape.Ticks + " and cannot go to " + tick);
            while (_runner.World.Tick < tick)
            {
                OnlyItsRules();
                _runner.Seen?.Invoke();
                if (_runner.World.Tick % 60 == 0) await Frames(1);
            }
            await Frames(2);
        }

        /// <summary>The game again, with the seed and the numbers of this recording, at its beginning. Step and Until play it.</summary>
        protected async Task Replay(Tape tape)
        {
            await Restart();
            if (!_runner.Tape.Tuning.Equals(tape.Tuning)) await Restart("--tuning=" + NewFile("recorded.json", tape.Tuning.ToJson()));
            _runner.SetProcess(false);
            _runner.Restart(tape.Seed);
            _recorded = tape;
            _pressed = tape.Entries.ToLookup(entry => entry.Tick, entry => entry.Command);
        }

        /// <summary>A recorded game of tests/tapes.</summary>
        protected static Tape Recorded(string name)
        {
            return Tape.Load(ProjectSettings.GlobalizePath("res://tests/tapes/" + name));
        }

        protected void Press(Key key, bool pressed, char text = '\0')
        {
            using (InputEventKey e = new InputEventKey())
            {
                e.Keycode = key;
                e.PhysicalKeycode = key;
                e.Unicode = pressed ? text : 0;
                e.Pressed = pressed;
                Input.ParseInputEvent(e);
            }
            if (pressed) _down.Add(key); else _down.Remove(key);
        }

        /// <summary>A short press: the key is up again before the game has seen it go down. Then time for one step of the rules at least.
        /// A game that Step has stopped asks for no key by itself, so it makes a step for each of the two.</summary>
        protected async Task Tap(Key key, char text = '\0')
        {
            bool held = _down.Contains(key), stood = Stands();
            Press(key, true, text);
            if (stood) await StepIfItStands();
            if (!held) Press(key, false);
            if (stood) await StepIfItStands();
            await Frames(4);
            if (text == '\0') await Seconds(0.03); // a letter is for a line of text, and that needs no step
        }

        /// <summary>A key that has just paused the game or opened a bug report gets its frame, and no step.</summary>
        private async Task StepIfItStands()
        {
            await Frames(1);
            if (Stands()) await OneTick();
        }

        /// <summary>Has Step stopped the game, and would another one ask for the keys? Not in a recorded one, nor beside an open bug report.</summary>
        private bool Stands()
        {
            return !_runner.IsProcessing() && !_runner.Paused && !_runner.Blocked && _recorded == null;
        }

        /// <summary>The mouse is moved there and its button goes down, or up.</summary>
        protected static void Press(Vector2 at, bool pressed, MouseButton button = MouseButton.Left)
        {
            using (InputEventMouseMotion e = new InputEventMouseMotion())
            {
                e.Position = e.GlobalPosition = at;
                Input.ParseInputEvent(e);
            }
            using (InputEventMouseButton e = new InputEventMouseButton())
            {
                e.Position = e.GlobalPosition = at;
                e.ButtonIndex = button;
                e.Pressed = pressed;
                Input.ParseInputEvent(e);
            }
        }

        /// <summary>A click on the middle of it.</summary>
        protected async Task Click(Control what, MouseButton button = MouseButton.Left)
        {
            foreach (bool pressed in new[] { true, false }) Press(what.GetGlobalRect().GetCenter(), pressed, button);
            await Frames(1);
            await Seconds(0.03);
        }

        protected async Task Type(string text)
        {
            foreach (char c in text) await Tap(c < 128 ? (Key)char.ToUpperInvariant(c) : Key.None, c);
        }

        protected string NewFile(string name, string text)
        {
            string path = Path.Combine(_dir, name);
            File.WriteAllText(path, text);
            return path;
        }

        private static Dictionary<string, object> Json(string dir, string name)
        {
            return (Dictionary<string, object>)MiniJson.Parse(File.ReadAllText(Path.Combine(dir, name)));
        }

        private static void Is(Dictionary<string, object> from, string name, object expected)
        {
            string found = from.TryGetValue(name, out object value) ? value.ToString() : "missing";
            Check(found == expected.ToString(), name + " is " + found + " and not " + expected);
        }

        private void Plays(Tuning expected, string label)
        {
            Check(!_runner.Blocked && TuningSource.Error == "", "the game does not play: " + TuningSource.Error);
            Check(TuningSource.Label == label, "the values are played under the name '" + TuningSource.Label + "'");
            Check(_runner.World.Tuning.Equals(expected), "the world plays " + _runner.World.Tuning.ToJson().Trim() + " and not " + expected.ToJson().Trim());
            Check(_runner.Tape.Tuning.Equals(expected), "the tape does not carry the values the world plays");
        }

        /// <summary>A message that begins like this is in the log, and so on the console.</summary>
        protected static void Printed(string start)
        {
            Check(LogBuffer.Snapshot().Any(message => message.StartsWith(start, StringComparison.Ordinal)), "nothing in the log begins with " + start);
        }

        /// <summary>A number of the game with a value, as in a tuning file: one that is not the game's own and can be played, or one that is refused.</summary>
        private static string Value(bool good)
        {
            foreach (KeyValuePair<string, int> own in GameFactory.TuningDefaults())
            {
                foreach (int value in good ? new[] { own.Value - 1, own.Value + 1, own.Value / 2, own.Value * 2 } : new[] { int.MinValue, int.MaxValue })
                {
                    bool played = true;
                    try { GameFactory.CreateWorld(1, Tuning.Of(own.Key, value)); }
                    catch (ArgumentException) { played = false; }
                    if (played == good && value != own.Value) return "{\"" + own.Key + "\": " + value + "}";
                }
            }
            return good ? "{}" : UnknownName; // a game without numbers
        }

        private static string Argument(string prefix)
        {
            foreach (string argument in OS.GetCmdlineUserArgs())
                if (argument.StartsWith(prefix, StringComparison.Ordinal)) return argument.Substring(prefix.Length);
            throw new ArgumentException("missing " + prefix);
        }

        protected static KeyValuePair<string, Func<BootTest, Task>> Test(string name, Func<BootTest, Task> body)
        {
            return new KeyValuePair<string, Func<BootTest, Task>>(name, body);
        }

        protected static void Check(bool ok, string otherwise)
        {
            if (!ok) throw new CheckFailed(otherwise);
        }

        private sealed class CheckFailed : Exception
        {
            public CheckFailed(string message) : base(message)
            {
            }
        }

        // ------------------------------------------------------------ what every game has around it (Assets/Game/Frame.cs)
        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] Framed =
        {
            Test("the pause stops the game, and it goes on from the same tick", t => t.PauseStandsStill()),
            Test("every line of the pause does what it says", t => t.LinesOfThePause()),
            Test("the game pauses by itself, but only where a person plays", t => t.PausesByItself()),
            Test("the sound key and the whole screen work at any time", t => t.SoundAndScreen()),
            Test("what was set is there the next time, and a broken file does no harm", t => t.KeepsSettings()),
            Test("the best score is kept, and never that of a test", t => t.KeepsTheBest()),
            Test("a game that was closed goes on where it was", t => t.GoesOnWhereItWas()),
            Test("the name of the game stands there until its first picture is drawn", t => t.NobodySeesAnEmptyWindow()),
            Test("the first time the game says that it takes longer to get ready", t => t.TheFirstTimeItSaysThatItTakesLonger()),
            Test("begin again can be taken back, until the new game is worth keeping", t => t.BeginAgainCanBeTakenBack()),
            Test("a game that has changed since, or a broken file, begins anew", t => t.BeginsAnew()),
            Test("a gamepad is as good as the keys", t => t.GamepadPlays()),
            Test("a bug report in the middle of the pause leaves it open", t => t.ReportsFromThePause()),
            Test("the pause knows the keys and the maker of the game", t => t.KnowsTheGame()),
            Test("other numbers can be tried out and kept, and only where the studio has opened the game", t => t.TriesOtherNumbers()),
        };

        /// <summary>With the key, or as a game does it that needs the key itself.</summary>
        private async Task Pause()
        {
            if (Frame.Escape) await Tap(Key.Escape); else Frame.Now.Pause();
            await Frames(2);
            Check(Frame.Now.Open && _runner.Paused && Sounds.Held, "the game does not stand still");
        }

        private async Task PauseStandsStill()
        {
            Node2D panel = Only<Node2D>(Frame.Now);
            await Heard();
            await Ticks(5, "the game does not tick");
            Play(false);
            await Ticks(3, "the game does not tick");
            Check(!panel.Visible, "something of the pause is seen while the game is played");
            await Pause();
            Check(panel.Visible && DrawnBy(panel).Encloses(Root.GetVisibleRect()), "the pause is not drawn over the whole window");
            int tick = _runner.World.Tick, told = _runner.Tape.Entries.Count;
            string hash = _runner.World.StateHash();
            Play(true);
            await Seconds(0.2);
            Play(false);
            await Tap(Key.Right);
            Check(_runner.World.Tick == tick && _runner.World.StateHash() == hash, "the game goes on behind the pause");
            while (Frame.Now.Open) { await Tap(Key.Escape); } // if what was played has moved to another line, that does nothing
            await Ticks(5, "the game does not go on after the pause");

            await Pause();
            told = _runner.Tape.Entries.Count;
            Press(Key.Space, true); // the first line: Go on
            await Frames(2);
            Check(!Frame.Now.Open && !_runner.Paused, "Space on the first line does not go on");
            await Ticks(5, "the game does not go on");
            Check(_runner.Tape.Entries.Count == told, "the key that has closed the pause reaches the rules");
            Press(Key.Space, false);
            Check(_runner.Tape.Replay().StateHash() == _runner.World.StateHash(), "after a pause the replay of the tape is in another state than the game");
        }

        private async Task LinesOfThePause()
        {
            Settings.Load(NewFolder("lines"));
            bool left = false;
            Frame.Now.Leave = () => left = true;
            await Pause();
            foreach (string line in Frame.Lines)
            {
                if (!Frame.Now.Open) await Pause();
                World before = _runner.World;
                float effects = Sounds.Effects, music = Sounds.Music;
                bool whole = Settings.Whole;
                Rect2 place = Frame.Now.Place(Array.IndexOf(Frame.Lines, line));
                Check(Root.GetVisibleRect().Encloses(place), line + " does not lie in the window");
                foreach (bool pressed in new[] { true, false }) Press(place.GetCenter(), pressed);
                await Frames(3);
                switch (line)
                {
                    case "Go on":
                        Check(!Frame.Now.Open, "a click on " + line + " does not go on");
                        break;
                    case "Begin again":
                        Check(!Frame.Now.Open && _runner.World != before && _runner.World.Tick < 30, "the game does not begin again");
                        await Ticks(5, "the game does not tick after it has begun again");
                        break;
                    case "Sound":
                        await Tap(Key.Left);
                        Check(Sounds.Effects < effects && Sounds.Music == music, "the sound is at " + Sounds.Effects);
                        break;
                    case "Music":
                        await Tap(Key.A);
                        Check(Sounds.Music < music, "the music is at " + Sounds.Music);
                        for (int i = 0; i < 7; i++) await Tap(Key.D);
                        Check(Sounds.Music == 1f, "turned all the way up the music is at " + Sounds.Music);
                        break;
                    case "The whole screen":
                        Check(Settings.Whole != whole, "the click changes nothing");
                        await Tap(Key.F11);
                        Check(Settings.Whole == whole, "F11 does not change it back");
                        Root.Size = new Vector2I(1280, 720);
                        await Frames(2);
                        break;
                    case "Close the game":
                        Check(left, "the game is not closed");
                        break;
                    default: throw new CheckFailed("nobody has tried the line " + line);
                }
            }
            Settings.Load(null);
        }

        private async Task PausesByItself()
        {
            Check(!Frame.Now.Person, "a test is taken for a person");
            foreach (bool person in new[] { false, true })
            {
                Frame.Now.Person = person;
                Frame.Now.Notification((int)Node.NotificationWMWindowFocusOut);
                Check(!Frame.Now.Open, "it pauses although nobody has played yet");
                await Tap(Key.Right);
                Frame.Now.Notification((int)Node.NotificationWMWindowFocusOut);
                Check(Frame.Now.Open == person, person ? "the window has lost the keyboard, and the game goes on" : "a game that nobody plays is stopped by its window");
                if (!person) await Restart();
            }
            await Tap(Key.Escape);
            Stick(7, JoyAxis.LeftX, 1f);
            await Frames(2);
            Input.Singleton.EmitSignal(Input.SignalName.JoyConnectionChanged, 3, false);
            Check(!Frame.Now.Open, "a gamepad that nobody plays with stops the game");
            Input.Singleton.EmitSignal(Input.SignalName.JoyConnectionChanged, 7, false);
            Check(Frame.Now.Open, "the gamepad was pulled out, and the game goes on");
            Frame.Now.GoOn();
            Check(!Told().Any(command => command.Action == "x"), "the stick of a gamepad that is gone still steers");
        }

        private async Task SoundAndScreen()
        {
            if (Frame.M)
            {
                await Tap(Key.M);
                Check(Sounds.Off && Frame.Now.Sign == "Sound off", "after M the sound is on, and the sign says " + Frame.Now.Sign);
                await Until(() => Frame.Now.Sign == "" && !Only<Node2D>(Frame.Now).Visible, "the sign does not go away");
                await Pause();
                await Tap(Key.M);
                Check(!Sounds.Off && Frame.Now.Open, "in the pause M does not turn the sound on again");
                Frame.Now.GoOn();
            }
            bool whole = Settings.Whole;
            foreach (bool now in new[] { !whole, whole })
            {
                await Tap(Key.F11);
                Check(Settings.Whole == now, "F11 does not change between the whole screen and the window");
            }
            Root.Size = new Vector2I(1280, 720);
        }

        private async Task KeepsSettings()
        {
            Check(Settings.Folder == null, "a test reads what the person has set");
            string folder = NewFolder("kept");
            Settings.Load(folder);
            Check(Sounds.Effects == 1f && Sounds.Music == 1f && !Sounds.Off && !Settings.Whole, "a new game is not at its loudest, in a window");
            (Sounds.Effects, Sounds.Music, Sounds.Off, Settings.Whole) = (0.4f, 0f, true, true);
            Settings.Save();
            Settings.Load(null);
            Check(Sounds.Effects == 1f && !Sounds.Off && !Settings.Whole, "what was set is there although nothing is to be read");
            Settings.Load(folder);
            Check(Sounds.Effects == 0.4f && Sounds.Music == 0f && Sounds.Off && Settings.Whole, "what was set is not there the next time");
            foreach (string broken in new[] { "", "sound", "sound 99\nmusic -1\nsilent x", "\0\u0001 \uffff 3 3 3" })
            {
                File.WriteAllText(Path.Combine(folder, "settings.txt"), broken);
                Settings.Load(folder);
                Check(Sounds.Effects == 1f && Sounds.Music == 1f && !Sounds.Off && !Settings.Whole, "a broken file changes something");
            }
            Settings.Load(NewFile("no folder", ""));
            Settings.Save();
            Check(!Best.Take(0) && Best.Take(5) && Best.Score == 5, "what cannot be written does not count until the game is closed either");
            Settings.Load(null);
            await Frames(1);
        }

        private async Task KeepsTheBest()
        {
            Check(Best.Score == 0, "a test knows the best score of the person");
            string folder = NewFolder("best");
            Settings.Load(folder);
            Check(Best.Take(7) && !Best.Take(7) && !Best.Take(3) && Best.Take(9) && Best.Score == 9, "of 7, 7, 3 and 9 the best is " + Best.Score);
            Settings.Load(null);
            Check(Best.Score == 0 && Best.Take(1), "a best score is there although nothing is to be read");
            Settings.Load(folder);
            Check(Best.Score == 9, "the best score is not there the next time");
            Check(!Best.Take(12, less: true) && Best.Take(8, less: true) && Best.Score == 8, "where less is better the best is " + Best.Score);
            Sounds.Silent = true; // as when a closed game comes again to the end at which it was closed
            bool again = Best.Take(8, less: true), other = Best.Take(9, less: true);
            Sounds.Silent = false;
            Check(again && !other, "a game that was closed at its new best says afterwards that it is none");
            string was = File.ReadAllText(Path.Combine(folder, Best.Name));
            Settings.Load(folder);
            Best.Then = 0; // it goes on, and it was the very first one
            string said = Best.Score + " " + Best.Take(3) + " " + Best.Score + " " + Best.Take(8) + " " + Best.Take(8) + " " + Best.Take(5) + " " + Best.Score;
            Best.Then = null;
            Check(said == "0 True 3 True False False 8", "in a closed game that goes through its rounds again the best is: " + said);
            Check(Best.Score == 8 && File.ReadAllText(Path.Combine(folder, Best.Name)) == was, "the rounds of a closed game are written once more");
            File.WriteAllText(Path.Combine(folder, Best.Name), "nine");
            Settings.Load(folder);
            Check(Best.Score == 0, "a broken file gives a best score");
            Settings.Load(null);
            await Frames(1);
        }

        /// <summary>As a game that asks for it in the Begin of its view, when a person plays it.</summary>
        private static string Keeps(string folder)
        {
            Settings.Load(folder);
            Kept.On();
            return Path.Combine(folder, Kept.Name);
        }

        /// <summary>A moment is played with a key down. Returns the state.</summary>
        private async Task<string> PlaysOn(int ticks = 10)
        {
            await Heard();
            await Ticks(ticks, "the game does not tick");
            Play(false);
            await Ticks(5, "the game does not tick");
            Frame.Now.Pause();
            return _runner.World.StateHash();
        }

        private static int Sounded() { return Ear.All().Where(one => one.Sound is float[]).Sum(one => Sounds.Heard(one.Sound)); }

        private async Task GoesOnWhereItWas()
        {
            string folder = NewFolder("goes on");
            Kept.On();
            Frame.Now.Pause();
            Check(Kept.Says(99999) == "" && Directory.GetFiles(folder).Length == 0, "something is kept although no person plays");
            Frame.Now.GoOn();
            string file = Keeps(folder);
            string hash = await PlaysOn();
            int tick = _runner.World.Tick, told = _runner.Tape.Entries.Count;
            Frame.Now.Notification((int)Node.NotificationWMCloseRequest);
            Check(File.Exists(file) && Directory.GetFiles(folder).Length == 1, "nothing lies there when the game is closed in its pause");
            File.Delete(file);
            Frame.Now.Notification((int)Node.NotificationWMCloseRequest);
            Check(!File.Exists(file), "a window in which nobody has played since writes over that of another one");
            Frame.Now.GoOn();
            await Ticks(5, "the game does not go on");
            Directory.CreateDirectory(file + ".new"); // as on a full disk: it cannot be written
            Kept.Keep(_runner, wait: true);
            Directory.Delete(file + ".new");
            Kept.Keep(_runner, wait: true);
            Check(File.Exists(file), "what could not be written once is not written when the game is closed");
            File.Delete(file);
            await Ticks(5, "the game does not go on");
            _runner.Tape.Ticks++; // as when a step has failed: played again it would fail again
            Kept.Keep(_runner, wait: true);
            Check(!File.Exists(file), "a game that has come to a fault is kept with the fault");
            _runner.Tape.Ticks--;
            (hash, tick, told) = (_runner.World.StateHash(), _runner.World.Tick, _runner.Tape.Entries.Count);
            CurrentScene.Free(); // without a word, as when the program is ended
            Check(File.Exists(file), "nothing lies there when the game has ended");

            await Start();
            Keeps(folder);
            int sounded = Sounded();
            Frame.Now.Return();
            await Until(() => !Frame.Now.Comes, "it never comes");
            await Frames(3);
            Check(Frame.Now.Open && _runner.World.Tick == tick && _runner.World.StateHash() == hash, "after " + tick + " ticks the game was closed, and it goes on at " + _runner.World.Tick + ", in the pause: " + Frame.Now.Open);
            Check(Sounded() == sounded, "what was heard long ago is heard again");
            Check(Kept.Says(tick) == "" && Kept.Says(60 * 3600 + 3600) == "You have played for 1 hour 1 minute" && Kept.Says(23 * 3600) == "You have played for 23 minutes", "it says: " + Kept.Says(60 * 3600 + 3600));
            Frame.Now.GoOn();
            await Heard();
            Play(false);
            await Ticks(5, "the game does not go on");
            Check(_runner.Tape.Entries.Count > told && _runner.Tape.Ticks == _runner.World.Tick && _runner.Tape.Entries.Count(entry => entry.Tick < tick) == told, "the recording does not hold the whole game");
            Check(Tape.FromJson(_runner.Tape.ToJson()).Replay().StateHash() == _runner.World.StateHash(), "the recording of a game that went on ends in another state");
            hash = await PlaysOn();
            Kept.Keep(_runner, wait: true);
            Check(Kept.Return(_runner) && _runner.World.StateHash() == hash, "it cannot be closed and opened a second time");

            // After hours of play it takes longer than a frame: it comes in pieces, and nothing else goes on meanwhile.
            tick = _runner.World.Tick;
            Check(Kept.Ask(_runner), "nothing lies there");
            bool? there = null;
            int pieces = 0;
            for (System.Diagnostics.Stopwatch time = System.Diagnostics.Stopwatch.StartNew(); there == null && time.Elapsed.TotalSeconds < 20.0; pieces++)
            {
                there = Kept.Comes(_runner, 0.0);
                if (there == null && _runner.Coming) Check(_runner.World.Tick < tick, "it says that it is on its way, and it is there");
                else if (there == null) Thread.Sleep(1); // its file is still being read, and that is no matter of how often one asks
                Kept.Look(_runner);
            }
            Check(there == true && pieces > 1 && !_runner.Coming && _runner.World.Tick == tick && _runner.World.StateHash() == hash, "in " + pieces + " pieces it comes to " + _runner.World.Tick + " and not to " + tick);
            Check(Best.Then == null && !Sounds.Silent && !Ease.Ago, "what holds only for long ago still holds");
            Settings.Load(null);
        }

        private async Task NobodySeesAnEmptyWindow()
        {
            await Ticks(2, "the game does not tick");
            bool built = false;
            Curtain curtain = Curtain.Hang(Root, () => built = true);
            Check(!built, "the world is made before the name is seen");
            await Frames(1);
            Check(!built && curtain.Visible, "the world is made before the name is seen");
            await Until(() => built && _runner.Waits, "the curtain does not stop the game");
            int tick = _runner.World.Tick;
            await Frames(1);
            Check(_runner.World.Tick == tick || !_runner.Waits, "the game goes on behind the curtain");
            await Until(() => !curtain.Visible, "the curtain stays");
            Check(!_runner.Waits && !Root.Disable3D, "the curtain is gone, and the game still waits for it");
            await Ticks(3, "the game does not go on after it");
            curtain.Free();
        }

        private async Task TheFirstTimeItSaysThatItTakesLonger()
        {
            await Ticks(2, "the game does not tick");
            string folder = NewFolder("ready"), done = Path.Combine(folder, Curtain.Done);
            Settings.Load(folder);
            async Task Opens(string says, string when)
            {
                Curtain curtain = Curtain.Hang(Root, () => { }, folder);
                Check(curtain.Says == says, when + " it says: " + curtain.Says);
                await Until(() => !curtain.Visible, "the curtain stays");
                Check(curtain.Says == "" && File.Exists(done), when + " it is not written down that all is ready");
                curtain.Free();
            }
            const string longer = "Getting everything ready. This takes longer only the first time.";
            await Opens(longer, "the first time");
            await Opens("", "the second time");
            File.WriteAllText(done, File.ReadAllText(done).Replace(typeof(Curtain).Assembly.ManifestModule.ModuleVersionId.ToString(), "another"));
            await Opens(longer, "with a new version of the game");
            Settings.Load(null);
        }

        private async Task BeginAgainCanBeTakenBack()
        {
            int worth = Kept.Worth;
            try
            {
                string file = Keeps(NewFolder("again"));
                string hash = await PlaysOn(90);
                int tick = Kept.Worth = _runner.World.Tick;
                async Task Again()
                {
                    if (!Frame.Now.Open) Frame.Now.Pause();
                    await Frames(2);
                    await Tap(Key.Down);
                    await Tap(Key.Enter);
                    await Until(() => !Frame.Now.Comes, "it never comes");
                }
                await Again();
                await Ticks(3, "the game does not begin again");
                Check(_runner.World.Tick < tick && Kept.Before == tick, "it has not begun again, or the one before is forgotten");
                await Heard();
                Play(false);
                Kept.Keep(_runner, wait: true);
                string kept = File.ReadAllText(file);
                await Again();
                Check(Frame.Now.Open && _runner.World.Tick == tick && _runner.World.StateHash() == hash, "the same line does not lead back");
                await Again();
                await Ticks(3, "after the way back the game does not begin again");
                Check(File.ReadAllText(file) == kept, "a game of a few ticks has taken the place of a longer one");
                Kept.Worth = 30;
                await Heard();
                Play(false);
                await Until(() => _runner.World.Tick > 40, "the game does not tick");
                Kept.Keep(_runner, wait: true);
                Check(Kept.Before == 0 && File.ReadAllText(file) != kept, "the new game is never kept");
            }
            finally { Kept.Worth = worth; }
            Settings.Load(null);
        }

        private async Task BeginsAnew()
        {
            string folder = NewFolder("anew"), file = Keeps(folder);
            await PlaysOn();
            Kept.Keep(_runner, wait: true);
            string[] good = File.ReadAllText(file).Split('\n', 4);
            string With(string head, string numbers, string commands) { string rest = head + "\n" + numbers + "\n" + commands; return StateWriter.Sha256Hex(rest) + "\n" + rest; }
            string whole = string.Join("\n", good), other = new string('0', 64) + good[1].Substring(64);
            foreach ((string text, bool says) in new[] { ("", false), (whole.Substring(0, whole.Length - 5), false), ("\0\n\n\n\uffff", false), (whole.Replace(good[1], other), false),
                (With(good[1], good[2], "nobody wrote this\n"), false), (With(other, good[2], good[3]), true), (With(good[1], "{\"other\": 1}", good[3]), true) })
            {
                await Restart(); // the one that ends here may write its own
                File.WriteAllText(file, text);
                Keeps(folder);
                Frame.Now.Return();
                await Until(() => !Frame.Now.Comes, "it never comes");
                await Frames(2);
                Check((says ? _runner.World.Tick == 1 : _runner.World.Tick < 60) && Frame.Now.Open == says && Kept.Says(0) == (says ? "The game has changed since last time, so it starts over" : ""), "the pause is open: " + Frame.Now.Open + ", and it says: " + Kept.Says(0));
                if (!says) continue;
                Check(!Kept.Return(_runner) && Kept.Says(0) == "", "it says that again and again");
                Frame.Now.GoOn();
                await Ticks(3, "the game does not begin");
            }
            Settings.Load(null);
        }

        private async Task TriesOtherNumbers()
        {
            await Tap(Key.F2);
            Frame.Now.TryOthers();
            Check(!Frame.Now.Tries && !Frame.Now.Open, "numbers can be tried out although the studio has not opened the game");
            IReadOnlyList<KeyValuePair<string, int>> numbers = GameFactory.TuningDefaults();
            if (numbers.Count == 0) return;
            string first = numbers is Numbers all ? all.InOrder.First().Name : numbers[0].Key, folder = NewFolder("tried"), file = Path.Combine(folder, "new", "tried.json");
            Settings.Load(folder);
            Tuning own = _runner.Tape.Tuning;
            Frame.Now.Offer(file);
            await Pause();
            async Task Click(Rect2 place, float across = 0.5f)
            {
                Check(Root.GetVisibleRect().Encloses(place), "a line of the panel does not lie in the window");
                foreach (bool pressed in new[] { true, false }) Press(place.Position + place.Size * new Vector2(across, 0.5f), pressed);
                await Frames(3);
            }
            await Click(Frame.Now.Place(-1));
            Check(Frame.Now.Tries && _runner.Paused, "the line of the pause does not open the panel");

            World before = _runner.World;
            await Tap(Key.Right); // for the first number, wherever the mouse has clicked
            if (_runner.World == before) await Tap(Key.Left);
            await Frames(2);
            Check(_runner.World != before && _runner.World.Tick == 1 && _runner.Tape.Tuning.IsSet(first) && !_runner.Tape.Tuning.Equals(own), "the key moves nothing, or no new round begins with it");
            Check(Settings.Folder == null, "a best score would be kept that was reached with other numbers");
            foreach (float across in new[] { 0f, 1f }) // as far as the rules let it go, and never further
            {
                await Click(Frame.Now.PlaceOf(first), across);
                Check(Frame.Now.Tries && _runner.Tape.Replay().StateHash() == _runner.World.StateHash(), "at an end of the slider there is no game");
            }
            await Tap(Key.Space);
            Check(!Frame.Now.Tries && !_runner.Paused, "Space does not go on with the game");
            await Ticks(5, "the game does not go on with the other numbers");
            Play(true);
            await Ticks(30, "the game does not go on with the other numbers");
            Play(false);
            Check(Tape.FromJson(_runner.Tape.ToJson()).Replay().StateHash() == _runner.World.StateHash(), "a bug report from a game with other numbers ends in another state");

            if (Frame.M)
            {
                await Tap(Key.M);
                Check(File.ReadAllText(Path.Combine(folder, "settings.txt")).Contains("silent 1") && Settings.Folder == null, "the sound that was turned off while trying is on again the next time");
                await Tap(Key.M);
            }
            await Tap(Key.F2);
            Check(Frame.Now.Tries, "F2 does not open the panel again");
            int now = _runner.Tape.Tuning.Get(first, int.MinValue);
            await Click(Frame.Now.PlaceOf("Keep these for my game"));
            Dictionary<string, object> kept = (Dictionary<string, object>)MiniJson.Parse(File.ReadAllText(file));
            Dictionary<string, object> row = (Dictionary<string, object>)((List<object>)kept["numbers"]).Single();
            Check((string)row["name"] == first && Convert.ToInt32(row["now"]) == now && Convert.ToInt32(row["was"]) != now && ((string)row["words"]).Length > 0, "what was kept is not what was set");
            if (numbers.Count > 8)
            {
                Rect2 more = Frame.Now.PlaceOf("More");
                for (int i = 0; i < (numbers.Count - 1) / 8 + 1; i++) // through all pages, and the first one again
                {
                    await Click(more);
                    Check(Frame.Now.Tries && Frame.Now.PlaceOf("More").IsEqualApprox(more), "on the next page More lies somewhere else, and who clicks twice is out of the panel");
                }
            }
            await Click(Frame.Now.PlaceOf("As it was"));
            Check(_runner.Tape.Tuning.Equals(own) && Settings.Folder == folder, "As it was does not put everything back");
            await Tap(Key.Escape);
            await Ticks(5, "the game does not go on after the panel");
            _runner.Restart(_runner.Seed);
            Frame.Now.TryOthers();
            Check(_runner.World.Tick == 1 && _runner.Tape.Replay().StateHash() == _runner.World.StateHash(), "the panel stands before a black window when it is opened before the first tick");
            Frame.Now.GoOn();
            Settings.Load(null);
        }

        private async Task GamepadPlays()
        {
            _runner.SetProcess(false); // what the rules would be told is looked at here
            await Frames(1);
            Told(); // a click of the test before this one, which no tick has taken yet, and the next time that it was let go
            foreach ((JoyButton button, Key key) in new[] { (JoyButton.DpadLeft, Key.Left), (JoyButton.DpadRight, Key.Right), (JoyButton.DpadUp, Key.Up), (JoyButton.DpadDown, Key.Down) })
                await AsGoodAs(key, button.ToString(), down => Button(button, down));
            foreach ((JoyAxis axis, float far, Key key) in new[] { (JoyAxis.LeftX, -1f, Key.Left), (JoyAxis.LeftX, 1f, Key.Right), (JoyAxis.LeftY, -1f, Key.Up), (JoyAxis.LeftY, 1f, Key.Down) })
                await AsGoodAs(key, axis + " " + far, down => Stick(0, axis, down ? far : 0.1f));
            await AsGoodAs(Key.Space, "the lower button", down => Button(JoyButton.A, down));
            foreach (float far in new[] { 1f, -1f }) Stick(0, JoyAxis.LeftX, far); // all the way over, with nothing in between
            string thrown = await StillTold();
            Stick(0, JoyAxis.LeftX, 0f);
            await StillTold();
            Press(Key.Left, true);
            Check(thrown == await StillTold(), "a stick thrown from the right to the left does not steer to the left: " + thrown);
            Press(Key.Left, false);
            await StillTold();
            if (!Frame.Escape) return;
            Button(JoyButton.Start, true);
            Button(JoyButton.Start, false);
            await Frames(2);
            Check(Frame.Now.Open, "Start does not pause");
            Button(JoyButton.A, true);
            await Frames(2);
            Check(!Frame.Now.Open && Told().Length == 0, "the lower button does not go on, or the rules hear of it");
            Button(JoyButton.A, false);
        }

        /// <summary>What the rules are told in every tick by what is held, when all that came once has been told.</summary>
        private async Task<string> StillTold()
        {
            await Frames(2);
            for (int tick = 0; tick < 5; tick++) Told();
            return string.Join(", ", Told());
        }

        /// <summary>The rules are told the same when this is held and when the key is.</summary>
        private async Task AsGoodAs(Key key, string what, Action<bool> hold)
        {
            List<string> told = new List<string>();
            foreach (Action<bool> way in new Action<bool>[] { down => Press(key, down), hold })
            {
                Told();
                way(true);
                await Frames(2);
                string both = string.Join(", ", Told().Concat(Told())); // in the first tick and in one after it
                way(false);
                await Frames(2);
                told.Add(both + " / " + string.Join(", ", Told()));
            }
            Check(told[0] == told[1], what + " tells the rules " + told[1] + ", and " + key + " tells them " + told[0]);
        }

        private static Command[] Told()
        {
            List<Command> commands = new List<Command>();
            InputSource.Poll(commands);
            return commands.Where(command => !command.Action.StartsWith("point", StringComparison.Ordinal)).ToArray();
        }

        private async Task ReportsFromThePause()
        {
            string bugs = Path.Combine(_dir, "from the pause");
            await Restart("--bugs=" + bugs);
            await Ticks(3, "the game does not tick");
            await Pause();
            int tick = _runner.World.Tick;
            await Tap(Key.F9);
            Check(Root.GuiGetFocusOwner() is LineEdit && !Only<Node2D>(Frame.Now).Visible, "F9 in the pause does not ask for a note, or the pause lies behind it");
            await Type("m s");
            Check(!Sounds.Off, "an m in the note turns the sound off");
            await Tap(Key.Enter);
            Check(Directory.GetDirectories(bugs).Length == 1, "no bug report was written from the pause");
            await Seconds(0.1);
            Check(Frame.Now.Open && Only<Node2D>(Frame.Now).Visible && _runner.World.Tick == tick, "the pause is gone after the bug report");
            await Tap(Key.Escape);
            await Ticks(3, "the game does not go on");
        }

        private async Task KnowsTheGame()
        {
            About told = new About("A game.\r\n\r\nKeys\r\nSpace: beat the wings: fast\r\nno colon\r\n\r\nMade by\r\nAnn Example\r\n\r\nKnown problems\r\nThe moon: it jumps.\r\n");
            Check(told.Keys.Count == 1 && told.Keys[0] == ("Space", "beat the wings: fast") && told.Maker == "Ann Example", "the keys or the maker are not understood");
            foreach (string other in new[] { "", "\0\0", "Keys", "{\"a\": 5}" }) Check(new About(other).Keys.Count == 0 && new About(other).Maker == "", "something else is taken for keys");
            string about = ProjectSettings.GlobalizePath("res://Assets/ABOUT.txt");
            Check(_runner.World.Sim.GetType().Name == "PongGame" || !File.Exists(about) || !File.ReadAllText(about).StartsWith("Two paddles, one ball", StringComparison.Ordinal),
                "Assets/ABOUT.txt still tells of Pong, and the pause shows its keys: say there what this game is, and its keys");
            foreach ((string key, string does) in About.Game.Keys)
                Check(Frame.Own.All(own => own.Key != key) || key == "Escape" && !Frame.Escape || key == "M" && !Frame.M, "Assets/ABOUT.txt names " + key + ", which the pause says by itself: " + does);
            await Frames(1);
        }

        /// <summary>Assets/Talk.txt against the board of Words.Talk. What cannot be reached yet has to fit, too.</summary>
        private async Task TalkHasRoom()
        {
            foreach (Talk.Moment one in Talk.Moments)
            {
                foreach ((string who, string says) in one.Lines)
                {
                    List<string> rows = Words.Rows(says);
                    Check(rows.Count <= 3 && rows.All(row => Words.Wide(row, 25f) <= 590f) && Words.Wide(who, 20f) <= 590f,
                        "the board has no room for this line: make two of it, each below the other. \"" + one.Name + "\", " + who + ": " + says);
                }
                foreach (Talk.Line line in one.Lines)
                    foreach (Talk.Choice choice in line.Choices)
                        Check(Words.Wide(choice.Says, 21f) <= 800f, "there is no room for this answer in one row, so say it in fewer words. \"" + one.Name + "\": " + choice.Says);
            }
            Check(Words.Rows("One two").Count == 1 && Words.Rows(string.Concat(Enumerable.Repeat("seven words are in this long sentence ", 9))).Count > 3, "a long line is not broken into rows");
            string whole = string.Concat(Enumerable.Repeat("雪の谷はとても暗いです。", 4)); // no space in it
            List<string> two = Words.Rows(whole);
            Check(two.Count == 2 || two.Count == 3, "a sentence without spaces is not broken into rows: " + two.Count);
            Check(string.Concat(two) == whole && two.All(row => Words.Wide(row, 25f) <= 590f), "a sign gets lost where a row is broken, or a row is too long");
            await Frames(1);
        }

        private string NewFolder(string name) { return Directory.CreateDirectory(Path.Combine(_dir, name)).FullName; }

        private static void Button(JoyButton button, bool pressed)
        {
            using (InputEventJoypadButton e = new InputEventJoypadButton()) { e.ButtonIndex = button; e.Pressed = pressed; Input.ParseInputEvent(e); }
        }

        private static void Stick(int pad, JoyAxis axis, float far)
        {
            using (InputEventJoypadMotion e = new InputEventJoypadMotion()) { e.Device = pad; e.Axis = axis; e.AxisValue = far; Input.ParseInputEvent(e); }
        }
    }
}
