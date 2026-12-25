// Controls: C9 (determinism), C8 (boot smoke).
// Rule: a game plugs into the factory by implementing this interface. World
// owns the plumbing (tick counter, seed, RNG, command ordering, hashing);
// the game owns only its rules. To make a new game, add a folder next to
// Pong/, implement ISimulation, and change the marked lines in GameFactory.cs.
//
// A game's adjustable numbers come in through its constructor as a Tuning
// (see Tuning.cs): read each with tuning.Get(name, default) once, keep it in
// a readonly field, and refuse names the game does not have.

namespace Game.Sim
{
    public interface ISimulation
    {
        /// <summary>Called once by World, right after the RNG is created. Draw any initial randomness here.</summary>
        void Start(Rng rng);

        /// <summary>
        /// Advance exactly one tick. Commands arrive already sorted into the canonical
        /// order. Use only <paramref name="rng"/> for randomness; never read a clock.
        /// </summary>
        void Step(System.Collections.Generic.IReadOnlyList<Command> commands, Rng rng);

        /// <summary>Write every piece of state that affects future ticks, in a fixed order.</summary>
        void Write(StateWriter writer);

        /// <summary>Return null if the state is sane, else a message. Checked every tick by the boot smoke test (C8).</summary>
        string Validate();
    }
}
