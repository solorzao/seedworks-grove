// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: the world advances ONLY through Step(commands). Same seed + same
// commands on the same ticks => same state hash, on any machine, any time.
// There is no other way in: no clocks, no globals, no engine callbacks.

using System.Collections.Generic;

namespace Game.Sim
{
    public sealed class World
    {
        private static readonly Command[] NoCommands = new Command[0];

        private readonly Rng _rng;
        private readonly ISimulation _sim;
        private readonly List<Command> _ordered = new List<Command>();

        public World(int seed, ISimulation sim)
            : this(seed, sim, Tuning.Default)
        {
        }

        /// <summary>
        /// <paramref name="tuning"/> must be the one <paramref name="sim"/> was made with
        /// (GameFactory does both); World keeps it only to write it into the hashed state.
        /// </summary>
        public World(int seed, ISimulation sim, Tuning tuning)
        {
            Seed = seed;
            Tuning = tuning ?? Tuning.Default;
            _sim = sim;
            _rng = new Rng(seed);
            _sim.Start(_rng);
        }

        public int Seed { get; private set; }

        /// <summary>The values this world was made with. Only values that were set are in the hash.</summary>
        public Tuning Tuning { get; private set; }

        /// <summary>Number of completed steps. The next Step() is "tick Tick".</summary>
        public int Tick { get; private set; }

        /// <summary>The game rules object. Views may read it (cast to the concrete type); they must never mutate it.</summary>
        public ISimulation Sim
        {
            get { return _sim; }
        }

        public void Step()
        {
            Step(NoCommands);
        }

        public void Step(IReadOnlyList<Command> commands)
        {
            // Canonical order: input arrival order must never change the outcome.
            // (Insertion sort: tiny lists, no allocation, fully deterministic.)
            _ordered.Clear();
            if (commands != null)
            {
                for (int i = 0; i < commands.Count; i++)
                {
                    Command c = commands[i];
                    int j = _ordered.Count;
                    _ordered.Add(c);
                    while (j > 0 && Command.Compare(_ordered[j - 1], c) > 0)
                    {
                        _ordered[j] = _ordered[j - 1];
                        j--;
                    }
                    _ordered[j] = c;
                }
            }

            _sim.Step(_ordered, _rng);
            Tick++;
        }

        /// <summary>Canonical text of the whole world: framework fields first, then the game's, then any tuning values that were set.</summary>
        public string CanonicalState()
        {
            return WriteState().Canonical;
        }

        /// <summary>SHA-256 hex of the canonical state. Compare these to prove two runs are identical.</summary>
        public string StateHash()
        {
            return WriteState().Hash();
        }

        private StateWriter WriteState()
        {
            StateWriter w = new StateWriter();
            w.Int("tick", Tick);
            w.Int("seed", Seed);
            w.ULong("rng", _rng.State);
            _sim.Write(w);
            Tuning.Write(w); // after the game's lines; writes nothing when no value is set
            return w;
        }
    }
}
