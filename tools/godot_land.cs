// The land of a game from above, and answers about it in words: can one walk from here to there, how far is it, from where on the path is this seen.
//
// Controls: C9 (determinism), C12 (the copy of a ticket). Principle: P5.
// `tools/godot_run.py land` builds it beside a copy of the rules, in which Land.Walk tells Seen of each step. It is in no game, and a game says nothing for it:
// who walks there, past what and from where is seen while tests/tapes/sample.json is played, and the names of the places are those of the rules.
// --tape=<sample.json> --picture=<file.png> [--tuning=<file>] [--place=2] [--from=<place>] [--to=<place>], a place by its name or as -15,6

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;

namespace Game.Sim
{
    public static class StudioLand
    {
        private const int M = Land.M;
        private const BindingFlags Fixed = BindingFlags.Static | BindingFlags.Public | BindingFlags.DeclaredOnly;

        private sealed class Step { public Land On; public int X, Z, Dx, Dz; public Spots[] Standing; }
        private sealed class Place { public string Name; public int X, Z; }
        private static readonly List<Step> Steps = new List<Step>();
        private static Step _first;                    // of the one whom the keys move
        private static int _step;                      // how long it is
        private static readonly List<Place> Places = new List<Place>();
        private static readonly List<Spot> Trodden = new List<Spot>(); // some places of the path

        public static void Seen(Land on, int x, int z, int dx, int dz, Spots[] standing)
        {
            Steps.Add(new Step { On = on, X = x, Z = z, Dx = dx, Dz = dz, Standing = standing });
        }

        public static int Main(string[] args)
        {
            Console.SetOut(new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true });
            Console.SetError(new StreamWriter(Console.OpenStandardError(), new UTF8Encoding(false)) { AutoFlush = true });
            CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
            Dictionary<string, string> given = args.ToDictionary(arg => arg.Split('=')[0], arg => arg.Substring(arg.IndexOf('=') + 1));
            try
            {
                Tuning tuning = given.ContainsKey("--tuning") ? Tuning.Load(given["--tuning"]) : Tuning.Default;
                Find(given.ContainsKey("--tape") ? Tape.Load(given["--tape"]) : null, tuning, given.ContainsKey("--place") ? int.Parse(given["--place"]) : 0);
                List<Spot> way = new List<Spot>();
                if (given.ContainsKey("--from") || given.ContainsKey("--to"))
                {
                    Place from = Named(given.ContainsKey("--from") ? given["--from"] : "start"), to = Named(given.ContainsKey("--to") ? given["--to"] : "start");
                    way = Ask(from, to);
                }
                else foreach (Place one in Places) Console.WriteLine(About(one) + (one.Name == "start" ? "" : ", " + Far(Places[0], one, out _)));
                Draw(given["--picture"], way);
                return 0;
            }
            catch (Exception ex) when (ex is ArgumentException || ex is FormatException || ex is IOException || ex is InvalidOperationException)
            {
                Console.Error.WriteLine("ERROR: " + ex.Message);
                return 1;
            }
        }

        // ------------------------------------------------------------ what the rules say
        private static void Find(Tape sample, Tuning tuning, int place)
        {
            Tape keys = new Tape { Seed = 1, Ticks = 3600, Tuning = tuning }; // where there is no recorded game, or nobody walks in it
            for (int t = 0; t < keys.Ticks; t++)
            {
                keys.Add(t, new Command(1, t / 240 % 2 == 0 ? "y" : "x", t / 120 % 2 == 0 ? -1 : 1));
                if (t % 40 == 20) { keys.Add(t, new Command(1, "act", 1)); keys.Add(t, new Command(1, "again", 1)); }
            }
            foreach (Tape tape in new[] { sample, keys })
            {
                if (tape == null || _first != null) continue;
                ILookup<int, Command> doing = tape.Entries.ToLookup(entry => entry.Tick, entry => entry.Command);
                List<Command> Now(int tick) { return (tick == 0 && place > 0 ? new[] { new Command(1, "place", place) } : new Command[0]).Concat(doing[tick]).ToList(); }
                World world = GameFactory.CreateWorld(tape.Seed, tuning);
                for (int tries = 0; world.Tick < tape.Ticks && _first == null && tries < 40;)
                {
                    List<Command> now = Now(world.Tick);
                    Steps.Clear();
                    world.Step(now);
                    if (now.Count == 0 || Steps.Count == 0) continue;
                    List<Step> with = Steps.ToList();
                    World still = GameFactory.CreateWorld(tape.Seed, tuning); // the same game, and now nobody presses a key: what is missing then is what the keys did
                    while (still.Tick < world.Tick - 1) still.Step(Now(still.Tick));
                    Steps.Clear();
                    still.Step();
                    _first = with.Find(one => (one.Dx != 0 || one.Dz != 0) && !Steps.Any(other => other.X == one.X && other.Z == one.Z && other.Dx == one.Dx && other.Dz == one.Dz));
                    tries++;
                }
            }
            if (_first == null) throw new InvalidOperationException("nobody walks about with the keys on a Land here" + (place > 0 ? ", in place " + place : ""));
            _step = (int)Land.Root((long)_first.Dx * _first.Dx + (long)_first.Dz * _first.Dz);

            Add("start", _first.X, _first.Z);
            foreach (Type type in Assembly.GetExecutingAssembly().GetTypes().Where(type => (type.Namespace ?? "").StartsWith("Game") && type != typeof(Land) && !type.ContainsGenericParameters).OrderBy(type => type.FullName, StringComparer.Ordinal))
            {
                FieldInfo[] all = type.GetFields(Fixed);
                if (all.Any(field => field.FieldType == typeof(Land)) && !all.Any(field => ReferenceEquals(field.GetValue(null), _first.On))) continue; // of another land
                foreach (FieldInfo field in all)
                {
                    object its = field.GetValue(null);
                    string name = field.Name == "All" ? type.Name : field.Name;
                    if (its is Spot one) Add(name, one.X, one.Z);
                    Spot[] some = its is Spots spots ? spots.All : its as Spot[];
                    for (int i = 0; some != null && some.Length <= 12 && i < some.Length; i++) Add(Called(some[i]) ?? name + (some.Length > 1 ? " " + (i + 1) : ""), some[i].X, some[i].Z);
                    FieldInfo z = its is int && name.Length > 1 && name.EndsWith("X") ? type.GetField(name.Substring(0, name.Length - 1) + "Z", Fixed) : null;
                    if (z != null && z.FieldType == typeof(int)) Add(name.Substring(0, name.Length - 1), (int)its, (int)z.GetValue(null));
                }
            }
            StateWriter state = new StateWriter();
            GameFactory.CreateWorld(1, tuning).Sim.Write(state);
            foreach (Match x in Regex.Matches(state.Canonical, @"^(.+)([._])x=(-?\d+)$", RegexOptions.Multiline)) // who walks about, and where at first
            {
                Match z = Regex.Match(state.Canonical, "^" + Regex.Escape(x.Groups[1].Value + x.Groups[2].Value) + @"z=(-?\d+)$", RegexOptions.Multiline);
                if (z.Success) Add(x.Groups[1].Value, int.Parse(x.Groups[3].Value), int.Parse(z.Groups[1].Value));
            }
            Land land = _first.On;
            for (int j = 0; j <= land.Cells; j++)
                for (int i = 0; i <= land.Cells; i++)
                {
                    int x = i * land.Cell - land.Wide / 2, z = j * land.Cell - land.Wide / 2;
                    if (land.PathAt(i, j) <= 0 && land.Dry(x, z)) Trodden.Add(new Spot(x, z));
                }
        }

        private static string Called(Spot spot) { return typeof(Spot).GetField("Name")?.GetValue(spot) as string; }

        private static void Add(string name, int x, int z)
        {
            if (Math.Abs(x) < _first.On.Wide / 2 && Math.Abs(z) < _first.On.Wide / 2 && !Places.Any(one => one.X == x && one.Z == z)) Places.Add(new Place { Name = name, X = x, Z = z });
        }

        private static Place Named(string name)
        {
            Match at = Regex.Match(name, @"^(-?\d+(?:\.\d+)?)[ ,]+(-?\d+(?:\.\d+)?)$");
            if (at.Success) return new Place { Name = "there", X = (int)(decimal.Parse(at.Groups[1].Value) * M), Z = (int)(decimal.Parse(at.Groups[2].Value) * M) };
            return Places.Find(one => string.Equals(one.Name, name, StringComparison.OrdinalIgnoreCase))
                ?? throw new ArgumentException("no place is called `" + name + "`. Two numbers in metres, such as -15 6, or one of: " + string.Join(", ", Places.Select(one => one.Name)));
        }

        // ------------------------------------------------------------ in words
        private static string At(int x, int z) { return Metres(x) + " " + Metres(z); }
        private static string Metres(long at) { return ((decimal)at / M).ToString("0.#"); }

        private static string About(Place its)
        {
            Land land = _first.On;
            int beside = land.FromPath(its.X, its.Z), high = land.Height(its.X, its.Z);
            string text = its.Name + " " + At(its.X, its.Z) + ": " + (high < 0 ? Metres(-high) + " m under the water" : Metres(high) + " m high, " + land.Steep(its.X, its.Z) + " steep");
            if (Body(its.X, its.Z) is Spots all && !all.All.Any(one => one.X == its.X && one.Z == its.Z)) text += ", INSIDE of something that stands there";
            if (Trodden.Count == 0) return text;
            text += beside <= 0 ? ", on the path" : beside < 99 * M ? ", " + Metres(beside) + " m beside the path" : ", far from the path";
            List<int> from = Trodden.Where(one => Sees(one, its)).Select(one => Away(one.X, one.Z, its)).OrderBy(far => far).ToList();
            return text + (from.Count == 0 ? ", seen from NOWHERE on the path" : ", seen from " + from.Count + " of " + Trodden.Count + " places on the path, the nearest " + Metres(from[0]) + " m away, "
                + from.Count(far => far < 20 * M) + " nearer than 20 m");
        }

        private static int Away(int x, int z, Place to) { long dx = x - to.X, dz = z - to.Z; return (int)Land.Root(dx * dx + dz * dz); }

        /// <summary>Is nothing between somebody's eyes there and what stands here a metre high? What is right beside it does not count: it may stand in a list itself.</summary>
        private static bool Sees(Spot from, Place its)
        {
            Land land = _first.On;
            int far = Away(from.X, from.Z, its);
            long eye = land.Height(from.X, from.Z) + 1300, there = land.Height(its.X, its.Z) + M;
            for (int at = M / 2; at < far; at += M / 2)
            {
                int x = from.X + (int)((long)(its.X - from.X) * at / far), z = from.Z + (int)((long)(its.Z - from.Z) * at / far);
                if (land.Height(x, z) > eye + (there - eye) * at / far) return false;
                if (Body(x, z) != null && !_first.Standing.Any(all => all.Nearest(x, z, 6 * M, out _) is int i && i >= 0 && all.All[i].X == its.X && all.All[i].Z == its.Z)) return false;
            }
            return true;
        }

        /// <summary>What stands at that very place, or null. A gap is less than that by half of somebody, 300.</summary>
        private static Spots Body(int x, int z) { return _first.Standing.FirstOrDefault(all => all.All.Length > 0 && !Flat(all) && all.Gap(x, z, M) < -300); }

        /// <summary>One walks through grass.</summary>
        private static bool Flat(Spots all) { return all.Thick == 0 && Called(all.All[0]) == null; }

        /// <summary>How far it is on foot, in the real steps of the rules, and the way.</summary>
        private static string Far(Place from, Place to, out List<Spot> way)
        {
            Land land = _first.On;
            way = new List<Spot>();
            Place begins = from;
            for (int j = -18; !Stands(from.X, from.Z) && j <= 18; j++) // out of a house one comes where one can stand beside it
                for (int i = -18; i <= 18; i++)
                {
                    Place one = new Place { Name = from.Name, X = from.X + i * M / 2, Z = from.Z + j * M / 2 };
                    if (Stands(one.X, one.Z) && (begins == from || Away(one.X, one.Z, from) < Away(begins.X, begins.Z, from))) begins = one;
                }
            int room = M;
            bool inside = !Stands(to.X, to.Z); // a house fills its place: then as near as somebody can stand beside it
            while (inside && room < 9 * M && !Enumerable.Range(0, 24).Any(k => Stands(to.X + (room - 200) * Land.Sin(k * 15) / M, to.Z + (room - 200) * Land.Sin(k * 15 + 90) / M))) room += M / 2;
            for (int within = room; within <= (inside ? room + M : room); within += M / 2)
            {
                int x = begins.X, z = begins.Z, ticks = 0;
                long gone = 0;
                while (land.Way(x, z, to.X, to.Z, within, _step, out int dx, out int dz, _first.Standing))
                {
                    if (dx == 0 && dz == 0) return Metres(gone) + " m on foot from " + from.Name + " to " + Metres(Away(x, z, to)) + " m before it, " + ticks + " ticks";
                    if (++ticks > 100000) break;
                    int bx = x, bz = z;
                    land.Walk(ref x, ref z, dx, dz, _first.Standing);
                    gone += Land.Root((long)(x - bx) * (x - bx) + (long)(z - bz) * (z - bz));
                    way.Add(new Spot(x, z));
                }
                way.Clear();
            }
            return "NO WAY there on foot from " + from.Name;
        }

        private static List<Spot> Ask(Place from, Place to)
        {
            Console.WriteLine(About(from));
            Console.WriteLine(About(to));
            string said = Far(from, to, out List<Spot> way);
            if (said.StartsWith("NO"))
            {
                Place near = null;
                for (int z = -40; z <= 40; z++)
                    for (int x = -40; x <= 40; x++)
                    {
                        Place one = new Place { Name = "there", X = to.X + x * M, Z = to.Z + z * M };
                        if ((near == null || Away(one.X, one.Z, to) < Away(near.X, near.Z, to)) && Stands(one.X, one.Z) && Reaches(one.X, one.Z, from)) near = one;
                    }
                said += near == null ? "" : ". The nearest place to it that one comes to is " + At(near.X, near.Z) + ", " + Metres(Away(near.X, near.Z, to)) + " m away";
            }
            Console.WriteLine("From " + At(from.X, from.Z) + " to " + At(to.X, to.Z) + ": " + said);
            return way;
        }

        private static bool Stands(int x, int z)
        {
            Land land = _first.On;
            int high = land.Height(x, z);
            return high >= -M / 2 && (high <= 300 || land.Steep(x, z) <= 85) && !_first.Standing.Any(all => all.All.Length > 0 && !Flat(all) && all.Gap(x, z, 0) < 0);
        }

        private static bool Reaches(int x, int z, Place from) { return _first.On.Way(x, z, from.X, from.Z, M, _step, out _, out _, _first.Standing); }

        // ------------------------------------------------------------ from above
        private static byte[] _dots;
        private static int _across, _down;

        private static void Draw(string file, List<Spot> way)
        {
            Land land = _first.On;
            int west = int.MaxValue, east = int.MinValue, north = int.MaxValue, south = int.MinValue;
            for (int z = -land.Wide / 2; z < land.Wide / 2; z += M)
                for (int x = -land.Wide / 2; x < land.Wide / 2; x += M)
                    if (land.Height(x, z) > -M / 2) { west = Math.Min(west, x); east = Math.Max(east, x); north = Math.Min(north, z); south = Math.Max(south, z); }
            west = west / M - 4; east = east / M + 4; north = north / M - 4; south = south / M + 4;
            int size = Math.Max(3, 1100 / Math.Max(east - west, south - north)), line = Math.Max(east - west, south - north) > 160 ? 20 : 10, edge = 40; // dots to a metre
            _across = (east - west) * size + edge; _down = (south - north) * size + edge;
            _dots = new byte[_across * _down * 3];
            int top = 0;
            for (int z = north; z < south; z++) for (int x = west; x < east; x++) top = Math.Max(top, land.Height(x * M, z * M));
            int level = top > 12 * M ? 5 * M : 2 * M;
            bool[] away = new bool[(east - west + 1) * (south - north + 1)];
            for (int z = north; z <= south; z++)
                for (int x = west; x <= east; x++) away[(z - north) * (east - west + 1) + x - west] = Stands(x * M, z * M) && !Reaches(x * M, z * M, Places[0]);

            for (int b = edge; b < _down; b++)
                for (int a = edge; a < _across; a++)
                {
                    int x = west * M + (a - edge) * M / size, z = north * M + (b - edge) * M / size, high = land.Height(x, z), light = (land.Height(x + M, z + M) - land.Height(x - M, z - M)) / 30;
                    int red, green, blue;
                    if (high < -M / 2) { red = 40; green = 84; blue = 130; light = 0; }
                    else if (high < 0) { red = 92; green = 150; blue = 180; light = 0; }
                    else
                    {
                        int up = high * 100 / Math.Max(1, top);
                        red = 120 + up; green = 160 + up / 4; blue = 92 + up * 2 / 3;
                        if (land.FromPath(x, z) <= 0) { red = 232; green = 206; blue = 150; }
                        if (high > 300 && land.Steep(x, z) > 85 && (a + b) % 8 < 4) { red = 190; green = 40; blue = 40; light = 0; }
                        else if (high / level != land.Height(x, z + M / size) / level || high / level != land.Height(x + M / size, z) / level) light = -50;
                    }
                    Spots body = Body(x, z);
                    if (body != null) { (red, green, blue) = body.All.Length > 12 ? (28, 84, 44) : (96, 58, 44); light = 0; }
                    else if (away[((z + M / 2) / M - north) * (east - west + 1) + (x + M / 2) / M - west] && a % 6 < 3 && b % 6 < 3) { red = green = blue = 30; light = 0; }
                    bool rule = x >= 0 ? x / M % line == 0 && x % M < M / size : -x / M % line == 0 && -x % M < M / size;
                    rule |= z >= 0 ? z / M % line == 0 && z % M < M / size : -z / M % line == 0 && -z % M < M / size;
                    if (rule) { red = red * 3 / 4 + 10; green = green * 3 / 4 + 10; blue = blue * 3 / 4 + 10; }
                    Dot(a, b, red + light, green + light, blue + light);
                }
            int A(int x) { return edge + (int)((long)(x - west * M) * size / M); }
            int B(int z) { return edge + (int)((long)(z - north * M) * size / M); }
            for (int x = west / line * line; x < east; x += line) Write(x.ToString(), A(x * M) - 6, 12);
            for (int z = north / line * line; z < south; z += line) Write(z.ToString(), 2, B(z * M) - 5);
            foreach (Spot at in way) Square(A(at.X), B(at.Z), 1, 255, 40, 200);
            foreach (Place one in Places) Square(A(one.X), B(one.Z), 3, 255, 236, 90);
            List<(int X, int Z, int Wide)> taken = new List<(int, int, int)>();
            foreach (Place one in Places)
            {
                int x = A(one.X) + 7, z = B(one.Z) - 5, wide = one.Name.Length * 8;
                if (x + wide > _across) x = A(one.X) - 7 - wide;
                while (taken.Any(other => Math.Abs(other.Z - z) < 12 && x < other.X + other.Wide && other.X < x + wide)) z += 12;
                taken.Add((x, z, wide));
                Write(one.Name, x, z);
            }
            Save(file);
            Console.WriteLine("The land from above: x goes to the right, z down, a line every " + line + " m, a bend in the height every " + level / M + " m, the top is " + Metres(top)
                + " m. Blue is water (light: one wades), sand-coloured the path, red stripes too steep to walk, dark dots where one cannot get to from the start, green trees, brown what else stands in the way.");
        }

        private static void Square(int a, int b, int half, int red, int green, int blue)
        {
            for (int y = b - half; y <= b + half; y++) for (int x = a - half; x <= a + half; x++) Dot(x, y, red, green, blue);
        }

        private static void Dot(int a, int b, int red, int green, int blue)
        {
            if (a < 0 || b < 0 || a >= _across || b >= _down) return;
            int n = (b * _across + a) * 3;
            _dots[n] = (byte)Math.Clamp(red, 0, 255); _dots[n + 1] = (byte)Math.Clamp(green, 0, 255); _dots[n + 2] = (byte)Math.Clamp(blue, 0, 255);
        }

        // Five rows of three dots for each letter, each row a number in eights
        private const string Signs = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.";
        private static readonly string[] Rows = ("75557 26227 71747 71717 55711 74717 74757 71111 75757 75717 25755 65656 34443 65556 74647 74644 34553 55755 72227 11152 55655 44447 57755 65555 "
            + "25552 65644 25563 65655 34216 72222 55557 55552 55775 55255 55222 71247 00700 00002").Split(' ');

        private static void Write(string text, int a, int b)
        {
            for (int pass = 0; pass < 2; pass++) // dark below, light above
                for (int n = 0; n < text.Length; n++)
                {
                    int sign = Signs.IndexOf(char.ToUpperInvariant(text[n]));
                    for (int y = 0; sign >= 0 && y < 5; y++)
                        for (int x = 0; x < 3; x++)
                            if ((Rows[sign][y] - '0' >> 2 - x & 1) == 1) Square(a + n * 8 + x * 2, b + y * 2, pass == 0 ? 2 : 1, pass * 255, pass * 255, pass * 255);
                }
        }

        private static void Save(string file)
        {
            using MemoryStream packed = new MemoryStream();
            using (ZLibStream into = new ZLibStream(packed, CompressionLevel.Fastest, true))
                for (int y = 0; y < _down; y++) { into.WriteByte(0); into.Write(_dots, y * _across * 3, _across * 3); }
            using FileStream to = File.Create(file);
            to.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
            Chunk(to, "IHDR", Four(_across).Concat(Four(_down)).Concat(new byte[] { 8, 2, 0, 0, 0 }).ToArray());
            Chunk(to, "IDAT", packed.ToArray());
            Chunk(to, "IEND", new byte[0]);
        }

        private static byte[] Four(long n) { return new[] { (byte)(n >> 24), (byte)(n >> 16), (byte)(n >> 8), (byte)n }; }

        private static void Chunk(Stream to, string kind, byte[] its)
        {
            byte[] all = Encoding.ASCII.GetBytes(kind).Concat(its).ToArray();
            uint sum = 0xffffffff;
            foreach (byte one in all)
            {
                sum ^= one;
                for (int k = 0; k < 8; k++) sum = (sum & 1) == 1 ? sum >> 1 ^ 0xedb88320 : sum >> 1;
            }
            to.Write(Four(its.Length));
            to.Write(all);
            to.Write(Four(~sum));
        }
    }
}
