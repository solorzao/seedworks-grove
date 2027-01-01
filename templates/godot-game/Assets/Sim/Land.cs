// Controls: C7 (static gate), C9 (determinism).
// A land that the rules can walk on and that _space.Land(...) draws, the very same one. A page to read and to change, in metres, and each part is laid
// over those before it. 0,0 is the middle, x goes to the right (east), z towards the one who looks (south), height 0 is the sea:
//
//   public static readonly Land Island = new Land(400, 7,          // so wide with its sea, and the number that its little bumps and bends come from
//       Land.Isle(0, 0, 300, 4),                                   // rises out of the sea, 300 from shore to shore and 4 high inside. Wider than all: no sea, and it goes on in hills
//       Land.Hill(60, -70, 150, 28),                               // 150 from foot to foot, 28 higher than what is there
//       Land.Flat(-30, 88, 50, 2),                                 // even ground 2 high, for a village
//       Land.Bay(-30, 150, 90),                                    // the sea comes in, with a beach, also into the village. Land.Cliff(...): the same, and the land falls into it
//       Land.Path(3, -30, 88, 0, 40, 60, -70));                    // 3 wide, from place to place in soft bends; it evens out what it crosses. Last
//   public static readonly Spots Wood = Island.Strew(5, 300, -80, -40, 120);     // about 300 trees around -80,-40. The same list stops the walker and is drawn
//   public static readonly Spots Village = new Spots(0,            // what is built: here as large as it is solid, and _space.Build(Isle.Village) draws the same
//       Spot.House("Hanne", -8500, 22000, 25, 3),                  // whose, where, its front to the one who looks (0) or to the right (90), and which house it is
//       Spot.Bench("the bench", 4000, 18000), Spot.Post("the lamp", 1500, 20000));
//   public static readonly Spots Lights = Island.Beside(3, 3, 0, 0, 120, 20, Wood, Village);     // 3 places off the path to find something at, 20 apart
//
// Rivers, lakes, fords, bridges and fields in even rows are parts of the same page: Valley.cs shows them. A town with streets and squares too: Streets.cs.
// The rules ask in thousandths of a metre: Island.Height(X, Z), and Island.Walk(ref X, ref Z, dx, dz, Wood, Village) goes that step, or slides along.
// Village.Before("Hanne", out x, out z) is in front of her door, and Village.By(X, Z) says at whose door somebody stands.
// Island.Way(X, Z, toX, toZ, 2500, 75, out int dx, out int dz, Wood, Houses) is the next step to a place, round all of that; then hand it to Walk.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public sealed partial class Land
    {
        public const int M = 1000, Deepest = -9 * M;
        private const int One = 1024, Wade = 500, TooSteep = 85; // so deep one still walks, so many metres up on a hundred

        public sealed class Part
        {
            internal string Kind; internal int X, Z, Wide, High; internal int[] Along;
            internal Action<Land> Digs = null; // a part of another file, such as Land.Rail
        }

        public static Part Isle(int x, int z, int wide, int high = 4) { return Made("isle", x, z, wide, high); } // in metres, from shore to shore
        public static Part Hill(int x, int z, int wide, int high) { return Made("hill", x, z, wide, high); } // from foot to foot, and so much higher
        public static Part Bay(int x, int z, int wide) { return Made("bay", x, z, wide, 0); } // the sea comes in, with a beach
        public static Part Cliff(int x, int z, int wide) { return Made("cliff", x, z, wide, 0); } // the same, and the land falls into it
        public static Part Flat(int x, int z, int wide, int high) { return Made("flat", x, z, wide, high); } // even ground, so high above the sea
        public static Part Path(int wide, params int[] along) { return new Part { Kind = "path", Wide = wide * M, Along = along }; } // x, z, x, z
        private static Part Made(string kind, int x, int z, int wide, int high)
        {
            return new Part { Kind = kind, X = x * M, Z = z * M, Wide = wide * M, High = high * M };
        }

        /// <summary>For the view: the land is Cells by Cells squares, each so wide, and each of two flat triangles.</summary>
        public readonly int Cells, Cell, Wide;
        private readonly int _number, _side;
        private readonly int[] _high, _calm, _path; // for each corner: how high, how even it was made, how far beside a path

        public Land(int wide, int number, params Part[] parts)
        {
            int fine = Array.Exists(parts, part => part.Digs != null) ? 512 : 256; // what runs on a dam needs a land with more corners
            Cell = Math.Max(2, (wide + fine - 1) / fine) * M;
            Cells = wide * M / Cell; Wide = Cells * Cell; _side = Cells + 1; _number = number;
            _high = new int[_side * _side]; _calm = new int[_high.Length]; _path = new int[_high.Length];
            Array.Fill(_high, Deepest); Array.Fill(_path, 99 * M);
            bool wet = Array.Exists(parts, part => Turn(part) == 1 || Turn(part) == 2);
            if (wet) { _water = new int[_high.Length]; _bank = new int[_high.Length]; Array.Fill(_water, Deepest); Array.Fill(_bank, 99 * M); }
            for (int turn = 0; turn < (wet ? 5 : 1); turn++) // the water into the land, and the paths over the water
                foreach (Part part in parts) if (!wet || Turn(part) == turn) Make(part);
            for (int j = 0, n = 0; j < _side; j++)
                for (int i = 0; i < _side; i++, n++)
                {
                    int x = At(i), z = At(j), much = Math.Min(Math.Abs(_high[n]) + 200, 4 * M) * (One - _calm[n]) / One;
                    _high[n] += much * (Rough(x, z, 23 * M, 1) * 2 + Rough(x, z, 9 * M, 2)) / (12 * M);
                }
            foreach (Streets town in Towns) Beds(town); // a path that leads to it has moved the ground again
        }

        private void Make(Part part)
        {
            if (part.Digs != null) part.Digs(this); else if (part.Kind == "path") Pave(part); else if (part.Kind == "lake") Fill(part); else if (part.Kind == "river") Dig(part); else if (part.Kind == "ford") Shallow(part); else Lay(part);
        }

        /// <summary>How high one stands there, in thousandths of a metre: on the ground, a street or a bridge. Below 0 is the sea; over a river ask Dry or Water, too.</summary>
        public int Height(int x, int z) { return OnStreet(x, z, out int paved) ? paved : OnBridge(x, z, out int high, out _) ? high : Bed(x, z); }

        /// <summary>The ground itself, also below a bridge and below the water.</summary>
        public int Bed(int x, int z) { return On(_high, x, z); }

        private int On(int[] map, int x, int z)
        {
            long gx = (long)x + Wide / 2, gz = (long)z + Wide / 2;
            if (gx < 0 || gz < 0 || gx >= Wide || gz >= Wide) return Deepest;
            int n = (int)(gz / Cell) * _side + (int)(gx / Cell);
            long fx = gx % Cell, fz = gz % Cell, a = map[n], d = map[n + _side + 1];
            long beside = fx > fz ? map[n + 1] : map[n + _side];
            return (int)(a + (fx > fz ? (beside - a) * fx + (d - beside) * fz : (beside - a) * fz + (d - beside) * fx) / Cell);
        }

        /// <summary>How many metres it goes up on a hundred: 0 is even, 100 is half a right angle.</summary>
        public int Steep(int x, int z) { return (int)Root(Steep2(x, z)); }

        private long Steep2(int x, int z)
        {
            long a = Bed(x + M, z) - Bed(x - M, z), b = Bed(x, z + M) - Bed(x, z - M);
            return (a * a + b * b) / 400; // both over two metres, on a hundred
        }

        public bool Dry(int x, int z) { return Height(x, z) > Water(x, z); } // is it land there, and no water?

        /// <summary>How far beside the edge of a path: 0 and less is on it. 99 metres is far from any.</summary>
        public int FromPath(int x, int z) { return Near(_path, x, z); }

        /// <summary>One step on foot. Where it is too steep, too deep or something stands there it slides along. False when there is no way on.</summary>
        public bool Walk(ref int x, ref int z, int dx, int dz, params Spots[] standing) { return Go(ref x, ref z, dx, dz, false, standing); }

        /// <summary>The same for a boat, which stays on the water.</summary>
        public bool Sail(ref int x, ref int z, int dx, int dz, params Spots[] standing) { return Go(ref x, ref z, dx, dz, true, standing); }

        /// <summary>A step in a direction: 0 goes away from the one who looks (north), 90 to the right. _space.Follow takes the same number.</summary>
        public static void Ahead(int degrees, int step, out int dx, out int dz) { dx = step * Sin(degrees) / M; dz = -step * Sin(degrees + 90) / M; }

        /// <summary>In thousandths, in whole numbers, so that it is the same everywhere.</summary>
        public static int Sin(int degrees)
        {
            int d = (degrees % 360 + 360) % 360, half = d % 180, up = half * (180 - half);
            return (d < 180 ? 4 : -4) * M * up / (40500 - up);
        }

        /// <summary>Spots for many of one thing around there, by a number: not on a path, not in the water, not where it is steep, none too near another,
        /// in groves and not in rows. apart and low (how high above the sea they begin) are in metres; thick is how far one is kept off, in thousandths, and
        /// 0 is for what one walks through, such as grass. not: what has to stay free, such as the houses.</summary>
        public Spots Strew(int number, int many, int x, int z, int wide, int apart = 3, int thick = 400, int low = 1, params Spots[] not)
        {
            Rng rng = new Rng(number * 7919 + _number);
            List<Spot> all = new List<Spot>();
            Dictionary<(int, int), Spot> taken = new Dictionary<(int, int), Spot>(); // never two in one of these small squares
            int half = wide * M / 2, near = apart * M, small = Math.Max(1, near * 7 / 10);
            for (int i = 0; i < many * 30 && all.Count < many; i++)
            {
                int dx = rng.NextRange(-half, half), dz = rng.NextRange(-half, half), turn = rng.NextInt(360), size = rng.NextRange(70, 130);
                int px = x * M + dx, pz = z * M + dz;
                long from = Root((long)dx * dx + (long)dz * dz);
                if (from > half || Rough(px, pz, 17 * M, number) < from * 1000 / half - 900) continue; // thinner towards the edge
                if (Height(px, pz) < low * M || Damp(px, pz) || Steep(px, pz) > 60 || FromPath(px, pz) < 600 + thick) continue;
                if (thick > 0 && Near(_calm, px, pz) > One / 2 && FromPath(px, pz) > 8 * M) continue; // what was made even is for something else
                bool free = !Towns.Exists(town => town.Near(px, pz));
                foreach (Spots other in not) free &= other.Gap(px, pz, 5 * M) > M + thick;
                int cx = (px + Wide) / small, cz = (pz + Wide) / small;
                for (int b = -2; apart > 0 && b <= 2; b++)
                    for (int a = -2; a <= 2; a++)
                        if (taken.TryGetValue((cx + a, cz + b), out Spot there)) free &= (long)(there.X - px) * (there.X - px) + (long)(there.Z - pz) * (there.Z - pz) >= (long)near * near;
                if (!free) continue;
                all.Add(taken[(cx, cz)] = new Spot(px, pz, turn, size));
            }
            return new Spots(thick, all.ToArray());
        }

        /// <summary>So many places to find something at, such as a light or a chest: off the path (5 to 16 metres), seen from it and reached on foot straight from there, on even
        /// ground, so many metres apart. standing: the wood, the houses. Their Turn looks back to the path, as Put and Build take it. Each is 600 thick, for the walker.</summary>
        public Spots Beside(int number, int many, int x, int z, int wide, int apart, params Spots[] standing)
        {
            const int From = 5 * M, To = 16 * M;
            Rng rng = new Rng(number * 7919 + _number);
            List<Spot> all = new List<Spot>(), path = new List<Spot>();
            for (int j = 0; j < _side; j++)
                for (int i = 0; i < _side; i++)
                    if (PathAt(i, j) <= 0) path.Add(new Spot(At(i), At(j)));
            for (int i = 0; i < 4000 && all.Count < many; i++)
            {
                int px = x * M + rng.NextRange(-wide * M / 2, wide * M / 2), pz = z * M + rng.NextRange(-wide * M / 2, wide * M / 2);
                if (Height(px, pz) < M || Damp(px, pz) || Steep(px, pz) > 25 || all.Exists(one => one.Far(px, pz) < apart * M)) continue;
                if (Array.Exists(standing, other => other.Gap(px, pz, 3 * M) < 2 * M)) continue; // room to stand beside it
                Spot? best = null;
                foreach (Spot from in path)
                {
                    int far = from.Far(px, pz);
                    if (far < From) { best = null; break; }
                    if (far <= To && (best == null || far < best.Value.Far(px, pz)) && Sees(from.X, from.Z, px, pz, far, standing)) best = from;
                }
                if (best is Spot seen) all.Add(new Spot(px, pz, Towards(seen.X - px, seen.Z - pz)));
            }
            if (all.Count < many) throw new InvalidOperationException("only " + all.Count + " of " + many + " places are to be found beside the paths around "
                + x + ", " + z + ": a wider circle, less far apart, or a thinner wood");
            return new Spots(600, all.ToArray());
        }

        /// <summary>Can one walk straight from here to there, and see at once what lies there?</summary>
        private bool Sees(int x, int z, int px, int pz, int far, Spots[] standing)
        {
            long eye = Height(x, z) + 1300, there = Height(px, pz) + 1000;
            for (int at = M; at < far; at += M)
            {
                int ax = x + (int)((long)(px - x) * at / far), az = z + (int)((long)(pz - z) * at / far);
                if (Height(ax, az) > eye + (there - eye) * at / far || Amiss(ax, az, false, standing) > 0) return false;
            }
            return true;
        }

        /// <summary>How high somebody stands there: on the stone before this house's door, or on the ground where that is higher, before a house that looks uphill.</summary>
        public int Stands(Spot home, int x, int z) { return home.OnStep(x, z) ? Math.Max(Height(x, z), Height(home.X, home.Z) + 250) : Height(x, z); }

        /// <summary>The Turn of a house whose front looks there.</summary>
        private static int Towards(long dx, long dz)
        {
            int best = 0;
            for (int turn = 5; turn < 360; turn += 5)
                if (dx * Sin(turn) + dz * Sin(turn + 90) > dx * Sin(best) + dz * Sin(best + 90)) best = turn;
            return best;
        }

        // ---- the way to a place ----

        private const int Reach = 500 * M, Room = 70, Goals = 32, Lengths = 22; // the room left beside the net, what is kept, and the longest thread
        /// <summary>How fine the net is. Between the furniture of a room one passes where there is less than a metre: a Chamber has a finer one.</summary>
        internal int Grain = M / 2;
        private static readonly int[] Right = { 1, 0, -1, 0, 1, -1, -1, 1 }, Down = { 0, 1, 0, -1, 1, 1, -1, -1 };
        private readonly List<Net> _nets = new List<Net>();

        /// <summary>The next step on foot to a place, to hand to Walk: straight or slantwise, as somebody with four keys goes. 0, 0 when x, z is within so far of it
        /// (500 at least). It goes round what stands there, on a path where that is not much longer, and is false when nobody can get there. Ask in every tick: the way to
        /// a place is reckoned once and kept, for 32 places at a time. So let it be a place, and not somebody who walks about.</summary>
        public bool Way(int x, int z, int toX, int toZ, int within, int step, out int dx, out int dz, params Spots[] standing)
        {
            dx = dz = 0;
            within = Math.Max(M / 2, within);
            long ax = toX - x, az = toZ - z;
            if (ax * ax + az * az <= (long)within * within) return true;
            lock (_nets)
            {
                int half = Wide, left = -Wide / 2, top = left; // on a wide land only what is around the place, as far as somebody asks from
                for (int near = Reach / 2; near < Wide / 2 && half == Wide; near *= 2)
                    if (Math.Max(Math.Abs(ax), Math.Abs(az)) < near - 120 * M)
                    {
                        half = near;
                        left = Math.Clamp(toX / (100 * M) * 100 * M - near, -Wide / 2, Wide / 2 - 2 * near); // one net for all places near each other
                        top = Math.Clamp(toZ / (100 * M) * 100 * M - near, -Wide / 2, Wide / 2 - 2 * near);
                    }
                int side = (half == Wide ? Wide : 2 * half) / Grain + 1;
                Net net = _nets.Find(one => one.Is(standing) && one.Left == left && one.Top == top && one.Side == side);
                if (net != null) _nets.Remove(net);
                else if (_nets.Count == 8) _nets.RemoveAt(0); // only the one that nobody has asked for longest
                _nets.Add(net ??= new Net(this, standing, left, top, side));
                int way = net.To(toX, toZ, within).Next(x, z, Math.Max(1, step));
                if (way >= 0) (dx, dz) = Along(way, step);
                return way >= 0;
            }
        }

        private static (int, int) Along(int way, int step)
        {
            if (way > 3) step = step * 71 / 100;
            return (Right[way] * step, Down[way] * step);
        }

        /// <summary>Points over the whole land, half a metre apart, and which of them one can stand at.</summary>
        private sealed class Net
        {
            public readonly Land Land;
            public readonly Spots[] Standing;
            public readonly int Left, Top, Side, Grain;
            private readonly byte[] _free; // 0: nobody has looked yet
            private readonly ushort[] _between; // the same for its eight threads: a bit when one is free, and one 8 higher when it is not
            private readonly Dictionary<(int, int, int), Goal> _goals = new Dictionary<(int, int, int), Goal>();
            private long _asked;

            public Net(Land land, Spots[] standing, int left, int top, int side)
            {
                Land = land; Standing = (Spots[])standing.Clone(); Left = left; Top = top; Side = side; Grain = land.Grain;
                _free = new byte[Side * Side]; _between = new ushort[_free.Length];
            }

            public bool Is(Spots[] standing)
            {
                if (standing.Length != Standing.Length) return false;
                for (int i = 0; i < standing.Length; i++) if (standing[i] != Standing[i]) return false;
                return true;
            }

            public int X(int i) { return i * Grain + Left; }
            public int Z(int j) { return j * Grain + Top; }
            public int OfX(int x) { return Math.Clamp((x - Left + Grain / 2) / Grain, 0, Side - 1); }
            public int OfZ(int z) { return Math.Clamp((z - Top + Grain / 2) / Grain, 0, Side - 1); }

            public bool Free(int i, int j)
            {
                if (i < 0 || j < 0 || i >= Side || j >= Side) return false;
                int n = j * Side + i, x = X(i), z = Z(j);
                if (_free[n] == 0)
                    _free[n] = (byte)(Land.Amiss(x, z, false, Standing) == 0 && Land.Amiss(x - Room, z - Room, false, Standing) == 0 && Land.Amiss(x + Room, z + Room, false, Standing) == 0
                        && Land.Amiss(x + Room, z - Room, false, Standing) == 0 && Land.Amiss(x - Room, z + Room, false, Standing) == 0 ? 1 : 2);
                return _free[n] == 1;
            }

            /// <summary>Is there nothing thin between two free points, such as the edge of a bank?</summary>
            public bool Between(int i, int j, int way)
            {
                int n = j * Side + i, free = 1 << way, shut = free << 8;
                for (int part = 1; part < 6 && (_between[n] & (free | shut)) == 0; part++)
                    if (Land.Amiss(X(i) + Right[way] * Grain * part / 6, Z(j) + Down[way] * Grain * part / 6, false, Standing) > 0) _between[n] |= (ushort)shut;
                if ((_between[n] & shut) == 0) _between[n] |= (ushort)free;
                return (_between[n] & free) != 0;
            }

            public Goal To(int x, int z, int within)
            {
                if (!_goals.TryGetValue((x, z, within), out Goal goal))
                {
                    if (_goals.Count == Goals) // only the one that nobody has asked for longest: the others are on their way
                    {
                        (int, int, int) oldest = default; long least = long.MaxValue;
                        foreach (KeyValuePair<(int, int, int), Goal> one in _goals) if (one.Value.Asked < least) { least = one.Value.Asked; oldest = one.Key; }
                        _goals.Remove(oldest);
                    }
                    _goals[(x, z, within)] = goal = new Goal(this, x, z, within);
                }
                goal.Asked = ++_asked;
                return goal;
            }
        }

        /// <summary>How far it is to one place from each point of the net, reckoned outwards from there and no farther than somebody has asked. What it answers
        /// does not hang on who asked before, or a game that is played again would go another way.</summary>
        private sealed class Goal
        {
            public long Asked; // when, counted in questions
            private readonly Net _net;
            private readonly int[] _far;
            private readonly byte[] _way; // which of the eight directions leads on from there
            private readonly List<int>[] _open = new List<int>[Lengths];
            private readonly int _x, _z, _within;
            private readonly int _grain, _each; // _each: what one of _far counts beside metres, so that a finer net compares as the wide one does
            private int _at, _left; // all nearer than _at is settled; so many points wait

            public Goal(Net net, int x, int z, int within)
            {
                _net = net; _x = x; _z = z; _within = within; _grain = net.Grain; _each = _grain / 5;
                _far = new int[net.Side * net.Side];
                _way = new byte[_far.Length];
                Array.Fill(_far, int.MaxValue);
                for (int k = 0; k < Lengths; k++) _open[k] = new List<int>();
                long near = Math.Max(_grain * 3 / 4, within - 120); // she comes to rest a little beside the point
                for (int j = net.OfZ(z - within); j <= net.OfZ(z + within); j++)
                    for (int i = net.OfX(x - within); i <= net.OfX(x + within); i++)
                    {
                        long dx = net.X(i) - x, dz = net.Z(j) - z;
                        if (dx * dx + dz * dz <= near * near && net.Free(i, j)) Open(j * net.Side + i, 0);
                    }
            }

            private void Open(int n, int far) { _far[n] = far; _open[far % Lengths].Add(n); _left++; }

            /// <summary>From a point to the one beside it: on a path a third less.</summary>
            private int Stretch(int i, int j, int way) { return (_net.Land.FromPath(_net.X(i), _net.Z(j)) <= 0 ? 2 : 3) * (way < 4 ? 5 : 7); }

            private void Settle()
            {
                List<int> now = _open[_at % Lengths];
                foreach (int n in now)
                {
                    _left--;
                    if (_far[n] != _at) continue; // a shorter way was found meanwhile
                    int i = n % _net.Side, j = n / _net.Side;
                    for (int way = 0; way < 8; way++)
                    {
                        int a = i + Right[way], b = j + Down[way], far = _at + Stretch(i, j, way), to = b * _net.Side + a;
                        if (!_net.Free(a, b) || far >= _far[to] || way > 3 && !(_net.Free(a, j) && _net.Free(i, b)) || !_net.Between(i, j, way)) continue;
                        Open(to, far);
                        _way[to] = (byte)(way ^ 2); // back
                    }
                }
                now.Clear();
                _at++;
            }

            /// <summary>Which of the eight directions leads on, or -1.</summary>
            public int Next(int x, int z, int step)
            {
                while (_left > 0 && !Settled(_net.OfX(x), _net.OfZ(z))) More();
                if (OnNet(x, z, step, out int on, out _) && Goes(ref x, ref z, on, step, false)) return on;
                while (true) // beside it: the best of eight straight lines that lead back onto it
                {
                    long least = long.MaxValue; int best = -1;
                    for (int way = 0; way < 8; way++)
                    {
                        int px = x, pz = z;
                        for (int gone = step; gone < 2 * M + step && Goes(ref px, ref pz, way, step, true); gone += step)
                        {
                            long dx = _x - px, dz = _z - pz, far = 0;
                            if (dx * dx + dz * dz > (long)_within * _within && !OnNet(px, pz, step, out _, out far) || far + gone * 3 >= least) continue;
                            least = far + gone * 3; best = way;
                        }
                    }
                    if (_left == 0 || least <= (_at - Lengths) * (long)_each) return best; // what is not settled yet is farther
                    More();
                }
            }

            private void More() { for (int k = 0; k < 100 && _left > 0; k++) Settle(); }

            private bool Settled(int i, int j)
            {
                for (int b = j - 1; b <= j + 1; b++) for (int a = i - 1; a <= i + 1; a++) if (_net.Free(a, b) && _far[b * _net.Side + a] >= _at) return false;
                return true;
            }

            /// <summary>One step straight on, and not along something.</summary>
            private bool Goes(ref int x, ref int z, int way, int step, bool comesOut)
            {
                (int dx, int dz) = Along(way, step);
                int then = _net.Land.Amiss(x + dx, z + dz, false, _net.Standing);
                if (then > 0 && !(comesOut && then < _net.Land.Amiss(x, z, false, _net.Standing))) return false;
                x += dx; z += dz;
                return true;
            }

            /// <summary>Is somebody there on a thread of the net, which way does it lead, and how far is it from there?</summary>
            private bool OnNet(int x, int z, int step, out int way, out long far)
            {
                int i = _net.OfX(x), j = _net.OfZ(z), slack = step * 55 / 100 + 1;
                way = -1; far = long.MaxValue;
                for (int b = Math.Max(0, j - 1); b <= Math.Min(_net.Side - 1, j + 1); b++)
                    for (int a = Math.Max(0, i - 1); a <= Math.Min(_net.Side - 1, i + 1); a++)
                    {
                        int n = b * _net.Side + a, ox = x - _net.X(a), oz = z - _net.Z(b), its = _way[n];
                        if (_far[n] >= _at || _far[n] == 0) continue; // nobody is there and has not arrived
                        int along = ox * Right[its] + oz * Down[its], beside = Math.Abs(ox * Down[its] - oz * Right[its]), whole = _grain;
                        if (its > 3) { along = along * 71 / 100; beside = beside * 71 / 100; whole = _grain * 141 / 100; }
                        long left = _far[n] * (long)_each - along * (_far[n] - _far[n + Down[its] * _net.Side + Right[its]]) * (long)_each / whole;
                        if (beside > slack || along < -slack || along > whole - slack || left >= far) continue;
                        far = left; way = its;
                    }
                return way >= 0;
            }
        }

        // ---- how it is made ----

        private int At(int i) { return i * Cell - Wide / 2; }
        public int Corner(int i, int j) { return _high[j * _side + i]; }
        public int PathAt(int i, int j) { return _path[j * _side + i]; }

        private int Near(int[] map, int x, int z)
        {
            int i = Math.Clamp((x + Wide / 2 + Cell / 2) / Cell, 0, Cells), j = Math.Clamp((z + Wide / 2 + Cell / 2) / Cell, 0, Cells);
            return map[j * _side + i];
        }

        private void Lay(Part p)
        {
            int half = p.Wide / 2, far = half * 6 / 5 + 65 * M; // it reaches no farther
            for (int j = 0, n = 0; j < _side; j++)
                for (int i = 0; i < _side; i++, n++)
                {
                    int x = At(i), z = At(j);
                    long dx = x - p.X, dz = z - p.Z;
                    if (Math.Max(Math.Abs(dx), Math.Abs(dz)) > far) continue;
                    long from = Root(dx * dx + dz * dz);
                    if (p.Kind != "flat") from += (long)Rough(x, z, half * 2 / 3 + M, 3) * half / (6 * M) + Rough(x, z, 13 * M, 4) * 2; // no shore is a circle
                    long inside = half - from, h = _high[n];
                    if (p.Kind == "isle") h = Math.Max(h, inside < 0 ? Math.Max(Deepest, inside / 7) : p.High * inside / (inside + 7L * p.High + 1));
                    else if (p.Kind == "hill") h += (long)p.High * Soft(inside, half) / One;
                    else if (p.Kind == "flat")
                    {
                        int much = Soft(inside + 12 * M, 12 * M);
                        h += (p.High - h) * much / One;
                        _calm[n] = Math.Max(_calm[n], much);
                    }
                    else
                    {
                        long beach = p.Kind == "bay" ? 14 * M : 0; // flat at first, and steep behind that
                        long most = inside > 0 ? Math.Max(-5 * M, -inside / (beach > 0 ? 7 : 1)) : -inside < beach ? -inside / 10 : beach / 10 + (-inside - beach) * 2;
                        h = Math.Min(h, most);
                    }
                    _high[n] = (int)h;
                }
        }

        /// <summary>The way through its places in soft bends, a step about each metre.</summary>
        private List<(int X, int Z)> Bends(Part p)
        {
            List<(int X, int Z)> line = new List<(int, int)>();
            for (int i = 0; i + 1 < p.Along.Length; i += 2) line.Add((p.Along[i] * M, p.Along[i + 1] * M));
            for (int round = 0; round < 3; round++) // each corner is cut off three times: a soft bend
            {
                List<(int X, int Z)> next = new List<(int, int)> { line[0] };
                for (int i = 0; i + 1 < line.Count; i++)
                {
                    next.Add(((line[i].X * 3 + line[i + 1].X) / 4, (line[i].Z * 3 + line[i + 1].Z) / 4));
                    next.Add(((line[i].X + line[i + 1].X * 3) / 4, (line[i].Z + line[i + 1].Z * 3) / 4));
                }
                next.Add(line[line.Count - 1]);
                line = next;
            }
            List<(int X, int Z)> steps = new List<(int, int)>();
            for (int i = 0; i + 1 < line.Count; i++)
            {
                long dx = line[i + 1].X - line[i].X, dz = line[i + 1].Z - line[i].Z;
                int many = (int)(Root(dx * dx + dz * dz) / M) + 1;
                for (int k = 0; k < many; k++)
                {
                    int bend = Rough(line[i].X + (int)(dx * k / many), line[i].Z + (int)(dz * k / many), 15 * M, 5); // nobody walks as straight as a ruler
                    steps.Add((line[i].X + (int)(dx * k / many) + bend, line[i].Z + (int)(dz * k / many) + bend));
                }
            }
            return steps;
        }

        private void Pave(Part p)
        {
            List<(int X, int Z)> steps = Bends(p);
            int[] high = new int[steps.Count], even = new int[steps.Count];
            for (int i = 0; i < high.Length; i++) high[i] = Bed(steps[i].X, steps[i].Z);
            bool[] bridge = Crosses(steps, high);
            for (int round = 0; round < 3; round++)
            {
                for (int i = 0; i < high.Length; i++)
                {
                    int reach = Math.Min(7, Math.Min(i, high.Length - 1 - i)); long sum = 0;
                    for (int k = -reach; k <= reach; k++) sum += high[i + k];
                    even[i] = (int)(sum / (2 * reach + 1));
                }
                Array.Copy(even, high, high.Length);
            }
            Cross(p.Wide, steps, high, bridge);
            int margin = p.Wide + 4 * M, all = p.Wide / 2 + margin;
            Dictionary<int, (long From, int High, bool Free)> near = new Dictionary<int, (long, int, bool)>(); // Free: below a bridge
            for (int s = 0; s < steps.Count; s++)
                for (int j = Math.Max(0, (steps[s].Z - all + Wide / 2) / Cell); j <= Math.Min(Cells, (steps[s].Z + all + Wide / 2) / Cell); j++)
                    for (int i = Math.Max(0, (steps[s].X - all + Wide / 2) / Cell); i <= Math.Min(Cells, (steps[s].X + all + Wide / 2) / Cell); i++)
                    {
                        long dx = At(i) - steps[s].X, dz = At(j) - steps[s].Z, from = dx * dx + dz * dz;
                        int n = j * _side + i;
                        if (!near.TryGetValue(n, out (long From, int High, bool) there) || from < there.From) near[n] = (from, high[s] - (bridge[s] ? 100 : 0), bridge[s] && Bed(steps[s].X, steps[s].Z) < Water(steps[s].X, steps[s].Z));
                    }
            for (int n = 0; n < _high.Length; n++)
            {
                if (!near.TryGetValue(n, out (long From, int High, bool Free) there)) continue;
                int beside = (int)Root(there.From) - p.Wide / 2, much = Soft(margin - Math.Max(0, beside - M), margin);
                int held = _water != null && _bank[n] > 0 && _bank[n] <= Edge ? Math.Min(_high[n], _water[n] + Math.Min(300, _bank[n] * 4 / 10)) : int.MinValue; // no path cuts the bank of the water
                if (!there.Free && !Stream(n, there.High)) _high[n] = Math.Max(held, _high[n] + (int)((long)(there.High - _high[n]) * much / One));
                _calm[n] = Math.Max(_calm[n], much);
                _path[n] = Math.Min(_path[n], beside);
            }
        }

        private bool Go(ref int x, ref int z, int dx, int dz, bool sails, Spots[] standing)
        {
            if (dx == 0 && dz == 0) return false;
            int now = Amiss(x, z, sails, standing);
            if (Wall(x + dx, z + dz, standing) is Spot wall)
            {
                wall.Along(x, z, ref dx, ref dz);
                int then = Amiss(x + dx, z + dz, sails, standing);
                if (then == 0 || then < now) { x += dx; z += dz; return true; }
                if (Wall(x + dx, z + dz, standing) != null) return false; // a corner between two walls
            }
            for (int turn = 0; turn < 90; turn += 15)
                for (int side = 1; side >= (turn == 0 ? 1 : -1); side -= 2)
                    if (Turned(ref x, ref z, dx, dz, side * turn, now, sails, standing)) return true;
            // Straight against something: along it to the side where a way on is nearer, and to neither when there is none within three metres. Else it trembles to and fro
            long step = Math.Max(1, Root((long)dx * dx + (long)dz * dz));
            bool[] open = { true, true };
            for (int far = 150; far <= 3 * M; far += 150)
                for (int side = 1; side >= -1; side -= 2)
                {
                    int n = side > 0 ? 0 : 1, px = x - (int)(dz * side * far / step), pz = z + (int)(dx * side * far / step);
                    if (!open[n]) continue;
                    int there = Amiss(px, pz, sails, standing);
                    open[n] = there == 0 || there < now;
                    for (int turn = 75; open[n] && turn > 0; turn -= 30)
                        if (Turned(ref px, ref pz, dx, dz, side * turn, there, sails, standing)) return Turned(ref x, ref z, dx, dz, side * 90, now, sails, standing);
                }
            return false;
        }

        /// <summary>One step so many degrees beside where it wants to go, if one can be there.</summary>
        private bool Turned(ref int x, ref int z, int dx, int dz, int turn, int now, bool sails, Spots[] standing)
        {
            long cos = Sin(90 + turn), sin = Sin(turn), slow = Math.Max(M / 4, cos); // the farther it turns away the slower it goes
            int nx = x + (int)((dx * cos - dz * sin) / M * slow / M), nz = z + (int)((dx * sin + dz * cos) / M * slow / M);
            int then = Amiss(nx, nz, sails, standing);
            if (then > 0 && then >= now) return false; // who stands where nobody can may come out
            x = nx; z = nz;
            return true;
        }

        /// <summary>What is built and in whose wall somebody there would be.</summary>
        private static Spot? Wall(int x, int z, Spots[] standing)
        {
            foreach (Spots all in standing)
                if (all.Built) foreach (Spot one in all.All) if (one.Is != Game.Sim.Built.Any && one.Off(x, z, 0) < 300) return one;
            return null;
        }

        /// <summary>0 where one can be, else how far from it.</summary>
        private int Amiss(int x, int z, bool sails, Spots[] standing)
        {
            int over = Bed(x, z) - Water(x, z), much = sails ? Math.Max(0, over + 700) : Math.Max(0, -Wade - over);
            if (!sails && OnBridge(x, z, out _, out int rail)) much = rail;
            else if (!sails && over > 300) much = Math.Max(much, (int)Math.Max(0, Steep2(x, z) - TooSteep * TooSteep));
            int end = Math.Max(Math.Abs(x), Math.Abs(z)) - Wide / 2 + 2 * M, last = Wide / 2 - 1; // nobody walks over the end, and no boat leaves it but by the sea
            if (end > 0 && (!sails || Bed(Math.Clamp(x, -last, last), Math.Clamp(z, -last, last)) > -700)) much = Math.Max(much, end);
            foreach (Streets town in Towns) { bool paved = false; int by = sails ? 0 : town.Stops(x, z, out paved); much = paved ? by : Math.Max(much, by); }
            foreach (Spots all in standing) if (all.Solid) much = Math.Max(much, -all.Gap(x, z, 0));
            return much;
        }

        /// <summary>From 0 (at = 0 and less) softly to 1024 (at = all and more).</summary>
        private static int Soft(long at, long all)
        {
            long t = Math.Clamp(at * One / Math.Max(1, all), 0, One);
            return (int)(t * t * (3 * One - 2 * t) / One / One);
        }

        /// <summary>Soft bumps between -1000 and 1000, so wide.</summary>
        private int Rough(int x, int z, int wide, int layer)
        {
            long gx = (long)x + 4096L * wide, gz = (long)z + 4096L * wide;
            int i = (int)(gx / wide), j = (int)(gz / wide), a = Soft(gx % wide, wide), b = Soft(gz % wide, wide);
            int above = Chance(i, j, layer) * (One - a) + Chance(i + 1, j, layer) * a, below = Chance(i, j + 1, layer) * (One - a) + Chance(i + 1, j + 1, layer) * a;
            return (int)(((long)above * (One - b) + (long)below * b) / One / One) - M;
        }

        private int Chance(int i, int j, int layer)
        {
            unchecked
            {
                uint h = (uint)i * 374761393u + (uint)j * 668265263u + (uint)(_number * 31 + layer) * 2246822519u;
                h = (h ^ (h >> 13)) * 1274126177u;
                return (int)((h ^ (h >> 16)) % 2001u);
            }
        }

        internal static long Root(long of)
        {
            long root = 0;
            for (long bit = 1L << (of < 1L << 34 ? 16 : 30); bit > 0; bit >>= 1) if ((root + bit) * (root + bit) <= of) root += bit;
            return root;
        }
    }

    /// <summary>What the view builds by itself: _space.Build(Isle.Village). Any is everything else. From Wall on it is what a Chamber has (Chamber.cs).</summary>
    public enum Built { Any, House, Post, Bench, Boat, Stall, Well, Wall, Door, Window, Picture, Clock, TallClock, Stove, Shelf, Workbench, Chest, Bed, Stairs, Table, Chair, Counter, Barrel, Sacks, Plant, Carpet, Lamp, Hatch, Roof }

    /// <summary>One of many: where it stands in thousandths of a metre, which way it looks in degrees, how large it is in hundredths. Or one thing that is
    /// built, with a name, as wide and deep as it is, in thousandths too: then Turn 0 looks to the one who looks (south) and 90 to the right.</summary>
    public readonly struct Spot
    {
        public readonly int X, Z, Turn, Size, Wide, Deep, Number, Floors, Door; // Door: so far beside the middle of the front
        public readonly string Name;
        public readonly Built Is;
        public Spot(int x, int z, int turn = 0, int size = 100) : this(Built.Any, null, x, z, turn, 0, 0, 0, 0, 0, size) { }

        internal Spot(Built one, string name, int x, int z, int turn, int wide, int deep, int number = 0, int floors = 0, int door = 0, int size = 100)
        {
            Is = one; Name = name; X = x; Z = z; Turn = turn; Wide = wide; Deep = deep; Number = number; Floors = floors; Door = door; Size = size;
        }

        /// <summary>The number is which house it is: say more only when it has to be so.</summary>
        public static Spot House(string name, int x, int z, int turn = 0, int number = 1, int wide = 0, int floors = 0)
        {
            int n = Math.Abs(number);
            if (wide <= 0) wide = 3600 + n * 7 % 19 * 100;
            return new Spot(Built.House, name, x, z, turn, wide, 3400 + n * 5 % 11 * 100, number, floors > 0 ? floors : 1 + n / 2 % 2, (n * 37 % 51 - 25) * (wide - 1600) / 100);
        }
        public static Spot Post(string name, int x, int z) { return new Spot(Built.Post, name, x, z, 0, 340, 340); }
        public static Spot Bench(string name, int x, int z, int turn = 0) { return new Spot(Built.Bench, name, x, z, turn, 1700, 600); }
        /// <summary>One that lies there. Its bow looks to the right at 0.</summary>
        public static Spot Boat(string name, int x, int z, int turn = 0) { return new Spot(Built.Boat, name, x, z, turn, 4200, 1600); }

        /// <summary>A stall with an awning, its open side to the one who looks at 0. And a fountain.</summary>
        public static Spot Stall(string name, int x, int z, int turn = 0, int number = 1) { return new Spot(Built.Stall, name, x, z, turn, 2600, 1400, number); }
        public static Spot Well(string name, int x, int z, int number = 1) { return new Spot(Built.Well, name, x, z, 0, 3600, 3600, number); }
        internal static Spot Standing(Built one, string name, int x, int z, int turn, int wide, int deep, int number = 0, int floors = 0, int door = 0) { return new Spot(one, name, x, z, turn, wide, deep, number, floors, door); }

        internal int Far(int x, int z) { long dx = X - x, dz = Z - z; return (int)Land.Root(dx * dx + dz * dz); }

        /// <summary>A place seen from it: so far to its right, as one looks at its front, and so far before its middle.</summary>
        public void Beside(int right, int before, out int x, out int z)
        {
            long cos = Land.Sin(Turn + 90), sin = Land.Sin(Turn);
            x = X + (int)((right * cos + before * sin) / Land.M); z = Z + (int)((before * cos - right * sin) / Land.M);
        }

        /// <summary>How far it is from there to its wall; less than 0 is inside.</summary>
        internal int Off(int x, int z, int thick)
        {
            if (Is == Built.Any) return Far(x, z) - thick * Math.Min(100, Size) / 100;
            Seen(x - X, z - Z, out long right, out long before);
            return Box(Math.Abs(right) - Wide / 2, Math.Abs(before) - Deep / 2);
        }

        /// <summary>For the view: how far it is from there to its wall.</summary>
        public int From(int x, int z) { return Off(x, z, 0); }

        /// <summary>Is there the stone before its door? One steps on it, and the view lifts who stands there.</summary>
        public bool OnStep(int x, int z)
        {
            if (Is != Built.House) return false;
            Seen(x - X, z - Z, out long right, out long before);
            return Math.Abs(right - Door) < 650 && Math.Abs(before - Deep / 2) < 650;
        }

        private void Seen(long dx, long dz, out long right, out long before)
        {
            long cos = Land.Sin(Turn + 90), sin = Land.Sin(Turn);
            right = (dx * cos - dz * sin) / Land.M; before = (dx * sin + dz * cos) / Land.M;
        }

        /// <summary>What is left of a step into its wall: the part along it, and never less than a quarter, so that one comes round it in the end.</summary>
        internal void Along(int x, int z, ref int dx, ref int dz)
        {
            Seen(x - X, z - Z, out long right, out long before); Seen(dx, dz, out long toRight, out long toFront);
            long least = Land.Root(toRight * toRight + toFront * toFront) / 4, off = Math.Abs(right) - Wide / 2, ahead = Math.Abs(before) - Deep / 2; // the way out of the wall
            if (off <= 0 || ahead <= 0) { if (off > ahead) { off = 1; ahead = 0; } else { off = 0; ahead = 1; } }
            off *= right < 0 ? -1000 : 1000; ahead *= before < 0 ? -1000 : 1000;
            long all = Math.Max(1, Land.Root(off * off + ahead * ahead)), along = (ahead * toRight - off * toFront) / all;
            if (along == 0) along = ahead * right - off * before < 0 ? -1 : 1;
            along = along < 0 ? Math.Min(along, -least) : Math.Max(along, least);
            toRight = (ahead * along + off * 2) / all; toFront = (ahead * 2 - off * along) / all; // and by 2 away from it
            long cos = Land.Sin(Turn + 90), sin = Land.Sin(Turn);
            dx = (int)((toRight * cos + toFront * sin) / Land.M); dz = (int)((toFront * cos - toRight * sin) / Land.M);
        }

        private static int Box(long a, long b) { return (int)(a <= 0 || b <= 0 ? Math.Max(a, b) : Land.Root(a * a + b * b)); }
    }

    /// <summary>Many things, made once and never changed: new Spots(700, new Spot(12000, 5000), ...) for rocks, each 0.7 metres around its middle. What is built
    /// (Spot.House and its kin) has its own size, and a name that the rules can ask for.</summary>
    public sealed class Spots
    {
        private const int Square = 8 * Land.M;
        public readonly Spot[] All;
        public readonly int Thick;
        internal bool Solid { get { return Thick > 0 || Built; } }
        public int Every { get; internal set; } // in even rows, one each so far: then the view leans each with the slope
        private readonly Dictionary<(int, int), List<int>> _near = new Dictionary<(int, int), List<int>>();
        internal readonly bool Built;

        public Spots(int thick, params Spot[] all)
        {
            All = all; Thick = thick; Built = Array.Exists(all, one => one.Is != Game.Sim.Built.Any);
            for (int i = 0; i < all.Length; i++)
            {
                (int, int) square = (Of(all[i].X), Of(all[i].Z));
                if (!_near.TryGetValue(square, out List<int> there)) _near[square] = there = new List<int>();
                there.Add(i);
            }
        }

        /// <summary>How much room is left between somebody there and the nearest of them, as far as it is near; less than 0 when they are one in the other.</summary>
        public int Gap(int x, int z, int within = 2 * Land.M)
        {
            if (Built) // never many
            {
                int least = within + 1;
                foreach (Spot one in All)
                    if (Math.Max(Math.Abs(one.X - x), Math.Abs(one.Z - z)) < within + Thick + one.Wide + one.Deep + 1000) least = Math.Min(least, one.Off(x, z, Thick) - 300);
                return least;
            }
            int i = Nearest(x, z, within + Thick + 300, out int from);
            return i < 0 ? within + 1 : from - Thick * Math.Min(100, All[i].Size) / 100 - 300; // 300: half of somebody
        }

        public Spot Named(string name)
        {
            foreach (Spot one in All) if (one.Name == name) return one;
            throw new ArgumentException("nothing here is called " + name + ", only " + string.Join(", ", Array.ConvertAll(All, one => one.Name)));
        }

        /// <summary>In front of somebody's door, of a bench, a lamp: where one stands to knock or to talk.</summary>
        public void Before(string name, out int x, out int z) { Before(Named(name), out x, out z); }
        private static void Before(Spot one, out int x, out int z) { one.Beside(one.Door, one.Deep / 2 + 1100, out x, out z); }

        /// <summary>Before which of them somebody stands, or null.</summary>
        public string By(int x, int z, int within = 1500)
        {
            string found = null;
            foreach (Spot one in All)
            {
                if (one.Name == null) continue;
                Before(one, out int ax, out int az);
                int far = new Spot(ax, az).Far(x, z);
                if (far < within) { within = far; found = one.Name; }
            }
            return found;
        }

        /// <summary>Which of them is the nearest within so far, or -1: for what can be taken, or opened.</summary>
        public int Nearest(int x, int z, int within, out int from)
        {
            int best = -1; long least = (long)within * within;
            for (int b = Of(z - within); b <= Of(z + within); b++)
                for (int a = Of(x - within); a <= Of(x + within); a++)
                {
                    if (!_near.TryGetValue((a, b), out List<int> there)) continue;
                    foreach (int i in there)
                    {
                        long dx = All[i].X - x, dz = All[i].Z - z, far = dx * dx + dz * dz;
                        if (far < least) { least = far; best = i; }
                    }
                }
            from = (int)Land.Root(least);
            return best;
        }

        private static int Of(int at) { return (at + 4096 * Square) / Square; }
    }
}
