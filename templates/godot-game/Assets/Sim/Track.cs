// Controls: C7 (static gate), C9 (determinism).
// A way along which something runs by itself: a train, a mine cart, a boat, a sledge, a car. A smooth curve through a few points, in metres, x and z as on a Land:
//
//   public static readonly Track Line = new Track(4, 40,           // its bed is 4 wide, and it goes up by never more than 40 on a thousand
//       Track.Stop("the harbour", -300, 180, 60),                  // a place with a name, where the way is level for 60: a platform. What one only wants to ask for: 0
//       Track.Via(-180, 150), Track.Via(-60, 40),                  // it only goes through here. 60 apart and more: the bends are as wide as the points are far
//       Track.Stop("the vineyard", 100, -20, 50));
//   public static readonly Land Valley = new Land(1000, 7, Land.Isle(...), Land.Hill(...), Land.Rail(Line));     // the land is made to fit: a dam, a cutting, and
//                                                                  // a bridge or a tunnel where the land is far below or above. After what it crosses, before a Path
//   Via(x, z, high), for all points or for none, is a way through the air that no land has made: a cable car, a ride through a dream
//
// Along the way the rules count in thousandths of a metre from its beginning: Line.Where("the vineyard"), Line.Long.
//   Track.Place there = Line.At(s);            X, Z, High (the top of the rail), Turn (as Land.Ahead takes it), Steep (up on a thousand)     Line.Is(s) == Runs.Tunnel
//   int s = Line.Near(X, Z, out int off);      the nearest place on it, and how far beside it, to the right more than 0
//   Spots posts = Line.Beside(20, 3, 0, Line.Long);     every 20 metres one, 3 to the right of the middle (-3: to the left), its front to the way, none where there is no ground
// What runs there is a Train: g.Train = new Train(Line, 16000); it is so long, and At is its front.
//   in each Tick: g.Train.Step(pull, brake);   both in thousandths of a metre per second, in each second. 600 pulls well up 40 on a thousand (10 for each, and a little more), 900 brakes hard. Uphill and downhill come by themselves
//   Line.Where("the vineyard") - (g.Train.At - 6000)     how far a door that is 6 metres behind the front still is from the middle of the platform
//   g.Train.Needs(900)                                   how far it still goes when it is braked like that from now on, uphill and downhill
//   Track.Place car = g.Train.Car(8000, 5000);           the carriage whose middle is 8 metres behind the front, on two axles 5 apart
//   car.Beside(right, ahead, out x, out z);              where somebody is who stands there in it. In the rules keep right and ahead: then they go along

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    /// <summary>What is under the way: even ground, a dam or a cutting; a bridge; a hill above it.</summary>
    public enum Runs { Ground, Bridge, Tunnel }

    public sealed class Track
    {
        private const int M = Land.M, Fine = 1024;

        public sealed class Point { internal string Name; internal int X, Z, Level; internal int? High; }

        /// <summary>It goes through here.</summary>
        public static Point Via(int x, int z, int? high = null) { return new Point { X = x * M, Z = z * M, High = high * M }; }
        /// <summary>The same with a name, and level for so many metres.</summary>
        public static Point Stop(string name, int x, int z, int level = 50, int? high = null) { return new Point { Name = name, X = x * M, Z = z * M, Level = level, High = high * M }; }

        /// <summary>Somewhere on the way. ToX, ToUp and ToZ lead a metre ahead.</summary>
        public readonly struct Place
        {
            public readonly int X, Z, High, Turn, Steep, ToX, ToUp, ToZ;
            internal Place(long x, long z, long high, long dx, long dz, long up)
            {
                long far = Math.Max(1, Land.Root((dx * dx + dz * dz) * 256)); // sixteenths
                X = (int)x; Z = (int)z; High = (int)high;
                ToX = (int)(dx * 16 * M / far); ToZ = (int)(dz * 16 * M / far); ToUp = Steep = (int)(up * 16 * M / far);
                Turn = Bearing(dx, -dz);
            }

            /// <summary>A place that goes along with it: so far to its right and so far ahead of its middle.</summary>
            public void Beside(int right, int ahead, out int x, out int z)
            {
                x = X + (int)(((long)ToX * ahead - (long)ToZ * right) / M); z = Z + (int)(((long)ToZ * ahead + (long)ToX * right) / M);
            }
        }

        /// <summary>How long it is, and how wide its bed.</summary>
        public readonly int Long, Wide;
        public readonly IReadOnlyList<string> Names;
        private readonly int _steep, _steps;
        private readonly int[] _x, _z, _high; // a metre apart
        private readonly Runs[] _runs;
        private readonly Point[] _points;
        private readonly int[] _where; // each point, in steps
        private bool _laid;

        /// <summary>So wide, and never steeper than so many up on a thousand.</summary>
        public Track(int wide, int steep, params Point[] points)
        {
            if (points.Length < 2) throw new ArgumentException("a way goes from one place to another: two points at least");
            Wide = wide * M; _steep = steep; _points = points; _where = new int[points.Length];
            _laid = points[0].High != null;
            foreach (Point p in points) if (p.High != null != _laid) throw new ArgumentException("either every point of a way has a height or none has: without it the land says how high it is");
            List<(int X, int Z, int High)> steps = Curve(points, _where);
            _steps = steps.Count; Long = (_steps - 1) * M;
            _x = new int[_steps]; _z = new int[_steps]; _high = new int[_steps]; _runs = new Runs[_steps];
            for (int i = 0; i < _steps; i++) (_x[i], _z[i], _high[i]) = steps[i];
            Even(_x, 5, 2); Even(_z, 5, 2); // a bend begins softly
            List<string> names = new List<string>();
            foreach (Point p in points) if (p.Name != null) names.Add(p.Name);
            Names = names;
        }

        /// <summary>How far along the way this place is.</summary>
        public int Where(string name)
        {
            for (int i = 0; i < _points.Length; i++) if (_points[i].Name == name) return _where[i] * M;
            throw new ArgumentException("nothing on the way is called " + name + ", only " + string.Join(", ", Names));
        }

        /// <summary>The place so far along the way. Before its beginning and after its end it goes straight on.</summary>
        public Place At(int s)
        {
            Ready();
            (long ax, long az, long ah) = On(s - M); (long bx, long bz, long bh) = On(s + M); (long x, long z, long h) = On(s);
            return new Place(x, z, h, bx - ax, bz - az, bh - ah);
        }

        /// <summary>Something that stands with two axles there, so far apart: its middle is between them, and it looks from one to the other.</summary>
        public Place Car(int s, int axles)
        {
            Ready();
            (long ax, long az, long ah) = On(s - axles / 2); (long bx, long bz, long bh) = On(s + axles / 2);
            return new Place((ax + bx) / 2, (az + bz) / 2, (ah + bh) / 2, bx - ax, bz - az, bh - ah);
        }

        /// <summary>What is under the way there: ground, a bridge, or a tunnel around it.</summary>
        public Runs Is(int s) { Ready(); return _runs[Math.Clamp((s + M / 2) / M, 0, _steps - 1)]; }

        /// <summary>The nearest place on the way, and how far beside it: more than 0 is to the right of it.</summary>
        public int Near(int x, int z, out int off)
        {
            long least = long.MaxValue; int best = 0;
            for (int i = 0; i < _steps; i++)
            {
                long dx = x - _x[i], dz = z - _z[i], far = dx * dx + dz * dz;
                if (far < least) { least = far; best = i; }
            }
            int a = Math.Max(0, best - 1), b = Math.Min(_steps - 1, best + 1);
            long tx = _x[b] - _x[a], tz = _z[b] - _z[a], all = Math.Max(1, Land.Root(tx * tx + tz * tz));
            long ox = x - _x[best], oz = z - _z[best];
            off = (int)((oz * tx - ox * tz) / all);
            if (Math.Abs(ox * tx + oz * tz) / all > M) off = (off < 0 ? -1 : 1) * (int)Land.Root(least); // beyond its end
            return (int)Math.Clamp(best * (long)M + (ox * tx + oz * tz) / all, 0, Long);
        }

        /// <summary>Places beside the way, so many metres apart and so many to the right of its middle, from there to there (thousandths): posts, signs, a fence.
        /// The front of each looks to the way. None on a bridge or in a tunnel.</summary>
        public Spots Beside(int every, int right, int from, int to)
        {
            List<Spot> all = new List<Spot>();
            for (int s = Math.Max(0, from); s <= Math.Min(Long, to); s += every * M)
            {
                if (Is(s) != Runs.Ground) continue;
                Place there = At(s);
                there.Beside(right * M, 0, out int x, out int z);
                all.Add(new Spot(x, z, Bearing(Math.Sign(right) * there.ToZ, -Math.Sign(right) * there.ToX)));
            }
            return new Spots(0, all.ToArray());
        }

        private void Ready()
        {
            if (!_laid) throw new InvalidOperationException("this way has no heights yet: put Land.Rail(it) into a new Land(...) in the same class, or give each of its points a height");
        }

        private (long X, long Z, long High) On(long s)
        {
            int i = (int)Math.Clamp(s >= 0 ? s / M : -1, 0, _steps - 2);
            long part = s - (long)i * M;
            return (_x[i] + (_x[i + 1] - _x[i]) * part / M, _z[i] + (_z[i + 1] - _z[i]) * part / M, _high[i] + (_high[i + 1] - _high[i]) * part / M);
        }

        /// <summary>Degrees from ahead (0) to the right (90), in whole numbers.</summary>
        private static int Bearing(long right, long ahead)
        {
            long a = Math.Abs(right), b = Math.Abs(ahead), most = Math.Max(1, Math.Max(a, b)), part = Math.Min(a, b) * M / most;
            long small = (45 * part * M + 16 * part * (M - part) + M * M / 2) / (M * M), turn = a > b ? 90 - small : small;
            if (ahead < 0) turn = 180 - turn;
            return (int)(right < 0 && turn > 0 ? 360 - turn : turn);
        }

        /// <summary>A soft curve through the points: how it goes there follows from the two beside it, the nearer one more. Then steps of a metre along it.</summary>
        private static List<(int, int, int)> Curve(Point[] p, int[] where)
        {
            int n = p.Length;
            long[,] at = new long[n, 3], to = new long[n, 3];
            long[] far = new long[n];
            for (int i = 0; i < n; i++) { at[i, 0] = p[i].X; at[i, 1] = p[i].Z; at[i, 2] = p[i].High ?? 0; }
            for (int i = 0; i + 1 < n; i++)
            {
                long dx = at[i + 1, 0] - at[i, 0], dz = at[i + 1, 1] - at[i, 1];
                far[i] = Land.Root(dx * dx + dz * dz);
                if (far[i] < M) throw new ArgumentException("two points of a way lie on each other: " + p[i].X / M + ", " + p[i].Z / M);
            }
            for (int k = 0; k < 3; k++)
            {
                long Rise(int i) { return (at[i + 1, k] - at[i, k]) * 65536 / far[i]; }
                for (int i = 1; i + 1 < n; i++) to[i, k] = (Rise(i - 1) * far[i] + Rise(i) * far[i - 1]) / (far[i - 1] + far[i]);
                to[0, k] = n == 2 ? Rise(0) : (3 * Rise(0) - to[1, k]) / 2;
                to[n - 1, k] = n == 2 ? Rise(0) : (3 * Rise(n - 2) - to[n - 2, k]) / 2;
            }
            List<(int, int, int)> steps = new List<(int, int, int)> { (p[0].X, p[0].Z, p[0].High ?? 0) };
            long[] last = { at[0, 0], at[0, 1], at[0, 2] }, now = new long[3];
            long gone = 0;
            for (int i = 0; i + 1 < n; i++)
            {
                where[i] = steps.Count - 1;
                long many = Math.Min(far[i] / 100 + 1, 6000), all = many * many * many;
                for (long t = 1; t <= many; t++)
                {
                    long b = t * t * (3 * many - 2 * t), a = all - b, c = t * (many - t) * (many - t), d = t * t * (many - t);
                    for (int k = 0; k < 3; k++) now[k] = (a * at[i, k] + b * at[i + 1, k] + c * (to[i, k] * far[i] / 65536) - d * (to[i + 1, k] * far[i] / 65536)) / all;
                    long dx = now[0] - last[0], dz = now[1] - last[1], piece = Land.Root((dx * dx + dz * dz) * Fine * Fine);
                    while (piece > 0 && gone + piece >= M * Fine)
                    {
                        long part = M * Fine - gone;
                        for (int k = 0; k < 3; k++) last[k] += (now[k] - last[k]) * part / piece;
                        steps.Add(((int)last[0], (int)last[1], (int)last[2]));
                        piece -= part; gone = 0;
                    }
                    gone += piece;
                    for (int k = 0; k < 3; k++) last[k] = now[k];
                }
            }
            where[n - 1] = steps.Count - 1;
            if (steps.Count < 3) throw new ArgumentException("a way is three metres long at least");
            return steps;
        }

        /// <summary>Each is the middle of those beside it, so far to both sides.</summary>
        private static void Even(int[] of, int reach, int rounds)
        {
            int[] made = new int[of.Length];
            for (int round = 0; round < rounds; round++)
            {
                for (int i = 0; i < of.Length; i++)
                {
                    int far = Math.Min(reach, Math.Min(i, of.Length - 1 - i)); long sum = 0;
                    for (int k = -far; k <= far; k++) sum += of[i + k];
                    made[i] = (int)(sum / (2 * far + 1));
                }
                Array.Copy(made, of, made.Length);
            }
        }

        // ---- how high it lies, and what is done to the land ----

        private const int Look = 90, Soft = 8, Above = 1800; // what is narrower than so many metres it goes straight over or through; so high above the sea
        private const int Bank = 7 * M; // so far beside a river or a lake its bridge begins, for no water is dammed up

        internal void Lay(Land land)
        {
            int[] ground = new int[_steps], water = new int[_steps];
            for (int i = 0; i < _steps; i++)
            {
                ground[i] = land.Height(_x[i], _z[i]);
                water[i] = land.FromWater(_x[i], _z[i]) < Bank ? land.Water(_x[i], _z[i]) : int.MaxValue / 2;
            }
            if (!_laid) Heights(ground);
            _laid = true;
            Kinds(ground, water);
            land.Dig(_x, _z, _high, _runs, Wide);
        }

        private void Heights(int[] ground)
        {
            int[] level = new int[_steps], least = new int[_steps], most = new int[_steps], up = new int[_steps], down = new int[_steps];
            Array.Fill(level, Look); Array.Fill(least, int.MinValue / 2); Array.Fill(most, int.MaxValue / 2);
            for (int p = 0; p < _points.Length; p++)
                for (int i = 0; _points[p].Name != null && i < _steps; i++)
                {
                    int from = Math.Abs(i - _where[p]), own = Math.Max(Above, ground[_where[p]]), slope = _steep * Math.Max(0, from - _points[p].Level / 2 - 2 * Soft);
                    level[i] = Math.Min(level[i], from); // towards a stop it comes down to the ground there
                    if (_points[p].Level == 0) continue;
                    least[i] = Math.Max(least[i], own - slope); most[i] = Math.Min(most[i], own + slope); // and is level on it
                }
            for (int i = 0; i < _steps; i++)
            {
                int reach = Math.Min(level[i], Math.Min(i, _steps - 1 - i));
                int[] near = new int[2 * reach + 1];
                for (int k = -reach; k <= reach; k++) near[k + reach] = Math.Max(Above, ground[i + k]);
                Array.Sort(near);
                up[i] = down[i] = least[i] > most[i] ? (least[i] + most[i]) / 2 : Math.Clamp(near[reach], least[i], most[i]);
            }
            for (int i = 1; i < _steps; i++) { up[i] = Math.Max(up[i], up[i - 1] - _steep); down[i] = Math.Min(down[i], down[i - 1] + _steep); }
            for (int i = _steps - 2; i >= 0; i--) { up[i] = Math.Max(up[i], up[i + 1] - _steep); down[i] = Math.Min(down[i], down[i + 1] + _steep); }
            for (int i = 0; i < _steps; i++) _high[i] = (up[i] + down[i]) / 2; // as much is dug away as is heaped up
            Even(_high, Soft, 2);
        }

        private void Kinds(int[] ground, int[] water)
        {
            for (int i = 0; i < _steps; i++)
                _runs[i] = _high[i] - ground[i] > (ground[i] < 0 ? 1500 : 4500) || _high[i] > water[i] + 300 ? Runs.Bridge : ground[i] - _high[i] > 7500 ? Runs.Tunnel : Runs.Ground;
            Join(Runs.Bridge, 14); Join(Runs.Tunnel, 24);
        }

        /// <summary>No short pieces: a gap between two of them is filled, and one that is short itself is none.</summary>
        private void Join(Runs one, int least)
        {
            for (int filling = 1; filling >= 0; filling--)
                for (int i = 0; i < _steps;)
                {
                    int from = i;
                    bool is1 = _runs[from] == one;
                    while (i < _steps && _runs[i] == one == is1) i++;
                    if (is1 == (filling == 0) && i - from < least && (filling == 0 || from > 0 && i < _steps)) for (int k = from; k < i; k++) _runs[k] = filling == 1 ? one : Runs.Ground;
                }
        }
    }

    /// <summary>What runs along a way: where its front is, how fast it is, and what pulls, rolls and brakes.</summary>
    public sealed class Train
    {
        public readonly Track Line;
        /// <summary>From the front to the end, in thousandths of a metre.</summary>
        public readonly int Long;
        /// <summary>So much slower it gets by itself, in thousandths of a metre per second in each second.</summary>
        public int Drag = 40;
        public int At { get; private set; }
        /// <summary>Thousandths of a metre in a second, less than 0 backwards. 10000 is 36 kilometres an hour.</summary>
        public int Speed { get; private set; }
        /// <summary>How hard it has come to an end of the way in this tick, or 0.</summary>
        public int Bump { get; private set; }
        private int _gain, _way; // what is left of a whole number

        public Train(Track line, int lengthwise, int at = 0) { Line = line; Long = lengthwise; At = Math.Max(lengthwise, at); }

        /// <summary>One tick, a sixtieth of a second. pull less than 0 goes backwards; brake holds it against both.</summary>
        public void Step(int pull, int brake)
        {
            const int Ticks = 60;
            int goes = pull - Falls(At), holds = Math.Max(0, brake) + Drag;
            Bump = 0;
            if (Speed == 0 && Math.Abs(goes) <= holds) { _gain = 0; return; }
            int way = Speed != 0 ? Math.Sign(Speed) : Math.Sign(goes), before = Speed;
            _gain += goes - way * holds;
            Speed += _gain / Ticks; _gain %= Ticks;
            if (before != 0 && Math.Sign(Speed) == -Math.Sign(before)) { Speed = 0; _gain = 0; } // it stands first
            _way += Speed;
            At += _way / Ticks; _way %= Ticks;
            if (At >= Long && At <= Line.Long) return;
            At = Math.Clamp(At, Long, Line.Long); Bump = Math.Abs(Speed); Speed = 0; _way = _gain = 0;
        }

        /// <summary>What a hill takes from it in each second, with its front there. Less than 0: it pushes.</summary>
        private int Falls(int at) { return (Line.At(at - Long / 4).Steep + Line.At(at - Long * 3 / 4).Steep) / 2 * 981 / 100; }

        /// <summary>So far it still goes until it stands, when it is braked like that from now on, uphill and downhill. What does not hold on a slope goes to the end of the way.</summary>
        public int Needs(int brake)
        {
            int way = Math.Sign(Speed), end = way < 0 ? At - Long : Line.Long - At;
            long fast = (long)Speed * Speed;
            for (int gone = 0; gone < end; gone += Land.M)
            {
                long slows = 2L * (brake + Drag + way * Falls(At + way * (gone + Land.M / 2)));
                if (slows > 0 && fast <= slows * Land.M) return Math.Min(end, gone + (int)(fast / slows));
                fast -= slows * Land.M;
            }
            return end;
        }

        /// <summary>A carriage whose middle is so far behind the front, on two axles so far apart.</summary>
        public Track.Place Car(int behind, int axles) { return Line.Car(At - behind, axles); }

        public void Write(StateWriter writer, string name)
        {
            writer.Int(name + ".at", At); writer.Int(name + ".speed", Speed); writer.Int(name + ".gain", _gain); writer.Int(name + ".way", _way);
        }
    }

    public sealed partial class Land
    {
        /// <summary>The land is made to fit this way, and the way gets its heights from the land.</summary>
        public static Part Rail(Track line) { return new Part { Kind = "rail", Digs = land => { land.Tracks.Add(line); line.Lay(land); } }; }

        /// <summary>For the view: where a hill has to be open.</summary>
        public readonly List<Track> Tracks = new List<Track>();

        internal void Dig(int[] x, int[] z, int[] high, Runs[] runs, int wide)
        {
            int reach = wide / 2 + 16 * M;
            long[] from = new long[_high.Length]; int[] near = new int[_high.Length];
            Array.Fill(from, long.MaxValue);
            for (int s = 0; s < x.Length; s++)
                for (int j = Math.Max(0, (z[s] - reach + Wide / 2) / Cell); j <= Math.Min(Cells, (z[s] + reach + Wide / 2) / Cell); j++)
                    for (int i = Math.Max(0, (x[s] - reach + Wide / 2) / Cell); i <= Math.Min(Cells, (x[s] + reach + Wide / 2) / Cell); i++)
                    {
                        long dx = At(i) - x[s], dz = At(j) - z[s], far = dx * dx + dz * dz;
                        int n = j * _side + i;
                        if (far < from[n]) { from[n] = far; near[n] = s; }
                    }
            for (int n = 0; n < _high.Length; n++)
            {
                if (from[n] > (long)reach * reach) continue;
                int s = near[n], far = (int)Root(from[n]), beside = far - wide / 2, off = Math.Max(0, beside - Cell * 3 / 4);
                if (runs[s] == Runs.Tunnel) { _high[n] = Math.Max(_high[n], high[s] + 6800 - Math.Max(0, far - 4 * M) * 13 / 20); continue; } // the hill covers it, on a slope too
                if (runs[s] == Runs.Bridge) { if (beside < Cell) _high[n] = Math.Min(_high[n], high[s] - 2 * M); }
                else
                {
                    int floor = high[s] - 350; // the bed lies on it
                    _high[n] = Math.Clamp(_high[n], floor - off * 13 / 20, floor + off * 4 / 5);
                    _calm[n] = Math.Max(_calm[n], Soft(8 * M - off, 8 * M));
                }
                _path[n] = Math.Min(_path[n], Math.Max(300, beside)); // nothing grows on it, and nobody takes it for a path
            }
        }
    }
}
