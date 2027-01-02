// Photographs of real rock, bark, planks and ground. The studio lays them into a game when the person wants them: Assets/Photos, and in it PHOTOS.txt with a line for each, such as
//   rock: rock_face_03, 2.7 m, 0.95       which photograph, how wide the piece is that it shows, and how much its light and dark count (0: only how it feels)
// Only the looks that are as real as it gets wear them (Surfaces.cs). The kit goes on painting: moss, wet, patches, where one ground ends and the next begins. A photograph says what paint cannot:
// how much lighter or darker each grain is than the mean of them all, which way it leans, how rough it is and how much in the shade. What is made keeps the colour of the game, and the ground
// meets that of the photograph half way (HalfWay). Without the folder nothing is different.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Godot;

namespace Game.Runtime
{
    internal static class Photos
    {
        /// <summary>Of what there can be one: a folder with colour.jpg, normal.jpg, arm.jpg (shade, roughness, metal) and height.jpg.</summary>
        internal static readonly string[] Names = { "grass", "pasture", "path", "soil", "forest", "sand", "pebbles", "snow", "rock", "cliffs", "stone", "cobbles", "plaster", "tiles", "planks", "bark", "brick", "iron", "cloth" };

        private sealed class Photo
        {
            public string Name, Wrong;
            public float Metres, Counts;
            public Color Own; // its mean, in light
            public Image Seen, Felt;
        }

        private static Photo[] _all;
        private static bool _listed, _few;
        private static Texture2DArray _seen, _felt;
        private static readonly StringName SeenName = "photos_seen", FeltName = "photos_felt";

        internal static bool Any { get { return _all is { Length: > 0 }; } }
        internal static bool Has(string name) { return Any && Array.Exists(_all, one => one.Name == name); }

        /// <summary>Once, before the shaders are written. Whatever cannot be read is left out and said, and its surface is painted as it always was.</summary>
        internal static void Load(bool modest)
        {
            if (_all != null) return;
            _all = Listed(); _few = modest;
            if (_all.Length == 0) return;
            Parallel.ForEach(_all, one =>
            {
                try { Develop(one, modest ? 512 : 1024); }
                catch (Exception wrong) { one.Wrong = wrong.Message; }
            });
            foreach (Photo one in _all) if (one.Wrong != null) GD.Print($"photos: {one.Name} is left out. {one.Wrong}");
            _all = _all.Where(one => one.Wrong == null).ToArray();
            if (_all.Length == 0) return;
            _seen = Pile(one => one.Seen); _felt = Pile(one => one.Felt);
            foreach (Photo one in _all) { one.Seen.Dispose(); one.Felt.Dispose(); one.Seen = one.Felt = null; }
        }

        /// <summary>One texture for all of them: a surface may look into a few only, and a Mac has the fewest.</summary>
        private static Texture2DArray Pile(Func<Photo, Image> of)
        {
            Texture2DArray made = new Texture2DArray();
            made.CreateFromImages(new Godot.Collections.Array<Image>(_all.Select(of)));
            return made;
        }

        internal static void Give(Shader to)
        {
            if (!Any) return;
            to.SetDefaultTextureParameter(SeenName, _seen); to.SetDefaultTextureParameter(FeltName, _felt);
        }

        private static Photo[] Listed()
        {
            using Stream file = typeof(Photos).Assembly.GetManifestResourceStream("Text/PHOTOS");
            if (file == null) return Array.Empty<Photo>();
            _listed = true;
            using StreamReader reader = new StreamReader(file);
            Dictionary<string, Photo> found = new Dictionary<string, Photo>();
            while (reader.ReadLine() is string line)
            {
                string[] sides = line.Split(':', 2), says = sides[^1].Split(',');
                string name = sides[0].Trim();
                if (sides.Length < 2 || says.Length < 3 || Array.IndexOf(Names, name) < 0) continue;
                bool Number(string word, out float number) { return float.TryParse(word.Replace("m", "").Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out number); }
                if (Number(says[1], out float metres) && metres > 0.01f && Number(says[2], out float counts)) found[name] = new Photo { Name = name, Metres = metres, Counts = Mathf.Clamp(counts, 0f, 1f) };
            }
            return Names.Where(found.ContainsKey).Select(name => found[name]).ToArray();
        }

        // ---- from four files to two pictures ----

        private static readonly float[] Light = Enumerable.Range(0, 256).Select(i => i <= 10 ? i / 3294.6f : MathF.Pow((i / 255f + 0.055f) / 1.055f, 2.4f)).ToArray();
        private static readonly byte[] Shown = Enumerable.Range(0, 4096).Select(i => i / 4095f).Select(l => (byte)MathF.Round(255f * (l < 0.0031308f ? l * 12.92f : 1.055f * MathF.Pow(l, 1f / 2.4f) - 0.055f))).ToArray();
        private const float Most = 4f; // so many times as bright as the mean a grain can be

        private static string Of(Photo one, string what) { return typeof(Photos).Assembly.GetManifestResourceNames().FirstOrDefault(file => file.Replace('\\', '/') == $"Photos/{one.Name}/{what}"); }

        private static byte[] Read(Photo one, string what, int side, Image.Format format)
        {
            string name = Of(one, what) ?? throw new IOException($"There is no {what}.jpg.");
            using Stream stream = typeof(Photos).Assembly.GetManifestResourceStream(name);
            byte[] all = new byte[stream.Length];
            stream.ReadExactly(all);
            using Image image = new Image();
            bool whole = all.Length > 4 && all[0] == 0xFF && all[1] == 0xD8 && all[^2] == 0xFF && all[^1] == 0xD9; // before Godot complains of it in the log
            if (!whole || image.LoadJpgFromBuffer(all) != Error.Ok || image.IsEmpty()) throw new IOException($"Its {what}.jpg is damaged.");
            if (image.GetWidth() != side || image.GetHeight() != side) image.Resize(side, side, Image.Interpolation.Cubic);
            image.Convert(format);
            return image.GetData();
        }

        /// <summary>Seen: how many times as bright as the mean, a quarter of it, and how high. Felt: which way it leans, how much rougher than the mean, how much light comes there. Both with their
        /// smaller sizes, reckoned in light and not in the numbers of a file, or rock would be darker the farther away it is.</summary>
        private static void Develop(Photo one, int side)
        {
            byte[] colour = Read(one, "colour", side, Image.Format.Rgb8), normal = Read(one, "normal", side, Image.Format.Rgb8), arm = Read(one, "arm", side, Image.Format.Rgb8), height = Of(one, "height") == null ? null : Read(one, "height", side, Image.Format.L8);
            int many = side * side;
            if (height == null) // not each has one: then what is dark lies low
            {
                height = new byte[many];
                for (int i = 0; i < many; i++) height[i] = (byte)((colour[3 * i] * 3 + colour[3 * i + 1] * 6 + colour[3 * i + 2]) / 10);
            }
            double r = 0, g = 0, b = 0, x = 0, y = 0, rough = 0;
            int[] highs = new int[256], shades = new int[256];
            for (int i = 0, k = 0; i < many; i++, k += 3)
            {
                r += Light[colour[k]]; g += Light[colour[k + 1]]; b += Light[colour[k + 2]]; x += normal[k]; y += normal[k + 1]; shades[arm[k]]++; rough += arm[k + 1]; highs[height[i]]++;
            }
            one.Own = new Color((float)(r / many), (float)(g / many), (float)(b / many));
            float red = (float)(many / Math.Max(r, 1.0)), green = (float)(many / Math.Max(g, 1.0)), blue = (float)(many / Math.Max(b, 1.0)), lit = 255f / Math.Max(1, At(shades, many * 8 / 10)), even = (float)(rough / many), counts = one.Counts, white = (float)(many / Math.Max(0.3 * r + 0.59 * g + 0.11 * b, 1.0)),
                share = one.Name == "cliffs" ? 0.33f : 0.5f; // half of a cliff is moss in the shade: what a game calls rock are its ledges, and they are not white

            int dx = 128 - (int)Math.Round(x / many), dy = 128 - (int)Math.Round(y / many), low = At(highs, many / 100), high = Math.Max(low + 1, At(highs, many - many / 100));
            ushort[][] bright = { new ushort[many], new ushort[many], new ushort[many] };
            byte[][] rest = { new byte[many], new byte[many], new byte[many], new byte[many], new byte[many] }; // how high, leans across, leans down, how rough, how much light
            for (int i = 0, k = 0; i < many; i++, k += 3)
            {
                // how bright it is counts whole, its colour half: beside moss grey stone is pink, when one asks each colour for its own mean
                float cr = Light[colour[k]], cg = Light[colour[k + 1]], cb = Light[colour[k + 2]], grey = (0.3f * cr + 0.59f * cg + 0.11f * cb) * white;
                bright[0][i] = Kept(1f + (share * (grey + cr * red) - 1f) * counts); bright[1][i] = Kept(1f + (share * (grey + cg * green) - 1f) * counts); bright[2][i] = Kept(1f + (share * (grey + cb * blue) - 1f) * counts);
                rest[0][i] = Byte((height[i] - low) * 255 / (high - low)); rest[1][i] = Byte(normal[k] + dx); rest[2][i] = Byte(normal[k + 1] + dy);
                rest[3][i] = Byte((int)(128f + (arm[k + 1] - even) * 0.5f)); rest[4][i] = Byte((int)(arm[k] * lit));
            }
            int all = 0;
            for (int wide = side; wide > 0; wide /= 2) all += wide * wide * 4;
            byte[] seen = new byte[all], felt = new byte[all];
            for (int wide = side, at = 0; wide > 0; wide /= 2)
            {
                for (int i = 0; i < wide * wide; i++, at += 4)
                {
                    seen[at] = Shown[bright[0][i] >> 4]; seen[at + 1] = Shown[bright[1][i] >> 4]; seen[at + 2] = Shown[bright[2][i] >> 4]; seen[at + 3] = rest[0][i];
                    felt[at] = rest[1][i]; felt[at + 1] = rest[2][i]; felt[at + 2] = rest[3][i]; felt[at + 3] = rest[4][i];
                }
                int half = wide / 2;
                for (int v = 0; v < half; v++) for (int u = 0; u < half; u++)
                {
                    int to = v * half + u, from = 2 * v * wide + 2 * u;
                    foreach (ushort[] row in bright) row[to] = (ushort)((row[from] + row[from + 1] + row[from + wide] + row[from + wide + 1] + 2) >> 2);
                    foreach (byte[] row in rest) row[to] = (byte)((row[from] + row[from + 1] + row[from + wide] + row[from + wide + 1] + 2) >> 2);
                }
            }
            one.Seen = Image.CreateFromData(side, side, true, Image.Format.Rgba8, seen);
            one.Felt = Image.CreateFromData(side, side, true, Image.Format.Rgba8, felt);
        }

        private static ushort Kept(float much) { return (ushort)Math.Clamp(much * (65535f / Most), 0f, 65535f); }
        private static byte Byte(int much) { return (byte)Math.Clamp(much, 0, 255); }
        private static int At(int[] many, int first) { int i = 0; for (int sum = many[0]; sum <= first && i < 255; sum += many[i]) i++; return i; }

        /// <summary>The colour of a game and that of the photograph meet half way: a painted meadow is brighter than any real one, and painted sand is nearly white. paint: so much of it the shader leaves,
        /// on the whole. tint: how much of the photograph's own tint comes along. Little of it for grass: among its blades lie so many dead ones that each photograph is brown in the mean.</summary>
        internal static Color HalfWay(string name, Color of, float paint, float tint = 0.5f)
        {
            if (!Any || Array.Find(_all, one => one.Name == name) is not Photo photo) return of;
            Color light = of.SrgbToLinear(), own = photo.Own * (1f / paint);
            float mine = Mathf.Max(0.001f, Bright(light)), its = Mathf.Max(0.001f, Bright(own)), to = 0.5f * (mine + its);
            light = (light * (to / mine)).Lerp(own * (to / its), tint);
            return new Color(Mathf.Min(1f, light.R), Mathf.Min(1f, light.G), Mathf.Min(1f, light.B)).LinearToSrgb();
        }
        private static float Bright(Color light) { return 0.3f * light.R + 0.59f * light.G + 0.11f * light.B; }

        // ---- what is asked for ----

        private static readonly SortedSet<string> _asked = new SortedSet<string>(StringComparer.Ordinal);
        private static int _said;

        internal static int Used; // a bit for each thing of Made that a model was made of
        private static readonly (Made Of, string Name)[] Needs = { (Made.Plaster, "plaster"), (Made.Plaster, "brick"), (Made.Stone, "stone"), (Made.Tile, "tiles"), (Made.Wood, "planks"), (Made.Painted, "planks"), (Made.Bark, "bark"), (Made.Rock, "rock") };

        /// <summary>A surface of this kind is in the game. The studio reads from the log which photographs a game needs, and leaves the others out of it.</summary>
        internal static void Ask(string name)
        {
            if (_listed && _asked.Add(name) && name is "grass" or "rock") _asked.Add(name == "grass" ? "pasture" : "cliffs"); // what they look like from far away
        }

        /// <summary>In each frame: one line whenever something new was asked for.</summary>
        internal static void Say()
        {
            if (!_listed) return;
            foreach ((Made of, string name) in Needs) if ((Used >> (int)of & 1) != 0) _asked.Add(name);
            if (_asked.Count == _said) return;
            _said = _asked.Count;
            GD.Print("[photos] " + string.Join(' ', _asked));
        }

        // ---- in the shaders ----

        /// <summary>For a shader that wears them, behind Stuff: which layer is whose (-1: there is none, and it stays painted), how many metres each is wide, and how one looks at them.</summary>
        internal static string Words { get { return Any ? Layers + Looking : ""; } }
        private static string Layers
        {
            get
            {
                StringBuilder says = new StringBuilder($"\nconst bool FEW = {(_few ? "true" : "false")}; "); // a small computer looks once where others look four times
                foreach (string name in Names) says.Append($"const float {name.ToUpperInvariant()} = {Array.FindIndex(_all, one => one.Name == name)}.0; ");
                says.Append($"const float METRES[{_all.Length}] = {{ ").Append(string.Join(", ", _all.Select(one => one.Metres.ToString("0.0###", CultureInfo.InvariantCulture)))).Append(" };");
                return says.ToString();
            }
        }

        private const string Looking = @"
uniform sampler2DArray photos_seen : source_color, repeat_enable, filter_linear_mipmap_anisotropic; uniform sampler2DArray photos_felt : repeat_enable, filter_linear_mipmap_anisotropic;
struct Photo { vec3 c; float high; vec2 rise; float rough; float shade; float there; }; // how many times as bright as the mean; how high; how much higher the pixel beside and the one above are, in metres; how much rougher; how much light; and whether there is one
Photo unworn() { return Photo(vec3(1.0), 0.5, vec2(0.0), 0.0, 1.0, 0.0); }
Photo mixed(Photo a, Photo b, float w) { return Photo(mix(a.c, b.c, w), mix(a.high, b.high, w), mix(a.rise, b.rise, w), mix(a.rough, b.rough, w), mix(a.shade, b.shade, w), mix(a.there, b.there, w)); }
// One piece of a photograph. turn and by: each is turned and shifted in its own way. p: where, in metres, right and up: how far it is to the pixel beside and to the one above
Photo piece(float of, float wide, mat2 turn, vec2 by, vec2 p, vec2 right, vec2 up) {
  vec2 x = turn * right, y = turn * up; vec3 spot = vec3(turn * p / wide + by, of);
  vec4 c = textureGrad(photos_seen, spot, x / wide, y / wide), f = textureGrad(photos_felt, spot, x / wide, y / wide); vec2 slope = f.xy * 2.0 - 1.0; slope = vec2(-slope.x, slope.y) / max(0.35, sqrt(max(0.0, 1.0 - dot(slope, slope))));
  return Photo(c.rgb * 4.0, c.a, vec2(dot(slope, x), dot(slope, y)), f.z * 2.0 - 1.0, f.w, 1.0); }
// turns: how far each piece is turned against the one beside it. 0: it is laid in rows, and goes on along them only. -1: boards and bark, along the grain only. -2: tiles, where each has its place: always the same piece
Photo turned(float of, float wide, float i, float turns, vec2 p, vec2 right, vec2 up) { vec2 s = vec2(cos(i * max(turns, 0.0)), sin(i * max(turns, 0.0))); return piece(of, wide, mat2(s, vec2(-s.y, s.x)), i * vec2(turns < 0.0 ? 0.0 : 0.7549, turns == 0.0 ? 0.0 : 0.5698), p, right, up); }
float wins(float a, float b, float w) { return w <= 0.0 ? 0.0 : w >= 1.0 ? 1.0 : smoothstep(-0.1, 0.1, 2.0 * w - 1.0 + b - a); } // no mean of two stones: what lies higher is seen, and what is left of the light and dark of a photograph is all of it
// It lies there in pieces, and where two of them meet the higher grain lies on top: so nothing comes back in rows
Photo strewn(float of, float wide, float turns, vec2 p, vec2 right, vec2 up) {
  if (FEW || turns < -1.5) return turned(of, wide, 0.0, turns, p, right, up);
  vec2 large = vec2(turns < 0.0 ? 0.0 : 0.45, 0.45) / wide; float k = both(p * large + of * 5.3 + wide, right * large, up * large).g * 8.0, i = floor(k), w = clamp((k - i - 0.25) * 2.0, 0.0, 1.0);
  if (w <= 0.0) return turned(of, wide, i, turns, p, right, up); Photo b = turned(of, wide, i + 1.0, turns, p, right, up); if (w >= 1.0) return b;
  Photo a = turned(of, wide, i, turns, p, right, up); return mixed(a, b, wins(a.high, b.high, w)); }
// As large as it is, and from some steps away another one of it that shows much more, or the same seven times as large: from there one sees no grain, and still no slope is even.
// again: how strongly it counts
Photo photo(float of, float from_far, float much, float again, float turns, vec2 p, vec2 right, vec2 up) {
  if (of < 0.0 || much < 0.01) return unworn();
  float wide = METRES[int(of)], more = from_far < 0.0 ? wide * 7.0 : METRES[int(from_far)], px = max(length(right), length(up)), near = seen(wide * 0.12, px), away = again * mix(from_far < 0.0 || FEW ? 0.0 : 0.4, 1.0, smoothstep(0.008, 0.04, px)) * seen(more * 0.2, px); Photo a = unworn();
  if (near > 0.0) a = mixed(a, strewn(of, wide, turns, p, right, up), near * (1.0 - 0.3 * smoothstep(0.008, 0.04, px) * away));
  if (away > 0.01) { Photo b = strewn(from_far < 0.0 ? of : from_far, more, turns, p, right, up); a.c *= mix(vec3(1.0), b.c, away); a.rise += b.rise * away; a.rough += b.rough * away; a.shade *= mix(1.0, b.shade, away); a.there = max(a.there, away); }
  return a; }
// From three sides, so that nothing is stretched where it is steep
Photo photo_around(float of, float from_far, float much, vec3 p, vec3 face, vec3 right, vec3 up) {
  if (of < 0.0 || much < 0.01) return unworn();
  vec3 w = pow(abs(face), vec3(5.0)); w = max(w / (w.x + w.y + w.z) - 0.12, 0.0); w /= w.x + w.y + w.z; Photo all = photo(of, from_far, w.y, 1.0, 2.4, p.xz, right.xz, up.xz); Photo one;
  if (w.x > 0.01) { one = photo(of, from_far, 1.0, 1.0, 2.4, p.zy, right.zy, up.zy); all = mixed(all, one, wins(all.high, one.high, w.x / (w.x + w.y))); }
  if (w.z > 0.01) { one = photo(of, from_far, 1.0, 1.0, 2.4, p.xy, right.xy, up.xy); all = mixed(all, one, wins(all.high, one.high, w.z)); } all.rise *= 1.5; return all; }
// Where one ground ends and the next begins, what stands higher there looks out of the other: stones out of sand, tufts out of a path
float meets(inout Photo on, Photo next, float w) {
  w = mix(w, wins(on.high, next.high, w), max(on.there, next.there)); on = mixed(on, next, w); return w; }
";

        /// <summary>How rock stands out of a meadow when there is a photograph of it: that has layers and cracks of its own, and painted ones over them looked drawn.</summary>
        internal const string Stands = @"  what = vec4(0.5, 0.5, 0.0, smoothstep(0.85, 0.75, lies)); return bush * (1.0 - what.w); }
";

        /// <summary>In the shader of the ground, once it knows how much of what lies where. What lies under something else is not looked at, and what is small is painted only where there is no photograph of it.</summary>
        internal static string Ground { get { return Any ? Grounds : ""; } }
        private const string Grounds = @"
  float free_ = 1.0 - snowed, paths_ = trod * free_; free_ *= 1.0 - trod; float soils_ = tilled * free_; free_ *= 1.0 - tilled; float rocks_ = what.w * free_; free_ *= 1.0 - what.w; float sands_ = beach * free_; free_ *= 1.0 - beach; float woods_ = under * free_; free_ *= 1.0 - under;
  Photo on = photo(GRASS, PASTURE, free_, 0.8, 2.4, at.xz, right.xz, above.xz); under = meets(on, photo(FOREST, -1.0, woods_, 0.5, 2.4, at.xz, right.xz, above.xz), under); beach = meets(on, photo(SAND, -1.0, sands_, 0.5, 2.4, at.xz, right.xz, above.xz), beach);
  what.w = meets(on, photo_around(ROCK, CLIFFS, rocks_, at, up, right, above), what.w); tilled = meets(on, photo(SOIL, -1.0, soils_, 0.5, 2.4, at.xz, right.xz, above.xz), tilled);
  trod = meets(on, photo(PATH, -1.0, paths_, 0.5, 2.4, at.xz, right.xz, above.xz), trod); snowed = meets(on, photo(SNOW, -1.0, snowed, 0.5, 2.4, at.xz, right.xz, above.xz), snowed);
  close *= 1.0 - on.there; tiny *= 1.0 - on.there; grit = mix(grit, 0.5, on.there); fine += (0.5 - on.high) * 0.7 * on.there; // and moss and patches go by what lies high and what lies low in it
";

        /// <summary>And at its end.</summary>
        internal static string Grain { get { return Any ? Grains : ""; } }
        private const string Grains = @"  c *= on.c; rough = clamp(rough + on.rough * (1.0 - damp), 0.04, 1.0); rise += on.rise; AO = on.shade; AO_LIGHT_AFFECT = 0.5;
";

        /// <summary>In the shader of what is made, before it asks what a surface is. Where there is a photograph of it, the small things in the paint are left out as if one saw them from far away.</summary>
        internal static string Things { get { return Any ? Thing : "  const float painted = 1.0;\n"; } }
        private const string Thing = @"
  float of_ = -1.0, turns_ = 0.0; vec3 dx_ = dFdx(onto), dy_ = dFdy(onto); bool flat_lies = f.y > max(f.x, f.z) + 0.03;
  vec3 row_ = !flat_lies && f.x > f.z + 0.03 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0), sink_ = flat_lies ? vec3(0.0, 0.0, -1.0) : vec3(0.0, -1.0, 0.0); // which way a row goes, and which way down: a picture has its rows from the top
  if (what == 1.0) { of_ = PLASTER; turns_ = 2.4; }
  else if (what == 2.0 && grown > 0.0) of_ = STONE;
  else if (what == 3.0) { of_ = TILES; turns_ = -2.0; row_ = vec3(0.0, 0.0, 1.0); sink_ = vec3(sign(-(dFdx(there.y) * dx_.x + dFdy(there.y) * dy_.x) + 1e-9), 0.0, 0.0); }
  else if (what == 4.0 || what == 16.0) { of_ = PLANKS; turns_ = -1.0; float way_ = grown > 3.0 ? grown - 3.0 : grown;
    if (way_ == 1.0) { sink_ = vec3(1.0, 0.0, 0.0); row_ = f.y > f.z + 0.03 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0); } else if (way_ == 3.0) { sink_ = vec3(0.0, 0.0, 1.0); row_ = f.y > f.x + 0.03 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0); }
    else { sink_ = vec3(0.0, 1.0, 0.0); row_ = f.x > f.z + 0.03 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0); } }
  vec2 spot_ = vec2(dot(onto, row_), dot(onto, sink_)), aside_ = vec2(dot(dx_, row_), dot(dx_, sink_)), over_ = vec2(dot(dy_, row_), dot(dy_, sink_));
  if (what == 15.0) { of_ = BARK; turns_ = -1.0; spot_ = vec2(atan(onto.x, onto.z) * 0.31831, -onto.y * 1.6); aside_ = dFdx(spot_); over_ = dFdy(spot_); aside_.x -= 2.0 * round(aside_.x * 0.5); over_.x -= 2.0 * round(over_.x * 0.5); } // once around it, and no seam where it meets itself
  Photo on; if (what == 17.0) on = photo_around(ROCK, -1.0, 1.0, onto + vec3(root.x, 0.0, root.y) * 0.37, f, dx_, dy_); // a stone as one finds it has no rows
  else on = photo(of_, -1.0, 1.0, 0.0, turns_, spot_ + fract(root * vec2(0.37, 0.61)) * 7.0, aside_, over_); if (leaps) on.rise = vec2(0.0);
  if (what == 1.0) on.shade = mix(1.0, on.shade, 0.35); // a wall of lime is almost even, also in the shade
  if (what == 16.0) on.there = 0.0; // boards with paint on them are painted, and one feels the wood below it (Bared)
  float painted = 1.0 - on.there; if (what != 1.0) px = mix(px, 10.0, on.there); fine *= painted; // plaster keeps its hair cracks
  if (what == 2.0 || what == 3.0) wide += (0.5 - on.high) * 0.25 * on.there; // moss sits where it is deep
";

        /// <summary>Boards with paint on them: the light and dark of bare wood is seen where the paint is off.</summary>
        internal static string Bared { get { return Any ? " on.c = mix(vec3(1.0), on.c, bare); on.shade = mix(1.0, on.shade, 0.3 + 0.7 * bare); on.rise *= 0.5 + 0.5 * bare;" : ""; } }

        /// <summary>And when all its colours are mixed. Lean: the slope of a surface is that of the paint and that of the photograph.</summary>
        internal static string Worn { get { return Any ? "  c *= on.c; rough = clamp(rough + on.rough, 0.04, 1.0); AO = on.shade; AO_LIGHT_AFFECT = 0.5;\n" : ""; } }
        internal static string Lean { get { return Any ? "leant(face, VERTEX, vec2(dFdx(h), dFdy(h)) + on.rise)" : "bent(face, VERTEX, h)"; } }

        /// <summary>The bricks where the plaster has come off.</summary>
        internal const string Bricks = @"      vec2 s = vec2(q.x, -q.y); c = mix(c, vec3(0.31, 0.13, 0.08), bare); on = mixed(on, piece(BRICK, METRES[int(BRICK)], mat2(1.0), vec2(0.0), s, dFdx(s), dFdy(s)), bare); h = mix(h, -0.02, bare); }
";

        /// <summary>A street of cobbles: each stone and what lies between them is in the photograph.</summary>
        internal const string Stones = @"  Photo on = photo(COBBLES, -1.0, 1.0, 0.3, 0.0, at.xz, dFdx(at.xz), dFdy(at.xz)); float joint = smoothstep(0.2, 0.5, on.high), any = 0.5; vec2 slope = vec2(0.0);
";
        internal const string Cobbled = "  c *= 0.84 * on.c;\n";
        internal const string Trodden = "  rise = on.rise; rough = clamp(rough + on.rough * (1.0 - soaked), 0.03, 1.0); AO = on.shade; AO_LIGHT_AFFECT = 0.5;\n";

        /// <summary>The bark of a spruce: once around the trunk, and no seam where it meets itself.</summary>
        internal static string Trunk { get { return Has("bark") ? Barks : ""; } }
        private const string Barks = @"
    vec2 p = vec2(turn * 0.03125, -onto.y * 1.6), right = dFdx(p), up = dFdy(p); right.x -= 2.0 * round(right.x * 0.5); up.x -= 2.0 * round(up.x * 0.5); Photo on = mixed(unworn(), piece(BARK, 2.0, mat2(1.0), fract(root * vec2(0.37, 0.61)), p, right, up), seen(0.25, px)); fine *= 1.0 - on.there; grit = mix(grit, 0.5, on.there);";
        internal static string Barked { get { return Has("bark") ? "    c *= on.c; rough = clamp(rough + on.rough, 0.04, 1.0); AO = on.shade; NORMAL = leant(NORMAL, VERTEX, on.rise);\n" : ""; } }
    }
}
