// The map in the journal (Book.cs): a land from above, painted from what the rules know of it (Assets/Sim/Land.cs), or the places of a game one behind
// the other (Assets/Sim/Places.cs). What one has not seen is blank paper. Nothing of it is made before somebody turns to it.

using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    internal sealed class Chart
    {
        private const int M = Land.M, W = 748, H = 392; // units of the picture, and pixels of what is painted
        private const float X = 106f, Y = 92f;

        private readonly Land _land;
        private readonly Spots[] _standing;
        private readonly List<(string Name, float X, float Z)> _names;
        private readonly Rect2 _all; // what there is of the land, in metres
        private Rect2 _part;         // what of it is on the map
        private ImageTexture _painted;
        private readonly float[] _mask = new float[W * H];
        private readonly List<Vector2> _coast = new List<Vector2>(), _lines = new List<Vector2>(), _ripples = new List<Vector2>();
        private readonly List<(float X, float Y, int What, int Number)> _things = new List<(float, float, int, int)>(); // what: 0 a fir, 1 a tree, 2 a house, 3 a boat
        private readonly List<(string Words, Vector2 At)> _said = new List<(string, Vector2)>();
        private readonly List<Vector2[]> _rails = new List<Vector2[]>();
        private int _seen = -1;

        internal Chart(Land land, Spots[] standing, List<(string Name, float X, float Z)> names)
        {
            _land = land; _standing = standing; _names = names;
            if (land == null) return;
            const int Steps = 90;
            float least = float.MaxValue, top = float.MaxValue, right = float.MinValue, low = float.MinValue;
            for (int j = 0; j <= Steps; j++)
                for (int i = 0; i <= Steps; i++)
                {
                    int x = (int)((i / (float)Steps - 0.5f) * (land.Wide - 2 * M)), z = (int)((j / (float)Steps - 0.5f) * (land.Wide - 2 * M));
                    if (land.Bed(x, z) < 0) continue;
                    (least, right, top, low) = (Mathf.Min(least, x), Mathf.Max(right, x), Mathf.Min(top, z), Mathf.Max(low, z));
                }
            _all = least > right ? new Rect2(-land.Wide / 2f / M, -land.Wide / 2f / M, land.Wide / (float)M, land.Wide / (float)M)
                : new Rect2(least / M, top / M, (right - least) / M, (low - top) / M).Grow(0.07f * (right - least) / M + 8f);
        }

        // ------------------------------------------------------------ a land
        private Vector2 On(float x, float z) { return new Vector2(X + (x - _part.Position.X) / _part.Size.X * W, Y + (z - _part.Position.Y) / _part.Size.Y * H); }

        private float Mask(Vector2 at)
        {
            int i = (int)(at.X - X), j = (int)(at.Y - Y);
            return i < 0 || j < 0 || i >= W || j >= H ? 0f : _mask[j * W + i];
        }

        /// <summary>Painted anew when one has seen more of it since.</summary>
        private void Ready(Journal journal, Ink ink)
        {
            if (_seen == journal.Squares && _painted != null) return;
            _seen = journal.Squares;
            (int left, int top, int right, int low) = journal.Around; // as much of it as one has been about in, and some blank paper around that
            float square = Journal.Square / (float)M, least = Mathf.Min(150f, 0.5f * _all.Size.X);
            Rect2 part = new Rect2(left * square, top * square, (right - left + 1) * square, (low - top + 1) * square);
            part = part.Grow(Mathf.Max(0.08f * part.Size.X, Mathf.Max(8f, (least - part.Size.X) * 0.5f)));
            if (part.Size.X / W > _all.Size.X / W && part.Size.Y / H > _all.Size.Y / H) part = _all;
            float by = Mathf.Max(0.3f, Mathf.Max(part.Size.X / W, part.Size.Y / H)); // metres for a unit
            _part = new Rect2(part.GetCenter() - new Vector2(W, H) * by * 0.5f, new Vector2(W, H) * by);

            float[] high = new float[W * H], water = new float[W * H], path = new float[W * H];
            Parallel.For(0, H, j =>
            {
                for (int i = 0; i < W; i++)
                {
                    int n = j * W + i, x = (int)((_part.Position.X + (i + 0.5f) * by) * M), z = (int)((_part.Position.Y + (j + 0.5f) * by) * M);
                    high[n] = _land.Bed(x, z) / (float)M; water[n] = _land.Water(x, z) / (float)M; path[n] = Path(x, z);
                    _mask[n] = Seen(journal, x / (float)Journal.Square, z / (float)Journal.Square, i, j);
                }
            });
            byte[] bytes = new byte[W * H * 4];
            Color grass = new Color("c3cb8d"), dry = new Color("dcc48a"), rock = new Color("bfb09a"), sea = new Color("9fc3c6"), far = new Color("cfdccd"), sand = new Color("ecdcae"), way = new Color("b98a58");
            Parallel.For(0, H, j =>
            {
                for (int i = 0; i < W; i++)
                {
                    int n = j * W + i;
                    if (_mask[n] <= 0f) continue;
                    float over = high[n] - water[n], rough = Rough(i, j, 46f, 1) * 0.6f + Rough(i, j, 15f, 2) * 0.4f;
                    Color color;
                    if (over <= 0f) color = sea.Lerp(far, Mathf.Clamp(-over / 7f, 0f, 1f) * 0.8f).Darkened(0.07f * rough + 0.1f * Mathf.Max(0f, 1f + over * 1.6f));
                    else
                    {
                        color = high[n] < 14f ? grass.Lerp(dry, Mathf.Clamp((high[n] - 3f) / 11f, 0f, 1f)) : dry.Lerp(rock, Mathf.Clamp((high[n] - 14f) / 16f, 0f, 1f));
                        if (water[n] <= 0f) color = sand.Lerp(color, Mathf.Clamp(over / 1.3f, 0f, 1f));
                        int a = n - (i > 1 ? 2 : 0), b = n + (i < W - 2 ? 2 : 0), c = n - (j > 1 ? 2 * W : 0), d = n + (j < H - 2 ? 2 * W : 0);
                        float light = Mathf.Clamp((high[b] - high[a] + high[d] - high[c]) / (4f * by) * 0.8f, -0.26f, 0.26f); // from above and the left, as on every painted map
                        color = light < 0f ? color.Lerp(new Color("63644f"), -light) : color.Lerp(new Color("fff6d8"), light);
                        float worn = Mathf.Clamp((Mathf.Max(0f, 1.3f * by - 1.5f) - path[n]) / (0.8f * by), 0f, 1f);
                        color = color.Lerp(way, 0.75f * worn).Darkened(0.06f * rough);
                    }
                    bytes[4 * n] = (byte)(255f * color.R); bytes[4 * n + 1] = (byte)(255f * color.G); bytes[4 * n + 2] = (byte)(255f * color.B);
                    bytes[4 * n + 3] = (byte)(230f * _mask[n]);
                }
            });
            using (Image image = Image.CreateFromData(W, H, false, Image.Format.Rgba8, bytes))
            {
                if (_painted == null) _painted = ImageTexture.CreateFromImage(image); else _painted.Update(image);
            }

            float[] dryness = new float[W * H];
            for (int n = 0; n < dryness.Length; n++) dryness[n] = high[n] - water[n];
            _coast.Clear(); _lines.Clear(); _ripples.Clear(); _things.Clear(); _said.Clear(); _rails.Clear();
            Level(dryness, 0f, _coast);
            foreach (float deep in new[] { -1.1f, -2.4f }) Level(high, deep, _ripples);
            for (int up = 8; up < 90; up += 8) Level(high, up, _lines);
            Strew(by);
            foreach (Track line in _land.Tracks)
            {
                List<Vector2> run = new List<Vector2>();
                for (int s = 0; s <= line.Long; s += 3 * M)
                {
                    Track.Place at = line.At(s);
                    Vector2 there = On(at.X / (float)M, at.Z / (float)M);
                    if (Mask(there) > 0.5f) run.Add(there);
                    else { if (run.Count > 1) _rails.Add(run.ToArray()); run.Clear(); }
                }
                if (run.Count > 1) _rails.Add(run.ToArray());
            }
        }

        /// <summary>Trees apart enough to be told, houses, boats, and the names that have room.</summary>
        private void Strew(float by)
        {
            HashSet<(int, int)> taken = new HashSet<(int, int)>();
            List<Rect2> full = new List<Rect2>();
            List<(string, Vector2)> names = new List<(string, Vector2)>();
            foreach (Spots all in _standing)
                foreach (Spot one in all.All)
                    if (one.Is == Built.House || one.Is == Built.Boat)
                    {
                        Vector2 at = On(one.X / (float)M, one.Z / (float)M);
                        if (Mask(at) < 0.4f) continue;
                        _things.Add((at.X, at.Y, one.Is == Built.House ? 2 : 3, one.Number));
                        for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++) taken.Add(((int)(at.X / 12f) + a, (int)(at.Y / 10f) + b));
                        full.Add(new Rect2(at - new Vector2(13f, 19f), new Vector2(26f, 20f)));
                        if (one.Is == Built.House && !string.IsNullOrEmpty(one.Name)) names.Add((one.Name, at));
                    }
            foreach ((string name, float x, float z) in _names) if (Mask(On(x, z)) > 0.4f) names.Insert(0, (name, On(x, z)));
            int kind = 0;
            foreach (Spots all in _standing)
            {
                if (all.Built || all.Every > 0 || all.Thick < 200) continue;
                kind++;
                foreach (Spot one in all.All)
                {
                    Vector2 at = On(one.X / (float)M, one.Z / (float)M);
                    if (Mask(at) < 0.6f || !taken.Add(((int)(at.X / 12f), (int)(at.Y / 10f))) || Art.Any(one.X, one.Z, 5) < 0.18f) continue;
                    _things.Add((at.X, at.Y, kind % 2 == 1 ? 0 : 1, one.X));
                }
            }
            _things.Sort((a, b) => a.Y.CompareTo(b.Y));
            foreach ((string name, Vector2 at) in names)
            {
                float wide = Words.Wide(name, 13f) + 6f;
                foreach (Vector2 beside in new[] { new Vector2(-wide * 0.5f, 3f), new Vector2(-wide * 0.5f, -36f), new Vector2(15f, -14f), new Vector2(-15f - wide, -14f) })
                {
                    Rect2 box = new Rect2(at + beside, new Vector2(wide, 15f));
                    if (box.Position.X < X || box.End.X > X + W || box.End.Y > Y + H || full.Exists(other => other.Intersects(box))) continue;
                    full.Add(box);
                    _said.Add((name, new Vector2(box.GetCenter().X, box.Position.Y + 12f)));
                    break;
                }
            }
        }

        /// <summary>How far beside the edge of a path, in metres, and smooth between the corners of the land.</summary>
        private float Path(int x, int z)
        {
            float gx = Mathf.Clamp((x + _land.Wide / 2f) / _land.Cell, 0f, _land.Cells - 0.01f), gz = Mathf.Clamp((z + _land.Wide / 2f) / _land.Cell, 0f, _land.Cells - 0.01f);
            int i = (int)gx, j = (int)gz;
            return Mathf.Lerp(Mathf.Lerp(_land.PathAt(i, j), _land.PathAt(i + 1, j), gx - i), Mathf.Lerp(_land.PathAt(i, j + 1), _land.PathAt(i + 1, j + 1), gx - i), gz - j) / M;
        }

        private static float Seen(Journal journal, float x, float z, int i, int j)
        {
            int a = Mathf.FloorToInt(x), b = Mathf.FloorToInt(z);
            float all = 0f;
            for (int v = -1; v <= 1; v++)
                for (int u = -1; u <= 1; u++)
                    if (journal.Seen(a + u, b + v)) all += Mathf.Max(0f, 1.5f - Mathf.Abs(a + u + 0.5f - x)) * Mathf.Max(0f, 1.5f - Mathf.Abs(b + v + 0.5f - z));
            float part = all / 4f - 0.16f - 0.3f * Rough(i, j, 21f, 3) - 0.16f * Rough(i, j, 7f, 4);
            float edge = Mathf.Min(Mathf.Min(i, W - 1 - i), Mathf.Min(j, H - 1 - j)) / 16f + Rough(i, j, 19f, 5) * 0.6f; // it ends softly before the edge of the paper
            return Mathf.SmoothStep(0.2f, 0.5f, part) * Mathf.SmoothStep(0.1f, 1f, edge);
        }

        /// <summary>Soft spots from 0 to 1, so wide.</summary>
        internal static float Rough(float x, float y, float wide, int layer)
        {
            x /= wide; y /= wide;
            int i = Mathf.FloorToInt(x), j = Mathf.FloorToInt(y);
            float a = Mathf.SmoothStep(0f, 1f, x - i), b = Mathf.SmoothStep(0f, 1f, y - j);
            return Mathf.Lerp(Mathf.Lerp(Art.Any(i, j, layer), Art.Any(i + 1, j, layer), a), Mathf.Lerp(Art.Any(i, j + 1, layer), Art.Any(i + 1, j + 1, layer), a), b);
        }

        /// <summary>The line along which it is so high, in short pieces.</summary>
        private void Level(float[] field, float level, List<Vector2> into)
        {
            const int S = 3;
            Span<Vector2> cuts = stackalloc Vector2[4];
            for (int j = 0; j + S < H; j += S)
                for (int i = 0; i + S < W; i += S)
                {
                    int n = j * W + i;
                    if (_mask[n] < 0.45f) continue;
                    float a = field[n] - level, b = field[n + S] - level, c = field[n + S * W + S] - level, d = field[n + S * W] - level;
                    if (a > 0f == b > 0f && b > 0f == c > 0f && c > 0f == d > 0f) continue;
                    int many = 0;
                    if (a > 0f != b > 0f) cuts[many++] = new Vector2(i + S * a / (a - b), j);
                    if (b > 0f != c > 0f) cuts[many++] = new Vector2(i + S, j + S * b / (b - c));
                    if (c > 0f != d > 0f) cuts[many++] = new Vector2(i + S * d / (d - c), j + S);
                    if (d > 0f != a > 0f) cuts[many++] = new Vector2(i, j + S * a / (a - d));
                    for (int k = 0; k + 1 < many; k += 2) { into.Add(cuts[k] + new Vector2(X, Y)); into.Add(cuts[k + 1] + new Vector2(X, Y)); }
                }
        }

        internal void Draw(Ink ink, Journal journal, int tick)
        {
            if (journal.Places != null) { Row(ink, journal, tick); return; }
            if (_land == null) return;
            Ready(journal, ink);
            ink.At(0f, 0f);
            ink.On.DrawTextureRect(_painted, new Rect2(X, Y, W, H), false, new Color(1f, 1f, 1f, ink.Show));
            void Lines(List<Vector2> all, Color color, float wide) { if (all.Count > 0) ink.On.DrawMultiline(all.ToArray(), ink.Faint(color), wide, true); }
            Lines(_lines, new Color(ink.Dark, 0.2f), 0.8f);
            Lines(_ripples, new Color("4f7f8c") { A = 0.34f }, 0.9f);
            Lines(_coast, new Color(ink.Dark, 0.9f), 1.7f);
            foreach (Vector2[] run in _rails)
            {
                ink.On.DrawPolyline(run, ink.Faint(ink.Dark), 2f, true);
                for (int i = 1; i < run.Length; i++) { Vector2 over = (run[i] - run[i - 1]).Normalized().Orthogonal() * 3.6f; ink.On.DrawLine(run[i] - over, run[i] + over, ink.Faint(ink.Dark), 1.1f, true); }
            }
            foreach ((float x, float y, int what, int number) in _things)
                if (what == 2) ink.House(x, y, 1f, number); else if (what == 3) ink.Boat(x, y + 2f, 0.7f); else ink.Tree(x, y, 0.66f + 0.2f * Art.Any(number, 3, 3), number, what == 0);
            foreach ((string words, Vector2 at) in _said) Name(ink, words, at.X, at.Y, 13f);
            foreach (Journal.Entry one in journal.All)
            {
                if (one.Chapter != Chapter.Wants || one.Done || one.X == Journal.Nowhere) continue;
                Vector2 at = On(one.X / (float)M, one.Z / (float)M).Clamp(new Vector2(X + 20f, Y + 30f), new Vector2(X + W - 20f, Y + H - 6f));
                ink.Flag(at.X, at.Y, 1f, ink.Gold, tick);
                if (one.Who != "" && !_said.Exists(other => other.Words == one.Who && other.At.DistanceTo(at) < 60f)) Name(ink, one.Who, at.X + 8f, at.Y - 31f, 14f);
            }
            if (journal.X != Journal.Nowhere)
            {
                Vector2 at = On(journal.X / (float)M, journal.Z / (float)M);
                ink.Pin(at.X, at.Y, 1f, Ink.Red, tick);
            }
        }

        /// <summary>Words on the map, with a little paper around each letter.</summary>
        private static void Name(Ink ink, string words, float x, float y, float size)
        {
            for (int i = 0; i < 8; i++) ink.Say(words, x + 1.5f * Mathf.Cos(i * 0.785f), y + 1.5f * Mathf.Sin(i * 0.785f), size, new Color(ink.Paper.Lightened(0.2f), 0.55f), 0.5f);
            ink.Say(words, x, y, size, ink.Dark, 0.5f);
        }

        // ------------------------------------------------------------ places, one behind the other
        private static readonly (string[] Words, int What)[] Kinds =
        {
            (new[] { "forest", "wood", "grove", "orchard", "garden" }, 1), (new[] { "lake", "river", "pond", "brook", "bridge", "well" }, 2),
            (new[] { "sea", "harbour", "harbor", "shore", "beach", "island", "bay" }, 3), (new[] { "hill", "mountain", "pass", "cave", "peak", "valley" }, 4),
            (new[] { "tower", "castle", "lighthouse", "mill" }, 5), (new[] { "village", "town", "house", "farm", "street", "square", "inn", "market" }, 6),
        };

        private static int Rows(int many) { return many <= 4 ? 1 : many <= 10 ? 2 : 3; }

        private static Vector2 Spot(int i, int many)
        {
            int rows = Rows(many), each = (many + rows - 1) / rows, row = i / each, of = i % each;
            if (row % 2 == 1) of = each - 1 - of; // there and back, as one writes a long way on one sheet
            float wide = 640f / each;
            return new Vector2(160f + wide * (of + 0.5f), 92f + 380f / rows * (row + 0.56f) + 26f * Mathf.Sin(i * 2.1f + 0.6f));
        }

        private static void Row(Ink ink, Journal journal, int tick)
        {
            IReadOnlyList<Place> all = Places.All;
            int rows = Rows(all.Count);
            float size = Mathf.Min(1.5f, 640f / ((all.Count + rows - 1) / rows) / 165f); // as large as leaves some of the way to be seen
            for (int i = 0; i + 1 < all.Count; i++) // the way: dots, and from the last place that one knows a few that fade
            {
                bool from = journal.Places.Been(all[i].Number), to = journal.Places.Been(all[i + 1].Number);
                if (!from && !to) continue;
                Vector2 a = Spot(i, all.Count), b = Spot(i + 1, all.Count), bend = (b - a).Orthogonal() * 0.13f * (i % 2 == 0 ? 1f : -1f);
                int many = Mathf.CeilToInt(a.DistanceTo(b) / 11f);
                ink.At(0f, 0f);
                for (int k = 1; k < many; k++)
                {
                    float t = k / (float)many, far = from ? t : 1f - t, fade = from && to ? 1f : Mathf.Clamp(1.5f - far * 2.1f, 0f, 1f);
                    Vector2 at = a.Lerp(b, t) + bend * Mathf.Sin(t * Mathf.Pi);
                    bool Over(Vector2 place) { Vector2 off = at - place; return Mathf.Abs(off.X) < 62f * size && off.Y > -26f * size && off.Y < 62f * size; }
                    if (Over(a) || Over(b)) continue; // not through a drawing, and not through its name
                    ink.Dot(at.X, at.Y, 2.2f, new Color(Ink.Red, 0.85f * fade));
                }
            }
            for (int i = 0; i < all.Count; i++)
            {
                if (!journal.Places.Been(all[i].Number)) continue;
                Vector2 at = Spot(i, all.Count);
                Scene(ink, all[i], at, size);
                ink.Say(all[i].Name, at.X, at.Y + 54f * size, 17f, ink.Dark, 0.5f, 640f / Mathf.Min(all.Count, 5) + 40f);
                Journal.Entry waits = journal.Of(Chapter.Wants).Find(one => !one.Done && one.Place == all[i].Number);
                if (waits != null)
                {
                    ink.Flag(at.X + 38f * size, at.Y - 2f, 1.1f, ink.Gold, tick);
                    Name(ink, waits.Who, at.X + 50f * size, at.Y - 36f, 15f);
                }
                if (journal.Places.Here == null || journal.Places.Here.Number != all[i].Number) continue;
                ink.Pin(at.X - 34f * size, at.Y + 14f * size, 1.2f, Ink.Red, tick);
            }
        }

        private static void Scene(Ink ink, Place place, Vector2 at, float size)
        {
            string own = "map-" + place.Name.ToLowerInvariant().Replace(' ', '-'), name = place.Name.ToLowerInvariant();
            int n = place.Number, what = 0;
            foreach ((string[] words, int kind) in Kinds) foreach (string word in words) if (what == 0 && name.Contains(word)) what = kind;
            ink.At(at.X, at.Y, size);
            Color ground = what == 2 || what == 3 ? new Color("a9cacb") : what == 4 ? new Color("d9c79a") : new Color("c9d09b");
            ink.Wash(0f, 8f, 64f, 29f, new Color(ground, 0.75f), n);
            ink.Wash(-8f, 12f, 40f, 15f, new Color(ground.Darkened(0.08f), 0.5f), n + 4);
            if (ink.Art.Has(own)) { ink.At(0f, 0f); ink.Art.DrawInto(own, new Rect2(ink.Off + at - new Vector2(60f, 62f) * size, new Vector2(120f, 92f) * size), new Color(1f, 1f, 1f, ink.Show)); return; }
            void Trees(int many, float from, float to, float y, bool fir) { for (int k = 0; k < many; k++) ink.Tree(at.X + (from + (to - from) * (k + 0.5f) / many) * size, at.Y + (y + 9f * Art.Any(n, k, 8)) * size, (1.05f + 0.5f * Art.Any(n, k, 9)) * size, n * 9 + k, fir); }
            switch (what)
            {
                case 1: Trees(6, -52f, 52f, -6f, true); Trees(5, -44f, 46f, 9f, n % 2 == 0); break;
                case 2: Trees(3, -56f, -20f, -8f, true); ink.Waves(at.X + 6f * size, at.Y + 16f * size, 1.15f * size, new Color("4f7f8c")); ink.Waves(at.X + 30f * size, at.Y + 4f * size, 0.9f * size, new Color("4f7f8c")); Trees(2, 34f, 60f, -6f, false); break;
                case 3: ink.Waves(at.X - 24f * size, at.Y + 6f * size, 1.1f * size, new Color("4f7f8c")); ink.Waves(at.X + 26f * size, at.Y + 24f * size, 1.1f * size, new Color("4f7f8c")); ink.Boat(at.X + 12f * size, at.Y + 8f * size, 1.7f * size); break;
                case 4: ink.Hill(at.X + 22f * size, at.Y, 1.15f * size, new Color("cdbb93")); ink.Hill(at.X - 16f * size, at.Y + 8f * size, 1.5f * size, new Color("dcca9f")); Trees(3, 14f, 52f, 10f, true); break;
                case 5: ink.Hill(at.X, at.Y + 10f * size, 1.5f * size, new Color("cfd0a0")); ink.Tower(at.X, at.Y - 22f * size, 1.05f * size); Trees(3, -54f, -24f, 6f, true); break;
                case 6: ink.House(at.X - 28f * size, at.Y - 2f * size, 1.15f * size, n * 5 + 1); ink.House(at.X + 24f * size, at.Y - 4f * size, 1.1f * size, n * 5 + 2); ink.House(at.X - 3f * size, at.Y + 13f * size, 1.4f * size, n * 5 + 3); Trees(2, 38f, 60f, 6f, false); break;
                default: ink.Hill(at.X + 18f * size, at.Y + 2f * size, 1.2f * size, new Color("cfd0a0")); Trees(2, -50f, -14f, 2f, false); Trees(2, 20f, 54f, 8f, true); break;
            }
        }
    }
}
