// Controls: C8 (boot smoke).
// Plays the game for a few seconds as fast as it goes, which is hours of play, while another thread makes .NET clean
// up its memory over and over. Godot 4.8.0 can crash or freeze when something of its own is thrown away at such a
// moment (docs/engine-seams.md, "Faults of Godot 4.8.0").
// `python tools/godot_run.py crashes` puts this into a copy of the game as LongRun.cs. It is never part of a game.

using System;
using System.Diagnostics;
using System.Threading;
using Game.Runtime;
using Godot;

namespace Game.Tests
{
    public sealed partial class LongRun : SceneTree
    {
        private const double Seconds = 6;
        private const double PauseSeconds = 0.0005;  // without a pause between two clean-ups the game never gets a turn

        // A run in which little happened proves nothing. After its 6 seconds a usual one has 6000 ticks or more, also on a
        // computer that has much else to do. When one has too little by then it goes on until it has enough, but not for ever.
        private const int LeastTicks = 3600;
        private const int LeastCleanUps = 300;
        private const double MostSeconds = 30;

        private readonly Stopwatch _watch = Stopwatch.StartNew();
        private System.Threading.Thread _cleaner;
        private volatile bool _stop;
        private volatile int _cleanUps;
        private Node _game;
        private SimRunner _runner;

        public override void _Initialize()
        {
            string scene = ProjectSettings.GetSetting("application/run/main_scene").AsString();
            _game = ResourceLoader.Load<PackedScene>(scene).Instantiate();
            Root.AddChild(_game);
            _cleaner = new System.Threading.Thread(CleanUp) { IsBackground = true };
            _cleaner.Start();
        }

        public override bool _Process(double delta)
        {
            double seconds = _watch.Elapsed.TotalSeconds;
            if (seconds < Seconds) return false;
            if (_runner == null) _runner = Runner();  // once, because every search makes something that is thrown away
            int ticks = _runner == null ? 0 : _runner.World.Tick;
            bool enough = ticks >= LeastTicks && _cleanUps >= LeastCleanUps;
            if (!enough && seconds < MostSeconds) return false;
            _stop = true;
            _cleaner.Join();

            GD.Print("LONG RUN: ", ticks, " ticks, ", _cleanUps, " clean-ups");
            if (!enough)
            {
                GD.PushError($"the long run did too little to prove anything: {ticks} ticks, {_cleanUps} clean-ups");
                Quit(1);
            }
            return true;
        }

        private SimRunner Runner()
        {
            foreach (Node child in _game.GetChildren())
            {
                if (child is SimRunner runner) return runner;
            }
            return null;
        }

        private void CleanUp()
        {
            Stopwatch pause = new Stopwatch();
            while (!_stop)
            {
                GC.Collect(GC.MaxGeneration, GCCollectionMode.Forced, blocking: true, compacting: true);
                _cleanUps++;
                pause.Restart();
                while (pause.Elapsed.TotalSeconds < PauseSeconds) System.Threading.Thread.Yield();
            }
        }
    }
}
