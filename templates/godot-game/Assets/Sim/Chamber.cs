// Controls: C7 (static gate), C9 (determinism).
// A room that one goes into: a page to read and to change, in thousandths of a metre. 0,0 is the middle of the floor, x goes to the right, z towards the one
// who looks, from where the wall is left out as in a doll's house. _space draws the very same (Kit/Indoors.cs):
//
//   public static readonly Chamber Workshop = new Chamber("Hanne", 7000, 4600, Trade.Clocks,       // whose house on the land it is, how wide and deep, and what lies around in it
//       Chamber.Door(-2500), Chamber.Window(-300), Chamber.Window(1300),                              // at the back wall, so far beside its middle
//       Chamber.Workbench(-600, 90), Chamber.Stove(2500), Chamber.Clock(-1400), Chamber.Shelf(0, 270),   // 90: at the left wall, looks to the right. 270: at the right wall. There the number is z
//       Chamber.Table(600, 300), Chamber.Chair(600, 1100, 180), Chamber.Lamp(600, 300),               // free in the room, x and z. 180 looks to the back
//       Chamber.Stairs(1200, "the attic"));                                                     // leads to the room of that name, which has a Chamber.Hatch(..., "Hanne")
//   new Chamber("the attic", 4800, 4000, Trade.Home, Chamber.Roof(), ...)                     // under the roof: its sides lean in, and so do windows at 90 and 270
//
// In the rules of the game, where X, Z and Turn are hers outside and inside (Land.cs, Turn as Land.Ahead takes it):
//   public Indoors In;                              In = new Indoors(Isle.Village, Isle.Workshop, Isle.Attic);   in Start
//   if (In.Goes(ref X, ref Z, ref Turn)) return;    first in Step, behind all who go on with their own day: half a second, and in its middle she is there
//   if (In.Here is Chamber room) room.Walk(ref X, ref Z, dx, dz); else Isle.Island.Walk(ref X, ref Z, dx, dz, Isle.Wood, Isle.Village);
//   busy |= In.Step(X, Z, again && !busy);          with what else answers the key (Doings.cs). In.Near is where it leads now, "" is out, or null: that is the hint
//   In.Write(w);                                    in Write
// Who else is in there: whose day says so on the page of Lives, "6 in the bakery, at the oven: bakes" (Rooms.cs). The same X and Z count from the middle of the room in there, and from that of the
// land outside. So ask what is near with the right ones:
//   busy |= Lives.Step(In, X, Z, again, Talk);      only who is in the same room sees her. Journal.Here(In.Outside(X, Z)): on the map she is before the door of the house
//   (int x, int z) = In.At(Isle.Bakery, X, Z);      before a doing that is in this room (Doings.cs): Clock.Step(x, z, again && !busy, ...). While she is elsewhere she is far away from it. null: outside
// A Touch of each room has its chairs and its things: room.Named("the armchair").

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    /// <summary>What lies about in a room, on its tables and shelves.</summary>
    public enum Trade { Home, Clocks, Bakery, Tavern }

    public sealed partial class Chamber
    {
        public readonly string Name;
        public readonly int Wide, Deep;
        public readonly Trade Trade;
        /// <summary>Under a roof: the walls on both sides are low and lean in.</summary>
        public readonly bool Slant;
        /// <summary>Everything in it, in its place, for the view.</summary>
        public readonly Spot[] All;
        /// <summary>What stops who walks: the walls and the furniture.</summary>
        public readonly Spots Solid;
        private readonly Land _floor;

        public Chamber(string name, int wide, int deep, Trade trade, params Spot[] all)
        {
            if (string.IsNullOrEmpty(name)) throw new ArgumentException("a room has a name: that of its house, or one that a stair leads to");
            (Name, Wide, Deep, Trade) = (name, wide, deep, trade);
            All = Array.ConvertAll(all, At);
            const int M = Land.M;
            Slant = Array.Exists(all, one => one.Is == Built.Roof);
            int low = Slant ? 600 : 0; // there one would stand with the head in the roof
            List<Spot> solid = new List<Spot>
            {
                new Spot(Built.Wall, null, 0, -deep / 2 - M / 2, 0, wide + 2 * M, M), new Spot(Built.Wall, null, 0, deep / 2 + M / 2, 0, wide + 2 * M, M),
                new Spot(Built.Wall, null, -wide / 2 - M / 2 + low, 0, 0, M, deep), new Spot(Built.Wall, null, wide / 2 + M / 2 - low, 0, 0, M, deep),
            };
            foreach (Spot one in All) if (Stops(one.Is)) solid.Add(one);
            Solid = new Spots(0, solid.ToArray());
            _floor = new Land(Math.Max(wide, deep) / M + 10, 1, Land.Flat(0, 0, 900, 1)) { Grain = 200 };
            if (Array.FindIndex(All, one => one.Is == Built.Door || one.Is == Built.Hatch || one.Is == Built.Stairs) < 0)
                throw new ArgumentException("nobody gets out of the room of " + name + ": it needs a Chamber.Door, or a Chamber.Hatch with the room below");
            foreach (Spot one in All)
                if (Leads(one) != null && Gap(one) < 0) throw new ArgumentException("in the room of " + name + " there is no room to stand 0.65 m before the " + one.Is.ToString().ToLowerInvariant());
            Spot[] outs = Array.FindAll(All, one => Leads(one) != null);
            for (int i = 1; i < outs.Length; i++)
            {
                Before(outs[0], out int x, out int z); Before(outs[i], out int ax, out int az);
                if (!Way(x, z, ax, az, 500, 75, out _, out _)) throw new ArgumentException("in the room of " + name + " nobody gets from the " + outs[0].Is.ToString().ToLowerInvariant()
                    + " to the " + outs[i].Is.ToString().ToLowerInvariant() + ": what stands there leaves less than a metre between");
            }
        }

        // ---- what is in it. along: so far beside the middle of its wall, as the page is read: x at the back wall, z at the two others

        /// <summary>It lies right under the roof.</summary>
        public static Spot Roof() { return new Spot(Built.Roof, null, 0, 0, 0, 0, 0); }
        public static Spot Door(int along, int turn = 0) { return OnWall(Built.Door, "", along, turn, 1000, 0); }
        public static Spot Window(int along, int turn = 0, int wide = 1100) { return OnWall(Built.Window, null, along, turn, wide, 0); }
        public static Spot Picture(int along, int turn = 0, int number = 1) { return OnWall(Built.Picture, null, along, turn, 600, 0, number); }
        /// <summary>It goes, and shows the hour of the town. With a name it is one of its own: it can be wrong, stand still and be set (Turn.cs here, Clocks.cs in the kit).</summary>
        public static Spot Clock(int along, int turn = 0, int number = 1, string name = null) { return OnWall(Built.Clock, name, along, turn, 400, 0, number); }
        public static Spot TallClock(int along, int turn = 0, int number = 1, string name = null) { return OnWall(Built.TallClock, name, along, turn, 520, 340, number); }
        /// <summary>A fire burns in it. So wide by itself; in a bakery it is the oven.</summary>
        public static Spot Stove(int along, int turn = 0, int wide = 1100, string name = null) { return OnWall(Built.Stove, name, along, turn, wide, 500 + wide * 3 / 10); }
        public static Spot Shelf(int along, int turn = 0, int number = 1, int wide = 1300, string name = null) { return OnWall(Built.Shelf, name, along, turn, wide, 340, number); }
        public static Spot Workbench(int along, int turn = 0, int number = 1, int wide = 1900, string name = null) { return OnWall(Built.Workbench, name, along, turn, wide, 700, number); }
        public static Spot Chest(int along, int turn = 0, int number = 1, string name = null) { return OnWall(Built.Chest, name, along, turn, 950, 520, number); }
        /// <summary>Its head is at the wall.</summary>
        public static Spot Bed(int along, int turn = 0, int number = 1, string name = null) { return OnWall(Built.Bed, name, along, turn, 1100, 2000, number); }
        /// <summary>It goes up to the right, along the wall, to the room of this name. Where no room has that name it is only to be seen.</summary>
        public static Spot Stairs(int along, string to, int turn = 0) { return OnWall(Built.Stairs, to, along, turn, 2400, 850, 1, -850); }
        public static Spot Table(int x, int z, int turn = 0, int number = 1, int wide = 1500, int deep = 850, string name = null) { return new Spot(Built.Table, name, x, z, turn, wide, deep, number); }
        /// <summary>0.45 high, as Sits takes it. At 0 one looks out of it at the one who looks.</summary>
        public static Spot Chair(int x, int z, int turn = 0, int number = 1, string name = null) { return new Spot(Built.Chair, name, x, z, turn, 440, 440, number); }
        public static Spot Counter(int x, int z, int turn = 0, int number = 1, int wide = 2400, string name = null) { return new Spot(Built.Counter, name, x, z, turn, wide, 620, number); }
        public static Spot Barrel(int x, int z, int number = 1) { return new Spot(Built.Barrel, null, x, z, 0, 560, 560, number); }
        public static Spot Sacks(int x, int z, int turn = 0, int number = 1) { return new Spot(Built.Sacks, null, x, z, turn, 900, 520, number); }
        public static Spot Plant(int x, int z, int number = 1) { return new Spot(Built.Plant, null, x, z, 0, 360, 360, number); }
        public static Spot Carpet(int x, int z, int turn = 0, int number = 1, int wide = 2400, int deep = 1500) { return new Spot(Built.Carpet, null, x, z, turn, wide, deep, number); }
        /// <summary>It hangs from the ceiling and is lit in the evening. One or two are enough.</summary>
        public static Spot Lamp(int x, int z) { return new Spot(Built.Lamp, null, x, z, 0, 400, 400); }
        /// <summary>The way down through the floor, with a rail, to the room of this name.</summary>
        public static Spot Hatch(int x, int z, string to, int turn = 0) { return new Spot(Built.Hatch, to, x, z, turn, 1000, 1000); }

        private static Spot OnWall(Built one, string name, int along, int turn, int wide, int deep, int number = 1, int door = 0)
        {
            if (turn != 0 && turn != 90 && turn != 270) throw new ArgumentException("the walls are at 0 (the back one), 90 (the left one) and 270 (the right one), and not at " + turn);
            return new Spot(one, name, along, int.MinValue, turn, wide, deep, number, 0, door);
        }

        /// <summary>To its wall, where it was told none of the two.</summary>
        private Spot At(Spot one)
        {
            if (one.Z != int.MinValue) return one;
            int back = (one.Turn == 0 ? Deep : Wide) / 2 - one.Deep / 2, x = one.X, z = -back;
            if (one.Turn != 0) (x, z) = (one.Turn == 90 ? -back : back, one.X);
            return new Spot(one.Is, one.Name, x, z, one.Turn, one.Wide, one.Deep, one.Number, 0, one.Door);
        }

        private static bool Stops(Built one) { return one != Built.Door && one != Built.Window && one != Built.Picture && one != Built.Clock && one != Built.Carpet && one != Built.Lamp && one != Built.Roof; }

        // ---- who walks in it

        /// <summary>One step, as Land.Walk does it: along what stands there.</summary>
        public bool Walk(ref int x, ref int z, int dx, int dz) { return _floor.Walk(ref x, ref z, dx, dz, Solid); }

        /// <summary>The next step to a place in here, round all that stands there, as Land.Way does it.</summary>
        public bool Way(int x, int z, int toX, int toZ, int within, int step, out int dx, out int dz) { return _floor.Way(x, z, toX, toZ, within, step, out dx, out dz, Solid); }

        public Spot Named(string name) { return Array.Find(All, one => one.Name == name) is { Name: not null } found ? found : throw new ArgumentException("nothing in the room of " + Name + " is called " + name); }

        /// <summary>Where one stands at it: before the stove, the counter, the door ("").</summary>
        public void Before(string name, out int x, out int z) { Before(Named(name), out x, out z); }
        private static void Before(Spot one, out int x, out int z) { one.Beside(one.Door, one.Deep / 2 + 650, out x, out z); }

        private int Gap(Spot one) { Before(one, out int x, out int z); return Solid.Gap(x, z); }

        /// <summary>Where a door, a stair or a hatch leads, or null.</summary>
        internal static string Leads(Spot one) { return one.Is == Built.Door || one.Is == Built.Stairs || one.Is == Built.Hatch ? one.Name : null; }

        /// <summary>At which way out somebody stands.</summary>
        internal Spot? Out(int x, int z)
        {
            foreach (Spot one in All)
            {
                if (Leads(one) == null) continue;
                Before(one, out int ax, out int az);
                if (new Spot(ax, az).Far(x, z) < 750) return one;
            }
            return null;
        }

        /// <summary>Where one comes in from there, and which way one looks then.</summary>
        internal void Enter(string from, out int x, out int z, out int turn)
        {
            int n = Array.FindIndex(All, one => Leads(one) == from);
            Spot by = All[n >= 0 ? n : Array.FindIndex(All, one => Leads(one) != null)];
            Before(by, out x, out z);
            turn = Looks(by);
        }

        /// <summary>The front of a thing, as Land.Ahead counts it.</summary>
        internal static int Looks(Spot one) { return ((180 - one.Turn) % 360 + 360) % 360; }
    }

    /// <summary>Is she in one of the houses, and the way in and out of them.</summary>
    public sealed partial class Indoors
    {
        /// <summary>So many ticks the way takes: in the middle of them she is there.</summary>
        public const int Takes = 30;

        private readonly Spots _houses;
        /// <summary>All rooms of the game, for the view.</summary>
        public readonly IReadOnlyList<Chamber> Rooms;
        /// <summary>The room that she is in, or null: outside.</summary>
        public Chamber Here { get; private set; }
        /// <summary>How many ticks the way still takes. 0: she is not on the way.</summary>
        public int Going { get; private set; }
        /// <summary>In the one tick in which she has come in or out.</summary>
        public bool Arrived { get; private set; }
        /// <summary>Where the key leads now: the name of a room, "" for out of the house, or null.</summary>
        public string Near { get; private set; }
        private string _to, _house; // where the way leads, and through whose door one came in
        private readonly HashSet<Chamber> _been = new HashSet<Chamber>();

        /// <summary>Was she ever in there?</summary>
        public bool Been(Chamber room) { return _been.Contains(room); }

        /// <summary>houses: where they stand on the land. A room that is called as one of them is behind its door; the others are reached by stairs.</summary>
        public Indoors(Spots houses, params Chamber[] rooms)
        {
            _houses = houses; Rooms = rooms;
            for (int i = 0; i < rooms.Length; i++)
                if (Array.FindIndex(rooms, one => one.Name == rooms[i].Name) < i) throw new ArgumentException("two rooms are called " + rooms[i].Name);
            foreach (Chamber one in rooms)
                if (Behind(one) == null) throw new ArgumentException("nobody gets out of " + one.Name + ": no house is called so, and no stair leads from there to one that is");
        }

        private Chamber Called(string name) { foreach (Chamber one in Rooms) if (one.Name == name) return one; return null; }

        /// <summary>Through the door of which house one comes out of that room: where she came in when that is possible, for the story may have taken her there by no door.</summary>
        private string Behind(Chamber room)
        {
            List<Chamber> all = new List<Chamber> { room }; string found = null;
            for (int i = 0; i < all.Count; i++)
            {
                if (Array.Exists(_houses.All, one => one.Name == all[i].Name)) { found ??= all[i].Name; if (all[i].Name == _house) return _house; }
                foreach (Spot one in all[i].All)
                    if (!string.IsNullOrEmpty(Chamber.Leads(one)) && Called(one.Name) is Chamber next && !all.Contains(next)) all.Add(next);
            }
            return found;
        }

        /// <summary>First in each tick. True while she is on the way: then she does nothing else.</summary>
        public bool Goes(ref int x, ref int z, ref int turn)
        {
            Arrived = false;
            if (Going == 0) return false;
            if (--Going != Takes / 2) return true;
            string from = Here == null ? "" : Here.Name;
            Here = _to == "" ? null : Called(_to);
            if (Here != null) _house = Array.Exists(_houses.All, one => one.Name == Here.Name) ? Here.Name : Behind(Here);
            if (Here != null) { Here.Enter(from, out x, out z, out turn); _been.Add(Here); }
            else
            {
                _houses.Before(_house, out x, out z);
                int ahead = Chamber.Looks(_houses.Named(_house)), most = int.MinValue; // along the house, to the freer side: the camera stands behind her, and not in the house
                foreach (int to in new[] { ahead + 110, ahead + 250 })
                {
                    Land.Ahead(to, -5 * Land.M, out int dx, out int dz);
                    int free = _houses.Gap(x + dx, z + dz, 4 * Land.M);
                    if (free > most) (most, turn) = (free, to % 360);
                }
            }
            Arrived = true; Near = null;
            return true;
        }

        /// <summary>In each tick in which nobody talks. True: she stands at a door, and the key is for it now.</summary>
        public bool Step(int x, int z, bool again)
        {
            Near = Here == null ? _houses.By(x, z, 1100) : Here.Out(x, z) is Spot way ? Chamber.Leads(way) : null;
            if (Near != null && Near != "" && Called(Near) == null) Near = null; // a house that is shut
            if (Near != null && again) Go(Near);
            return Near != null;
        }

        /// <summary>The story takes her there: to a room, or "" out of the house.</summary>
        public void Go(string to)
        {
            if (to != "" && Called(to) == null) throw new ArgumentException("there is no room called " + to);
            if (Going == 0 && to != (Here == null ? "" : Here.Name)) (_to, Going) = (to, Takes);
        }

        public void Write(StateWriter w)
        {
            w.Str("in", Here == null ? "" : Here.Name); w.Str("in.house", _house ?? ""); w.Int("in.going", Going); w.Str("in.to", _to ?? ""); w.Str("in.near", Near ?? "-");
        }
    }
}
