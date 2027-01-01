// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: Godot's frame rate must never leak into the simulation. This runs the World at a fixed
// 60 Hz using an accumulator, feeds it the Commands gathered from InputSource, and records every
// Command on a Tape so any session can be replayed without Godot. When the values asked for cannot
// be used (TuningSource) it does not tick at all.

using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class SimRunner : Node
    {
        public const int TicksPerSecond = 60;
        private const double StepSeconds = 1.0 / TicksPerSecond;
        private const int MaxStepsPerFrame = 8; // avoid a death spiral after a long hitch

        public int Seed = 12345;

        /// <summary>Numbers that the person is trying out, or null. They go before those of the game (Trying.cs).</summary>
        public Tuning Tried;

        /// <summary>The command line of the game. It can name the values to play.</summary>
        public string[] Arguments = Boot.CommandLine();

        /// <summary>1 = real time, less = slow motion (F4). Only changes how often we step, never what a step does.</summary>
        public float TimeScale = 1f;

        /// <summary>True while the bug report (BugReporter) or the pause (Frame) stands over the game: no tick is made. The report sets it here,
        /// the pause sets Resting, so that a report in the middle of the pause leaves that as it was.</summary>
        public bool Paused { get { return Reporting || Resting; } set { Reporting = value; } }
        public bool Reporting { get; private set; }
        public bool Resting;

        /// <summary>
        /// True when the values asked for could not be used (TuningSource.Error says why). The world
        /// then exists only so nothing else breaks: it holds the defaults and never ticks.
        /// </summary>
        public bool Blocked { get; private set; }

        public World World { get; private set; }

        /// <summary>Everything fed to the world since Restart. Tape.Ticks is kept equal to World.Tick, and one more once a step has failed.</summary>
        public Tape Tape { get; private set; }

        /// <summary>The view looks at the world: in Take it is called in each tick, for no frame is drawn meanwhile.</summary>
        public Action Seen;

        private double _accumulator;
        private bool _failed;
        private readonly List<Command> _commands = new List<Command>();

        public override void _Ready()
        {
            Restart(Seed);
        }

        public void Restart(int seed)
        {
            Seed = seed;
            Tuning tuning = TuningSource.Load(Arguments); // command line, then the shipped file, then defaults
            Blocked = TuningSource.Blocked;
            if (Tried != null && !Blocked) foreach (KeyValuePair<string, int> one in Tried.Values) tuning = tuning.With(one.Key, one.Value);
            World = GameFactory.CreateWorld(seed, tuning);
            Tape = new Tape();
            Tape.Seed = seed;
            Tape.Tuning = tuning; // so a bug bundle replays with the values that were played
            // When blocked, TuningSource has already printed the one line that says so.
            if (!Blocked && Tried == null) GD.Print("tuning: " + TuningSource.Label + (tuning.Equals(Tuning.Default) ? " (defaults)" : " " + tuning.ToJson().Trim()));
            Tape.Ticks = 0;
            _accumulator = 0.0;
            _failed = false;
        }

        /// <summary>Goes on at the end of a recording (Kept.cs). The view sees each tick of it as it once did, so afterwards it knows all that it knew then,
        /// and its picture is the same. Nobody hears any of it.</summary>
        public void Take(Tape tape)
        {
            Seed = tape.Seed;
            Tape = tape;
            _accumulator = 0.0;
            _failed = false;
            Sounds.Silent = true;
            World = GameFactory.CreateWorld(tape.Seed, tape.Tuning);
            Tape.Entry[] all = tape.Entries.OrderBy(entry => entry.Tick).ToArray();
            void See() { try { Seen?.Invoke(); } catch (Exception) { /* Godot has printed it when the game was played, and the game went on */ } }
            int next = 0;
            See();
            while (World.Tick < tape.Ticks)
            {
                _commands.Clear();
                for (; next < all.Length && all[next].Tick <= World.Tick; next++) _commands.Add(all[next].Command);
                World.Step(_commands);
                See();
            }
            Sounds.Silent = false;
            InputSource.Forget(all.LastOrDefault(entry => entry.Command.Action == "click").Command.Value == 1); // is a button of the mouse still down for the rules?
        }

        public override void _Process(double delta)
        {
            if (Blocked) return; // not the values that were asked for: nothing is played
            if (Paused) return;
            if (_failed) return; // a step that threw has left half a state; nothing that comes after it could be replayed

            _accumulator += delta * TimeScale;
            int steps = 0;
            while (_accumulator >= StepSeconds && steps < MaxStepsPerFrame)
            {
                _commands.Clear();
                InputSource.Poll(_commands);
                for (int i = 0; i < _commands.Count; i++) Tape.Add(World.Tick, _commands[i]);
                Tape.Ticks = World.Tick + 1; // before the step: if it throws, the replay of a bug report has to come to it too
                _failed = true;
                World.Step(_commands);
                _failed = false;
                _accumulator -= StepSeconds;
                steps++;
            }
            if (steps == MaxStepsPerFrame) _accumulator = 0.0;
        }
    }
}
