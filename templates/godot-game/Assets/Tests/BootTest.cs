// Controls: C8 (boot smoke, Godot tier).
// Rule: "it compiles" is not "it boots". This loads the scene the project starts with, lets the
// game build itself and run in real time, and looks at it from outside: the game does not know it
// is being tested. It is given keys as a keyboard gives them, and at most another command line. The
// results file is written last, so a run that ends early leaves none.
// Run by checks.py --godot, which also fails on any error Godot prints:
//   godot --headless --path . --script res://Assets/Tests/BootTest.cs -- --results=<file> --run=<id>

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Game.Runtime;
using Game.Sim;
using Game.Sim.Pong;
using Godot;

namespace Game.Tests
{
    public sealed partial class BootTest : SceneTree
    {
        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =
        {
            Test("the game starts and ticks at its own pace", t => t.StartsAndTicks()),
            Test("the picture is drawn", t => t.IsDrawn()),
            Test("held keys move the paddle", t => t.KeysMoveThePaddle()),
            Test("the recorded tape ends in the same state", t => t.TapeReplays()),
            Test("F3 hides the debug line and shows it again", t => t.F3HidesTheLine()),
            Test("F4 is slow motion", t => t.F4IsSlowMotion()),
            Test("the game plays its own numbers when it is told nothing", t => t.PlaysItsOwnNumbers()),
            Test("a variant is played under its name", t => t.PlaysAVariant()),
            Test("numbers that cannot be used are not played", t => t.DoesNotPlayBadNumbers()),
            Test("every way to ask for a variant wrongly is refused", t => t.RefusesWrongFlags()),
            Test("F9 writes a bug report that replays to the same state", t => t.F9WritesABugReport()),
            Test("Escape leaves no bug report behind", t => t.EscapeLeavesNothing()),
            Test("keys used during a bug report do not move the paddle", t => t.KeysDoNotLeak()),
            Test("a bug report that cannot be written keeps its note", t => t.KeepsTheNote()),
            Test("the last 500 lines that Godot printed are kept", t => t.KeepsTheLog()),
        };

        // Values of this game: one that it can play, and two that it must refuse.
        private const string Good = "{\"paddle_speed\": 900}";
        private const string UnknownName = "{\"no_such_number\": 5}";
        private const string RefusedValue = "{\"paddle_speed\": 0}";

        private static readonly StringName NoSuchSetting = "no/such/setting";

        private readonly HashSet<Key> _down = new HashSet<Key>();
        private string _dir;
        private SimRunner _runner;
        private PongView _view;
        private DebugOverlay _overlay;

        public override void _Initialize()
        {
            RunAll();
        }

        private async void RunAll()
        {
            int code = 1;
            try
            {
                string results = Argument("--results=");
                string run = Argument("--run=");
                _dir = Directory.CreateTempSubdirectory("boot test ").FullName; // a blank in it on purpose: real paths have them
                List<string> lines = new List<string>();
                int passed = 0;
                foreach (KeyValuePair<string, Func<BootTest, Task>> test in All)
                {
                    string message = "";
                    try
                    {
                        await Start();
                        await test.Value(this);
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
            int drawn = 0;
            _view.Draw += () => drawn++;
            await Seconds(0.3);
            Check(drawn > 1, "the view was drawn " + drawn + " times in 0.3 seconds");
        }

        private async Task KeysMoveThePaddle()
        {
            PongGame pong = (PongGame)_runner.World.Sim;
            int start = pong.Paddle1Y;
            await Seconds(0.2);
            Check(pong.Paddle1Y == start, "the paddle moved although no key was held");
            foreach (Key up in new[] { Key.W, Key.Up }) await Moves(pong, up, -1);
            foreach (Key down in new[] { Key.S, Key.Down }) await Moves(pong, down, 1);
        }

        private async Task Moves(PongGame pong, Key key, int direction)
        {
            int before = pong.Paddle1Y;
            Press(key, true);
            await Seconds(0.2);
            Press(key, false);
            await Seconds(0.1);
            int after = pong.Paddle1Y;
            Check(Math.Sign(after - before) == direction, key + " moved the paddle from " + before + " to " + after);
            await Seconds(0.1);
            Check(pong.Paddle1Y == after, "the paddle kept moving after " + key + " was let go");
        }

        private async Task TapeReplays()
        {
            Press(Key.S, true);
            await Seconds(0.3);
            Press(Key.S, false);
            await Seconds(0.3);
            Tape tape = Tape.FromJson(_runner.Tape.ToJson());
            Check(tape.Entries.Count > 0, "nothing was recorded although a key was held");
            Check(tape.Ticks == _runner.World.Tick, "the tape has " + tape.Ticks + " ticks, the game " + _runner.World.Tick);
            Check(tape.Replay().StateHash() == _runner.World.StateHash(), "the replay of the tape ends in another state than the game");
        }

        private async Task F3HidesTheLine()
        {
            Check(_overlay.Drawn == OverlayDraw.LineOnly, "at the start " + _overlay.Drawn + " is drawn");
            await Tap(Key.F3);
            Check(_overlay.Drawn == OverlayDraw.Nothing, "after F3 " + _overlay.Drawn + " is drawn");
            await Tap(Key.F3);
            Check(_overlay.Drawn == OverlayDraw.LineOnly, "after F3 twice " + _overlay.Drawn + " is drawn");
        }

        private async Task F4IsSlowMotion()
        {
            // At full speed half a second is 30 ticks. A computer that is busy with something else can lose some of them.
            int normal = 0;
            for (int i = 0; i < 4 && normal <= 15; i++) normal = await TicksIn(0.5);
            Check(normal > 15, normal + " ticks in half a second");
            await Tap(Key.F4);
            int slow = await TicksIn(0.5);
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
            Printed("tuning: E-0001/a " + Good);
            await Ticks(5, "the game does not tick");
            Check(_overlay.Drawn == OverlayDraw.TagAndLine, "with a variant " + _overlay.Drawn + " is drawn");
            await Tap(Key.F3);
            Check(_overlay.Drawn == OverlayDraw.TagOnly, "with a variant and after F3 " + _overlay.Drawn + " is drawn");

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
            Check(_overlay.Drawn == OverlayDraw.Blocked, _overlay.Drawn + " is drawn");
            await Tap(Key.F3);
            Check(_overlay.Drawn == OverlayDraw.Blocked, "after F3 " + _overlay.Drawn + " is drawn");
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
            foreach (string wrong in new[] { "--Tuning=x", "-tuning=x", "\u2013tuning=x", "tuning=x", "--tuning", "--tuning-file=x", "--VARIANT=E-0001/b", "--variants=E-0001/b", "-studioTuning", "-studioVariant" })
            {
                Refused("E-0001/a", "the argument " + wrong + " is not accepted; write exactly --tuning=<file> --variant=<E-0001/a>", good, label, wrong);
                Refused("variant", "the argument " + wrong + " is not accepted; ", wrong, "x.json");
            }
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
            string bugs = Path.Combine(_dir, "bug reports");
            await Restart("--tuning=" + NewFile("good.json", Good), "--variant=E-0001/a", "--bugs=" + bugs, "--commit=0a1b2c3+changes");
            Press(Key.S, true);
            await Ticks(10, "the game does not tick");
            Press(Key.S, false);
            await Ticks(5, "the game does not tick");

            GD.Print("printed before the bug report");
            await Tap(Key.F9);
            int tick = _runner.World.Tick;
            string hash = _runner.World.StateHash();
            Check(Root.GuiGetFocusOwner() is LineEdit, "F9 does not ask for a note");
            await Type(note);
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
            bool window = DisplayServer.GetName() != "headless";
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
            string log = File.ReadAllText(Path.Combine(dir, "log.txt"));
            Check(log.Contains("printed before the bug report"), "log.txt does not hold what was printed before F9");
            Check(!log.Contains("printed during the bug report"), "log.txt goes on after F9");

            Tape tape = Tape.Load(Path.Combine(dir, "tape.json"));
            Check(tape.Entries.Count > 0, "the tape of the bug report is empty although a key was held");
            Check(tape.Tuning.Equals(Tuning.FromJson(Good)), "the tape carries " + tape.Tuning.ToJson().Trim() + " and not the values that were played");
            World replay = tape.Replay();
            Check(replay.StateHash() == hash, "the replay of the bug report ends in another state than the game");
            Is(state, "canonical", replay.CanonicalState());

            // A second one at once: it does not write over the first.
            await Tap(Key.F9);
            await Tap(Key.Enter);
            Check(Directory.GetDirectories(bugs).Length == 2, "a second bug report at once was not written beside the first");
            Check(Json(dir, "meta.json")["note"].Equals(note), "the second bug report was written over the first");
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
        }

        private async Task KeysDoNotLeak()
        {
            await Restart("--bugs=" + Path.Combine(_dir, "held"));
            PongGame pong = (PongGame)_runner.World.Sim;
            foreach (Key held in new[] { Key.Down, Key.S })
            {
                Press(held, true);
                await Ticks(5, "the game does not tick");
                await Tap(Key.F9);
                int before = pong.Paddle1Y;
                await Type("ws");
                await Seconds(0.1);
                Check(((LineEdit)Root.GuiGetFocusOwner()).Text == "ws", "with " + held + " held down the note reads " + ((LineEdit)Root.GuiGetFocusOwner()).Text);
                await Tap(Key.Enter);
                await Ticks(10, "the game does not go on");
                Check(pong.Paddle1Y == before, held + ", held since before the bug report, moved the paddle from " + before + " to " + pong.Paddle1Y);
                Press(held, false);
                await Ticks(2, "the game does not go on");
                await Moves(pong, held, 1);
            }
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
            await Tap(Key.Escape);
            await Ticks(5, "the game does not go on after Escape");
        }

        private async Task KeepsTheLog()
        {
            GD.Print("printed by the game\nin two lines");
            Printed("printed by the game");
            Printed("in two lines");
            ProjectSettings.GetSettingWithOverride(NoSuchSetting); // Godot warns about it
            Printed("WARNING: ");
            Check(LogBuffer.Snapshot().Any(line => line.Contains("no/such/setting")), "a warning of Godot itself is not in the log");
            await Task.Run(() => GD.Print("printed by another thread"));
            Printed("printed by another thread");

            const int each = 20000; // enough for the threads to get in each other's way
            Thread[] threads = Enumerable.Range(0, 4).Select(t => new Thread(() => { for (int i = 0; i < each; i++) LogBuffer.Add(t + ":" + i); })).ToArray();
            foreach (Thread thread in threads) thread.Start();
            foreach (Thread thread in threads) thread.Join();
            List<string> lines = LogBuffer.Snapshot();
            Check(lines.Count == 500, "the log holds " + lines.Count + " lines");
            for (int t = 0; t < 4; t++)
            {
                int[] seen = lines.Where(line => line.StartsWith(t + ":", StringComparison.Ordinal)).Select(line => int.Parse(line.Substring(2))).ToArray();
                Check(seen.SequenceEqual(Enumerable.Range(each - seen.Length, seen.Length)), "lines of one thread are missing or in another order");
            }
        }

        // ------------------------------------------------------------ helpers
        /// <summary>The game again, started with these words on its command line.</summary>
        private async Task Restart(params string[] arguments)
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
            Root.AddChild(game);
            CurrentScene = game;
            await ToSignal(this, SceneTree.SignalName.ProcessFrame);
            _runner = Only<SimRunner>(game);
            _view = Only<PongView>(game);
            _overlay = Only<DebugOverlay>(game);
            Check(_runner.World != null, "the SimRunner has no World");
        }

        private void Stop()
        {
            foreach (Key key in _down.ToArray()) Press(key, false); // a test that failed may have left one down
            if (CurrentScene != null) CurrentScene.Free();
            _runner = null;
            _view = null;
            _overlay = null;
        }

        private static T Only<T>(Node game) where T : Node
        {
            List<T> found = new List<T>();
            foreach (Node child in game.GetChildren()) if (child is T) found.Add((T)child);
            Check(found.Count == 1, "the game has " + found.Count + " " + typeof(T).Name + " and not one");
            return found[0];
        }

        private async Task Seconds(double seconds)
        {
            ulong end = Time.GetTicksUsec() + (ulong)(seconds * 1000000.0);
            while (Time.GetTicksUsec() < end) await ToSignal(this, SceneTree.SignalName.ProcessFrame);
        }

        private async Task Frames(int count)
        {
            for (int i = 0; i < count; i++) await ToSignal(this, SceneTree.SignalName.ProcessFrame);
        }

        private async Task<int> TicksIn(double seconds)
        {
            int before = _runner.World.Tick;
            await Seconds(seconds);
            return _runner.World.Tick - before;
        }

        /// <summary>Let the game make this many ticks. It has two seconds for it.</summary>
        private async Task Ticks(int count, string otherwise)
        {
            int end = _runner.World.Tick + count;
            ulong late = Time.GetTicksUsec() + 2000000;
            while (_runner.World.Tick < end)
            {
                Check(Time.GetTicksUsec() < late, otherwise);
                await Frames(1);
            }
        }

        private void Press(Key key, bool pressed, char text = '\0')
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

        /// <summary>A short press: the key is up again before the game has seen it go down.</summary>
        private async Task Tap(Key key, char text = '\0')
        {
            bool held = _down.Contains(key);
            Press(key, true, text);
            if (!held) Press(key, false);
            await Frames(4);
        }

        private async Task Type(string text)
        {
            foreach (char c in text) await Tap(c < 128 ? (Key)char.ToUpperInvariant(c) : Key.None, c);
        }

        private string NewFile(string name, string text)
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

        /// <summary>A line that begins like this is in the log, and so on the console.</summary>
        private static void Printed(string start)
        {
            Check(LogBuffer.Snapshot().Any(line => line.StartsWith(start, StringComparison.Ordinal)), "nothing in the log begins with " + start);
        }

        private static string Argument(string prefix)
        {
            foreach (string argument in OS.GetCmdlineUserArgs())
                if (argument.StartsWith(prefix, StringComparison.Ordinal)) return argument.Substring(prefix.Length);
            throw new ArgumentException("missing " + prefix);
        }

        private static KeyValuePair<string, Func<BootTest, Task>> Test(string name, Func<BootTest, Task> body)
        {
            return new KeyValuePair<string, Func<BootTest, Task>>(name, body);
        }

        private static void Check(bool ok, string otherwise)
        {
            if (!ok) throw new CheckFailed(otherwise);
        }

        private sealed class CheckFailed : Exception
        {
            public CheckFailed(string message) : base(message)
            {
            }
        }
    }
}
