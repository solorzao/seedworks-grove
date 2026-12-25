// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: ALL input to the simulation is a Command. Keyboard, voice, network, AI
// and replay tapes all produce the same struct, so a recorded stream of
// Commands is a complete description of a play session.
//
// Commands are plain data: a player slot, an action name and an integer value.
// Keep values integral (e.g. -1/0/1, or a fixed-point amount) so they survive a
// JSON round trip bit-for-bit.

namespace Game.Sim
{
    public readonly struct Command
    {
        /// <summary>Player slot, 1-based by convention (0 = system/no player).</summary>
        public readonly int Player;

        /// <summary>What to do, e.g. "move". Compared ordinally, case-sensitive.</summary>
        public readonly string Action;

        /// <summary>Integer argument; meaning depends on Action.</summary>
        public readonly int Value;

        public Command(int player, string action, int value)
        {
            Player = player;
            Action = action ?? string.Empty;
            Value = value;
        }

        /// <summary>
        /// Total order used by World to canonicalise the commands of one tick, so
        /// the result never depends on the order input happened to arrive in.
        /// </summary>
        public static int Compare(Command a, Command b)
        {
            int c = a.Player.CompareTo(b.Player);
            if (c != 0) return c;
            c = string.CompareOrdinal(a.Action, b.Action);
            if (c != 0) return c;
            return a.Value.CompareTo(b.Value);
        }

        public override string ToString()
        {
            return "P" + Player + " " + Action + " " + Value;
        }
    }
}
