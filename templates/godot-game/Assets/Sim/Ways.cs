// How people who walk by themselves come from place to place: on paths where that is not much longer, round what is solid, and round each other.
// Lives.cs and Crowd.cs stand on it, and a game needs to call nothing of this file. What it gives the view is Person: where somebody is and what they do.
//   X, Z      in thousandths, as everything in the rules. In a flat game X is along the picture and Z is the depth
//   Turn      which way they look, in degrees: 0 away from the one who looks, 90 to the right
//   Goes      they walk just now     In: they are in a house, and nobody sees them     Does: "sits", "sweeps", "talks" ..., or "" on the way
//   Greets    they have just seen who plays, and greet for a moment
//   Room      in a game where one meets people in their rooms (Rooms.cs): the one that they are in. Inside is where in it, and there X and Z count from its middle
//   Late      so many minutes their own clock is behind that of the town, if the page gives them one, and Hour: what it shows, in thousandths of an hour

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public sealed partial class Land
    {
        internal readonly List<Ways> Found = new List<Ways>(); // what was reckoned for those who walk here: the same for every game on this land

        /// <summary>Can somebody be there, and not in a wall, in the water or where it is too steep?</summary>
        internal bool Stands(int x, int z, Spots[] standing) { return Amiss(x, z, false, standing) == 0; }

        /// <summary>The same with a little room around them.</summary>
        internal bool Stands(int x, int z, Spots[] standing, int room)
        {
            foreach (Spots all in standing) if (all.Solid && all.Gap(x, z, room) < room) return false;
            return Amiss(x, z, false, None) == 0;
        }
        private static readonly Spots[] None = new Spots[0];
    }

    /// <summary>Somebody who walks by themselves, as the view sees them.</summary>
    public sealed class Person
    {
        public readonly string Name;
        /// <summary>Which one of them it is, from 0: the looks of the figure follow from it.</summary>
        public readonly int Number;
        public int X { get; internal set; }
        public int Z { get; internal set; }
        public int Turn { get; internal set; }
        /// <summary>Where they go, or where they are when they have come there. It stays the same while they walk, so whoever wants to meet them asks Land.Way for the way to it.</summary>
        public int ToX { get { return At?.X ?? X; } }
        public int ToZ { get { return At?.Z ?? Z; } }
        public bool Goes { get; internal set; }
        public bool In { get; internal set; }
        public string Does { get; internal set; } = "";
        /// <summary>How high the seat is while they sit.</summary>
        public int High { get; internal set; }
        /// <summary>Ticks for which they still greet who plays; 0: they do not.</summary>
        public int Greets { get; internal set; }
        /// <summary>They have something to say that hangs on what was done: the view sets a mark above their head.</summary>
        public bool News { get; internal set; }
        /// <summary>So many minutes their own clock is behind that of the town; less than 0: it is ahead.</summary>
        public int Late { get; internal set; }
        /// <summary>What their own clock shows, in thousandths of an hour.</summary>
        public int Hour { get { return Lives == null ? 0 : Lives.HourOf(this); } }

        /// <summary>The room that they are in, or null: outside, or in a house that has none. And they themselves as one meets them in there: X and Z count from the middle of the room (Rooms.cs).</summary>
        public Chamber Room { get; internal set; }
        public Person Inside { get; internal set; }

        internal int Minute { get { return Lives == null ? 0 : Lives.MinuteOf(this); } }
        internal Lives Lives; // whose day it is, or nobody's
        internal bool Own; // the page gives them an hour of their own
        internal string Home; // the house with which they came (House.cs), or null
        internal bool Met; // who plays has been near them
        internal int Pace, DX, DZ, Waits, Side = 1, Ease, Lane; // the last step; ticks without coming nearer; on which side they pass; ticks in which they squeeze by
        internal int[] Route; // x, z, x, z to where they go
        internal int Along, AimX, AimZ, Least;
        internal Stand? At; // where they are or go to, and they have it for themselves
        internal string Place; // its name
        internal int Entry = -1, Takes = -1, Seen, Rests;
        internal Leg Is = Leg.There;
        internal readonly List<Person> Near = new List<Person>(); // for whoever reckons their step: who is around them

        /// <summary>For how many ticks they have not come nearer to where they go.</summary>
        public int Waiting { get { return Is == Leg.There ? Inside?.Waiting ?? 0 : Waits; } }
        /// <summary>They step into a door or onto a seat, or out of it.</summary>
        public bool Leaves { get { return Is == Leg.Out || Is == Leg.Into; } }

        internal Person(string name, int number, int pace) { Name = name; Number = number; Pace = pace; Lane = 250 + number * 137 % 400; }
        internal void Still() { Goes = false; DX = DZ = 0; }
    }

    /// <summary>There; out of a seat or a door; on the way; the last step into a seat or a door.</summary>
    internal enum Leg { There, Out, Way, Into }

    /// <summary>A place for one: where the way ends, where they are in the end (on the bench, in the door), and where they look.</summary>
    internal readonly struct Stand
    {
        public readonly int X, Z, EndX, EndZ, Turn, High;
        public readonly bool In;
        public Stand(int x, int z, int turn, int high = 0) : this(x, z, x, z, turn, false, high) { }
        public Stand(int x, int z, int endX, int endZ, int turn, bool inside, int high = 0) { X = x; Z = z; EndX = endX; EndZ = endZ; Turn = turn; In = inside; High = high; }
    }

    internal sealed class Ways
    {
        private const int M = 1000, Many = 64;
        internal const int Ground = 90, Bench = 450; // so high sits who sits down on the ground, and on a seat
        private static readonly int[] Right = { 1, 0, -1, 0, 1, -1, -1, 1 }, Down = { 0, 1, 0, -1, 1, 1, -1, -1 };
        private static readonly int[] Turns = { 0, 14, -14, 28, -28, 45, -45, 65, -65, 85, -85, 110, -110 };

        public readonly Land Land;
        public readonly Spots[] Standing;
        public readonly int Wide, Left, Top, Cols, Rows; // Wide: as much room as one of them takes
        private readonly int _grain, _room, _turns; // how fine the net is, how much room there has to be around a knot of it, and how far before a corner they turn
        private readonly byte[] _free; // 0: nobody has looked yet, 1 no, 2 a path, 3 free
        private readonly Dictionary<(int, int), int[]> _routes = new Dictionary<(int, int), int[]>();
        private readonly int[] _far, _stamp, _from;
        private int _now;
        private Person _past; // while a way around somebody is looked for

        private Ways(Land land, int wide, int left, int top, int right, int bottom, Spots[] standing, int grain = 0)
        {
            Land = land; Wide = wide; Standing = (Spots[])standing.Clone(); Left = left; Top = top;
            (_grain, _room, _turns) = grain == 0 ? (wide * 5 / 6, wide / 6, wide * 3 / 4) : (grain, 0, grain);
            Cols = (right - left) / _grain + 1; Rows = (bottom - top) / _grain + 1;
            _free = new byte[Cols * Rows]; _far = new int[_free.Length]; _stamp = new int[_free.Length]; _from = new int[_free.Length];
        }

        /// <summary>Those through a room: a finer net, for there is less room between what stands in it.</summary>
        internal static Ways In(Land floor, Spots solid, int wide, int deep) { return new Ways(floor, 600, -wide / 2, -deep / 2, wide / 2, deep / 2, new[] { solid }, 200); }

        /// <summary>Those of this land, once for all games on it.</summary>
        public static Ways Of(Land land, int wide, int left, int top, int right, int bottom, Spots[] standing)
        {
            if (land == null) return new Ways(null, wide, left, top, right, bottom, standing);
            int edge = land.Wide / 2;
            (left, top, right, bottom) = (Math.Max(left, -edge), Math.Max(top, -edge), Math.Min(right, edge), Math.Min(bottom, edge));
            lock (land.Found)
            {
                Ways found = land.Found.Find(one => one.Left == left && one.Top == top && one.Cols == (right - left) / one._grain + 1 && one.Rows == (bottom - top) / one._grain + 1
                    && one.Wide == wide && System.Linq.Enumerable.SequenceEqual(one.Standing, standing));
                if (found == null) land.Found.Add(found = new Ways(land, wide, left, top, right, bottom, standing));
                return found;
            }
        }

        /// <summary>So many metres when they are as wide as people are, and as much less or more when they are not.</summary>
        public int Of(int thousandths) { return (int)((long)thousandths * Wide / 600); }

        public bool Stands(int x, int z)
        {
            if (Land != null) return Land.Stands(x, z, Standing);
            foreach (Spots all in Standing) if (all.Solid && all.Gap(x, z, Wide) < Wide / 2 - 300) return false;
            return true;
        }

        public static int Far(int x, int z, int toX, int toZ) { long dx = toX - x, dz = toZ - z; return (int)Land.Root(dx * dx + dz * dz); }

        /// <summary>The direction in degrees, in whole numbers: 0 is away from the one who looks, 90 to the right.</summary>
        public static int Turn(int dx, int dz)
        {
            long a = Math.Abs((long)dx), b = Math.Abs((long)dz), most = Math.Max(a, b);
            if (most == 0) return 0;
            long part = Math.Min(a, b) * 1000 / most, degrees = (45 * part + 16 * part * (1000 - part) / 1000 + 500) / 1000;
            if (a > b) degrees = 90 - degrees;
            if (dz > 0) degrees = 180 - degrees;
            return (int)(dx < 0 ? (360 - degrees) % 360 : degrees);
        }

        // ---- the way ----

        private int X(int n) { return n % Cols * _grain + Left; }
        private int Z(int n) { return n / Cols * _grain + Top; }
        private int Cell(int x, int z) { return Math.Clamp((z - Top + _grain / 2) / _grain, 0, Rows - 1) * Cols + Math.Clamp((x - Left + _grain / 2) / _grain, 0, Cols - 1); }

        private int Kind(int i, int j)
        {
            if (i < 0 || j < 0 || i >= Cols || j >= Rows) return 1;
            int n = j * Cols + i;
            if (_past != null && Far(X(n), Z(n), _past.X, _past.Z) < Wide) return 1;
            if (_free[n] == 0)
            {
                int x = X(n), z = Z(n);
                bool free = Land != null ? Land.Stands(x, z, Standing, _room) : Stands(x, z);
                _free[n] = (byte)(!free ? 1 : Land != null && Land.FromPath(x, z) <= 0 ? 2 : 3);
            }
            return _free[n];
        }

        /// <summary>One of its points, by a number, if one can be there, and on a path if it has to be.</summary>
        public (int X, int Z)? Any(int number, bool path)
        {
            int n = number % _free.Length, kind;
            lock (_routes) kind = Kind(n % Cols, n / Cols);
            return kind == 1 || path && kind != 2 ? ((int, int)?)null : (X(n), Z(n));
        }

        /// <summary>The nearest point of the net where one can be, or -1.</summary>
        private int Free(int x, int z)
        {
            int n = Cell(x, z), i = n % Cols, j = n / Cols, best = -1; long least = long.MaxValue;
            for (int ring = 0; ring < 6 && best < 0; ring++)
                for (int b = j - ring; b <= j + ring; b++)
                    for (int a = i - ring; a <= i + ring; a++)
                    {
                        if (Math.Max(Math.Abs(a - i), Math.Abs(b - j)) != ring || Kind(a, b) == 1) continue;
                        long dx = a * _grain + Left - x, dz = b * _grain + Top - z;
                        if (dx * dx + dz * dz < least) { least = dx * dx + dz * dz; best = b * Cols + a; }
                    }
            return best;
        }

        /// <summary>The corners of the way from there to there, and its end: x, z, x, z. null: nobody can get there. It hangs on nothing but the two places.</summary>
        public int[] Route(int x, int z, int toX, int toZ)
        {
            lock (_routes)
            {
                int from = Free(x, z), to = Free(toX, toZ);
                if (from < 0 || to < 0) return null;
                if (!_routes.TryGetValue((from, to), out int[] found))
                {
                    if (_routes.Count == 1000) _routes.Clear();
                    _routes[(from, to)] = found = Search(from, to);
                }
                if (found == null) return null;
                int[] route = (int[])found.Clone();
                (route[route.Length - 2], route[route.Length - 1]) = (toX, toZ);
                return route;
            }
        }

        /// <summary>In a room, where there is not much space beside somebody: the way around the nearest one who stands there, or null.</summary>
        private int[] Past(Person one)
        {
            Person who = null; int least = 2 * Wide;
            if (_room == 0) foreach (Person other in one.Near) if (Far(one.X, one.Z, other.X, other.Z) < least) { least = Far(one.X, one.Z, other.X, other.Z); who = other; }
            if (who == null) return null;
            one.Rests++;
            lock (_routes)
            {
                _past = who;
                int from = Free(one.X, one.Z), to = Free(one.At.Value.X, one.At.Value.Z);
                int[] found = from < 0 || to < 0 ? null : Search(from, to);
                _past = null;
                return found;
            }
        }

        public int Long(int x, int z, int[] route)
        {
            int all = 0;
            for (int i = 0; i + 1 < route.Length; i += 2) { all += Far(x, z, route[i], route[i + 1]); x = route[i]; z = route[i + 1]; }
            return all;
        }

        private int Guess(int n, int to)
        {
            int a = Math.Abs(n % Cols - to % Cols), b = Math.Abs(n / Cols - to / Cols);
            return 2 * (5 * Math.Max(a, b) + 2 * Math.Min(a, b));
        }

        private int[] Search(int from, int to)
        {
            _now++;
            List<int>[] open = new List<int>[Many];
            for (int k = 0; k < Many; k++) open[k] = new List<int>();
            int at = Guess(from, to), left = 1;
            open[at % Many].Add(from);
            (_far[from], _stamp[from], _from[from]) = (0, _now, from);
            for (; left > 0; at++)
            {
                List<int> now = open[at % Many];
                for (int k = 0; k < now.Count; k++, left--) // it grows meanwhile
                {
                    int n = now[k], i = n % Cols, j = n / Cols;
                    if (_far[n] + Guess(n, to) != at) continue; // a shorter way was found meanwhile
                    if (n == to) return Corners(from, to);
                    for (int way = 0; way < 8; way++)
                    {
                        int a = i + Right[way], b = j + Down[way], kind = Kind(a, b), next = b * Cols + a;
                        if (kind == 1 || way > 3 && (Kind(a, j) == 1 || Kind(i, b) == 1)) continue;
                        int far = _far[n] + (way < 4 ? 5 : 7) * kind;
                        if (_stamp[next] == _now && _far[next] <= far) continue;
                        (_far[next], _stamp[next], _from[next]) = (far, _now, n);
                        open[(far + Guess(next, to)) % Many].Add(next);
                        left++;
                    }
                }
                now.Clear();
            }
            return null;
        }

        /// <summary>Straight on as far as one sees, where that is no longer than along the path.</summary>
        private int[] Corners(int from, int to)
        {
            List<int> all = new List<int>(), made = new List<int>();
            for (int n = to; n != from; n = _from[n]) all.Add(n);
            all.Add(from);
            all.Reverse();
            for (int i = 0; i < all.Count - 1;)
            {
                int j = i + 1;
                for (int by = 16; by > 0; by /= 4) while (j + by < all.Count && Straight(all[i], all[j + by])) j += by;
                made.Add(X(all[j])); made.Add(Z(all[j]));
                i = j;
            }
            if (made.Count == 0) { made.Add(X(to)); made.Add(Z(to)); }
            return made.ToArray();
        }

        private bool Straight(int from, int to)
        {
            int x = X(from), z = Z(from), dx = X(to) - x, dz = Z(to) - z, steps = Math.Max(1, Far(0, 0, dx, dz) * 2 / _grain), cost = 0;
            long each = Far(0, 0, dx, dz) * 5L / steps;
            for (int k = 1; k <= steps; k++)
            {
                int px = x + (int)((long)dx * k / steps), pz = z + (int)((long)dz * k / steps), n = Cell(px, pz), kind = Kind(n % Cols, n / Cols);
                if (kind == 1 || !Stands(px, pz)) return false;
                cost += (int)(each * kind);
            }
            return cost / _grain <= _far[to] - _far[from] + 4;
        }

        // ---- the steps ----

        /// <summary>They set out, from where they are.</summary>
        public bool Sets(Person one, Stand to)
        {
            bool seat = one.Is == Leg.Out || one.Is == Leg.Into || one.Is == Leg.There && one.At is Stand from && (from.X != one.X || from.Z != one.Z); // in a door, or on a bench
            int x = one.X, z = one.Z;
            if (one.Is == Leg.Out) { x = one.AimX; z = one.AimZ; } else if (seat) { x = one.At.Value.X; z = one.At.Value.Z; }
            int[] route = Route(x, z, to.X, to.Z);
            if (route == null) return false;
            one.Route = route; one.Along = 0; one.Waits = one.Ease = 0; one.Does = "";
            if (seat) { one.Is = Leg.Out; one.AimX = x; one.AimZ = z; } else { one.Is = Leg.Way; Aims(one); }
            one.Least = int.MaxValue;
            one.At = to;
            return true;
        }

        /// <summary>At once: there they are.</summary>
        public static void Puts(Person one, Stand there)
        {
            (one.X, one.Z, one.Turn, one.In, one.At, one.Is, one.Route) = (there.EndX, there.EndZ, there.Turn, there.In, there, Leg.There, null);
            one.High = there.High;
            one.Waits = one.Ease = one.Along = one.AimX = one.AimZ = one.Least = 0; // nothing is left of the way before: whoever begins anew begins as the first time
            one.Side = 1;
            one.Still();
        }

        /// <summary>Everybody keeps a little to the right of the middle, each in their own lane, so that most pass without thinking about it.</summary>
        private void Aims(Person one)
        {
            (one.AimX, one.AimZ) = (one.Route[one.Along], one.Route[one.Along + 1]);
            one.Least = int.MaxValue;
            if (one.Along + 2 >= one.Route.Length) return;
            long dx = one.AimX - one.X, dz = one.AimZ - one.Z, far = Math.Max(1, Land.Root(dx * dx + dz * dz));
            for (int lane = Of(one.Lane); lane > Wide / 6; lane /= 2)
            {
                int x = one.AimX - (int)(dz * lane / far), z = one.AimZ + (int)(dx * lane / far);
                if (!Stands(x, z)) continue;
                (one.AimX, one.AimZ) = (x, z);
                return;
            }
        }

        /// <summary>One tick of somebody who is on the way. True: they have just arrived.</summary>
        public bool Goes(Person one, IReadOnlyList<Person> others, IReadOnlyList<Person> more, Person plays)
        {
            if (one.Is == Leg.There) return false;
            if (one.Ease > 0) one.Ease--;
            int far = Far(one.X, one.Z, one.AimX, one.AimZ);
            if (one.Is == Leg.Way)
            {
                bool last = one.Along + 2 >= one.Route.Length;
                if (!last && far < _turns) { one.Along += 2; Aims(one); far = Far(one.X, one.Z, one.AimX, one.AimZ); last = one.Along + 2 >= one.Route.Length; }
                if (last && (far <= one.Pace || far < 2 * Wide && one.Waits > 150))
                {
                    Stand there = one.At.Value;
                    if (there.EndX == there.X && there.EndZ == there.Z) return Arrives(one, far <= one.Pace);
                    (one.Is, one.AimX, one.AimZ, one.Waits, one.Least) = (Leg.Into, there.EndX, there.EndZ, 0, int.MaxValue);
                    far = Far(one.X, one.Z, one.AimX, one.AimZ);
                }
            }
            else if (far <= one.Pace || one.Is == Leg.Out && one.Waits > 60 && Stands(one.X, one.Z)) // or somebody stands just where they get up: then on from here
            {
                if (one.Is == Leg.Into) return Arrives(one, true);
                one.Is = Leg.Way;
                if (far > one.Pace && Route(one.X, one.Z, one.At.Value.X, one.At.Value.Z) is int[] other) (one.Route, one.Along) = (other, 0);
                Aims(one);
                far = Far(one.X, one.Z, one.AimX, one.AimZ);
            }
            if (far < one.Least - Wide / 6) { one.Least = far; one.Waits = 0; }
            else if (++one.Waits % (_room == 0 ? 60 : 240) == 0 && one.Is == Leg.Way && (Past(one) ?? Route(one.X, one.Z, one.At.Value.X, one.At.Value.Z)) is int[] anew) { one.Route = anew; one.Along = 0; (one.AimX, one.AimZ, one.Least) = (anew[0], anew[1], int.MaxValue); one.Ease = 180; }
            else if (one.Waits == 90) { one.Ease = 90; if (one.Is == Leg.Way) (one.AimX, one.AimZ) = (one.Route[one.Along], one.Route[one.Along + 1]); }
            Steps(one, one.AimX, one.AimZ, far, one.Is == Leg.Way, others, more, plays);
            return false;
        }

        private static bool Arrives(Person one, bool right)
        {
            Stand there = one.At.Value;
            if (right) { one.X = there.EndX; one.Z = there.EndZ; } else one.At = there = new Stand(one.X, one.Z, there.Turn, there.High > 0 ? Ground : 0); // somebody stands there: then it is here
            one.Turn = there.Turn; one.In = there.In; one.High = there.High; one.Is = Leg.There; one.Route = null;
            one.Still();
            return true;
        }

        /// <summary>One step towards there, or beside it when somebody or something is in the way. False: they wait.</summary>
        public bool Steps(Person one, int toX, int toZ, int far, bool ground, IReadOnlyList<Person> others, IReadOnlyList<Person> more, Person plays)
        {
            int pace = Math.Min(one.Pace, far), room = _room == 0 && one.Rests > 5 ? 0 : one.Waits > 300 ? Wide * 2 / 5 : one.Ease > 0 ? Wide * 2 / 3 : Wide + Wide / 20;
            if (pace <= 0) { one.Still(); return false; }
            one.Near.Clear();
            Gather(one, others); if (more != null) Gather(one, more);
            if (plays != null && !plays.In && Close(one, plays)) one.Near.Add(plays);
            long fx = (long)(toX - one.X) * pace / far, fz = (long)(toZ - one.Z) * pace / far;
            int bestX = 0, bestZ = 0, best = 0, side = one.Side;
            bool was = !ground || Stands(one.X, one.Z);
            foreach (int angle in Turns)
            {
                int turn = angle * one.Side;
                long cos = Land.Sin(90 + turn), sin = Land.Sin(turn);
                int dx = (int)((fx * cos - fz * sin) / M), dz = (int)((fx * sin + fz * cos) / M);
                int soon = Soon(one, dx, dz, room);
                if (soon <= best || was && ground && !Stands(one.X + dx, one.Z + dz)) continue;
                (best, bestX, bestZ, side) = (soon, dx, dz, angle < 0 ? -one.Side : one.Side);
                if (soon == Ahead) break;
            }
            if (best <= 0) { one.Still(); return false; }
            one.Side = side; // they stay on that side until they are past
            one.X += bestX; one.Z += bestZ; one.DX = bestX; one.DZ = bestZ; one.Goes = true;
            one.Turn = Turn(bestX, bestZ);
            return true;
        }

        private const int Ahead = 48; // so many ticks they look ahead

        private void Gather(Person one, IReadOnlyList<Person> others)
        {
            for (int i = 0; i < others.Count; i++) if (others[i] != one && !others[i].In && Close(one, others[i])) one.Near.Add(others[i]);
        }

        private bool Close(Person one, Person other) { return Math.Abs(other.X - one.X) < 5 * Wide && Math.Abs(other.Z - one.Z) < 5 * Wide; }

        /// <summary>In how many ticks somebody would be too near when both go on like this, or Ahead. 0: in this very step, and it does not lead away from them.</summary>
        private int Soon(Person one, int dx, int dz, int room)
        {
            int soon = Ahead;
            foreach (Person other in one.Near)
            {
                long x = other.X - one.X, z = other.Z - one.Z, vx = other.DX - dx, vz = other.DZ - dz, now = x * x + z * z, limit = (long)room * room;
                long nearer = x * vx + z * vz; // less than 0: they come nearer
                if (now < limit)
                {
                    if (nearer < 0) return 0;
                    continue;
                }
                if (nearer >= 0) continue;
                long speed = vx * vx + vz * vz, when = Math.Min(soon, -nearer / Math.Max(1, speed));
                long ax = x + vx * when, az = z + vz * when;
                if (ax * ax + az * az >= limit) continue;
                int low = 0, high = (int)when; // the first tick in which they are too near
                while (high - low > 1)
                {
                    int middle = (low + high) / 2;
                    ax = x + vx * middle; az = z + vz * middle;
                    if (ax * ax + az * az < limit) high = middle; else low = middle;
                }
                soon = Math.Min(soon, low);
            }
            return soon;
        }
    }
}
