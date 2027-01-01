// Lets the stand-in of an older game play, and writes down what it did, as templates/godot-game/SimTests/Program.cs --play does for the others.
//
// Controls: C21 (a tape is what happened), C9 (determinism). Principle: P5.
// Only for a game whose SimTests/Measure.cs plays a whole match by itself, in Run(seed, ticks, tuning). `tools/godot_run.py picture --played`
// builds it beside that file and a copy of the rules, where World.Step tells Saw of each step. It is in no game.
// --play=<file.json> [--seed=N] [--ticks=N] [--tuning=<file>]

using System;
using System.Collections.Generic;
using Game.Sim;

namespace SimTests
{
    public static class StudioPlay
    {
        private static World _world;
        private static Tape _tape;

        public static void Saw(World world, IReadOnlyList<Command> commands)
        {
            if (!ReferenceEquals(world, _world)) { _world = world; _tape = new Tape(); }
            foreach (Command command in commands) _tape.Add(world.Tick, command);
        }

        public static int Main(string[] args)
        {
            Dictionary<string, string> given = new Dictionary<string, string> { { "--seed", "1" }, { "--ticks", "7200" } }; // two minutes: when a round is over nobody can ask here
            foreach (string arg in args) given[arg.Split('=')[0]] = arg.Substring(arg.IndexOf('=') + 1);
            try
            {
                int seed = int.Parse(given["--seed"]), ticks = int.Parse(given["--ticks"]);
                Tuning tuning = given.ContainsKey("--tuning") ? Tuning.Load(given["--tuning"]) : Tuning.Default;
                string counters = "";
                foreach (KeyValuePair<string, long> kv in Measure.Run(seed, ticks, tuning))
                    if (kv.Key != "ticks") counters += " " + kv.Key + "=" + kv.Value;
                Tape tape = _tape;
                string hash = _world.StateHash();
                tape.Seed = seed;
                tape.Ticks = _world.Tick;
                tape.Tuning = tuning;
                if (tape.Replay().StateHash() != hash) throw new InvalidOperationException("the round, played again from its recording, goes another way");
                tape.Save(given["--play"]);
                Console.WriteLine("PLAYED seed=" + seed + " ticks=" + tape.Ticks + " rounds=- hash=" + hash + counters);
                foreach (string change in Walk.Changes(tape)) Console.WriteLine(change);
                return 0;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("ERROR: " + ex.GetType().Name + ": " + ex.Message);
                return 1;
            }
        }
    }
}
