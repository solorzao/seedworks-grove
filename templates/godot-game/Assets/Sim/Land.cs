// Controls: C7 (static gate), C9 (determinism).
// A land that the rules can walk on and that _space.Land(...) draws, the very same one. A page to read and to change, in metres, and each part is laid
// over those before it. 0,0 is the middle, x goes to the right (east), z towards the one who looks (south), height 0 is the sea:
//
//   public static readonly Land Island = new Land(400, 7,          // so wide with its sea, and the number that its little bumps and bends come from
//       Land.Isle(0, 0, 300, 4),                                   // rises out of the sea, 300 from shore to shore and 4 high inside. Wider than all: no sea
//       Land.Hill(60, -70, 150, 28),                               // 150 from foot to foot, 28 higher than what is there
//       Land.Flat(-30, 88, 50, 2),                                 // even ground 2 high, for a village
//       Land.Bay(-30, 150, 90),                                    // the sea comes in, with a beach, also into the village. Land.Cliff(...): the same, and the land falls into it
//       Land.Path(3, -30, 88, 0, 40, 60, -70));                    // 3 wide, from place to place in soft bends; it evens out what it crosses. Last
//   public static readonly Spots Wood = Island.Strew(5, 300, -80, -40, 120);     // about 300 trees around -80,-40. The same list stops the walker and is drawn
//
// The rules ask in thousandths of a metre: Island.Height(X, Z), and Island.Walk(ref X, ref Z, dx, dz, Wood, Houses) goes that step, or slides along.
// Island.Way(X, Z, toX, toZ, 2500, 75, out int dx, out int dz, Wood, Houses) is the next step to a place, round all of that; then hand it to Walk.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public sealed class Land
    {
        public const int M = 1000, Deepest = -9 * M;
        private const int One = 1024, Wade = 500, TooSteep = 85; // so deep one still walks, so many metres up on a hundred

        public sealed class Part
        {
            internal string Kind; internal int X, Z, Wide, High; internal int[] Along;
        }

        public static Part Isle(int x, int z, int wide, int high = 4) { return Made("isle", x, z, wide, high); }
        public static Part Hill(int x, int z, int wide, int high) { return Made("hill", x, z, wide, high); }
        public static Part Bay(int x, int z, int wide) { return Made("bay", x, z, wide, 0); }
        public static Part Cliff(int x, int z, int wide) { return Made("cliff", x, z, wide, 0); }
        public static Part Flat(int x, int z, int wide, int high) { return Made("flat", x, z, wide, high); }
        public static Part Path(int wide, params int[] along) { return new Part { Kind = "path", Wide = wide * M, Along = along }; }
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
            Cell = Math.Max(2, (wide + 255) / 256) * M;
            Cells = wide * M / Cell; Wide = Cells * Cell; _side = Cells + 1; _number = number;
            _high = new int[_side * _side]; _calm = new int[_high.Length]; _path = new int[_high.Length];
            Array.Fill(_high, Deepest); Array.Fill(_path, 99 * M);
            foreach (Part part in parts) if (part.Kind == "path") Pave(part); else Lay(part);
            for (int j = 0, n = 0; j < _side; j++)
                for (int i = 0; i < _side; i++, n++)
                {
                    int x = At(i), z = At(j), much = Math.Min(Math.Abs(_high[n]) + 200, 4 * M) * (One - _calm[n]) / One;
                    _high[n] += much * (Rough(x, z, 23 * M, 1) * 2 + Rough(x, z, 9 * M, 2)) / (12 * M);
                }
        }

        /// <summary>How high the ground is, in thousandths of a metre. Below 0 is water.</summary>
        public int Height(int x, int z)
        {
            long gx = (long)x + Wide / 2, gz = (long)z + Wide / 2;
            if (gx < 0 || gz < 0 || gx >= Wide || gz >= Wide) return Deepest;
            int n = (int)(gz / Cell) * _side + (int)(gx / Cell);
            long fx = gx % Cell, fz = gz % Cell, a = _high[n], d = _high[n + _side + 1];
            long beside = fx > fz ? _high[n + 1] : _high[n + _side];
            return (int)(a + (fx > fz ? (beside - a) * fx + (d - beside) * fz : (beside - a) * fz + (d - beside) * fx) / Cell);
        }

        /// <summary>How many metres it goes up on a hundred: 0 is even, 100 is half a right angle.</summary>
        public int Steep(int x, int z) { return (int)Root(Steep2(x, z)); }

        private long Steep2(int x, int z)
        {
            long a = Height(x + M, z) - Height(x - M, z), b = Height(x, z + M) - Height(x, z - M);
            return (a * a + b * b) / 400; // both over two metres, on a hundred
        }

        public bool Dry(int x, int z) { return Height(x, z) > 0; }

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
                if (Height(px, pz) < low * M || Steep(px, pz) > 60 || FromPath(px, pz) < 600 + thick) continue;
                if (thick > 0 && Near(_calm, px, pz) > One / 2 && FromPath(px, pz) > 8 * M) continue; // what was made even is for something else
                bool free = true;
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

        // ---- the way to a place ----

        private const int Grain = M / 2, Room = 70, Goals = 32, Lengths = 22; // how fine the net is, the room left beside it, what is kept, and the longest thread
        private static readonly int[] Right = { 1, 0, -1, 0, 1, -1, -1, 1 }, Down = { 0, 1, 0, -1, 1, 1, -1, -1 };
        private readonly List<Net> _nets = new List<Net>();

        /// <summary>The next step on foot to a place, to hand to Walk: straight or slantwise, as somebody with four keys goes. 0, 0 when x, z is within so far of it
        /// (500 at least). It goes round what stands there, on a path where that is not much longer, and is false when nobody can get there. Ask in every tick: the way to
        /// a place is reckoned once and kept, for 32 places at a time. So let it be a place, and not somebody who walks about.</summary>
        public bool Way(int x, int z, int toX, int toZ, int within, int step, out int dx, out int dz, params Spots[] standing)
        {
            dx = dz = 0;
            within = Math.Max(Grain, within);
            long ax = toX - x, az = toZ - z;
            if (ax * ax + az * az <= (long)within * within) return true;
            lock (_nets)
            {
                Net net = _nets.Find(one => one.Is(standing));
                if (net == null)
                {
                    if (_nets.Count == 8) _nets.Clear();
                    _nets.Add(net = new Net(this, standing));
                }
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
            public readonly int Side;
            private readonly byte[] _free; // 0: nobody has looked yet
            private readonly ushort[] _between; // the same for its eight threads: a bit when one is free, and one 8 higher when it is not
            private readonly Dictionary<(int, int, int), Goal> _goals = new Dictionary<(int, int, int), Goal>();
            private long _asked;

            public Net(Land land, Spots[] standing)
            {
                Land = land; Standing = (Spots[])standing.Clone(); Side = land.Wide / Grain + 1;
                _free = new byte[Side * Side]; _between = new ushort[_free.Length];
            }

            public bool Is(Spots[] standing)
            {
                if (standing.Length != Standing.Length) return false;
                for (int i = 0; i < standing.Length; i++) if (standing[i] != Standing[i]) return false;
                return true;
            }

            public int At(int i) { return i * Grain - Land.Wide / 2; }
            public int Of(int at) { return Math.Clamp((at + Land.Wide / 2 + Grain / 2) / Grain, 0, Side - 1); }

            public bool Free(int i, int j)
            {
                if (i < 0 || j < 0 || i >= Side || j >= Side) return false;
                int n = j * Side + i, x = At(i), z = At(j);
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
                    if (Land.Amiss(At(i) + Right[way] * Grain * part / 6, At(j) + Down[way] * Grain * part / 6, false, Standing) > 0) _between[n] |= (ushort)shut;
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
            private int _at, _left; // all nearer than _at is settled; so many points wait

            public Goal(Net net, int x, int z, int within)
            {
                _net = net; _x = x; _z = z; _within = within;
                _far = new int[net.Side * net.Side];
                _way = new byte[_far.Length];
                Array.Fill(_far, int.MaxValue);
                for (int k = 0; k < Lengths; k++) _open[k] = new List<int>();
                long near = Math.Max(Grain * 3 / 4, within - 120); // she comes to rest a little beside the point
                for (int j = net.Of(z - within); j <= net.Of(z + within); j++)
                    for (int i = net.Of(x - within); i <= net.Of(x + within); i++)
                    {
                        long dx = net.At(i) - x, dz = net.At(j) - z;
                        if (dx * dx + dz * dz <= near * near && net.Free(i, j)) Open(j * net.Side + i, 0);
                    }
            }

            private void Open(int n, int far) { _far[n] = far; _open[far % Lengths].Add(n); _left++; }

            /// <summary>From a point to the one beside it: on a path a third less.</summary>
            private int Thread(int i, int j, int way) { return (_net.Land.FromPath(_net.At(i), _net.At(j)) <= 0 ? 2 : 3) * (way < 4 ? 5 : 7); }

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
                        int a = i + Right[way], b = j + Down[way], far = _at + Thread(i, j, way), to = b * _net.Side + a;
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
                while (_left > 0 && !Settled(_net.Of(x), _net.Of(z))) More();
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
                    if (_left == 0 || least <= (_at - Lengths) * 100L) return best; // what is not settled yet is farther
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
                int i = _net.Of(x), j = _net.Of(z), slack = step * 55 / 100 + 1;
                way = -1; far = long.MaxValue;
                for (int b = Math.Max(0, j - 1); b <= Math.Min(_net.Side - 1, j + 1); b++)
                    for (int a = Math.Max(0, i - 1); a <= Math.Min(_net.Side - 1, i + 1); a++)
                    {
                        int n = b * _net.Side + a, ox = x - _net.At(a), oz = z - _net.At(b), its = _way[n];
                        if (_far[n] >= _at || _far[n] == 0) continue; // nobody is there and has not arrived
                        int along = ox * Right[its] + oz * Down[its], beside = Math.Abs(ox * Down[its] - oz * Right[its]), whole = Grain;
                        if (its > 3) { along = along * 71 / 100; beside = beside * 71 / 100; whole = Grain * 141 / 100; }
                        long left = _far[n] * 100L - along * (_far[n] - _far[n + Down[its] * _net.Side + Right[its]]) * 100L / whole;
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

        private void Pave(Part p)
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
            int[] high = new int[steps.Count], even = new int[steps.Count];
            for (int i = 0; i < high.Length; i++) high[i] = Height(steps[i].X, steps[i].Z);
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
            int margin = p.Wide + 4 * M, all = p.Wide / 2 + margin;
            Dictionary<int, (long From, int High)> near = new Dictionary<int, (long, int)>();
            for (int s = 0; s < steps.Count; s++)
                for (int j = Math.Max(0, (steps[s].Z - all + Wide / 2) / Cell); j <= Math.Min(Cells, (steps[s].Z + all + Wide / 2) / Cell); j++)
                    for (int i = Math.Max(0, (steps[s].X - all + Wide / 2) / Cell); i <= Math.Min(Cells, (steps[s].X + all + Wide / 2) / Cell); i++)
                    {
                        long dx = At(i) - steps[s].X, dz = At(j) - steps[s].Z, from = dx * dx + dz * dz;
                        int n = j * _side + i;
                        if (!near.TryGetValue(n, out (long From, int High) there) || from < there.From) near[n] = (from, high[s]);
                    }
            for (int n = 0; n < _high.Length; n++)
            {
                if (!near.TryGetValue(n, out (long From, int High) there)) continue;
                int beside = (int)Root(there.From) - p.Wide / 2, much = Soft(margin - Math.Max(0, beside - M), margin);
                _high[n] += (int)((long)(there.High - _high[n]) * much / One);
                _calm[n] = Math.Max(_calm[n], much);
                _path[n] = Math.Min(_path[n], beside);
            }
        }

        private bool Go(ref int x, ref int z, int dx, int dz, bool sails, Spots[] standing)
        {
            if (dx == 0 && dz == 0) return false;
            int now = Amiss(x, z, sails, standing);
            for (int turn = 0; turn <= 90; turn += 15)
                for (int side = 1; side >= (turn == 0 ? 1 : -1); side -= 2)
                {
                    long cos = Sin(90 + turn), sin = side * Sin(turn), slow = Math.Max(M / 4, cos); // the farther it turns away the slower it goes
                    int nx = x + (int)((dx * cos - dz * sin) / M * slow / M), nz = z + (int)((dx * sin + dz * cos) / M * slow / M);
                    int then = Amiss(nx, nz, sails, standing);
                    if (then > 0 && then >= now) continue; // who stands where nobody can may come out
                    x = nx; z = nz;
                    return true;
                }
            return false;
        }

        /// <summary>0 where one can be, else how far from it.</summary>
        private int Amiss(int x, int z, bool sails, Spots[] standing)
        {
            int high = Height(x, z), much = sails ? Math.Max(0, high + 700) : Math.Max(0, -Wade - high);
            if (!sails && high > 300) much = Math.Max(much, (int)Math.Max(0, Steep2(x, z) - TooSteep * TooSteep));
            foreach (Spots all in standing) if (all.Thick > 0) much = Math.Max(much, -all.Gap(x, z, 0));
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

    /// <summary>One of many: where it stands in thousandths of a metre, which way it looks in degrees, how large it is in hundredths.</summary>
    public readonly struct Spot
    {
        public readonly int X, Z, Turn, Size;
        public Spot(int x, int z, int turn = 0, int size = 100) { X = x; Z = z; Turn = turn; Size = size; }
    }

    /// <summary>Many of one thing, made once and never changed: new Spots(4000, new Spot(12000, 5000, 90), ...) for houses, each 4 metres around its middle.</summary>
    public sealed class Spots
    {
        private const int Square = 8 * Land.M;
        public readonly Spot[] All;
        public readonly int Thick;
        private readonly Dictionary<(int, int), List<int>> _near = new Dictionary<(int, int), List<int>>();

        public Spots(int thick, params Spot[] all)
        {
            All = all; Thick = thick;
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
            int i = Nearest(x, z, within + Thick + 300, out int from);
            return i < 0 ? within + 1 : from - Thick * Math.Min(100, All[i].Size) / 100 - 300; // 300: half of somebody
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
