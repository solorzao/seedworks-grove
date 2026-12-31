// Controls: C9 (determinism).
// Rule: this is the ONLY place that names the concrete game. It is that of the template, but that a sketch
// has neither adjustable numbers nor counters.

using System.Collections.Generic;

namespace Game.Sim
{
    public static class GameFactory
    {
        public static ISimulation CreateSimulation()
        {
            return CreateSimulation(Tuning.Default);
        }

        public static ISimulation CreateSimulation(Tuning tuning)
        {
            return new Sketch();
        }

        public static World CreateWorld(int seed)
        {
            return CreateWorld(seed, Tuning.Default);
        }

        /// <summary>Throws ArgumentException when the game does not have a name in <paramref name="tuning"/> or cannot run with a value.</summary>
        public static World CreateWorld(int seed, Tuning tuning)
        {
            if (tuning == null) tuning = Tuning.Default;
            return new World(seed, CreateSimulation(tuning), tuning);
        }

        /// <summary>The game's tunable names with their default values, sorted by name. A fresh copy every call.</summary>
        public static IReadOnlyList<KeyValuePair<string, int>> TuningDefaults()
        {
            return new KeyValuePair<string, int>[0];
        }

        /// <summary>The names of the run counters the game reports for experiments, sorted by name.</summary>
        public static string[] CounterNames()
        {
            return new string[0];
        }
    }
}
