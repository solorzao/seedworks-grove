// Plays in place of a person, as well as somebody clumsy (hand 0), fair (1) or good (2). `python tools/sketch.py try` lets them play whole
// rounds and says how long these take and who wins. It looks at the rules as a person looks at the screen, and does what the keys can do.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public static class StandIn
    {
        // How well each of them plays, clumsy, fair and good: ticks out of 30 in which they hesitate, and how often in a hundred they go wrong.
        private static readonly int[] Hesitates = { 15, 7, 1 }, Errs = { 22, 8, 0 };

        /// <summary>What this hand does in this tick, as commands of player 1.</summary>
        public static void Play(ISimulation game, int tick, int hand, Rng chance, List<Command> doing)
        {
            Sketch g = (Sketch)game;
            if (g.Phase == Phase.Over) { if (g.PhaseTicks > 90) doing.Add(new Command(1, "again", 1)); return; }
            if (g.Phase == Phase.Waiting && g.PhaseTicks < 40) return; // looks first
            if (g.Phase == Phase.Waiting) { doing.Add(new Command(1, "x", 1)); return; } // the key that begins the round, as in Sketch.Step
            if (tick % 30 < Hesitates[hand]) return;

            // HERE: what it wants to do now. This one runs to the nearest star.
            int want = -1; long least = long.MaxValue;
            for (int i = 0; i < Sketch.Things; i++)
            {
                long x = (g.ThingX[i] - g.X) / Sketch.U, y = (g.ThingY[i] - g.Y) / Sketch.U, far = x * x + y * y;
                if (!g.Taken[i] && far < least) { least = far; want = i; }
            }
            if (want < 0) return;
            int way = chance.NextInt(100) < Errs[hand] ? -1 : 1;
            Go("x", (g.ThingX[want] - g.X) * way, doing);
            Go("y", (g.ThingY[want] - g.Y) * way, doing);
        }

        private static void Go(string key, int far, List<Command> doing)
        {
            if (Math.Abs(far) > 14 * Sketch.U) doing.Add(new Command(1, key, Math.Sign(far)));
        }

        public static bool Over(ISimulation game) { return ((Sketch)game).Phase == Phase.Over; }
        public static bool Won(ISimulation game) { return ((Sketch)game).Won; }
        public static int Points(ISimulation game) { return ((Sketch)game).Points; }
    }
}
