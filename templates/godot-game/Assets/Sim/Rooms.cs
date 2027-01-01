// People in the rooms of the houses (Chamber.cs): one goes in at the bakery, and there she stands at her oven, greets, answers, and goes home by the door when it is time. It belongs to Lives.cs:
//
//       .Rooms(Isle.Bakery, Isle.Workshop, Isle.Attic)       // on the page of Lives: the rooms that there are. Who is "in the bakery" is met there from now on
//       .Has("Greta", "6 in the bakery, at the oven: bakes", "9 in the bakery, behind the counter: serves", "13 the market", "18 home, on the chair: sits", "22 home")
// "at", "behind" or "on" one of its things: the oven (or the stove), the workbench, the counter, the table, the chair, the bed, the shelf, the chest, the window, the door, the clock, or the
// name that a thing has on the page of the room. Without one they are where that is done: who bakes at the oven, who serves behind the counter, who sits on a chair.
// "22 home" alone is sleep: they go up the stairs or to their bed, and nobody meets them before the next hour of their day. A house without a room stays shut, and who is in it is not met.
// Who is "in the attic", where a stair leads, goes there through the house below. Chamber.Chair(600, 1100, name: "the armchair") in a room is "on the armchair" here.
//
//   bool busy = Lives.Step(In, X, Z, again, Talk);    in place of Lives.Step(X, Z, ...), with the Indoors of the game: who is in the same room as she is greets, hears and answers her,
//                                                     and while she is in a house nobody in the streets sees her
//   Lives["Greta"].Room, .Inside                      the room that Greta is in, or null, and Greta as one meets her there: her X and Z count from its middle, as those of who plays do.
//                                                     Greta's own X and Z are those of the door meanwhile
//   Lives.Where("Greta")                              in words: "in the bakery", "at the market", "on the way to the market", "at home"
//   ## Greta, in the bakery                           in Talk.txt: as long as she is in there. ## Greta, at home
// The view: _space.People(g.Lives) shows them in their rooms, too.

using System;
using System.Collections.Generic;
using System.Linq;

namespace Game.Sim
{
    public sealed partial class Lives
    {
        private readonly List<Chamber> _rooms = new List<Chamber>();
        private readonly Dictionary<Chamber, List<Person>> _guests = new Dictionary<Chamber, List<Person>>(); // who is in there
        private Chamber _here; // the room that who plays is in, or null: outside
        internal string Guests = null; // who is named now comes with this house (House.cs), and lives there when none has their own name
        /// <summary>Who plays, in the room where they are. Outside it is Plays.</summary>
        internal readonly Person Visits = new Person("", -1, 0);
        internal Person Her { get { return _here == null ? Plays : Visits; } }

        /// <summary>The rooms in which one meets people: those that the Indoors of the game has.</summary>
        public Lives Rooms(params Chamber[] rooms)
        {
            foreach (Chamber one in rooms) if (!_rooms.Contains(one)) { _rooms.Add(one); _guests[one] = new List<Person>(); }
            return this;
        }

        /// <summary>One tick in a game with rooms: x and z are where who plays is, in the room of way.Here or outside. All else is as in the other Step.</summary>
        public bool Step(Indoors way, int x, int z, bool again = false, Talk talk = null)
        {
            if (_rooms.Count == 0 && way.Rooms.Count > 0) Rooms(way.Rooms.ToArray());
            bool same = way.Here == _here && Jumps == Visits.Seen && Math.Abs(x - Visits.X) < 1200 && Math.Abs(z - Visits.Z) < 1200;
            _here = way.Here;
            if (_here != null)
            {
                (Visits.DX, Visits.DZ) = same ? (x - Visits.X, z - Visits.Z) : (0, 0);
                (Visits.X, Visits.Z, Visits.Seen) = (x, z, Jumps);
                (x, z) = way.Outside(x, z);
            }
            return Ticks(x, z, again, talk);
        }

        /// <summary>Where somebody is, in words: "in the bakery", "behind the stall", "at the market", "on the way to the market", "at home".</summary>
        public string Where(string name)
        {
            Life life = Of(name);
            if (Ways == null) Start();
            string place = life.Now.Place, home = place == name ? "home" : null;
            if (life.Who.Is != Leg.There) return "on the way " + (home ?? "to " + place);
            return life.Now.Side == By.In ? home != null ? "at home" : "in " + place : life.Now.Side == By.Behind ? "behind " + place : "at " + place;
        }

        /// <summary>The same with the place of it on the land, for the journal: Journal.Finds = Lives.Finds. null: nobody is called so.</summary>
        public (string Where, int X, int Z)? Finds(string name)
        {
            return _lives.Find(one => one.Who.Name == name)?.Who is Person who ? (Where(name), who.X, who.Z) : ((string, int, int)?)null;
        }

        // ---- which room ----

        private Chamber Called(string name) { return _rooms.Find(one => one.Name == name); }

        /// <summary>Those that only a stair leads to have no place on the land: it is the house below.</summary>
        private void Above()
        {
            foreach (Person one in _all) if (one.Home != null && !_places.ContainsKey(one.Name) && _places.TryGetValue(one.Home, out Named its)) _places[one.Name] = its;
            foreach (Chamber room in _rooms)
            {
                if (_places.ContainsKey(room.Name)) continue;
                List<Chamber> all = new List<Chamber> { room };
                for (int i = 0; i < all.Count; i++)
                {
                    if (_places.TryGetValue(all[i].Name, out Named house)) { _places[room.Name] = house; break; }
                    foreach (Spot one in all[i].All) if (Chamber.Leads(one) is string to && Called(to) is Chamber next && !all.Contains(next)) all.Add(next);
                }
            }
        }

        private bool One(string place, string other) { return place == other || _places.TryGetValue(place, out Named a) && _places.TryGetValue(other, out Named b) && a == b; }

        /// <summary>The room behind the door of the house in which this hour is spent, or null.</summary>
        private Chamber Ground(Time hour) { return hour.Side == By.In && _rooms.Count > 0 ? _rooms.Find(one => one.Street && One(one.Name, hour.Place)) : null; }

        /// <summary>The room in which one can meet them in this hour, or null: then they are outside, asleep, or in a house that stays shut.</summary>
        private Chamber Room(Person one, Time hour)
        {
            if (hour.Side != By.In || _rooms.Count == 0 || hour.Place == one.Name && hour.Thing == null && hour.Does == "") return null;
            return Called(hour.Place) ?? (hour.Place == one.Name && one.Home != null ? Called(one.Home) : null);
        }

        /// <summary>The name of the door, the stair or the hatch in this room that leads to that one. to: null for out of the house.</summary>
        private string Out(Chamber from, Chamber to)
        {
            List<(Chamber Room, string First)> all = new List<(Chamber, string)> { (from, null) };
            for (int i = 0; i < all.Count; i++)
                foreach (Spot one in all[i].Room.All)
                {
                    if (!(Chamber.Leads(one) is string leads)) continue;
                    Chamber next = leads == "" ? null : Called(leads);
                    if (leads != "" && next == null) continue;
                    if (next == to) return all[i].First ?? leads;
                    if (next != null && !all.Exists(each => each.Room == next)) all.Add((next, all[i].First ?? leads));
                }
            return null;
        }

        // ---- in there ----

        /// <summary>Somebody comes into a room by this way, or with null out of all of them.</summary>
        private void Enters(Life life, Chamber room, Stand at = default)
        {
            Person one = life.Who;
            if (one.Room != null) _guests[one.Room].Remove(one.Inside);
            one.Room = room;
            if (room == null) { one.Inside = null; life.Leaves = false; return; }
            one.Inside ??= new Person(one.Name, one.Number, one.Pace) { Lives = this, Lane = 0 };
            _guests[room].Add(one.Inside);
            Ways.Puts(one.Inside, at);
        }

        private static Stand Enter(Chamber room, string from) { room.Enter(from, out int x, out int z, out int turn); return new Stand(x, z, turn); }

        /// <summary>Where they go to sleep, and get up again: a stair, a bed, or the door.</summary>
        private static Stand Sleeps(Chamber room)
        {
            foreach (Built what in new[] { Built.Stairs, Built.Bed })
                foreach (Spot one in room.All)
                    if (one.Is == what) foreach (Stand there in Beside(one, By.Front, true)) if (room.Ways.Stands(there.X, there.Z)) return new Stand(there.X, there.Z, there.Turn);
            return Enter(room, "");
        }

        /// <summary>They set out in their room: to their place in it, or to where it leads to the other one, out of the house or to sleep.</summary>
        private void Heads(Life life)
        {
            Person one = life.Who, body = one.Inside;
            Chamber to = life.Leaves ? null : Room(one, life.Now);
            bool sleeps = to == null && !life.Leaves;
            life.Way = sleeps ? "" : one.Room == to ? null : Out(one.Room, to) ?? "";
            if (sleeps && !one.Room.Street) (life.Way, sleeps) = (Out(one.Room, Ground(life.Now)) ?? "", false);
            Stand there = life.Way == null ? Seat(one, one.Room, life.Now) : sleeps ? Sleeps(one.Room) : Enter(one.Room, life.Way);
            (body.Pace, body.Rests) = (one.Pace, 0); // Rests: so often they have looked for a way around somebody. After six seconds they get past all the same
            if (!one.Room.Ways.Sets(body, there)) { Ways.Puts(body, there); Reaches(life); } // Faults says that nobody gets there
        }

        /// <summary>They are where they went in the room.</summary>
        private void Reaches(Life life)
        {
            Person one = life.Who;
            if (life.Way == null) { one.Inside.Does = life.Now.Does; return; }
            Chamber next = life.Way == "" ? null : Called(life.Way);
            bool anew = next != null;
            Enters(life, next, anew ? Enter(next, one.Room.Name) : default);
            if (anew) Heads(life);
        }

        /// <summary>They are in the house now: through its door, or they have got up.</summary>
        private void Comes(Life life, bool up)
        {
            Chamber room = Ground(life.Now);
            if (room == null || up && Room(life.Who, life.Now) == null) return;
            Enters(life, room, up ? Sleeps(room) : Enter(room, ""));
            Heads(life);
        }

        /// <summary>At once: there they are.</summary>
        private void Rests(Life life)
        {
            Enters(life, null);
            life.Way = null;
            if (!(Room(life.Who, life.Now) is Chamber room)) return;
            Enters(life, room, Seat(life.Who, room, life.Now));
            life.Who.Inside.Does = life.Now.Does;
        }

        /// <summary>So many minutes of their day it takes them to get out of the house.</summary>
        private int Inner(Life life)
        {
            Person one = life.Who;
            if (one.Room == null) return 0;
            Stand door = Enter(one.Room, Out(one.Room, null) ?? "");
            int[] route = one.Room.Ways.Route(one.Inside.X, one.Inside.Z, door.X, door.Z);
            return (route == null ? 0 : one.Room.Ways.Long(one.Inside.X, one.Inside.Z, route) / one.Pace / Pace) + (one.Room.Street ? 2 : 12);
        }

        // ---- where one is in there ----

        private const int Arm = 430; // so far before a thing one stands who does something there

        private Stand Seat(Person one, Chamber room, Time hour)
        {
            Stand first = default; bool any = false;
            foreach (Stand there in Seats(room, hour))
            {
                if (!room.Ways.Stands(there.X, there.Z)) continue;
                if (!any) (first, any) = (there, true);
                if (_guests[room].TrueForAll(other => other == one.Inside || !(other.At is Stand its) || Ways.Far(its.EndX, its.EndZ, there.EndX, there.EndZ) > 620 && Ways.Far(its.X, its.Z, there.X, there.Z) > 400)) return there;
            }
            return any ? first : Enter(room, "");
        }

        /// <summary>All places in a room for this hour, the best one first.</summary>
        private static IEnumerable<Stand> Seats(Chamber room, Time hour)
        {
            bool sits = hour.Does.StartsWith("sits", StringComparison.Ordinal);
            List<(Spot Spot, By Side)> things = new List<(Spot, By)>();
            void Adds(Built what, By side = By.Front) { foreach (Spot one in room.All) if (one.Is == what) things.Add((one, side)); }
            if (hour.Thing != null)
            {
                foreach (Spot one in room.Things(hour.Thing))
                    if (sits && one.Is == Built.Table) foreach (Spot chair in room.All.Where(each => each.Is == Built.Chair && Ways.Far(each.X, each.Z, one.X, one.Z) < 1700)) things.Add((chair, By.Front)); // "at the table: sits" is on a chair at it
                    else things.Add((one, hour.Inside));
                foreach (Spot one in room.Things(hour.Thing)) if (sits && one.Is == Built.Table) things.Add((one, hour.Inside));
            }
            else if (sits || hour.Does is "reads" or "writes" or "eats" or "drinks" or "sews") { Adds(Built.Chair); Adds(Built.Table); }
            else if (hour.Does is "bakes" or "cooks") { Adds(Built.Stove); Adds(Built.Table); }
            else if (hour.Does is "works" or "mends" or "paints" or "carves") { Adds(Built.Workbench); Adds(Built.Table); Adds(Built.Counter); }
            else if (hour.Does is "serves" or "sells") Adds(Built.Counter, By.Behind);
            else if (hour.Does != "sweeps")
            {
                foreach (Spot one in room.All) if (one.Is == Built.Counter) yield return Beside(one, By.Behind, false).First(); // the first one is who serves there, and the next ones want to buy something
                Adds(Built.Counter); Adds(Built.Workbench); Adds(Built.Stove); Adds(Built.Table); Adds(Built.Chair);
            }
            foreach ((Spot one, By side) in things) foreach (Stand there in Beside(one, side, sits)) yield return there;
            for (int k = 0; k < 30; k++) // and else on the floor, where there is room
            {
                Land.Ahead(k * 360 / 6 + k / 6 * 30 + 180, k == 0 ? 0 : 500 + k / 6 * 500, out int x, out int z);
                yield return new Stand(x, z, k % 2 == 0 ? 150 : 210);
            }
        }

        private static IEnumerable<Stand> Beside(Spot one, By side, bool sits)
        {
            int looks = Chamber.Looks(one), x, z;
            if (one.Is == Built.Chair && side != By.Behind) // from before it, or from one of its sides
            {
                foreach ((int right, int before) in new[] { (0, 1), (1, 0), (-1, 0) }) { one.Beside(right * (one.Wide / 2 + Arm), before * (one.Deep / 2 + Arm), out x, out z); yield return new Stand(x, z, one.X, one.Z, looks, false, Ways.Bench); }
                yield break;
            }
            if (one.Is == Built.Bed && side != By.Behind)
                foreach (int right in new[] { 1, -1 })
                {
                    one.Beside(right * (one.Wide / 2 + Arm), 350, out x, out z); one.Beside(right * (one.Wide / 2 - 160), 350, out int edge, out int there);
                    yield return sits ? new Stand(x, z, edge, there, ((looks - right * 90) % 360 + 360) % 360, false, 520) : new Stand(x, z, ((looks + right * 90) % 360 + 360) % 360);
                }
            foreach (bool back in one.Is == Built.Table ? new[] { side == By.Behind, side != By.Behind } : new[] { side == By.Behind })
                for (int k = 0; k < 7; k++)
                {
                    int along = (k + 1) / 2 * (k % 2 == 1 ? 1 : -1) * 640, off = one.Deep / 2 + (one.Deep == 0 ? 600 : Arm);
                    if (Math.Abs(along) > one.Wide / 2) break;
                    one.Beside(one.Door + along, back ? -off : off, out x, out z);
                    yield return new Stand(x, z, side == By.Behind ? looks : back ? looks : (looks + 180) % 360);
                }
        }

        /// <summary>What is wrong with an hour that is spent in a room, or null.</summary>
        private string Amiss(Person one, Time hour)
        {
            if (!(Room(one, hour) is Chamber room)) return hour.Thing == null ? null : one.Name + " is \"" + hour.Word + " " + hour.Thing + "\" in " + hour.Place + " at " + hour.From / 60 + ", and that has no room: make a Chamber of this name, and .Rooms(...) has it";
            if (hour.Thing != null && room.Things(hour.Thing).Count == 0) return one.Name + " is \"" + hour.Word + " " + hour.Thing + "\" at " + hour.From / 60 + ", and there is no such thing in " + room.Name + ", only " + room.Has;
            Stand there = Seats(room, hour).FirstOrDefault(each => room.Ways.Stands(each.X, each.Z)), from = Enter(room, Out(room, null) ?? "");
            if (there.X == 0 && there.Z == 0 && !room.Ways.Stands(0, 0) || room.Ways.Route(from.X, from.Z, there.X, there.Z) == null) return one.Name + " finds no way through " + room.Name + " to " + (hour.Thing ?? "a place") + " at " + hour.From / 60 + ": what stands there leaves less than a metre between";
            return null;
        }
    }

    public sealed partial class Chamber
    {
        private static readonly (string Word, Built Is)[] Words =
        {
            ("oven", Built.Stove), ("stove", Built.Stove), ("fire", Built.Stove), ("workbench", Built.Workbench), ("bench", Built.Workbench), ("counter", Built.Counter), ("table", Built.Table), ("chair", Built.Chair),
            ("bed", Built.Bed), ("shelf", Built.Shelf), ("chest", Built.Chest), ("window", Built.Window), ("door", Built.Door), ("clock", Built.TallClock), ("clock", Built.Clock), ("picture", Built.Picture),
            ("stairs", Built.Stairs), ("barrel", Built.Barrel), ("sacks", Built.Sacks), ("plant", Built.Plant),
        };
        private Ways _ways;

        /// <summary>It has a door of its own out of the house.</summary>
        internal bool Street { get { return Array.Exists(All, one => one.Is == Built.Door); } }

        /// <summary>What is called so: by the name that it has on the page, or what it is, as "the table".</summary>
        internal List<Spot> Things(string name)
        {
            List<Spot> found = new List<Spot>(Array.FindAll(All, one => one.Name == name && Leads(one) == null));
            string word = name.StartsWith("the ", StringComparison.Ordinal) ? name.Substring(4) : name;
            if (found.Count == 0) foreach ((string each, Built what) in Words) if (each == word) found.AddRange(Array.FindAll(All, one => one.Is == what));
            return found;
        }

        /// <summary>Its things in words, for who asked for another one.</summary>
        internal string Has { get { return string.Join(", ", Array.FindAll(All, one => one.Name != null && Leads(one) == null).Select(one => one.Name).Concat(Words.Where(one => Array.Exists(All, each => each.Is == one.Is)).Select(one => "the " + one.Word)).Distinct()); } }

        /// <summary>The net of ways through it, for those who walk in it by themselves.</summary>
        internal Ways Ways { get { lock (_floor) return _ways ??= Ways.In(_floor, Solid, Wide, Deep); } }
    }

    public sealed partial class Indoors
    {
        /// <summary>Her place for what is in this room, or with null for what is outside. As long as she is elsewhere that is far away: so a doing (Doings.cs) is near only where it is.</summary>
        public (int X, int Z) At(Chamber room, int x, int z) { return room == Here ? (x, z) : (Land.M * Land.M, Land.M * Land.M); }

        /// <summary>The place on the land where she is: in a house that is before its door. For the journal, the map and all who are outside.</summary>
        public (int X, int Z) Outside(int x, int z)
        {
            if (Here == null) return (x, z);
            _houses.Before(_house, out x, out z);
            return (x, z);
        }
    }
}
