// Controls: C8 (boot smoke, Godot tier).
// Rule: "it compiles" is not "it boots". This loads the scene the project starts with, lets the
// game build itself and run in real time, and looks at it from outside: the game does not know it
// is being tested. The results file is written last, so a run that ends early leaves none.
// Run by checks.py --godot, which also fails on any error Godot prints:
//   godot --headless --path . --script res://Assets/Tests/BootTest.cs -- --results=<file> --run=<id>

using System;
using System.Collections.Generic;
using System.IO;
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
        };

        private SimRunner _runner;
        private PongView _view;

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

        // ------------------------------------------------------------ helpers
        /// <summary>Start the game as Godot does: the scene that project.godot names.</summary>
        private async Task Start()
        {
            string main = ProjectSettings.GetSetting("application/run/main_scene").AsString();
            Check(main != "", "project.godot names no scene to start with");
            PackedScene scene = ResourceLoader.Load<PackedScene>(main);
            Check(scene != null, "cannot load " + main);
            Node game = scene.Instantiate();
            Root.AddChild(game);
            CurrentScene = game;
            await ToSignal(this, SceneTree.SignalName.ProcessFrame);
            _runner = Only<SimRunner>(game);
            _view = Only<PongView>(game);
            Check(_runner.World != null, "the SimRunner has no World");
        }

        private void Stop()
        {
            if (CurrentScene != null) CurrentScene.Free();
            _runner = null;
            _view = null;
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

        private static void Press(Key key, bool pressed)
        {
            InputEventKey e = new InputEventKey();
            e.PhysicalKeycode = key;
            e.Pressed = pressed;
            Input.ParseInputEvent(e);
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
