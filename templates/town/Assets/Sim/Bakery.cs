// One house of the town, with all that belongs to it alone (House.cs). The next one is a file beside it, and nothing here changes.

using System.Collections.Generic;

namespace Game.Sim
{
    public sealed class Bakery : TownHouse
    {
        public static readonly Chamber Shop = new Chamber("the bakery", 8400, 4600, Trade.Bakery, Chamber.Door(-3300), Chamber.Clock(-1900, name: "the clock"), Chamber.Stairs(0, "her room"),
            Chamber.Stove(2900, 0, 1900), Chamber.Counter(-900, 900), Chamber.Window(-300, 90), Chamber.Shelf(300, 270), Chamber.Sacks(3300, 1600), Chamber.Lamp(600, 700));
        public override Chamber[] Rooms { get { return new[] { Shop }; } }

        /// <summary>Who lives here, and when they do what. Her clock is five hours slow: at ten in the morning it is five for her, and she sleeps.</summary>
        public override void Live(Lives lives)
        {
            lives.Has("Greta", "6 in the bakery, at the oven: bakes", "9 in the bakery, behind the counter: serves", "13 in the bakery, at the oven: bakes", "15 in the bakery, behind the counter: serves", "20 home").Late("Greta", 300);
        }

        /// <summary>What one does here: one takes hold of her clock and sets it right.</summary>
        public Turn Clock;
        public override void Start(Lives lives, Rng rng) { Clock = new Turn(lives, "Greta", Shop, "the clock"); }
        public override bool Step(Sketch g, bool again, bool act, IReadOnlyList<Command> commands) { return Clock.Step(g.X, g.Z, again, act, commands, g.In.Here); }
        public override bool Holds { get { return Clock.Held; } }
        public override void Write(StateWriter w) { Clock.Write(w, "greta.clock"); }
    }
}
