// Controls: C7 (static gate), C9 (determinism).
// A town on a land: squares and streets with houses along them, wall to wall. One line for a street, none for a house, and only what counts has a name.
// In metres, as Land.cs, and in any order, for the squares are always laid first:
//
//   public static readonly Streets Harbour = new Streets(7,                    // the number that its houses come from
//       Streets.Market("the market", 0, 8, 26, 20, 9),                         // around 0, 8, so wide and deep, 9 high: a fountain and stalls
//       Streets.Square("the quay", 0, 62, 56, 9, 2),                           // the same without them. Without a height it lies as high as the land does there
//       Streets.Street(4, -8, 62, -12, 40, -6, 12),                            // 4 wide, from place to place, houses on both sides. Where it is steep it has steps
//       Streets.Terrace(4, 0, -28, 42, -26),                                   // houses only above it, and a low wall to look over on the side where the land falls
//       Streets.Shop("the bakery", -13, 12), Streets.Home("Hanne", -12, 44), Streets.Tower("the clock tower", 13, 0)); // the house that stands nearest to there
//   Each house comes from where it stands: one more name changes the front of that one house, and one more street only what is beside it.
//   public static readonly Land Island = new Land(400, 7, Land.Isle(0, 0, 300, 4), Land.Hill(0, -60, 200, 24), Land.Town(Harbour), Land.Path(3, 42, -26, 80, -40));
//
// Streets that begin, end or cross on one another or on a square belong together; where one ends outside one walks on over the land, and a Path may go on.
// Walk and Way know the town by themselves, steps and walls too: nothing has to be handed to them. Height is the step that one stands on.
// Harbour.Houses.Before("the bakery", out x, out z) is in front of its door, Harbour.Houses.By(X, Z) says at whose door somebody stands. _space.Town(Isle.Harbour) draws it.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public sealed partial class Land
    {
        /// <summary>For the view: the towns on it.</summary>
        public readonly List<Streets> Towns = new List<Streets>();

        public static Part Town(Streets town) { return new Part { Kind = "town", Digs = land => { land.Towns.Add(town); town.Lay(land); } }; }

        private bool OnStreet(int x, int z, out int high)
        {
            high = 0;
            foreach (Streets town in Towns) if (town.On(x, z, out high)) return true;
            return false;
        }

        /// <summary>The ground below a town: under its cobbles, even below its houses, and as it was behind them.</summary>
        internal void Beds(Streets town)
        {
            for (int j = 0, n = 0; j < _side; j++)
                for (int i = 0; i < _side; i++, n++)
                {
                    if (!town.Bed(At(i), At(j), _high[n], out int high, out int from)) continue;
                    _high[n] = high; _calm[n] = One; _path[n] = Math.Min(_path[n], from);
                }
        }
    }

    public sealed class Streets
    {
        private const int M = Land.M, Fine = 100, None = int.MinValue, Body = 300, Band = 1200; // Band: so thick is the edge of a street that nobody walks through
        private const int Rise = 150; // of one step

        public enum Front { Home, Shop, Tower }
        /// <summary>What closes a street where no house stands: a wall higher than a man, one to look over, the edge of a quay.</summary>
        public enum Closes { Garden, Low, Quay }

        public sealed class Part
        {
            internal string Kind, Name; internal int X, Z, Wide, Deep, High = None; internal int[] Along;
        }

        public static Part Square(string name, int x, int z, int wide, int deep, int high = None) { return new Part { Kind = "square", Name = name, X = x * M, Z = z * M, Wide = wide * M, Deep = deep * M, High = high == None ? None : high * M }; }
        public static Part Market(string name, int x, int z, int wide, int deep, int high = None) { Part made = Square(name, x, z, wide, deep, high); made.Kind = "market"; return made; }
        public static Part Street(int wide, params int[] along) { return new Part { Kind = "street", Wide = wide * M, Along = along }; }
        public static Part Terrace(int wide, params int[] along) { return new Part { Kind = "terrace", Wide = wide * M, Along = along }; }
        public static Part Shop(string name, int x, int z) { return new Part { Kind = "shop", Name = name, X = x * M, Z = z * M }; }
        public static Part Home(string name, int x, int z) { return new Part { Kind = "home", Name = name, X = x * M, Z = z * M }; }
        public static Part Tower(string name, int x, int z) { return new Part { Kind = "tower", Name = name, X = x * M, Z = z * M }; }

        /// <summary>One step of a street: so far from its beginning, how high below and above it, and whether it goes up on the way from there.</summary>
        public readonly struct Step
        {
            public readonly int At, Low, High; public readonly bool Up;
            public Step(int at, int low, int high, bool up) { At = at; Low = low; High = high; Up = up; }
        }

        /// <summary>A square (X and Z have one place, the middle) or a street from place to place.</summary>
        public sealed class Way
        {
            public string Name; public bool Square, Market, Terrace;
            public int Wide, Deep, High, Long;
            public int[] X, Z, From; // From: how far each place is from the first one
            public int[] Level, Feet; // for each tenth of a metre of a street: how high it lies, and how high one stands who climbs its steps
            public readonly List<Step> Steps = new List<Step>();
            internal bool OpenAtFirst, OpenAtLast;

            /// <summary>How far somebody is beside it (0 and less: on it), how far along, and how far from its walls, for an open end has none.</summary>
            internal int Off(int x, int z, int near, out int at, out int walls)
            {
                int best = int.MaxValue; at = 0; walls = int.MaxValue;
                if (Square)
                {
                    long a = Math.Abs(x - X[0]) - Wide / 2, b = Math.Abs(z - Z[0]) - Deep / 2;
                    return walls = (int)(a > 0 && b > 0 ? Land.Root(a * a + b * b) : Math.Max(a, b));
                }
                int reach = Wide / 2 + near;
                for (int i = 0; i + 1 < X.Length; i++)
                {
                    if (x < Math.Min(X[i], X[i + 1]) - reach || x > Math.Max(X[i], X[i + 1]) + reach || z < Math.Min(Z[i], Z[i + 1]) - reach || z > Math.Max(Z[i], Z[i + 1]) + reach) continue;
                    long dx = X[i + 1] - X[i], dz = Z[i + 1] - Z[i], ax = x - X[i], az = z - Z[i], all = From[i + 1] - From[i];
                    long along = (ax * dx + az * dz) / all, side = Math.Abs(ax * dz - az * dx) / all, over = along < 0 ? -along : Math.Max(0, along - all);
                    bool end = along < 0 && i == 0 || along > all && i + 2 == X.Length, open = along < all / 2 ? i == 0 && OpenAtFirst : i + 2 == X.Length && OpenAtLast;
                    int off = (int)(over == 0 ? side : end ? Math.Max(side, over + Wide / 2) : Land.Root(over * over + side * side)) - Wide / 2;
                    if (off < best) { best = off; at = From[i] + (int)Math.Clamp(along, 0, all); }
                    walls = Math.Min(walls, open && over < 1500 ? (int)side - Wide / 2 : off);
                }
                return best;
            }

            internal int Stands(int at) { return Square ? High : Feet[Math.Clamp((at + Fine / 2) / Fine, 0, Feet.Length - 1)]; }

            /// <summary>The place so far along it.</summary>
            public void Place(int at, out int x, out int z)
            {
                int i = 0;
                while (i + 2 < X.Length && at > From[i + 1]) i++;
                long all = From[i + 1] - From[i], part = at - From[i];
                x = X[i] + (int)((X[i + 1] - X[i]) * part / all); z = Z[i] + (int)((Z[i + 1] - Z[i]) * part / all);
            }
        }

        /// <summary>For the view: a line of places a quarter of a metre apart along the edge of the streets, with the way out of them in thousandths, and how high they lie.</summary>
        public sealed class Edge
        {
            public readonly List<int> X = new List<int>(), Z = new List<int>(), OutX = new List<int>(), OutZ = new List<int>(), High = new List<int>();
            public Closes Is;
            internal Way Of; internal bool Falls;
            internal Edge Like() { return new Edge { Of = Of, Falls = Falls, Is = Is }; }
            internal void Take(Edge from, int i) { X.Add(from.X[i]); Z.Add(from.Z[i]); OutX.Add(from.OutX[i]); OutZ.Add(from.OutZ[i]); High.Add(from.High[i]); }
        }

        /// <summary>For the view: what goes over a street from house to house, an arch with a room on it or a line with washing.</summary>
        public readonly struct Across
        {
            public readonly int X, Z, Turn, Wide, High, Number; public readonly bool Arch;
            public Across(int x, int z, int turn, int wide, int high, int number, bool arch) { X = x; Z = z; Turn = turn; Wide = wide; High = high; Number = number; Arch = arch; }
        }

        public readonly List<Way> Ways = new List<Way>(); // the squares first
        public readonly List<Edge> Walls = new List<Edge>(), Kerbs = new List<Edge>();
        public readonly List<Across> Over = new List<Across>();
        public readonly List<Front> Fronts = new List<Front>(); // one for each of Houses.All
        /// <summary>All houses; what has a name can be asked for. Things: fountain, stalls, lamps, benches. Pots: barrels and baskets beside the doors. All of them are solid without being handed to Walk.</summary>
        public Spots Houses { get { return _houses ?? throw new InvalidOperationException("the houses of a town are there when its land is made, with Land.Town(...) among its parts: write the land before whoever asks for them"); } }
        public Spots Things { get; private set; }
        public Spots Pots { get; private set; }

        private readonly int _number;
        private readonly Part[] _parts;
        private readonly List<Spot> _built = new List<Spot>();
        private readonly List<Edge> _edges = new List<Edge>();
        private Spots _houses;
        private int _left = int.MaxValue, _top = int.MaxValue, _right = int.MinValue, _foot = int.MinValue;

        public Streets(int number, params Part[] parts) { _number = number; _parts = parts; }

        // ---- what the rules ask ----

        private bool Away(int x, int z, int reach) { return x < _left - reach || x > _right + reach || z < _top - reach || z > _foot + reach; }

        /// <summary>Is somebody there on its cobbles, and how high?</summary>
        public bool On(int x, int z, out int high)
        {
            high = 0;
            if (Away(x, z, 0)) return false;
            foreach (Way one in Ways)
                if (one.Off(x, z, 0, out int at, out _) <= 0) { high = one.Stands(at); return true; }
            return false;
        }

        private int Off(int x, int z, int near, out Way way, out int at, out int walls)
        {
            int best = int.MaxValue; way = null; at = 0; walls = int.MaxValue;
            foreach (Way one in Ways)
            {
                int off = one.Off(x, z, near, out int there, out int its);
                walls = Math.Min(walls, its);
                if (off < best && best > 0) { best = off; way = one; at = there; } // the first that has it, as in On
            }
            return best;
        }

        /// <summary>How much somebody there is in a wall, 0 when not. paved: it is on the cobbles, so neither how steep the land is nor its water counts.</summary>
        internal int Stops(int x, int z, out bool paved)
        {
            paved = false;
            if (_houses == null || Away(x, z, 9 * M)) return 0;
            int off = Off(x, z, 2 * M, out _, out _, out int walls);
            if (walls <= -Body && off <= 0)
            {
                paved = true;
                return Math.Max(0, Math.Max(-Things.Gap(x, z, 0), -Pots.Gap(x, z, 0)));
            }
            if (walls > -Body && off < Band) return Math.Min(walls + Body, Band - off) + 1;
            return Math.Max(0, -_houses.Gap(x, z, 0));
        }

        internal bool Near(int x, int z) { return !Away(x, z, 9 * M) && Off(x, z, 9 * M, out _, out _, out _) < 8 * M; }

        internal bool Bed(int x, int z, int was, out int high, out int from)
        {
            high = was; from = 0;
            if (Away(x, z, 20 * M)) return false;
            from = Off(x, z, 20 * M, out Way way, out int at, out _);
            if (way == null || from > 18 * M) return false;
            if (from < 3 * M) // below the lowest and the highest that lies around it, for the land has a corner only each two metres
            {
                int least = int.MaxValue, most = int.MinValue;
                for (int b = -3; b <= 3; b++) for (int a = -3; a <= 3; a++) if (On(x + a * M, z + b * M, out int there)) { least = Math.Min(least, there); most = Math.Max(most, there); }
                if (least < int.MaxValue) { high = least - 60 - (most - least) / 4; if (from <= 0) return true; }
            }
            int level = way.Stands(at) - 60;
            bool free = true;
            foreach (Edge one in Walls)
                if (free && one.Is != Closes.Garden)
                    for (int i = 0; i < one.X.Count; i += 4) if (Math.Abs(one.X[i] - x) < from + 3 * M && Math.Abs(one.Z[i] - z) < from + 3 * M) { free = false; break; }
            if (!free) // it falls behind a low wall, so that one sees far over it
            {
                int most = Math.Min(high, level);
                if (from > 3 * M) most = level + (int)((long)Math.Max(0, was - level) * Math.Clamp((from - 12 * M) * 1000 / (6 * M), 0, 1000) / 1000);
                high = Math.Min(was, most); return true;
            }
            if (from >= 3 * M) high = level;
            int part = Math.Clamp((from - 7 * M) * 1000 / (11 * M), 0, 1000);
            high += (int)((long)(was - high) * part / 1000);
            return true;
        }

        // ---- how it is laid ----

        internal void Lay(Land land)
        {
            if (_houses != null) throw new InvalidOperationException("a town lies on one land only");
            foreach (Part one in _parts)
                if (one.Kind == "square" || one.Kind == "market")
                    Ways.Add(new Way { Name = one.Name, Square = true, Market = one.Kind == "market", Wide = one.Wide, Deep = one.Deep, X = new[] { one.X }, Z = new[] { one.Z }, High = one.High == None ? land.Bed(one.X, one.Z) + 60 : one.High });
            foreach (Part one in _parts)
            {
                if (one.Along == null) continue;
                int n = one.Along.Length / 2;
                if (n < 2) throw new ArgumentException("a street needs two places at least: Streets.Street(4, x, z, x, z)");
                Way way = new Way { Wide = one.Wide, Terrace = one.Kind == "terrace", X = new int[n], Z = new int[n], From = new int[n] };
                for (int i = 0; i < n; i++)
                {
                    way.X[i] = one.Along[2 * i] * M; way.Z[i] = one.Along[2 * i + 1] * M;
                    if (i > 0) way.From[i] = way.From[i - 1] + (int)Long(way.X[i] - way.X[i - 1], way.Z[i] - way.Z[i - 1]);
                }
                way.Long = way.From[n - 1];
                Ways.Add(way);
            }
            foreach (Way one in Ways)
                for (int i = 0; i < one.X.Length; i++)
                {
                    int a = one.Wide / 2, b = one.Square ? one.Deep / 2 : a;
                    _left = Math.Min(_left, one.X[i] - a); _right = Math.Max(_right, one.X[i] + a); _top = Math.Min(_top, one.Z[i] - b); _foot = Math.Max(_foot, one.Z[i] + b);
                }
            for (int i = 0; i < Ways.Count; i++) if (!Ways[i].Square) Climb(i, land);
            foreach (Way one in Ways) Rims(one, land);
            Settle(land);
            Close(land);
            Furnish();
            land.Beds(this);
        }

        private static long Long(long dx, long dz) { return Math.Max(1, Land.Root(dx * dx + dz * dz)); }

        private bool On(Way one, int x, int z, out int at) { return one.Off(x, z, 0, out at, out _) <= 0; }

        /// <summary>How high a street lies: as what it meets, else as the land at its ends; between them in a slope, or in flights of steps with room to rest.</summary>
        private void Climb(int index, Land land)
        {
            Way p = Ways[index];
            int n = p.Long / Fine + 1;
            int[] level = new int[n]; bool[] flat = new bool[n];
            Array.Fill(level, None);
            void Even(int middle, int reach) { for (int i = Math.Max(0, (middle - reach) / Fine); i <= Math.Min(n - 1, (middle + reach) / Fine); i++) flat[i] = true; }
            for (int i = 0; i < n; i++)
            {
                p.Place(i * Fine, out int x, out int z);
                for (int k = 0; k < index && level[i] == None; k++) if (On(Ways[k], x, z, out int at)) level[i] = Ways[k].Stands(at);
                if (level[i] != None) Even(i * Fine, p.Wide / 4 + 500);
            }
            for (int i = 1; i + 1 < p.X.Length; i++) Even(p.From[i], p.Wide / 2 + 300);
            for (int k = index + 1; k < Ways.Count; k++)
                for (int at = 0; at <= Ways[k].Long; at += 500)
                {
                    Ways[k].Place(at, out int x, out int z);
                    if (On(p, x, z, out int there)) Even(there, Ways[k].Wide / 2 + 300);
                }
            p.OpenAtFirst = level[0] == None; p.OpenAtLast = level[n - 1] == None;
            if (p.OpenAtFirst) { level[0] = land.Bed(p.X[0], p.Z[0]) + 60; Even(0, 3500); } // even, so that the land can lie right below its end
            if (p.OpenAtLast) { level[n - 1] = land.Bed(p.X[^1], p.Z[^1]) + 60; Even(p.Long, 3500); }
            for (int a = 0; a < n - 1; a++)
            {
                if (level[a + 1] != None) continue;
                int b = a + 1; while (level[b] == None) b++;
                Flight(p, level, flat, a, b);
                a = b - 1;
            }
            p.Level = level; p.Feet = (int[])level.Clone();
            foreach (Step one in p.Steps) // one goes up before the step and not into it
                for (int k = 1; k <= 2; k++)
                {
                    int i = one.At / Fine + (one.Up ? -k : k - 1);
                    if (i >= 0 && i < n) p.Feet[i] = Math.Max(p.Feet[i], one.High - (one.High - one.Low) * k / 3);
                }
        }

        private static void Flight(Way p, int[] level, bool[] flat, int a, int b)
        {
            int from = level[a], climb = level[b] - from, free = 0;
            for (int i = a + 1; i < b; i++) if (!flat[i]) free++;
            if (Math.Abs(climb) > free * Fine * 11 / 20) { free = b - a - 1; for (int i = a + 1; i < b; i++) flat[i] = false; }
            if (Math.Abs(climb) > Math.Max(1, free) * Fine * 7 / 10)
                throw new InvalidOperationException("the street from " + p.X[0] / M + ", " + p.Z[0] / M + " climbs " + Math.Abs(climb) / 100 * 100 + " thousandths of a metre on only " + free * Fine
                    + ": give it more bends, or make what it leads to lower");
            bool steps = Math.Abs(climb) * 10 > free * Fine;
            int done = 0;
            if (steps && Math.Abs(climb) * 10 < free * Fine * 3) // room to rest: seven metres of steps and three without
            {
                int rest = 0;
                for (int i = a + 1; i < b; i++) if (!flat[i] && done++ % 100 >= 70) { flat[i] = true; rest++; }
                free -= rest; done = 0;
            }
            int many = Math.Max(1, (Math.Abs(climb) + Rise / 2) / Rise), last = 0;
            for (int i = a + 1; i < b; i++)
            {
                if (!flat[i]) done++;
                if (!steps) { level[i] = from + (int)((long)climb * done / Math.Max(1, free)); continue; }
                int now = Math.Min(many, (done * many + free / 2) / Math.Max(1, free));
                if (now != last) p.Steps.Add(new Step(i * Fine, from + climb * (climb > 0 ? last : now) / many, from + climb * (climb > 0 ? now : last) / many, climb > 0));
                level[i] = from + climb * now / many; last = now;
            }
        }

        /// <summary>The edges of it, as if nothing else were there.</summary>
        private void Rims(Way p, Land land)
        {
            if (p.Square)
            {
                int a = p.Wide / 2, b = p.Deep / 2, x = p.X[0], z = p.Z[0];
                for (int k = 0; k < 4; k++) // where the land falls, or the sea is, it is open, with a wall to look over
                {
                    int ox = k == 1 ? M : k == 3 ? -M : 0, oz = k == 0 ? -M : k == 2 ? M : 0, there = land.Bed(x + ox * (a + 9 * M) / M, z + oz * (b + 9 * M) / M);
                    Line(p, x + (ox + oz) * a / M, z + (oz - ox) * b / M, x + (ox - oz) * a / M, z + (oz + ox) * b / M, ox, oz);
                    _edges[^1].Falls = there < p.High - 3 * M || there < 600;
                }
                return;
            }
            for (int side = -1; side <= 1; side += 2)
            {
                long above = 0; // is the land higher on this side?
                for (int at = 0; p.Terrace && at <= p.Long; at += 2 * M)
                {
                    int k = Seg(p, at); p.Place(at, out int x, out int z); Normal(p, k, side, out int ox, out int oz);
                    above += land.Bed(x + ox * 9, z + oz * 9) - land.Bed(x - ox * 9, z - oz * 9);
                }
                int beside = p.Wide / 2;
                for (int i = 0; i + 1 < p.X.Length; i++)
                {
                    Normal(p, i, side, out int ox, out int oz);
                    int first = _edges.Count;
                    Line(p, p.X[i] + ox * beside / M, p.Z[i] + oz * beside / M, p.X[i + 1] + ox * beside / M, p.Z[i + 1] + oz * beside / M, ox, oz);
                    if (i + 2 < p.X.Length) // round the corner
                    {
                        Normal(p, i + 1, side, out int nx, out int nz);
                        Edge arc = new Edge { Of = p };
                        for (int t = 0; t <= 8; t++)
                        {
                            long ax = ox * (8 - t) + nx * t, az = oz * (8 - t) + nz * t, all = Long(ax, az);
                            arc.OutX.Add((int)(ax * M / all)); arc.OutZ.Add((int)(az * M / all));
                            arc.X.Add(p.X[i + 1] + arc.OutX[t] * beside / M); arc.Z.Add(p.Z[i + 1] + arc.OutZ[t] * beside / M);
                            arc.High.Add(p.Stands(p.From[i + 1]));
                        }
                        _edges.Add(arc);
                    }
                    for (int k = first; k < _edges.Count; k++) _edges[k].Falls = p.Terrace && above < 0;
                }
            }
        }

        private static int Seg(Way p, int at) { int i = 0; while (i + 2 < p.X.Length && at > p.From[i + 1]) i++; return i; }

        private static void Normal(Way p, int i, int side, out int x, out int z)
        {
            long dx = p.X[i + 1] - p.X[i], dz = p.Z[i + 1] - p.Z[i], all = Long(dx, dz);
            x = (int)(dz * side * M / all); z = (int)(-dx * side * M / all);
        }

        private void Line(Way p, int ax, int az, int bx, int bz, int ox, int oz)
        {
            Edge made = new Edge { Of = p };
            long all = Long(bx - ax, bz - az);
            int many = (int)Math.Max(1, (all + 125) / 250);
            for (int i = 0; i <= many; i++)
            {
                int x = ax + (int)((long)(bx - ax) * i / many), z = az + (int)((long)(bz - az) * i / many);
                p.Off(x - ox * 50 / M, z - oz * 50 / M, M, out int at, out _);
                made.X.Add(x); made.Z.Add(z); made.OutX.Add(ox); made.OutZ.Add(oz); made.High.Add(p.Stands(at));
            }
            _edges.Add(made);
        }

        // ---- the houses ----

        private int Any(int what, int many) { return (int)(new Rng(_number * 7919 + what * 104729).NextInt(many)); }

        /// <summary>Each row of houses comes from where its street lies and from nothing else: one more shop changes the front of one house, and one more street only what stands at it.</summary>
        private void Settle(Land land)
        {
            foreach (Part one in _parts) if (one.Kind == "tower") Rises(one);
            foreach (Edge edge in _edges) Row(edge, true);
            foreach (Edge edge in _edges) Row(edge, false); // and what fits into the gaps
            foreach (Part one in _parts) if (one.Kind == "shop" || one.Kind == "home") Moves(one);
            _houses = new Spots(0, _built.ToArray());
        }

        private void Row(Edge edge, bool first)
        {
            if (edge.Falls || edge.X.Count < 10) return;
            long dx = edge.X[^1] - edge.X[0], dz = edge.Z[^1] - edge.Z[0], all = Long(dx, dz);
            for (long at = 0; at < all;)
            {
                int number = _number + (Math.Abs(edge.X[0] / M) * 37 + Math.Abs(edge.Z[0] / M) * 61) % 1000 + (int)(at / 3500); // two that stand side by side never have the same
                int wide = 3900 + Any(number * 3, 18) * 100, deep = 4800 + Any(number * 3 + 1, 12) * 100, took = first ? wide : 200;
                Front front = Any(number * 3 + 2, 100) < (edge.Of.Square ? 60 : 12) ? Front.Shop : Front.Home;
                foreach ((int w, int d) in first ? new[] { (wide, deep), (wide, 3900) } : new[] { (wide, deep), (wide, 3900), (3500, deep), (3500, 3600) })
                {
                    long middle = at + w / 2;
                    if (middle + w / 2 > all + 900) continue; // it may stand out a little at the corner of a bend
                    if (!Stand(edge, edge.X[0] + (int)(dx * middle / all), edge.Z[0] + (int)(dz * middle / all), edge.OutX[0], edge.OutZ[0], w, d, null, front, number)) continue;
                    took = w; break;
                }
                at += took;
            }
        }

        private static InvalidOperationException Nowhere(Part one)
        {
            return new InvalidOperationException("there is no room for " + one.Name + " at a street or a square near " + one.X / M + ", " + one.Z / M + ": name a place beside one of them, farther from what has a name already");
        }

        /// <summary>A tower stands at the edge that is nearest to its place.</summary>
        private void Rises(Part one)
        {
            List<(long Far, Edge Edge, int At)> near = new List<(long, Edge, int)>();
            foreach (Edge edge in _edges)
                for (int i = 0; i < edge.X.Count; i++)
                    if (!edge.Falls) { long dx = edge.X[i] - one.X, dz = edge.Z[i] - one.Z, far = dx * dx + dz * dz; if (far < 225L * M * M) near.Add((far, edge, i)); }
            near.Sort((a, b) => a.Far.CompareTo(b.Far));
            foreach ((long _, Edge edge, int at) in near)
                if (edge.X.Count > 9 && Stand(edge, edge.X[at], edge.Z[at], edge.OutX[at], edge.OutZ[at], 5000, 5000, one.Name, Front.Tower, _number)) return;
            throw Nowhere(one);
        }

        /// <summary>Who has a name lives in the house that stands nearest to there. Only its front becomes another one, and a hut is taken where there is nothing else.</summary>
        private void Moves(Part one)
        {
            int best = -1; long least = 225L * M * M;
            for (int huts = 0; huts < 2 && best < 0; huts++)
                for (int i = 0; i < _built.Count; i++)
                {
                    if (_built[i].Name != null || huts == 0 && (_built[i].Wide < 3900 || _built[i].Deep < 4500)) continue;
                    _built[i].Beside(0, _built[i].Deep / 2, out int x, out int z);
                    long dx = x - one.X, dz = z - one.Z;
                    if (dx * dx + dz * dz < least) (best, least) = (i, dx * dx + dz * dz);
                }
            if (best < 0) throw Nowhere(one);
            Spot was = _built[best]; Front front = one.Kind == "shop" ? Front.Shop : Front.Home; int door = Door(front, was.Wide, was.Number);
            foreach (int at in new[] { door, -door, was.Door })
            {
                was.Beside(at, was.Deep / 2 + 700, out int x, out int z); // one has to get to its door
                door = at; if (Off(x, z, 0, out _, out _, out _) <= -500) break;
            }
            _built[best] = Spot.Standing(Built.House, one.Name, was.X, was.Z, was.Turn, was.Wide, was.Deep, was.Number, was.Floors, door); Fronts[best] = front;
        }

        private int Door(Front front, int wide, int number)
        {
            return front == Front.Tower ? 0 : front == Front.Shop ? (Any(number + 7, 2) == 0 ? -1 : 1) * (wide / 2 - 850) : (Any(number, 51) - 25) * (wide - 1900) / 50;
        }

        private static int Turned(long dx, long dz)
        {
            int best = 0; long most = long.MinValue;
            for (int turn = 0; turn < 360; turn++) { long is_ = dx * Land.Sin(turn) + dz * Land.Sin(turn + 90); if (is_ > most) { most = is_; best = turn; } }
            return best;
        }

        private bool Stand(Edge edge, int x, int z, int ox, int oz, int wide, int deep, string name, Front front, int number)
        {
            int out_ = deep / 2 + 20, turn = Turned(-ox, -oz), door = Door(front, wide, number);
            int floors = front == Front.Tower ? 5 : edge.Of.Square ? 3 + Any(number, 2) : 2 + Any(number, 5) / 2;
            Spot made = Spot.Standing(Built.House, name, x + (int)((long)ox * out_ / M), z + (int)((long)oz * out_ / M), turn, wide, deep, number, floors, door);
            for (int a = -wide / 2 + 120; ; a = Math.Min(wide / 2 - 120, a + 700))
            {
                for (int b = -deep / 2 + 150; ; b = Math.Min(deep / 2 - 130, b + 700))
                {
                    made.Beside(a, b, out int px, out int pz);
                    if (Off(px, pz, 0, out _, out _, out _) <= 0) return false;
                    foreach (Spot other in _built) if (other.Off(px, pz, 0) < -60) return false;
                    if (b == deep / 2 - 130) break;
                }
                if (a == wide / 2 - 120) break;
            }
            foreach (Spot other in _built)
            {
                if (Math.Max(Math.Abs(other.X - made.X), Math.Abs(other.Z - made.Z)) > 9 * M) continue;
                for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++) { other.Beside(a * (other.Wide / 2 - 120), b * (other.Deep / 2 - 130), out int px, out int pz); if (made.Off(px, pz, 0) < -60) return false; }
            }
            made.Beside(door, deep / 2 + 700, out int dx, out int dz); // one has to get to its door
            if (Off(dx, dz, 0, out _, out _, out _) > -500) return false;
            _built.Add(made); Fronts.Add(front);
            return true;
        }

        private bool Housed(int x, int z)
        {
            foreach (Spot one in _built) if (Math.Abs(one.X - x) < 6 * M && Math.Abs(one.Z - z) < 6 * M && one.Off(x, z, 0) <= 0) return true;
            return false;
        }

        /// <summary>Where the edge is that of the whole town, and where no house closes it.</summary>
        private void Close(Land land)
        {
            foreach (Edge edge in _edges)
            {
                Edge kerb = null, wall = null;
                for (int i = 0; i < edge.X.Count; i++)
                {
                    int x = edge.X[i], z = edge.Z[i], px = x + edge.OutX[i] * 150 / M, pz = z + edge.OutZ[i] * 150 / M;
                    bool real = Off(px, pz, 0, out _, out _, out _) > 0 && Off(x, z, 0, out _, out _, out _) > -40, free = real && !Housed(px, pz);
                    if (real) { (kerb ??= edge.Like()).Take(edge, i); } else Done(Kerbs, ref kerb);
                    if (free) (wall ??= edge.Like()).Take(edge, i); else Closed(land, ref wall);
                }
                Done(Kerbs, ref kerb); Closed(land, ref wall);
            }
        }

        private static void Done(List<Edge> all, ref Edge one) { if (one != null && one.X.Count > 1) all.Add(one); one = null; }

        private void Closed(Land land, ref Edge wall)
        {
            if (wall == null) return;
            int i = wall.X.Count / 2, below = land.Bed(wall.X[i] + wall.OutX[i] * 5, wall.Z[i] + wall.OutZ[i] * 5);
            wall.Is = below < 600 && wall.High[i] < 4 * M ? Closes.Quay : wall.Falls || wall.X.Count > 20 && below < wall.High[i] + 300 ? Closes.Low : Closes.Garden;
            Done(Walls, ref wall);
        }

        // ---- what stands in the streets ----

        private void Furnish()
        {
            List<Spot> things = new List<Spot>(), pots = new List<Spot>();
            Things = new Spots(0); Pots = new Spots(330);
            bool Free(int x, int z, int room) // from doors and from what is there
            {
                foreach (Spot one in things) if (one.Off(x, z, 0) < room) return false;
                foreach (Spot one in _built) { one.Beside(one.Door, one.Deep / 2 + 900, out int dx, out int dz); if (Long(dx - x, dz - z) < room + 500) return false; }
                return true;
            }
            foreach (Way one in Ways)
            {
                if (!one.Square) continue;
                int x = one.X[0], z = one.Z[0], a = one.Wide / 2, b = one.Deep / 2;
                if (one.Market)
                {
                    int place = 0;
                    things.Add(Spot.Standing(Built.Well, one.Name + ", the fountain", x, z, 0, 3600, 3600, _number));
                    for (int side = -1; side <= 1; side += 2)
                        for (int at = 3200 + 1700; at <= a - 4200; at += 3600)
                            for (int row = -1; row <= 1; row += 2)
                                if (b >= 7 * M && (place++ == 0 || Any(900 + place, 10) < 8)) things.Add(Spot.Standing(Built.Stall, null, x + side * at, z + row * Math.Min(4200, b - 3600), row > 0 ? 0 : 180, 2600, 1400, things.Count + _number));
                }
                for (int i = 0; i < 9; i++) // lamps in its corners, and where it is wide also between them
                {
                    int px = x + (i % 3 - 1) * (a - 1300), pz = z + (i / 3 - 1) * (b - 1300);
                    if (i != 4 && (i % 2 == 0 || (i == 1 || i == 7 ? a : b) >= 9 * M) && Free(px, pz, 500) && !things.Exists(other => other.Is == Built.Post && Long(other.X - px, other.Z - pz) < 7 * M)) things.Add(Spot.Post(null, px, pz));
                }
            }
            foreach (Way one in Ways)
            {
                if (one.Square) continue;
                int side = 1, last = -9 * M;
                for (int at = 3 * M; one.Wide >= 4 * M && at < one.Long - 2 * M; at += 500)
                {
                    if (at - last < 13 * M || !Flat(one, at)) continue;
                    one.Place(at, out int x, out int z); Normal(one, Seg(one, at), side, out int ox, out int oz);
                    int px = x + ox * (one.Wide / 2 - 330) / M, pz = z + oz * (one.Wide / 2 - 330) / M;
                    if (!Free(px, pz, 500) || Off(px, pz, 0, out Way its, out _, out _) > -300 || its != one) continue;
                    things.Add(Spot.Post(null, px, pz)); last = at; side = -side;
                }
            }
            foreach (Edge wall in Walls) // to sit and to look over the roofs
                if (wall.Is == Closes.Low && wall.Falls)
                    for (int i = 14; i < wall.X.Count - 10; i += 50)
                    {
                        int px = wall.X[i] - wall.OutX[i] * 480 / M, pz = wall.Z[i] - wall.OutZ[i] * 480 / M;
                        if (wall.High[i - 4] == wall.High[i + 4] && Free(px, pz, 1400)) things.Add(Spot.Standing(Built.Bench, null, px, pz, Turned(-wall.OutX[i], -wall.OutZ[i]), 1700, 600));
                    }
            Things = new Spots(0, things.ToArray());
            for (int i = 0; i < _built.Count; i++)
            {
                Spot one = _built[i];
                int right = one.Door > 0 ? -one.Wide / 2 + 600 : one.Wide / 2 - 600;
                one.Beside(one.Door, one.Deep / 2 + 600, out int dx, out int dz);
                Off(dx, dz, 0, out Way way, out _, out _);
                if (way == null || way.Wide < 4 * M || Fronts[i] != Front.Home || Any(one.Number + 500, 100) > 45) continue;
                for (int k = 0; k < 1 + Any(one.Number + 600, 2); k++)
                {
                    one.Beside(right + (one.Door > 0 ? 1 : -1) * k * 720, one.Deep / 2 + 380, out int px, out int pz);
                    if (Free(px, pz, 450) && Off(px, pz, 0, out _, out _, out _) < -250) pots.Add(new Spot(px, pz, Any(one.Number + 700, 360), 100));
                }
            }
            Pots = new Spots(330, pots.ToArray());
            foreach (Way one in Ways)
            {
                if (one.Square || one.Wide > 4200) continue;
                bool arch = false; int last = -9 * M;
                for (int at = 4 * M; at < one.Long - 4 * M; at += 300)
                {
                    if (at - last < 9 * M || !Flat(one, at)) continue;
                    int k = Seg(one, at); one.Place(at, out int x, out int z); Normal(one, k, 1, out int ox, out int oz);
                    int out_ = one.Wide / 2 + 400; bool both = true;
                    for (int s = -1100; s <= 1100; s += 550)
                        both &= Housed(x + ox * out_ / M - oz * s / M, z + oz * out_ / M + ox * s / M) && Housed(x - ox * out_ / M - oz * s / M, z - oz * out_ / M + ox * s / M);
                    if (!both) continue;
                    bool now = !arch && one.Wide <= 3200 && at > one.Long * 2 / 5;
                    Over.Add(new Across(x, z, Turned(-oz, ox), one.Wide, one.Stands(at), Over.Count + _number, now));
                    arch |= now; last = at;
                }
            }
        }

        private static bool Flat(Way one, int at) { return Math.Abs(one.Stands(at - 700) - one.Stands(at + 700)) < 320; }
    }
}
