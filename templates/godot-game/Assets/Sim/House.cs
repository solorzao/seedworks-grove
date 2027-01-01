// Controls: C9 (determinism).
// A town in which each house that one goes into is a file of its own here, and another one in the view (Kit/HouseView.cs). Nobody lists them, so two or three are built at the same time. A town
// is one place, with all its streets: a place of Places.cs is for what one travels to.
//
//   Assets/Sim/TownGame.cs     once, and first: the land, all streets and squares, walking, talking, the day. A house with a name and without a file is shut. In its constructor:
//     Houses = new Houses<TownHouse>();                                  all that there are
//     Lives = Houses.Live(new Lives(Isle.Island).Has("Nils", "6 the quay: fishes", "20 home"));      who belongs to none of them stands here; each house brings its own people
//     In = Houses.Doors(Isle.Harbour.Houses); Houses.Start(rng); Lives.Start(8);      in Start: the way into them (Indoors, Chamber.cs), and as if nobody had been there
//     foreach (TownHouse one in Houses.All) busy |= one.Step(this, again && !busy, act, commands);      in Step, with what else answers the key
//     if (Houses.Holds) return;                                          behind it: while she has hold of something in one of them she walks nowhere
//     Houses.Write(w);  in Write, and Houses.Validate() in Validate
//   Assets/Sim/TownHouse.cs    what the houses of this game have in common:      public abstract class TownHouse : House
//     { public abstract bool Step(TownGame g, bool again, bool act, IReadOnlyList<Command> commands); }
//   Assets/Sim/Bakery.cs       one house: its room, who lives there, and what one can do
//     public sealed class Bakery : TownHouse
//     {
//         public static readonly Chamber Shop = new Chamber("the bakery", 6000, 4400, Trade.Bakery, Chamber.Door(-2100), Chamber.Stove(1700, 0, 1900), Chamber.Clock(-400, name: "the clock"));
//         public override Chamber[] Rooms { get { return new[] { Shop }; } }
//         public override void Live(Lives lives) { lives.Has("Greta", "6 in the bakery, at the oven: bakes", "13 the market", "20 home").Late("Greta", 360); }
//         public Turn Clock;
//         public override void Start(Lives lives, Rng rng) { Clock = new Turn(lives, "Greta", Shop, "the clock"); }
//         public override bool Step(TownGame g, bool again, bool act, IReadOnlyList<Command> commands) { return Clock.Step(g.X, g.Z, again, act, commands, g.In.Here); }
//         public override bool Holds { get { return Clock.Held; } }
//         public override void Write(StateWriter w) { Clock.Write(w, "greta.clock"); }
//     }
// A small town, whole:  python tools/kit.py example
// What is said there stands in Assets/Talk.txt, under "## Greta, in the bakery". "home" is this house for its people, when none on the land has their name.
//
// In the state are only the houses in which one has been, and of their people only those to whom one has come near: so a new house changes no recorded game that does not lead there.

using System;
using System.Collections.Generic;
using System.Linq;

namespace Game.Sim
{
    /// <summary>A house that one goes into, with all that belongs to it alone.</summary>
    public abstract class House
    {
        /// <summary>Its rooms. The first one is called as the house is on the land.</summary>
        public abstract Chamber[] Rooms { get; }
        /// <summary>Who lives or works here: the same lines as on the page of Lives.</summary>
        public virtual void Live(Lives lives) { }
        /// <summary>When the game begins, each time: what one can do here is made anew.</summary>
        public virtual void Start(Lives lives, Rng rng) { }
        /// <summary>She has hold of something here, and walks nowhere meanwhile.</summary>
        public virtual bool Holds { get { return false; } }
        /// <summary>Every piece of state that only this house has.</summary>
        public virtual void Write(StateWriter w) { }
        public virtual string Validate() { return null; }
    }

    public sealed class Houses<T> where T : House
    {
        /// <summary>One of each house of the game, by the names of their classes.</summary>
        public readonly IReadOnlyList<T> All;
        private Indoors _in;
        private Lives _lives;

        /// <summary>Those that there are, or in a test only these.</summary>
        public Houses(params T[] these)
        {
            All = these.Length > 0 ? these : typeof(T).Assembly.GetTypes().Where(one => !one.IsAbstract && typeof(T).IsAssignableFrom(one))
                .OrderBy(one => one.FullName, StringComparer.Ordinal).Select(one => (T)Activator.CreateInstance(one)).ToArray();
        }

        /// <summary>The house of this class: Houses.Of&lt;Bakery&gt;().</summary>
        public TOne Of<TOne>() where TOne : T { return All.OfType<TOne>().First(); }

        /// <summary>The way into all of them. streets: where they stand.</summary>
        public Indoors Doors(Spots streets) { return _in = new Indoors(streets, All.SelectMany(one => one.Rooms).ToArray()); }

        /// <summary>The people of the streets, and with them those of each house.</summary>
        public Lives Live(Lives lives)
        {
            foreach (T one in All) { lives.Guests = one.Rooms[0].Name; one.Live(lives); }
            lives.Guests = null;
            return _lives = lives.Rooms(All.SelectMany(one => one.Rooms).ToArray());
        }

        public void Start(Rng rng) { foreach (T one in All) one.Start(_lives, rng); }
        public bool Holds { get { return All.Any(one => one.Holds); } }

        public string Validate() { return All.Select(one => one.Validate() is string wrong ? one.Rooms[0].Name + ": " + wrong : null).FirstOrDefault(wrong => wrong != null); }

        public void Write(StateWriter w)
        {
            foreach (T one in All)
            {
                if (!Array.Exists(one.Rooms, _in.Been)) continue;
                w.Str("house", one.Rooms[0].Name);
                one.Write(w);
            }
        }
    }
}
