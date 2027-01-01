// A stand-in, only until the kit's Sounds.cs has these members itself. Then this file goes.

namespace Game.Runtime
{
    public sealed partial class Sounds
    {
        /// <summary>How loud, 0 to 1.</summary>
        public static float Effects = 1f, Music = 1f;

        /// <summary>M: everything is silent, and goes on.</summary>
        public static bool Off;

        /// <summary>The game stands still: every sound stays where it is.</summary>
        public static bool Held;
    }
}
