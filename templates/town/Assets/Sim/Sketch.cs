// A small town that lives by the clock, whole and to be played: its streets, its people with their day, a room behind a door, a clock that is wrong, a book with a map.
// It is here to be changed: the person's own town, people, words and errands take the place of these, one after the other, and it runs all the while. What stays is the order
// in Step. What it looks like says Assets/Game/SketchView.cs, and each house is a file of its own, here and there: Bakery.cs and BakeryView.cs. What is said stands in Assets/Talk.txt.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    /// <summary>The town on its island: squares and streets, and of its houses only those that count.</summary>
    public static class Isle
    {
        public static readonly Streets Harbour = new Streets(7, Streets.Market("the market", 0, 8, 26, 20, 9), Streets.Square("the quay", 0, 62, 56, 9, 2), Streets.Street(4, -8, 62, -12, 40, -6, 12),
            Streets.Terrace(4, 0, -28, 42, -26), Streets.Shop("the bakery", -13, 12), Streets.Home("Hanne", -15, 44), Streets.Home("Nils", -5, 42), Streets.Tower("the clock tower", 13, 0));
        public static readonly Land Island = new Land(400, 7, Land.Isle(0, 0, 300, 4), Land.Hill(0, -60, 200, 24), Land.Town(Harbour));
    }

    /// <summary>What the houses of this town have in common.</summary>
    public abstract class TownHouse : House { public abstract bool Step(Sketch g, bool again, bool act, IReadOnlyList<Command> commands); }

    public enum Phase { Waiting, Playing, Over }

    public sealed class Sketch : ISimulation, ILives
    {
        public static readonly Numbers Numbers = new Numbers(
            new Number("walk", 70, 30, 140, "How fast one walks"),
            new Number("hour", 30, 10, 90, "How many seconds an hour of the town takes"));
        private readonly IReadOnlyDictionary<string, int> N;

        public readonly Houses<TownHouse> Houses = new Houses<TownHouse>();
        public Lives Lives { get; }
        public Talk Talk;
        public Journal Journal;
        public Indoors In;
        public int X, Z, Turn, PhaseTicks; // where one is, outside or in the room of In.Here, and where the camera looks
        public Phase Phase;
        public bool Told; // one has told Hanne
        public bool Right { get { return Lives.Did("Greta's clock is right"); } }

        public Sketch(Tuning tuning)
        {
            N = Numbers.With(tuning);
            Lives = Houses.Live(new Lives(Isle.Island) { Pace = N["hour"] } // each house brings its own people, and here are those of the streets
                .Has("Nils", "6 the quay: fishes", "12 in the bakery, at the counter", "13 the market: sits", "19 home")
                .Has("Hanne", "7 the market: sweeps", "11 the quay: looks at the sea", "13 the market: sits", "18 home"));
        }

        public void Start(Rng rng)
        {
            Enter(Phase.Waiting); Told = false; Talk = new Talk(); Journal = new Journal(Talk) { Finds = Lives.Finds }; // the book tells where somebody is now
            In = Houses.Doors(Isle.Harbour.Houses); Houses.Start(rng); Lives.Start(10);
            Isle.Harbour.Houses.Before("Hanne", out X, out Z); Turn = 0;
            Journal.Want("Find out why there is no bread", "Greta");
        }

        public void Step(IReadOnlyList<Command> commands, Rng rng)
        {
            int x = 0, y = 0; bool again = false, act = false; PhaseTicks++;
            foreach (Command one in commands)
                if (one.Action == "x") x = Math.Sign(one.Value); else if (one.Action == "y") y = Math.Sign(one.Value); else if (one.Action == "again") again = true; else if (one.Action == "act") act = one.Value != 0;
            if (Phase == Phase.Over) { if (again && PhaseTicks > 40) Start(rng); return; }
            if (Phase == Phase.Waiting && (x != 0 || y != 0)) Enter(Phase.Playing);

            if (Journal.Step(commands)) return;                                                             // the book is open: all stands still
            bool busy = Lives.Step(In, X, Z, again, Talk);                                                  // everybody goes on with their day, and who is near answers
            if (In.Goes(ref X, ref Z, ref Turn)) return;                                                    // one is in a door
            if (Talk.Step(commands)) { Journal.Met(Talk.Who); Told |= Right && Talk.Who == "Hanne"; return; }   // somebody talks, and one listens
            foreach (TownHouse one in Houses.All) busy |= one.Step(this, again && !busy, act, commands);    // what one's hands do in a house
            if (!Houses.Holds) { Walks(x, y); In.Step(X, Z, again && !busy); }                              // one walks, and goes through a door
            Journal.Clock(Lives.Day, Lives.Minute); Journal.Here(In.Outside(X, Z));

            if (Right) { Journal.Done("Find out why there is no bread"); Journal.Want("Tell Hanne that there will be bread", "Hanne"); }
            if (Told) { Journal.Done("Tell Hanne that there will be bread"); Enter(Phase.Over); }
        }

        /// <summary>Forward is away from the camera. It comes round with whom one steers, and in a room it stands still.</summary>
        private void Walks(int x, int y)
        {
            if (x == 0 && y == 0) return;
            if (In.Here == null) Turn = (Turn + x + 360) % 360;
            Land.Ahead((In.Here == null ? Turn : 0) + Ways.Turn(x, y), N["walk"], out int dx, out int dz);
            if (In.Here is Chamber room) room.Walk(ref X, ref Z, dx, dz); else Isle.Island.Walk(ref X, ref Z, dx, dz);
        }

        private void Enter(Phase phase) { Phase = phase; PhaseTicks = 0; }
        public string Validate() { return Lives.Validate() ?? Houses.Validate(); }

        public void Write(StateWriter w)
        {
            w.Int("phase", (int)Phase); w.Int("phase_ticks", PhaseTicks); w.Int("x", X); w.Int("z", Z); w.Int("turn", Turn); w.Bool("told", Told);
            In.Write(w); Lives.Write(w); Houses.Write(w); Talk.Write(w); Journal.Write(w);
        }
    }
}
