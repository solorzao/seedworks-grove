// Controls: C9 (determinism).
// Rule: this is the ONLY place that names the concrete game. Godot code and the
// SimTests runner both create worlds here, so swapping Pong for a new game is
// a change to this file only and nothing else in the plumbing moves.

using System.Collections.Generic;
using Game.Sim.Pong;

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
            return new PongGame(tuning); // <- replace with your game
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
            return PongGame.TuningDefaults(); // <- replace with your game
        }

        /// <summary>The names of the run counters the game reports for experiments, sorted by name.</summary>
        public static string[] CounterNames()
        {
            return (string[])PongGame.CounterNames.Clone(); // <- replace with your game
        }
    }
}
