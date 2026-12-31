// Plays a recorded game in place of whatever the keys, the clock and the game itself would do.
//
// Controls: C21 (a tape is what happened), C9 (determinism). Principle: P5.
// `tools/godot_run.py picture` puts this file into its own copy of a game and calls it there from two places: where a world is
// made (GameFactory.CreateWorld) and where it takes a step (World.Step). It is in no game, and in no finished program.
// STUDIO_TAPE names the recording. Without it everything goes on as if this were not here.

using System.Collections.Generic;
using GD = Godot.GD;

namespace Game.Sim
{
    public static class StudioTape
    {
        private static readonly string Path = System.Environment.GetEnvironmentVariable("STUDIO_TAPE");
        private static readonly Godot.StringName Shown = "studio_tick"; // godot_picture.gd reads there how far the game is
        private static readonly Dictionary<int, List<Command>> Commands = new Dictionary<int, List<Command>>();
        private static Tape _tape;

        /// <summary>Before a world is made: the seed and the values of the recording.</summary>
        public static void Begin(ref int seed, ref Tuning tuning)
        {
            if (string.IsNullOrEmpty(Path)) return;
            if (_tape == null)
            {
                Tape tape = Tape.Load(Path);
                foreach (Tape.Entry entry in tape.Entries)
                {
                    if (!Commands.TryGetValue(entry.Tick, out List<Command> now)) Commands[entry.Tick] = now = new List<Command>();
                    now.Add(entry.Command);
                }
                _tape = tape;
                GD.Print("tape: seed " + tape.Seed + ", " + tape.Ticks + " ticks");
            }
            seed = _tape.Seed;
            tuning = _tape.Tuning;
            Godot.Engine.Singleton.SetMeta(Shown, 0); // a new round, also when it begins in the very frame that ends the last one
        }

        /// <summary>What a world gets for its next step: what the recording has for that tick, and not <paramref name="commands"/>.</summary>
        public static IReadOnlyList<Command> Next(int tick, IReadOnlyList<Command> commands)
        {
            if (_tape == null) return commands;
            return Commands.TryGetValue(tick, out List<Command> now) ? now : new List<Command>();
        }

        /// <summary>After the step.</summary>
        public static void Done(World world)
        {
            if (_tape == null) return;
            Godot.Engine.Singleton.SetMeta(Shown, world.Tick);
            if (world.Tick == _tape.Ticks) GD.Print("tape: ended with STATE_HASH=" + world.StateHash());
        }
    }
}
