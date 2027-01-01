// Plays in place of a person: clumsy (hand 0), fair (1) or good (2). A story cannot be lost, and the good one is only quicker.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public static class StandIn
    {
        private static readonly int[] Hesitates = { 12, 6, 0 }; // ticks out of 30

        public static void Play(ISimulation game, int tick, int hand, Rng chance, List<Command> doing)
        {
            Sketch g = (Sketch)game;
            void Key(string key, int value = 1) { doing.Add(new Command(1, key, value)); }
            if (g.Phase == Phase.Over) { if (g.PhaseTicks > 90) Key("again"); return; }
            if (g.Phase == Phase.Waiting && g.PhaseTicks < 40) return;
            if (g.Talk.On) { if (tick % (30 + 20 * (2 - hand)) == 0) Key(g.Talk.Asks > 0 ? "choose" : "again"); return; }
            if (tick % 30 < Hesitates[hand] || g.In.Going > 0) return;

            Turn clock = g.Houses.Of<Bakery>().Clock;
            if (clock.Held) { if (clock.Way() != 0) Key("x", clock.Way()); else if (tick % 10 == 0) Key("again"); return; }
            string to = clock.Done ? "" : "the bakery"; // the room in which one has something to do, or out of it
            int x, z;
            if (g.In.Here is Chamber room) { if (clock.Done) room.Before("", out x, out z); else (x, z) = (clock.X, clock.Y); }
            else if (clock.Done) { Person hanne = g.Lives["Hanne"]; (x, z) = (hanne.ToX, hanne.ToZ); }
            else Isle.Harbour.Houses.Before(to, out x, out z);

            if (tick % 12 == 0 && (clock.Near || g.In.Near == to || clock.Done && g.Lives.Near == "Hanne")) Key("again");
            int dx, dz;
            if (g.In.Here is Chamber here) here.Way(g.X, g.Z, x, z, 300, 70, out dx, out dz); else Isle.Island.Way(g.X, g.Z, x, z, 900, 70, out dx, out dz);
            if (dx == 0 && dz == 0) return;
            int off = ((Ways.Turn(dx, dz) - (g.In.Here == null ? g.Turn : 0) + 180) % 360 + 360) % 360 - 180; // so far beside where the camera looks
            if (Math.Abs(off) > 22) Key("x", Math.Sign(off));
            if (Math.Abs(off) < 68) Key("y", -1); else if (Math.Abs(off) > 112) Key("y", 1);
        }

        public static bool Over(ISimulation game) { return ((Sketch)game).Phase == Phase.Over; }
        public static bool Won(ISimulation game) { return Over(game); }
        public static int Points(ISimulation game) { return ((Sketch)game).Right ? 1 : 0; }
    }
}
