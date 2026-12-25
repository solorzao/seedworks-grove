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

        private readonly Stopwatch _watch = Stopwatch.StartNew();
        private System.Threading.Thread _cleaner;
        private volatile bool _stop;
        private int _cleanUps;
        private Node _game;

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
            if (_watch.Elapsed.TotalSeconds < Seconds) return false;
            _stop = true;
            _cleaner.Join();

            int ticks = 0;
            foreach (Node child in _game.GetChildren())
            {
                if (child is SimRunner runner) ticks = runner.World.Tick;
            }
            GD.Print("LONG RUN: ", ticks, " ticks, ", _cleanUps, " clean-ups");
            // A run in which little happened proves nothing. A usual one has 100000 ticks and 5000 clean-ups.
            if (ticks < 3600 || _cleanUps < 300)
            {
                GD.PushError($"the long run did too little to prove anything: {ticks} ticks, {_cleanUps} clean-ups");
                Quit(1);
            }
            return true;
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
