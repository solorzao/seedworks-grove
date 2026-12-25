// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: Godot's frame rate must never leak into the simulation. This runs the World at a fixed
// 60 Hz using an accumulator, feeds it the Commands gathered from InputSource, and records every
// Command on a Tape so any session can be replayed without Godot.

using System.Collections.Generic;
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

        public World World { get; private set; }

        /// <summary>Everything fed to the world since Restart. Tape.Ticks is kept equal to World.Tick.</summary>
        public Tape Tape { get; private set; }

        private double _accumulator;
        private readonly List<Command> _commands = new List<Command>();

        public override void _Ready()
        {
            Restart(Seed);
        }

        public void Restart(int seed)
        {
            Seed = seed;
            World = GameFactory.CreateWorld(seed);
            Tape = new Tape();
            Tape.Seed = seed;
            Tape.Ticks = 0;
            _accumulator = 0.0;
        }

        public override void _Process(double delta)
        {
            _accumulator += delta;
            int steps = 0;
            while (_accumulator >= StepSeconds && steps < MaxStepsPerFrame)
            {
                _commands.Clear();
                InputSource.Poll(_commands);
                for (int i = 0; i < _commands.Count; i++) Tape.Add(World.Tick, _commands[i]);
                World.Step(_commands);
                Tape.Ticks = World.Tick;
                _accumulator -= StepSeconds;
                steps++;
            }
            if (steps == MaxStepsPerFrame) _accumulator = 0.0;
        }
    }
}
