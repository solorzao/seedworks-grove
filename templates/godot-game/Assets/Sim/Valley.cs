// Controls: C7 (static gate), C9 (determinism).
// What a land of Land.cs has besides: rivers, lakes, fords, bridges, and fields in rows. More parts for the same page, in metres, in any order, for the water
// is always laid into the finished land and the paths over the water:
//
//       Land.Lake(-60, -80, 50, 22),                               // 50 from shore to shore, and its water stands 22 high
//       Land.River(8, -60, -80, -20, 0, 30, 150),                  // 8 wide at least, from place to place in soft bends. It only ever falls, digs itself in where the
//                                                                  // land is higher, and ends in the sea, in a lake, in a river before it or over the edge of the land
//       Land.Ford(-20, 0),                                         // there one wades through. Where a Path crosses deep water there is a bridge by itself
//   public static readonly Spots Vines = Valley.Rows(40, 20, 60, 30, Land.Downhill, 2000, 1000, 300);     // a field 60 wide and 30 long around 40, 20: its rows
//                                                                  // run down the slope, 2000 apart, one plant each 1000, and 300 thick is a wall to the walker
//
// Water(X, Z) is how high the water stands there, Dry(X, Z) whether one is above it. Walk wades through a ford and slides along a deep bank; Sail goes below bridges.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public sealed partial class Land
    {
        public const int Downhill = 9999;
        private readonly int[] _water, _bank; // for each corner: how high a river or a lake stands there, and how far beside it that is. Null when there is none
        private readonly List<Course> _courses = new List<Course>(), _bridges = new List<Course>(), _lakes = new List<Course>();

        /// <summary>For the view: the middle of a river from its spring on, or of a bridge, a place about each metre, and how high the water or the planks are there.</summary>
        public sealed class Course
        {
            public readonly int Wide; // for a river without its banks
            public readonly int[] X, Z, High;
            public readonly bool[] Still; // in the sea, a lake or another river
            internal readonly int Left, Right, Top, Foot;

            internal Course(int wide, List<(int X, int Z)> line, int[] high, bool[] still = null)
            {
                Wide = wide; High = high; Still = still; X = new int[high.Length]; Z = new int[high.Length];
                Left = Top = int.MaxValue; Right = Foot = int.MinValue;
                for (int i = 0; i < X.Length; i++)
                {
                    (X[i], Z[i]) = line[i];
                    Left = Math.Min(Left, X[i] - wide); Right = Math.Max(Right, X[i] + wide); Top = Math.Min(Top, Z[i] - wide); Foot = Math.Max(Foot, Z[i] + wide);
                }
            }
        }

        public IReadOnlyList<Course> Rivers { get { return _courses; } }
        public IReadOnlyList<Course> Lakes { get { return _lakes; } } // each only its middle
        public IReadOnlyList<Course> Bridges { get { return _bridges; } }

        public static Part River(int wide, params int[] along) { return new Part { Kind = "river", Wide = wide * M, Along = along }; } // x, z, x, z
        public static Part Lake(int x, int z, int wide, int high) { return Made("lake", x, z, wide, high); }
        public static Part Ford(int x, int z, int wide = 6) { return Made("ford", x, z, wide, 0); }

        private static int Turn(Part part) { return part.Kind == "lake" ? 1 : part.Kind == "river" ? 2 : part.Kind == "ford" || part.Digs != null ? 3 : part.Kind == "path" ? 4 : 0; }

        /// <summary>How high the water stands there: a river, a lake, and 0 everywhere else, as the sea.</summary>
        public int Water(int x, int z) { return _water == null ? 0 : Math.Max(0, On(_water, x, z)); }

        /// <summary>For the view: how high the water stands at a corner, or far below the ground.</summary>
        public int WaterAt(int i, int j) { return _water == null ? Deepest : _water[j * _side + i]; }

        /// <summary>How far beside a river or a lake: 0 and less is in it. 99 metres is far from any.</summary>
        public int FromWater(int x, int z) { return _water == null ? 99 * M : Near(_bank, x, z); }

        private bool Damp(int x, int z) { return _water != null && Bed(x, z) - Water(x, z) < 300; }

        /// <summary>Many of one thing in even rows, such as vines, corn, tulips or apple trees: a field so wide across its rows and so long with them, in metres. turn: where the
        /// rows run, as Ahead takes it, or Land.Downhill. So far apart and one each so far, in thousandths; thick as for Strew. Free are paths, water, what is steep, and not.</summary>
        public Spots Rows(int x, int z, int wide, int along, int turn, int apart, int every, int thick = 0, params Spots[] not)
        {
            if (turn == Downhill) turn = Falls(x * M, z * M, Math.Min(wide, along) * M / 3);
            Rng rng = new Rng(x * 31 + z * 17 + _number);
            List<Spot> all = new List<Spot>();
            Spot middle = new Spot(x * M, z * M, 180 - turn);
            int rows = wide * M / apart, many = along * M / every;
            for (int row = 0; row <= rows; row++)
                for (int n = 0; n <= many; n++)
                {
                    int size = rng.NextRange(90, 110);
                    middle.Beside(row * apart - rows * apart / 2, n * every - many * every / 2, out int px, out int pz);
                    if (Height(px, pz) < M || Damp(px, pz) || FromWater(px, pz) < 3 * M || Steep(px, pz) > 75 || FromPath(px, pz) < 900 + thick) continue;
                    if (Math.Max(Math.Abs(px), Math.Abs(pz)) > Wide / 2 - 2 * Cell) continue;
                    if (Array.TrueForAll(not, other => other.Gap(px, pz, 5 * M) > M + thick)) all.Add(new Spot(px, pz, middle.Turn, size));
                }
            return new Spots(thick, all.ToArray()) { Every = every };
        }

        /// <summary>The direction in which it goes down the most.</summary>
        private int Falls(int x, int z, int far)
        {
            int best = 0, most = int.MinValue;
            for (int turn = 0; turn < 360; turn += 5)
            {
                Ahead(turn, far, out int dx, out int dz);
                int falls = Height(x - dx, z - dz) - Height(x + dx, z + dz);
                if (falls > most) { most = falls; best = turn; }
            }
            return best;
        }

        // ---- how the water comes into the land ----

        private int Edge { get { return Cell * 3 / 2; } } // so far beside its bank the water is still known, for what lies between two corners

        /// <summary>The ground beside water of that height: a bed below it, a bank that holds it, and a slope where the land is higher.</summary>
        private void Shore(int n, long beside, int level, long deep, bool open)
        {
            long h = _high[n], more = Math.Max(0, beside - 6 * M);
            if (beside <= 0) h = open ? Math.Min(h, level - deep) : Math.Clamp(h, level - deep * 2, level - deep);
            else if (!open) h = Math.Clamp(h, level + Math.Min(300, beside * 4 / 10) - more * 4 / 10, level + Math.Min(beside * 6 / 10, 300 + Math.Min(beside, 6 * M) * 35 / 100) + more);
            if (!open && beside > 0 && _bank[n] <= Edge && _water[n] > level) h = Math.Max(h, _water[n] + Math.Min(300, _bank[n] * 4 / 10)); // the bank of a lake above it stays
            _high[n] = (int)h;
            if (beside < _bank[n] && beside <= Edge) _water[n] = level;
            _bank[n] = (int)Math.Min(_bank[n], beside);
            _calm[n] = Math.Max(_calm[n], Soft(Edge + 6 * M - beside, 6 * M));
        }

        private void Fill(Part p)
        {
            int half = p.Wide / 2, far = half * 6 / 5 + 65 * M;
            _lakes.Add(new Course(p.Wide, new List<(int X, int Z)> { (p.X, p.Z) }, new[] { p.High }));
            for (int j = 0, n = 0; j < _side; j++)
                for (int i = 0; i < _side; i++, n++)
                {
                    int x = At(i), z = At(j);
                    long dx = x - p.X, dz = z - p.Z;
                    if (Math.Max(Math.Abs(dx), Math.Abs(dz)) > far) continue;
                    long from = Root(dx * dx + dz * dz) + (long)Rough(x, z, half * 2 / 3 + M, 3) * half / (5 * M) + Rough(x, z, 13 * M, 4) * 2, inside = half - Cell * 3 / 4 - from;
                    Shore(n, -inside, p.High, Math.Min(6 * M, Math.Min(inside * 4 / 10, M + inside / 6)), false);
                }
        }

        private void Dig(Part p)
        {
            List<(int X, int Z)> line = Bends(p);
            int many = line.Count, half = Math.Max(p.Wide / 2, Cell * 215 / 100), deep = Math.Clamp(p.Wide / 3, 1600, 3000);
            int[] most = new int[many], high = new int[many];
            int Ground(int x, int z) { int last = Wide / 2 - 1; return Bed(Math.Clamp(x, -last, last), Math.Clamp(z, -last, last)); } // outside it goes on as high as at the edge
            bool[] still = new bool[many], rim = new bool[many]; // rim: just behind a lake
            for (int i = 0; i < many; i++)
            {
                (int x, int z) = line[i];
                still[i] = Near(_bank, x, z) <= 0 || Ground(x, z) <= 0;
                if (still[i]) { most[i] = Water(x, z); continue; }
                (int X, int Z) a = line[Math.Max(0, i - 2)], b = line[Math.Min(many - 1, i + 2)];
                long dx = b.X - a.X, dz = b.Z - a.Z, far = Math.Max(1, Root(dx * dx + dz * dz));
                int lowest = Ground(x, z);
                for (int side = -1; side <= 1; side += 2) // it lies in the land, and not on it
                    lowest = Math.Min(lowest, Ground(x - (int)(dz * side * (half + 3 * M) / far), z + (int)(dx * side * (half + 3 * M) / far)));
                most[i] = Math.Max(0, lowest - 600);
            }
            for (int i = 1, left = 0; i < many; i++) // it leaves a lake as high as the lake is, so that the lake keeps its bank
            {
                left = still[i] ? 9 : left - 1;
                rim[i] = !still[i] && left > 0 && most[i - 1] > 0;
                if (rim[i]) most[i] = most[i - 1];
            }
            (int X, int Z) end = line[many - 1];
            if (!still[many - 1] && Math.Max(Math.Abs(end.X), Math.Abs(end.Z)) < Wide / 2 - 6 * Cell)
                throw new InvalidOperationException("the river ends on dry land at " + end.X / M + ", " + end.Z / M + ": let it go on into the sea, a lake, another river or over the edge of the land");
            for (int i = many - 1, least = 0; i >= 0; i--) // and never below the lake that it goes into
            {
                if (still[i]) { least = most[i]; continue; }
                if (most[i] < least - 6 * M)
                    throw new InvalidOperationException("the river would have to flow uphill after " + line[i].X / M + ", " + line[i].Z / M + ", up to " + least / M + " metres: another way for it, or its lake lower");
                most[i] = Math.Max(most[i], least);
            }
            for (int i = 0; i < many; i++) high[i] = i == 0 || most[i] < high[i - 1] ? most[i] : high[i - 1];
            for (int i = 0; i < many; i++)
                if (still[i] && high[i] < most[i])
                    throw new InvalidOperationException("the river would have to flow uphill at " + line[i].X / M + ", " + line[i].Z / M + ", up to " + most[i] / M + " metres: another way for it, or its lake lower");
            int[] soft = new int[many], from = new int[many];
            for (int i = 0; i < many; i++) from[i] = still[i] ? 0 : i == 0 ? 0 : from[i - 1] + 1;
            for (int i = many - 1, k = 0; i >= 0; i--) from[i] = Math.Min(from[i], k = still[i] ? 0 : i == many - 1 ? 0 : k + 1);
            for (int round = 0; round < 3; round++)
            {
                for (int i = 0; i < many; i++)
                {
                    int reach = Math.Min(14, from[i]); long sum = 0;
                    for (int k = -reach; k <= reach; k++) sum += high[i + k];
                    soft[i] = (int)(sum / (2 * reach + 1));
                }
                Array.Copy(soft, high, many);
            }
            for (int i = 0; i < many; i++) high[i] = Math.Min(high[i], Math.Min(most[i] + 500, i == 0 ? int.MaxValue : high[i - 1]));
            for (int i = many - 2; i >= 0; i--) // where it falls fast it digs deeper up to its lake: rapids, and no wall of water
            {
                int top = i;
                while (top >= 0 && !still[top] && !rim[top]) top--;
                if (top < i) high[i] = Math.Min(high[i], high[i + 1] + Math.Max(500, top < 0 ? 0 : (high[top] - high[i + 1]) / (i + 1 - top)));
            }

            int all = half + 50 * M;
            long[] near = new long[_high.Length]; int[] step = new int[_high.Length];
            Array.Fill(near, long.MaxValue);
            for (int s = 0; s < many; s++)
                for (int j = Math.Max(0, (line[s].Z - all + Wide / 2) / Cell); j <= Math.Min(Cells, (line[s].Z + all + Wide / 2) / Cell); j++)
                    for (int i = Math.Max(0, (line[s].X - all + Wide / 2) / Cell); i <= Math.Min(Cells, (line[s].X + all + Wide / 2) / Cell); i++)
                    {
                        long dx = At(i) - line[s].X, dz = At(j) - line[s].Z, far = dx * dx + dz * dz;
                        int n = j * _side + i;
                        if (far < near[n]) { near[n] = far; step[n] = s; }
                    }
            for (int n = 0; n < near.Length; n++)
            {
                if (near[n] == long.MaxValue) continue;
                long beside = Root(near[n]) - half;
                bool open = still[step[n]] || _bank[n] <= 0 || _high[n] < 0 && high[step[n]] < M; // what is water already needs no bank
                Shore(n, beside, high[step[n]], Math.Min(deep, Math.Min(-beside * 3 / 4, 400 - beside / 2)), open);
            }
            _courses.Add(new Course(2 * half, line, high, still));
        }

        private void Shallow(Part p)
        {
            long far = Math.Max(p.Wide / 2, Cell * 3 / 2), least = far + 15 * M;
            int x = p.X, z = p.Z;
            foreach (Course river in _courses) // it lies in the river that bends past there, from bank to bank
                for (int i = 0; i < river.X.Length; i++)
                {
                    long dx = river.X[i] - p.X, dz = river.Z[i] - p.Z, from = Root(dx * dx + dz * dz);
                    if (from >= least) continue;
                    least = from; x = river.X[i]; z = river.Z[i]; far = Math.Max(p.Wide / 2, river.Wide / 2 + Cell);
                }
            for (int n = 0; n < _high.Length; n++)
            {
                long dx = At(n % _side) - x, dz = At(n / _side) - z;
                if (_bank[n] <= 0 && dx * dx + dz * dz <= far * far) _high[n] = Math.Max(_high[n], _water[n] - 350);
            }
        }

        // ---- over the water ----

        /// <summary>Where a path needs a bridge. Between its ends the path takes no notice of the bed.</summary>
        private bool[] Crosses(List<(int X, int Z)> steps, int[] high)
        {
            bool[] over = new bool[high.Length];
            if (_water == null) return over;
            for (int i = 0; i < over.Length; i++) over[i] = FromWater(steps[i].X, steps[i].Z) <= Edge && Water(steps[i].X, steps[i].Z) - high[i] > Wade;
            for (int i = 0; i < over.Length; i++)
            {
                if (!over[i]) continue;
                int a = i, b = i;
                while (b + 1 < over.Length && over[b + 1]) b++;
                while (a > 0 && high[a] - Water(steps[a].X, steps[a].Z) < 250) over[--a] = true; // from dry ground to dry ground
                while (b < over.Length - 1 && high[b] - Water(steps[b].X, steps[b].Z) < 250) over[++b] = true;
                int from = high[a], to = high[b];
                for (int k = a + 1; k < b; k++) high[k] = from + (int)((long)(to - from) * (k - a) / (b - a));
                i = b;
            }
            return over;
        }

        private void Cross(int wide, List<(int X, int Z)> steps, int[] high, bool[] over)
        {
            if (_water == null) return;
            for (int i = 0; i < over.Length; i++)
            {
                int level = Water(steps[i].X, steps[i].Z);
                if (FromWater(steps[i].X, steps[i].Z) <= Edge) high[i] = over[i] ? high[i] : Bed(steps[i].X, steps[i].Z) < level ? Math.Min(high[i], level - 300) : Math.Max(high[i], level + 300);
            }
            for (int a = 0; a < over.Length; a++)
            {
                if (!over[a]) continue;
                int b = a, level = 0;
                while (b + 1 < over.Length && over[b + 1]) b++;
                for (int k = a; k <= b; k++) level = Math.Max(level, Water(steps[k].X, steps[k].Z));
                int planks = Math.Max(level + 1500, (high[a] + high[b]) / 2), many = b - a + 1;
                for (int k = 0; k < many; k++) high[a + k] = planks + 400 * (int)Soft(many / 2 - Math.Abs(k - many / 2), many / 2 + 1) / One; // it bows up a little
                for (int k = 1; a - k >= 0 && high[a - k] < planks - k * 250; k++) high[a - k] = planks - k * 250;
                for (int k = 1; b + k < over.Length && high[b + k] < planks - k * 250; k++) high[b + k] = planks - k * 250;
                for (int k = 1; a - k >= 0 && high[a - k] > planks + k * 250; k++) high[a - k] = planks + k * 250;
                for (int k = 1; b + k < over.Length && high[b + k] > planks + k * 250; k++) high[b + k] = planks + k * 250;
                int first = Math.Max(0, a - 4), last = Math.Min(over.Length - 1, b + 4); // it begins where the ground is no longer steep
                for (int k = first; k <= last; k++) over[k] = true;
                _bridges.Add(new Course(wide, steps.GetRange(first, last - first + 1), high[first..(last + 1)]));
                a = last;
            }
        }

        /// <summary>A corner in a stream stays as it is, unless a ford is there.</summary>
        private bool Stream(int n, int high) { return _water != null && _bank[n] <= 0 && high > _water[n] - 200; }

        /// <summary>Is there a bridge, how high are its planks, and how far is somebody there in its railing?</summary>
        private bool OnBridge(int x, int z, out int high, out int rail)
        {
            high = rail = 0;
            foreach (Course one in _bridges)
            {
                if (x < one.Left || x > one.Right || z < one.Top || z > one.Foot) continue;
                long least = long.MaxValue;
                for (int i = 0; i + 1 < one.X.Length; i++)
                {
                    long dx = one.X[i + 1] - one.X[i], dz = one.Z[i + 1] - one.Z[i], ax = x - one.X[i], az = z - one.Z[i], all = Math.Max(1, dx * dx + dz * dz), part = ax * dx + az * dz;
                    if (part < 0 && i == 0 || part > all && i + 2 == one.X.Length) continue;
                    part = Math.Clamp(part, 0, all);
                    long ox = ax - dx * part / all, oz = az - dz * part / all, far = ox * ox + oz * oz;
                    if (far < least) { least = far; high = one.High[i] + (int)((one.High[i + 1] - one.High[i]) * part / all); }
                }
                int half = one.Wide / 2, beside = least == long.MaxValue ? half + 301 : (int)Root(least);
                if (beside > half + 300) continue;
                if (high - Bed(x, z) < 400) { if (beside > half) continue; return true; }
                rail = beside < half - 250 ? 0 : Math.Min(beside - half + 250, half + 300 - beside) + 1;
                return true;
            }
            return false;
        }
    }
}
