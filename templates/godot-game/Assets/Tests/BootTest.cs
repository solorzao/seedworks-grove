// Controls: C8 (boot smoke, Godot tier).
// This game's own tests in the window, and what EveryGame.cs asks of it. What holds for every game is tested there, with the
// helpers that the tests here use; no ticket has to touch or read it. Add a test = one line in All, and one method.
// What a place or a part of the game brings is tested in a file of its own, such as ForestTest.cs, which nobody lists. It is a part
// of this class, so it has all that stands here, and the name of each thing in it says where it belongs (ForestDeerComes):
//   public sealed partial class BootTest
//   {
//       private static readonly KeyValuePair<string, Func<BootTest, Task>>[] ForestTests =
//       {
//           Test("the deer comes", t => t.ForestDeerComes()),
//       };
//       private async Task ForestDeerComes() { ... }
//   }
// Run by checks.py --godot, which also fails on any error Godot prints:
//   godot --headless --path . --script res://Assets/Tests/BootTest.cs -- --results=<file> --run=<id>

using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Game.Runtime;
using Game.Sim;
using Game.Sim.Pong;
using Godot;

namespace Game.Tests
{
    public sealed partial class BootTest : EveryGame
    {
        public static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =
        {
            Test("held keys move the paddle", t => t.KeysMoveThePaddle()),
            Test("the ball is heard where it touches something", t => t.BallIsHeard()),
            Test("a game that goes on is as one that was never closed", t => t.LooksTheSame()),
        };

        protected override void Play(bool on)
        {
            Press(Key.S, on);
        }

        protected override void Look(Image picture)
        {
            Vector2I paddle = (Vector2I)(new Vector2(PongGame.Paddle1X, Pong().Paddle1Y) * picture.GetHeight() / PongGame.FieldH);
            Vector2I beside = paddle - new Vector2I(paddle.X / 2, 0);
            Check(!picture.GetPixelv(paddle).IsEqualApprox(picture.GetPixelv(beside)), "there is no paddle in the picture at " + paddle);
        }

        private PongGame Pong()
        {
            return (PongGame)_runner.World.Sim;
        }

        private async Task KeysMoveThePaddle()
        {
            PongGame pong = Pong();
            int start = pong.Paddle1Y;
            await Seconds(0.2);
            Check(pong.Paddle1Y == start, "the paddle moved although no key was held");
            foreach (Key up in new[] { Key.W, Key.Up }) await Moves(pong, up, -1);
            foreach (Key down in new[] { Key.S, Key.Down }) await Moves(pong, down, 1);
            for (int i = 0; i < 6; i++)
            {
                int before = _runner.World.Tick;
                await Tap(Key.W);
                Check(_runner.World.Tick > before, "a short press was over before the rules made a step");
            }
            await Step();
            int stood = pong.Paddle1Y, tick = _runner.World.Tick;
            await Tap(Key.W);
            Check(pong.Paddle1Y < stood && _runner.World.Tick == tick + 2, "a short press did not reach a game that stands still");
            Window.WindowInputEventHandler pauses = e => _runner.Paused |= e is InputEventKey k && k.Pressed;
            Root.WindowInput += pauses;
            await Tap(Key.P); // a key that pauses the game: that is no step which fails
            Root.WindowInput -= pauses;
            Check(_runner.Paused && _runner.World.Tick == tick + 2, "a short press that pauses the game made a step of it");
            _runner.Paused = false;
        }

        private async Task BallIsHeard()
        {
            await Replay(Recorded("sample.json"));
            await Until(() => Pong().Hits > 0, "nobody hits the ball in the recorded game");
            await Step(2); // the view sees a tick in the frame behind it
            Check(Played("Paddle") == 1, "a paddle has hit the ball, and the sound of it was played " + Played("Paddle") + " times");
            await Until(() => Played("Wall") > 0, "the ball comes to the edge and nobody hears it");
            await Until(() => Played("Point") > 0, "a point and no sound");
        }

        /// <summary>What the view knows, and what is heard next, is the same as without closing.</summary>
        private async Task LooksTheSame()
        {
            await Replay(Recorded("sample.json"));
            await Until(() => Pong().Score1 + Pong().Score2 > 0, "no point in the recorded game");
            await Step(20);
            Tape tape = Tape.FromJson(_runner.Tape.ToJson());
            string Knows()
            {
                PongView view = Only<PongView>(CurrentScene);
                return string.Join(" ", new[] { typeof(PongView), typeof(Stage) }.SelectMany(type => type.GetFields(BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                    .Where(field => field.FieldType.IsValueType && field.Name != "Tick").Select(field => field.Name + "=" + field.GetValue(view)));
            }
            string before = Knows();
            await Restart();
            _runner.Resting = true;
            _runner.Take(tape);
            await Frames(2);
            Check(Knows() == before, "the view knew " + before + ", and afterwards " + Knows());
            Check(Played("Paddle") + Played("Wall") + Played("Point") == 0, "the game comes back with the noise of all that was");
            Settings.Load(null);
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
    }
}
