// What the world is made of when it is drawn as it is ("real" and "model" in Style.cs): plaster, cut stone, tiles, wood, iron, glass, leaves, cloth and skin, a sky
// that lights everything, water that shows it, and an eye that gets used to the dark. Nobody who builds a view has to think of it: a Model guesses from the colour
// of a thing what it is made of, and the kit says it where that would be wrong:   m.Is = Made.Cloth;  ...  m.Is = Made.Guessed;
// There is no picture of a surface in here: each is reckoned in the shader, in metres on the thing itself, and becomes even where it is too far away to be seen.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    /// <summary>What a thing is made of. Only the styles that are as real as it gets ask for it. The shaders and the photographs know each by its number: a new one comes at the end.</summary>
    internal enum Made
    {
        Guessed = -1, Paint, Plaster, Stone, Tile, Wood, Iron, Glass, Green, Cloth, Skin, Leaves, Needles, Hair, Eye, Worn, Bark,
        Painted, // 16: boards with paint on them. A photograph of old planks gives them only how they feel (high, leaning, rough): its light and dark are those of bare wood, and count where the paint is off (bare)
        Rock,    // 17: a stone as one finds it, and no masonry. A photograph of rock lies around it from three sides, never one of a wall
        Fur, Silk // 18, 19: the coat of an animal; thin cloth that the light goes through, such as a kite
    }

    public sealed partial class Model
    {
        /// <summary>What the following is made of. Without it the colour says it.</summary>
        internal Made Is = Made.Guessed;
        internal Color? Walls, Tiles; // the two colours of a house, which no guess tells apart
        internal Vector2 Covers;      // and how much of the ground it covers
        internal static (Color Skin, Color Hair)? Who; // while somebody is made
        private int _grain = 2, _laid; // along which of its sides the wood has grown: 1 x, 2 y, 3 z, and 3 more for boards that are one piece. _laid: when somebody has said it, and not the shape
        private Vector3 _foot;
        private readonly List<float> _made = new List<float>(), _hangs = new List<float>();
        private Vector4? _hang; // of a twig: its middle, and at which height of the trunk its branch begins, or NoBranch
        private const float NoBranch = -99f;
        private static readonly Color Pane = new Color("7f9fb5");

        private void Remember(Vector3 at, Color color)
        {
            Made what = Is != Made.Guessed ? Is : Guess(color); at -= _foot;
            bool wall = what != Made.Stone || Is == Made.Stone || Near(color, Space.Stone); // a wall has the colour of the kit's stone. Everything else that is grey stays painted
            if (wall) Photos.Used |= 1 << (int)what;
            _made.Add(at.X); _made.Add(at.Y); _made.Add(at.Z); _made.Add((int)what + (what == Made.Cloth && Who != null ? 0.5f : wall ? 0.1f * _grain : 0f)); // half: somebody wears it
            if (_hang is not Vector4 hang) return;
            while (_hangs.Count < _made.Count - 4) _hangs.Add(0f);
            _hangs.Add(hang.X); _hangs.Add(hang.Y); _hangs.Add(hang.Z); _hangs.Add(hang.W);
        }

        /// <summary>From where each twig hangs, for all points, or nothing when there is none.</summary>
        private float[] Hangs() { if (_hangs.Count > 0) while (_hangs.Count < _made.Count) _hangs.Add(0f); return _hangs.ToArray(); }

        /// <summary>From here on boards with paint on them, such as a door, a shutter, the hull of a boat. foot: the middle of their foot, where the paint is scuffed. They lie along the longest side of
        /// a Block and stand upright in everything else, or along: 1 x, 2 y, 3 z. one: a frame or a bar, that is, one piece without joints. Boards(null): the colour says again what things are made of.</summary>
        internal void Boards(Vector3? foot, int along = 0, bool one = false)
        {
            Is = foot == null ? Made.Guessed : Made.Painted; _foot = foot ?? Vector3.Zero;
            _laid = foot == null ? 0 : one ? 3 + (along > 0 ? along : 2) : along; _grain = _laid > 0 ? _laid : 2;
        }

        /// <summary>Which way a Block of this size has grown. What is narrow is one piece.</summary>
        private int Grain(Vector3 size)
        {
            int along = _laid > 0 ? (_laid - 1) % 3 + 1 : size.X > size.Y && size.X > size.Z ? 1 : size.Z > size.Y ? 3 : 2;
            float across = along == 1 ? Mathf.Max(size.Y, size.Z) : along == 2 ? Mathf.Max(size.X, size.Z) : Mathf.Max(size.X, size.Y);
            return Is == Made.Painted && (_laid > 3 || across < 0.16f) ? along + 3 : along;
        }

        private static bool Leafy(Color c) { c.ToHsv(out float hue, out float much, out _); return hue > 62f / 360f && hue < 170f / 360f && much > 0.22f; }

        /// <summary>A ball of which nobody has said what it is: a grey one is a stone as one finds it, a green one with bumps is a bush.</summary>
        private Made Ball(Color c, float bumps)
        {
            if (!Style.Now.Real || Is != Made.Guessed) return Is;
            Made what = Guess(c);
            return what == Made.Stone ? Made.Rock : what == Made.Paint && bumps > 0f && Leafy(c) ? Made.Green : what;
        }

        // A colour says little. Green is a door as well as a leaf: bushes and leaves say themselves what they are, and only what moves in the wind is a plant without a word. Dark is iron
        // only when it is grey or blue, and brown is wood, also a dark one: a post that shone like brass was wood in the eyes of whoever built it.
        private Made Guess(Color c)
        {
            if (Glow < 0f) return Made.Paint;
            if (Who is (Color skin, Color hair)) return Near(c, skin) ? Made.Skin : Near(c, hair) ? Made.Hair : c.V < 0.2f ? Made.Glass : Made.Cloth;
            if (Sway < 0f) return Made.Cloth;
            if (Near(c, Pane)) return Made.Glass;
            if (Walls is Color wall && Near(c, wall)) return Made.Plaster;
            if (Tiles is Color tile && Near(c, tile)) return Made.Tile;
            c.ToHsv(out float hue, out float much, out float bright);
            hue *= 360f;
            if (Sway > 0f) return Leafy(c) ? Made.Green : Made.Cloth;
            if (hue > 14f && hue < 45f && bright > 0.15f && bright < 0.76f && much > (bright < 0.36f ? 0.25f : 0.2f) && much < 0.58f + 1.2f * Mathf.Max(0f, 0.5f - bright)) return Made.Wood;
            if (bright < 0.36f && much < (hue > 190f && hue < 260f ? 0.45f : 0.3f)) return Made.Iron;
            return much < 0.2f && bright <= 0.9f ? Made.Stone : Made.Paint;
        }

        /// <summary>The same colour, or a little lighter or darker?</summary>
        private static bool Near(Color c, Color of)
        {
            float Lighter(float a, float b) { return b > 0.98f ? 0f : (a - b) / (1f - b); }
            float r = Lighter(c.R, of.R), g = Lighter(c.G, of.G), b = Lighter(c.B, of.B), middle = (r + g + b) / 3f;
            if (middle >= -0.004f) return middle < 0.2f && Mathf.Abs(r - middle) + Mathf.Abs(g - middle) + Mathf.Abs(b - middle) < 0.03f;
            r = c.R / Mathf.Max(0.01f, of.R); g = c.G / Mathf.Max(0.01f, of.G); b = c.B / Mathf.Max(0.01f, of.B); middle = (r + g + b) / 3f;
            return middle > 0.78f && Mathf.Abs(r - middle) + Mathf.Abs(g - middle) + Mathf.Abs(b - middle) < 0.03f;
        }

        internal static readonly Mesh.ArrayFormat WithMade = (Mesh.ArrayFormat)((long)Godot.Mesh.ArrayCustomFormat.RgbaFloat << (int)Godot.Mesh.ArrayFormat.FormatCustom0Shift
            | (long)Godot.Mesh.ArrayCustomFormat.RgbaFloat << (int)Godot.Mesh.ArrayFormat.FormatCustom1Shift);

        /// <summary>The same for some of these points.</summary>
        internal static float[] Of(float[] all, List<int> some)
        {
            float[] made = new float[some.Count * 4];
            for (int i = 0; i < some.Count; i++) Array.Copy(all, some[i] * 4, made, i * 4, 4);
            return made;
        }

        /// <summary>A small card with leaves or needles on it, seen from both sides. It takes the light as the whole crown does, so look goes out from its middle.</summary>
        internal void Twig(Color color, Vector3 at, Vector3 look, Vector3 right, Vector3 up)
        {
            Vector4? was = _hang; _hang = new Vector4(at.X, at.Y, at.Z, NoBranch);
            for (int side = 0; side < 2; side++)
            {
                int first = _points.Count;
                for (int i = 0; i < 4; i++)
                {
                    float x = i == 1 || i == 2 ? 1f : -1f, y = i > 1 ? 1f : -1f;
                    Point(at + right * x + up * y, look, color);
                    _made[^4] = x; _made[^3] = y; _made[^2] = _points.Count % 97;
                }
                _corners.AddRange(side == 0 ? new[] { first, first + 1, first + 2, first, first + 2, first + 3 } : new[] { first, first + 2, first + 1, first, first + 3, first + 2 });
            }
            _hang = was;
        }
    }

    public sealed partial class Space
    {
        private static string Stuff { get { return "const float small = " + (Style.Now.Small ? "1.0" : "0.0") + ";" + Rough_ + Stuffs; } } // small: it is all a model on a table
        // What is uneven is read from one small picture that Uneven has reckoned: what is far away then becomes even by itself, and nothing glitters.
        private const string Rough_ = @"
uniform sampler2D uneven : repeat_enable, filter_linear_mipmap_anisotropic;
vec2 eased(vec2 p) { vec2 t = p * 8.0 + 0.5, i = floor(t), f = t - i; return (i + f * f * (3.0 - 2.0 * f) - 0.5) / 512.0; }
float lumps(vec2 p) { return texture(uneven, eased(p)).r; }
float hills(vec2 p) { return texture(uneven, eased(p)).g; }
vec2 both(vec2 p, vec2 right, vec2 up) { return textureGrad(uneven, p / 64.0, right / 64.0, up / 64.0).rg; } // the two of them, for a slope: eased they would rise in little terraces. right and up: how far it is to the pixel beside, and to the one above
";
        // Stones of many sizes, packed as a stream leaves them: its bed, and the bank beside it
        private const string Cobbles = @"
// foam is the net between them, too. x: how far it is to the gap beside, y: a number of its own for each
vec2 packed_(vec2 p) { p += 1.8 * vec2(hills(p * 0.45), hills(p * 0.45 + 13.0)) - 0.9; vec2 i = floor(p), f = p - i; float one = 9.0, two = 9.0, its = 0.0;
  for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) { vec2 c = vec2(float(a), float(b)); float own = chance(i + c + 7.0); vec2 d = abs(c + 0.5 + 0.75 * (vec2(fract(own * 13.0), fract(own * 57.0)) - 0.5) - f);
    float r = (0.45 * max(d.x, d.y) + 0.6 * length(d)) / (0.62 + 0.75 * fract(own * 31.0)); if (r < one) { two = one; one = r; its = own; } else two = min(two, r); }
  return vec2(two - one, its); }
vec3 stone_(vec2 one) { return mix(vec3(0.125, 0.118, 0.105), vec3(0.15, 0.118, 0.08), smoothstep(0.35, 0.9, fract(one.y * 17.0))) * (0.35 + pow(fract(one.y * 71.0), 1.5)) * (1.1 - 0.6 * exp(-4.0 * one.x)); }
vec3 cobbled(vec2 p, float px, float grit) {
  float moss = lumps(p * 0.5 + 3.0); vec3 even_ = vec3(0.062, 0.056, 0.042) * (0.6 + 0.8 * grit), c = even_; float close = seen(0.34, px);
  if (close > 0.0) { vec2 large = packed_(p * 2.3), fine = vec2(0.3, 0.4); if (px < 0.05) fine = packed_(p * 6.1 + 3.0); float there = smoothstep(0.07, 0.3, large.x + 0.1 * (grit - 0.5)) * step(0.14, fract(large.y * 5.0));
    c = mix(even_, mix(stone_(fine) * (0.44 + 0.4 * smoothstep(0.0, 0.2, fine.x)), stone_(large) * (0.75 + 0.5 * grit), there), close); moss += 0.25 * (fract(large.y * 7.0) - 0.5) * close; }
  return mix(c, vec3(0.045, 0.056, 0.02) * (0.5 + grit), smoothstep(0.5, 0.68, moss) * 0.6); }
";
        private const string Stuffs = @"
vec3 leant(vec3 face, vec3 seen, vec2 rise) { // a surface leans away from where it rises: rise says how many metres from here to the pixel beside, and to the one above
  vec3 a = dFdx(seen), b = dFdy(seen), c = cross(b, face), d = cross(face, a), lean = rise.x * c + rise.y * d; float e = dot(a, c), flat_ = abs(e) + 1e-12;
  // no steeper than that, and flatter where the pixel beside and the pixel above lie nearly the same way, or where one looks along it: they tell no slope there, and a ridge or the edge of a plank was a row of dots
  float most = 0.7 * flat_ * min(1.0, 2.0 * flat_ / (length(a) * length(b) + 1e-12)), sees = smoothstep(0.0, 0.2, -dot(face, normalize(seen)));
  return normalize(flat_ * face - sign(e) * sees * lean * min(1.0, most / (length(lean) + 1e-15))); }
vec3 bent(vec3 face, vec3 seen, float h) { return leant(face, seen, vec2(dFdx(h), dFdy(h))); } // one answer for each four pixels: only for what is several pixels large
vec3 linear(vec3 c) { return mix(pow((c + 0.055) / 1.055, vec3(2.4)), c / 12.92, lessThan(c, vec3(0.04045))); }
vec3 dyed(vec3 c) { float g = dot(c, vec3(0.3, 0.59, 0.11)); return mix(vec3(g), c, 0.84) * 0.8; } // no wall gives back all of the light, and none is as bright as paint
float seen(float size, float step_) { return smoothstep(size * 0.7, size * 0.2, step_); } // can one see a thing of this size from here?
vec3 sown(vec3 c) { c = dyed(c); float g = dot(c, vec3(0.3, 0.6, 0.1)); return mix(vec3(g * 1.05, g, g * 0.5), c, 0.68) * vec3(0.48, 0.48, 0.45); } // no meadow is as green as it is painted
";

        private static string TruePainted { get { return @"shader_type spatial; render_mode diffuse_burley;
uniform float night = 0.0; uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float wet = 0.0;
uniform float stands = 0.0; varying vec3 there; varying vec3 onto; varying vec3 n; varying flat vec2 root; varying flat float is;
" + Clears + Noise + Breeze + Painting + Looks + Stuff + Photos.Words + @"
void vertex() {
  n = normalize(mat3(MODEL_MATRIX) * NORMAL); onto = CUSTOM0.xyz; is = CUSTOM0.w;
  vec3 at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; there = at; root = MODEL_MATRIX[3].xz;
  float blows = gust(at.xz), by = max(0.0, UV.y) * blows * (0.35 + 0.6 * sin(now * 1.3 + at.x * 0.35 + at.z * 0.2) + 0.4 * sin(now * 2.9 + at.x * 1.1 + at.y * 0.9));
  vec3 go = wind * by;
  if (UV.y < 0.0) {
    float side = dot(NORMAL, vec3(0.31, 0.0, 0.95)) < 0.0 ? -1.0 : 1.0;
    vec3 across = NORMAL * side, tangent = normalize(cross(vec3(0.0, 1.0, 0.0), across));
    float turn = now * 5.5 - dot(VERTEX, tangent) * 4.5 - VERTEX.y * 1.5, much = -UV.y * min(1.6, 0.2 + 0.8 * length(wind) * blows);
    go = mat3(MODEL_MATRIX) * across * much * (sin(turn) + 0.35 * sin(turn * 1.7 + 1.0) + 0.5);
    NORMAL = normalize(NORMAL + side * tangent * 4.5 * much * cos(turn));
  }
  VERTEX += (vec4(go, 0.0) * MODEL_MATRIX).xyz / dot(MODEL_MATRIX[0].xyz, MODEL_MATRIX[0].xyz);
}
void fragment() {
  " + Clear + @"
  float what = floor(is + 0.02), grown = floor(fract(is + 0.02) * 10.0);
  vec3 given = clamp(COLOR.rgb, 0.0, 1.0), c = given, f = abs(normalize(cross(dFdx(onto), dFdy(onto)) + 1e-9));
  if (stands > 0.5) c = worn_thing(c, there, root, normalize(n).y, UV.y);
  c = dyed(linear(c));
  // on a bevel two of them are the same, and every other pixel would choose the other side: that was a row of dots on each edge. So one of them goes before
  vec2 q = f.y > max(f.x, f.z) + 0.03 ? onto.xz : f.x > f.z + 0.03 ? onto.zy : onto.xy, far = vec2(there.x + there.z * 0.8, there.y + (there.z - there.x) * 0.1);
  float px = max(length(dFdx(q)), length(dFdy(q))), rough = 0.85, h = 0.0, glass = 0.0, iron = 0.0, sheen = 0.4, up = normalize(n).y; vec3 through = vec3(0.0), face = NORMAL;
  vec3 flat_ = normalize(cross(dFdx(VERTEX), dFdy(VERTEX)) + 1e-12); flat_ *= sign(dot(flat_, VIEW)); // on an edge thinner than a pixel the normal is guessed, and may look into the thing: that was a black dot
  if (what != 7.0 && what != 10.0 && what != 11.0 && (dot(face, flat_) < 0.55 || dot(face, VIEW) < 0.0)) face = flat_;
  float wide = lumps(far * 0.45), fine = seen(0.03, px), slant = smoothstep(0.1, 0.28, f.y) * smoothstep(0.985, 0.9, f.y); // slant: the edge between what stands and what lies
  bool leaps = length(dFdx(q)) + length(dFdy(q)) > 2.5 * (length(dFdx(onto)) + length(dFdy(onto))); // here one side ends and another begins: there is no step between them
" + Photos.Things + @"  if (what == 1.0) { // plaster: clouds in it, streaks where the rain runs, hair cracks, damp at the foot, and here and there the bricks
    float runs = lumps(vec2(far.x * 3.1, far.y * 0.33)), grit = lumps(q * 16.0), soft = lumps(q * 2.3);
    c *= 0.78 + 0.34 * wide + 0.1 * (soft - 0.5); c = mix(c, c * vec3(0.55, 0.51, 0.45), smoothstep(0.5, 0.8, runs) * 0.55);
    c *= mix(vec3(0.5, 0.49, 0.45), vec3(1.0), smoothstep(-0.1, 1.3, onto.y + wide * 1.1 - 0.5 + up * 9.0));
    h = soft * 0.012 + grit * 0.0035 * fine;
    float crack = abs(hills(q * 0.9 + 0.5 * soft) - 0.5), thin = smoothstep(0.011, 0.002, crack) * seen(0.02, px) * step(0.6 - 0.1 * painted, wide); c *= 1.0 - 0.5 * thin; h -= 0.004 * thin;
    float bare = smoothstep(0.655, 0.667, lumps(far * 0.7 + 17.0) + 0.11 * (lumps(q * 4.3) - 0.5) + 0.05 * (grit - 0.5) - 0.13 * smoothstep(0.62, 0.38, hills(far * 0.055 + 3.0)) + 0.05 * smoothstep(2.2, 0.0, onto.y));
    if (bare > 0.0) {
" + (Photos.Has("brick") ? Photos.Bricks : @"      vec2 s = q / vec2(0.25, 0.085); s.x += 0.5 * mod(floor(s.y), 2.0); vec2 i = floor(s), e = fract(s); float joint = smoothstep(0.0, 0.14, min(e.y, 1.0 - e.y)) * smoothstep(0.0, 0.05, min(e.x, 1.0 - e.x));
      vec3 brick = mix(vec3(0.3, 0.27, 0.23), vec3(0.34, 0.13, 0.075) * (0.7 + 0.6 * chance(i)), joint); c = mix(c, brick * (0.8 + 0.4 * grit), bare); h = mix(h, -0.02 + 0.008 * joint * fine, bare); }
") + @"    rough = 0.94;
  } else if (what == 2.0) { // cut stone, laid in rows
    vec2 size = vec2(0.58, 0.29), s = q / size; s.x += chance(vec2(floor(s.y), 5.0)); s += 0.05 * (vec2(hills(q * 5.0), hills(q * 5.0 + 8.0)) - 0.5); vec2 i = floor(s), e = min(fract(s), 1.0 - fract(s)) * size;
    float grit = mix(0.5, lumps(q * 9.0), painted), joint = mix(1.0, smoothstep(0.003 - px, max(0.018, px * 1.5), min(e.x, e.y)), seen(0.12, px) * (1.0 - slant)), any = mix(0.5, chance(i + 2.0), painted);
    c *= (0.72 + 0.42 * any) * (0.75 + 0.45 * grit) * mix(0.36, 1.0, joint); c *= mix(vec3(1.0), mix(vec3(1.06, 0.98, 0.88), vec3(0.94, 1.0, 1.06), fract(any * 7.0)), 0.8);
    h = (0.016 * joint + 0.013 * grit) * seen(0.06, px); c = mix(c, vec3(0.075, 0.1, 0.03) * (0.6 + 0.8 * grit), smoothstep(0.56, 0.72, wide + 0.25 * up * up * step(0.0, up) + 0.14 * (1.0 - joint)) * 0.75); rough = 0.88;
  } else if (what == 3.0) { // tiles of burnt clay, each over the one below it
    float down = sign(-(dFdx(there.y) * dFdx(onto.x) + dFdy(there.y) * dFdy(onto.x)) + 1e-9);
    vec2 s = vec2(onto.z / 0.21, onto.x * down / 0.3); float row = floor(s.y); s.x += 0.5 * mod(row, 2.0); vec2 i = vec2(floor(s.x), row), e = fract(s);
    float any = chance(i + floor(far * 0.2)), close = seen(0.3, px), side = min(e.x, 1.0 - e.x);
    c *= mix(1.0, (0.62 + 0.66 * any) * mix(0.34, 1.0, smoothstep(0.0, 0.2, e.y)) * mix(0.5, 1.0, smoothstep(0.0, 0.1, side)), close);
    c = mix(c, c * vec3(0.62, 0.6, 0.62), step(0.8, fract(any * 13.0)) * close); c *= 0.7 + 0.5 * mix(0.5, lumps(q * 8.0), painted);
    c = mix(c, vec3(0.11, 0.12, 0.045), smoothstep(0.54, 0.74, wide + 0.1 * hills(q * 9.0)) * 0.6); // moss
    h = (0.026 * sin(3.1416 * e.x) + 0.03 * e.y * smoothstep(1.0, 1.0 - max(0.06, px * 7.0), e.y) + 0.004 * lumps(q * 20.0)) * close; rough = 0.8;
  } else if (what == 4.0 || what == 15.0) { // wood, its grain the long way
    float along = grown == 1.0 ? onto.x : grown == 3.0 ? onto.z : onto.y, across = onto.x + onto.y + onto.z - along;
    float grain = lumps(vec2(across * 34.0 + 0.4 * hills(vec2(along * 1.5, across * 3.0)), along * 1.6)), knot = lumps(vec2(across * 7.0, along * 0.9));
    c *= mix(0.86, 0.46 + 0.95 * grain, seen(0.05, px)) * (0.75 + 0.5 * knot); c = mix(c, vec3(dot(c, vec3(0.33))) * vec3(1.0, 0.97, 0.92), 0.3 * wide); h = grain * 0.0045 * fine; rough = 0.78;
  } else if (what == 5.0) { // iron, painted long ago and nearly black. It rusts in small spots where the wet stays: at its foot and below
    float stays = max(smoothstep(0.34, 0.02, onto.y) * step(-0.4, onto.y), 0.7 * smoothstep(-0.35, -0.8, up)), spots = lumps(vec2(q.x, q.y * 0.5) * 25.0 + 3.0), rust = stays * smoothstep(0.62, 0.72, spots + 0.2 * stays);
    c = mix(c * 0.5 * (0.85 + 0.3 * wide), vec3(0.15, 0.062, 0.026) * (0.55 + 0.9 * lumps(q * 70.0)), rust * 0.85); iron = 0.55 * (1.0 - rust); rough = mix(0.4 + 0.12 * lumps(q * 11.0), 0.85, rust); h = (lumps(q * 30.0) * 0.001 + 0.0006 * rust) * fine;
  } else if (what == 6.0) { // a window: dark behind, and the sky in it
    glass = 1.0; c = vec3(0.014, 0.018, 0.02) * (0.6 + 0.8 * wide); rough = 0.05; h = hills(q * 2.6) * 0.004;
  } else if (what == 7.0) { // a bush from a little way off
    float leaf = lumps(q * 11.0); c *= 0.3 + 0.95 * leaf; h = leaf * 0.05 * seen(0.1, px); rough = 0.75; through = c * 0.5;
  } else if (what == 8.0) { // cloth
    vec2 w = q * 420.0; float weave = sin(w.x) * sin(w.y) * seen(0.016, px), fold = hills(vec2(onto.x * 9.0 + onto.z * 9.0, onto.y * 2.2)), falls_ = 0.006;
    if (grown == 5.0) { fold = 0.5 + 0.5 * sin(atan(onto.x, onto.z) * 13.0 + 5.0 * hills(vec2(onto.y * 1.3, 3.0))); falls_ = length(onto.xz) * (0.008 + 0.05 * smoothstep(0.25, -0.2, onto.y)); }
    c *= 0.8 + 0.1 * weave + 0.22 * fold; h = weave * 0.0006 + fold * falls_; rough = 1.0; through = c * 0.35 * step(0.0005, abs(UV.y));
  } else if (what == 9.0) { c = pow(c, vec3(0.95, 1.0, 1.02)) * (0.72 + 0.1 * lumps(q * 30.0)); rough = 0.5; through = vec3(0.07, 0.02, 0.011); h = lumps(q * 130.0) * 0.0006 * fine;
  } else if (what == 12.0) { float strand = hills(vec2((onto.x + onto.z) * 210.0, onto.y * 14.0)); c *= 0.34 + 0.72 * mix(0.5, strand, seen(0.012, px)); rough = 0.5; h = strand * 0.0012 * fine;
  } else if (what == 13.0) { c = given * given; rough = 0.06; sheen = 0.6; // an eye is wet
  } else if (what == 14.0) { // what somebody wears: woven, and creased where it has been sat on
    vec2 w = q * 1700.0; float weave = (0.5 + 0.5 * sin(w.x + w.y)) * seen(0.004, px), crease = hills(vec2(onto.x * 7.0 + onto.z * 5.0, onto.y * 8.0 + onto.x * 3.0)), worn_ = lumps(q * 7.0);
    c *= 0.74 + 0.14 * weave + 0.14 * crease + 0.16 * worn_; h = weave * 0.0002 + (crease * 0.008 + lumps(q * 26.0) * 0.0016) * fine; rough = 0.95; sheen = 0.25;
  } else if (what == 18.0) { // a coat: clumps of hair, three times as long as wide, which lie back along the body and hang down on the legs (COLOR.a). It does not shine
    vec2 down = vec2(q.x, q.y * 0.3), back = f.x > f.z + 0.03 && f.y <= max(f.x, f.z) + 0.03 ? vec2(q.y, q.x * 0.3) : down; float hangs = COLOR.a;
    float clump = mix(hills(back * 70.0), hills(down * 70.0), hangs), tuft = mix(hills(back * 190.0 + 7.0), hills(down * 190.0 + 7.0), hangs), hair = mix(hills(back * 480.0 + 3.0), hills(down * 480.0 + 3.0), hangs);
    c *= (0.88 + 0.24 * hills(q * 9.0)) * mix(1.0, 0.76 + 0.46 * clump, seen(0.03, px)) * mix(1.0, 0.66 + 0.66 * tuft, seen(0.012, px)) * mix(1.0, 0.74 + 0.5 * hair, seen(0.005, px));
    h = clump * 0.0016 * seen(0.03, px) + tuft * 0.0007 * seen(0.012, px); rough = 0.95; sheen = 0.14;
  } else if (what == 19.0) { // thin cloth with the light behind it: a kite, a sail
    vec2 w = q * 700.0; float weave = 0.5 + 0.5 * sin(w.x) * sin(w.y) * seen(0.009, px), crease = hills(q * 7.0); c *= 0.86 + 0.12 * crease + 0.06 * weave; h = crease * 0.004; rough = 0.72; sheen = 0.3; through = c * 0.85;
  } else if (what == 10.0) { // a twig with its leaves
    float there_ = 0.0, tone_ = 0.0; vec2 v = onto.xy;
    for (int i = 0; i < 9; i++) {
      float k = float(i), a = k * 2.4 + onto.z * 1.7, r = 0.2 + 0.23 * sqrt(k); vec2 m = vec2(cos(a), sin(a)) * r, d = v - m; float t = a + 0.6 * sin(k * 5.0 + onto.z); vec2 l = vec2(dot(d, vec2(cos(t), sin(t))), dot(d, vec2(-sin(t), cos(t))));
      if (small > 0.5) l *= vec2(1.0, 0.55 + 0.3 * hills(v * 9.0 + onto.z)); // crumbs of foam
      float shape = 1.0 - abs(l.y) / max(0.001, 0.17 * (1.0 - l.x * l.x / 0.105)) ; if (abs(l.x) < 0.32 && shape > 0.0 && shape <= 1.0) { there_ = 1.0; tone_ = 0.72 + 0.5 * fract(k * 0.377 + onto.z * 0.13) - 0.22 * step(0.86, shape); face = normalize(NORMAL + 0.5 * (VIEW_MATRIX * vec4(sin(a * 3.0), 0.25, cos(a * 5.0), 0.0)).xyz); }
    }
    if (there_ < 0.5) discard;
    c *= tone_ * (0.42 + 0.6 * wide) * vec3(1.16, 0.93, 0.82); rough = 0.62; sheen = 0.22; through = c * vec3(1.1, 1.15, 0.45);
  } else if (what == 11.0) { // a twig of a fir
    vec2 v = onto.xy; float stem = abs(v.x), long_ = 0.95 * (1.0 - 0.6 * (v.y * 0.5 + 0.5)) * smoothstep(-1.05, -0.5, v.y), comb = abs(fract(v.y * 5.5 - stem * 2.4 + onto.z * 0.37) - 0.5);
    if (stem > 0.05 && (stem > long_ || comb > mix(0.3, 0.12, stem / max(0.01, long_)))) discard;
    c *= (0.5 + 0.6 * stem) * (0.6 + 0.6 * wide); rough = 0.65; sheen = 0.22; through = c * 0.4;
  } else if (what == 16.0) { // boards with paint on them: joints, the grain below it, and bare (rubbed off) at the edges, beside the joints and most near the foot
    float way = grown > 3.5 ? grown - 3.0 : grown, along = way == 1.0 ? onto.x : way == 3.0 ? onto.z : onto.y, across = way == 1.0 ? (f.y > f.z + 0.03 ? onto.z : onto.y) : way == 3.0 ? (f.y > f.x + 0.03 ? onto.x : onto.y) : f.x > f.z + 0.03 ? onto.z : onto.x;
    float s = across / 0.115, i = floor(s), off = 0.22 * chance(vec2(i, 7.0)); if (s < i + off) { i -= 1.0; off = 0.22 * chance(vec2(i, 7.0)); } // each is 9 to 14 cm wide
    float e = min(s - i - off, i + 1.0 + 0.22 * chance(vec2(i + 1.0, 7.0)) - s) * 0.115 + step(3.5, grown) * 9.0, w = max(0.0045, px), gap = smoothstep(w, w * 0.35, e) * min(1.0, 0.0065 / w) * seen(0.115, px);
    float grain = lumps(vec2(across * 34.0 + i * 5.0 + 0.4 * hills(vec2(along * 1.5, across * 3.0)), along * 1.6)), spot = lumps(vec2(across * 5.0 + i * 3.7 + 20.0, along * 1.3 + i)), foot = smoothstep(0.55, 0.0, onto.y);
    float edge_ = smoothstep(14.0, 34.0, (length(dFdx(n)) + length(dFdy(n))) / (length(dFdx(onto)) + length(dFdy(onto)) + 1e-6)) * seen(0.05, px), bare = smoothstep(0.67, 0.715, 0.62 * spot + 0.38 * grain + 0.15 * edge_ + 0.05 * smoothstep(0.02, 0.003, e) + 0.15 * foot);
    c *= (0.9 + 0.16 * chance(vec2(i, 3.0))) * (0.86 + 0.28 * wide); c = mix(c, c * 0.86 + 0.05 * dot(c, vec3(0.3, 0.59, 0.11)), 0.6 * smoothstep(0.45, 0.7, spot)); c *= mix(1.0, 0.78 + 0.44 * grain, fine);
    c = mix(c, vec3(0.17, 0.135, 0.1) * (0.45 + 0.95 * grain), bare * 0.9); c = mix(c, vec3(0.07, 0.05, 0.035), 0.55 * smoothstep(0.22, 0.0, onto.y + 0.12 * (spot - 0.5)) * smoothstep(0.35, 0.6, lumps(vec2(across, onto.y) * 9.0) + 0.1)); // and the earth that splashes up
    c *= 1.0 - 0.78 * gap; h = (grain * 0.0012 - 0.0009 * bare) * fine - 0.004 * gap; rough = mix(0.58, 0.85, bare);" + Photos.Bared + @"
  } else if (what == 17.0) { // a stone as one finds it: no rows. Two views of the same lumps, so that there is no seam where it turns away
    vec3 p = onto + vec3(root.x, 0.0, root.y) * 0.37; vec2 a = p.xy + p.z * vec2(0.62, 0.35), b = p.zy + p.x * vec2(-0.58, 0.4); float any = chance(floor(root * 9.0) + 2.0), soft = mix(0.5, 0.5 * (lumps(a * 2.1) + lumps(b * 2.1 + 5.0)), painted), grit = mix(0.5, 0.5 * (lumps(a * 11.0) + lumps(b * 11.0 + 3.0)), painted);
    c *= (0.42 + 0.28 * any) * (0.28 + 0.9 * soft + 0.6 * grit) * mix(vec3(1.07, 0.98, 0.88), vec3(0.94, 1.0, 1.05), fract(any * 7.0));
    c = mix(c, vec3(0.2, 0.2, 0.135) * (0.5 + grit), 0.75 * smoothstep(0.5, 0.6, 0.5 * (lumps(a * 5.0 + 9.0) + lumps(b * 5.0 + 14.0)) + 0.1 * up + 0.24 * (fract(any * 13.0) - 0.62)) * smoothstep(-0.1, 0.5, up)); // lichen on top of some, and none on others
    c *= mix(0.5, 1.0, smoothstep(-0.02, 0.17, onto.y + 0.16 * (soft - 0.5))); h = (0.05 * soft * seen(0.3, px) + 0.014 * grit * seen(0.06, px)); rough = 0.9;
  } else { c *= 0.84 + 0.18 * lumps(q * 3.0) + 0.1 * wide; h = lumps(q * 14.0) * 0.0015 * fine; rough = 0.56; }
  if (small > 0.5 && glass < 0.5) { // cardboard and plaster with paint on them: strokes of a brush, edges where it has come off, and varnish
    vec2 b = what < 10.0 || what > 11.0 ? q : vec2(0.0); float stroke = hills(vec2(b.x * 5.0 + 0.7 * hills(b * 2.0), b.y * 46.0)) * 0.6 + hills(vec2(b.x * 9.0, b.y * 90.0)) * 0.4;
    vec3 paint = pow(linear(given), vec3(1.12)) * 0.8 * (0.8 + 0.34 * stroke); float skin = what == 7.0 || what > 9.5 && what < 11.5 ? 0.25 : what == 3.0 || what == 2.0 || what == 17.0 ? 0.4 : 0.72;
    c = mix(c, paint, skin); h = h * (1.0 - 0.6 * skin) + stroke * (what > 8.5 && (what < 15.5 || what > 17.5) ? 0.0012 : 0.006) * fine * step(0.5, skin); rough = mix(rough, 0.42, skin); iron *= 0.4; }
" + Photos.Worn + @"  float soaked = wet * smoothstep(-0.2, 0.8, up + 0.4) * (1.0 - glass); c *= 1.0 - 0.45 * soaked; rough = mix(rough, 0.16, soaked * 0.85);
  ALBEDO = c; ROUGHNESS = rough; METALLIC = iron; SPECULAR = glass > 0.5 ? 0.8 : sheen; BACKLIGHT = through; NORMAL = leaps ? face : " + Photos.Lean + @";
  EMISSION = UV.x < 0.0 ? c * -UV.x * 1.4 : vec3(1.0, 0.45, 0.13) * UV.x * night * (glass > 0.5 ? 0.75 * (0.35 + 1.1 * hills(q * 2.2 + 7.0)) : 5.0);
  if (solid > 0.5) EMISSION += edge(NORMAL, VIEW, n.y) * mix(0.5, 1.0, night); // round whoever walks: a thin edge of light from the sky, half as strong as in the toy world by day
}"; } }

        private static string TrueSoft { get { return @"shader_type spatial;
uniform vec3 mid : source_color; uniform float glow = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float wet = 0.0;" + Clears + @"
varying vec3 onto;
" + Noise + Stuff + @"
void vertex() { onto = VERTEX; }
void fragment() {
  " + Clear + @"
  vec2 q = onto.xy * 2.0 + onto.z; vec3 c = dyed(mid) * (0.84 + 0.3 * lumps(q * 3.0));
  ALBEDO = c; ROUGHNESS = 0.5 + 0.3 * lumps(q * 5.0); EMISSION = c * glow * 2.5; NORMAL = bent(NORMAL, VERTEX, lumps(q * 9.0) * 0.002); }"; } }

        private static string TrueGround { get { return @"shader_type spatial; render_mode diffuse_burley;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform vec3 sun = vec3(0.6, 0.9, 0.4); uniform float wet = 0.0;
uniform vec3 grass : source_color; uniform vec3 sand : source_color; uniform vec3 rock : source_color; uniform vec3 path : source_color;
varying vec3 at; varying vec3 n;
" + Noise + Breeze + Painting + Looks + Stuff + Cobbles + Photos.Words + @"
void vertex() { at = VERTEX; n = NORMAL; }
// where the bank of a river or a lake is sand: here and there, and where a path comes to it. Brook.cs reckons the same
float sandy(vec2 p, float path_) { return max(smoothstep(0.05, 0.35, sin(p.x * 0.15 + 1.0) * sin(p.y * 0.13 + 2.0) + 0.5 * sin((p.x + p.y) * 0.09)), smoothstep(9.0, 5.0, path_)); }
// Which way they rise there, from one point of the texture to the next: with a smaller step one sees from near that it is made of squares. xy: the lumps, zw: the hills
vec4 tilt(vec2 p, float px) {
  p /= 64.0; float far = max(0.0, log2(px * 8.0)); vec2 one = vec2(1.0 / 512.0, 0.0), is = textureLod(uneven, p, far).rg, a = textureLod(uneven, p + one.xy, far).rg - is, b = textureLod(uneven, p + one.yx, far).rg - is;
  return 8.0 * vec4(a.r, b.r, a.g, b.g); }
// What stands out of a meadow: heather, and rock in layers that lean a little, with cracks through them. Each pixel asks for itself and for the two beside it: when four of them had one
// slope, a rock far away ended in little stairs. how: which way it faces, how level it is, how much heather, how large a pixel is. what: layers, lumps, cracks, and how much is rock
float raised(vec3 p, vec3 right, vec3 up, vec4 how, out vec4 what) {
  vec2 is = both(p.xz * 1.7, right.xz * 1.7, up.xz * 1.7); float fine = mix(is.r, 0.25 + 0.5 * is.g, seen(0.08, how.w)); // from near only the largest of these hills, or one sees the squares of a grid
  float bush = smoothstep(0.5, 0.6, how.z + 0.14 * (fine - 0.5)) * fine * 0.35 * (1.0 - small), lies = how.y + (fine - 0.5) * 0.12; what = vec4(0.0); if (lies > 0.89) return bush;
" + (Photos.Has("rock") ? Photos.Stands : @"  mat3 to = mat3(vec3(1.0 - how.x, 0.16, 0.0), vec3(0.0, 1.0, 0.0), vec3(how.x, 0.0, 0.0)); vec2 q = (to * p).xy + (is - 0.5) * vec2(0.7, 0.3), a = (to * right).xy, b = (to * up).xy, lump = vec2(1.3, 2.6), layer = vec2(0.28, 1.7), gap = vec2(0.8, 0.45), skin = vec2(6.0, 11.0);
  is = both(q * lump, a * lump, b * lump); what.y = is.r; what.w = smoothstep(0.84, 0.76, lies + (is.r - 0.5) * 0.1); q += (is - 0.5) * vec2(0.6, 0.16); // each bends the next one, for the same reason
  what.x = both(q * layer, a * layer, b * layer).r;
  is = both(q * gap + vec2(0.5 * what.y, 0.0), a * gap, b * gap); float thick = 0.02 + 0.45 * how.w, crack = abs(mix(is.g, is.r, 0.4) - 0.5); what.z = smoothstep(thick, 0.0, crack) * min(1.0, 0.055 / thick); // a crack thinner than a pixel is wider and paler
  float high = what.x * 0.55 + what.y * 0.28 - 0.16 * what.z, close = seen(0.07, how.w);
  if (close > 0.0) { float rough_ = (both(q * skin, a * skin, b * skin).r - 0.5) * close; high += 0.06 * rough_; what.y += 0.5 * rough_; }
  return mix(bush, high, what.w); }
") + @"void fragment() {
  float wide = hills(at.xz * 0.045), patch_ = lumps(at.xz * 0.19 + 7.0), fine = lumps(at.xz * 1.7), px = max(length(dFdx(at.xz)), length(dFdy(at.xz))), tiny = seen(0.05, px), grit = lumps(at.xz * 9.0), level = at.y + (patch_ - 0.5) * 1.1 + (fine - 0.5) * 0.35;
  vec4 place = texture(map, at.xz * fit.x + fit.y); float over = min(at.y, (at.y - place.b) * 1.4); level = min(level, over + (patch_ - 0.5) * 1.1 + (fine - 0.5) * 0.35);
  vec3 up = normalize(n), right = dFdx(at), above = dFdy(at), here = at + vec3(0.0, 0.8 * patch_, 0.0); float close = seen(0.12, px), rough = 0.95, left = 1.0; // left: how much of what stands out feet and snow have left
  vec4 how = vec4(step(abs(up.z), abs(up.x)), up.y + (patch_ - 0.5) * 0.1, lumps(at.xz * 0.052 + 50.0) + 0.24 * (patch_ - 0.5) - smoothstep(2.6, 1.4, level), max(length(right), length(above))), what, other_; float large = raised(here, right, above, how, what);
  // how much lies there of what has fallen from spruces and larches, of sand, of ploughed earth, of what is trodden and of snow
  float fresh = smoothstep(0.3, 0.7, place.b) * (1.0 - small), sands = mix(1.0, sandy(at.xz, place.g) * smoothstep(0.945, 0.972, up.y), fresh), bank = fresh * (1.0 - sands) * smoothstep(0.85, 0.45, over + (fine - 0.5) * 0.6 + (patch_ - 0.5) * 0.3); // fresh: at a river or a lake, where not every bank is sand
  float under = smoothstep(0.2, 0.62, -place.a + 0.34 * (fine - 0.5) + 0.3 * (patch_ - 0.5)) * (1.0 - what.w), beach = smoothstep(1.35, 0.9, level) * smoothstep(0.7, 0.92, up.y) * sands, tilled = max(place.a, 0.0) * 0.9;
  float trod = smoothstep(0.35, -0.15, place.g + (fine - 0.5) * 1.1) * smoothstep(0.05, 0.3, over), snowed = white(at) * smoothstep(0.62, 0.8, up.y + (fine - 0.5) * 0.12) * (1.0 - 0.45 * smoothstep(0.3, -0.1, place.g));
" + Photos.Ground + @"  // what grows: dry and fresh, in patches, and the earth between
  float scrub = smoothstep(0.5, 0.6, how.z + 0.14 * (fine - 0.5)); vec4 bits = vec4(0.0, 0.05, 0.0, 0.0); // how high ripples lie, crumbs as large as a hand, clods as long as an arm, and how many stones there are
  vec3 green = sown(grass), c = mix(green, green * vec3(1.55, 1.22, 0.85), smoothstep(0.38, 0.78, wide * 0.6 + patch_ * 0.5)); c = mix(c, green * vec3(0.55, 0.68, 0.6), smoothstep(0.5, 0.75, fine) * 0.6);
  c = mix(c, green * vec3(0.5, 0.46, 0.5) * (0.45 + 1.1 * fine), scrub * 0.8); // heather and bracken
  c = mix(c, vec3(0.1, 0.07, 0.042), smoothstep(0.58, 0.72, fine * 0.6 + grit * 0.45) * 0.55 * close); c *= 0.55 + 0.9 * mix(0.5, grit, close); c = worn(c, at);
  float stands = smoothstep(28.0, 14.0, distance(at.xz, CAMERA_POSITION_WORLD.xz - 16.8 * INV_VIEW_MATRIX[2].xz)) * smoothstep(0.1, 0.9, place.g) * smoothstep(1.2, 1.7, at.y) * smoothstep(0.35, 0.8, over); c *= 1.0 - 0.45 * stands; // between the blades of Grass there is less light than on them
  // below spruces and larches: their brown needles in all directions, and moss
  if (under > 0.0) { float needle = max(hills(vec2(dot(at.xz, vec2(0.8, 0.6)) * 76.0, dot(at.xz, vec2(-0.6, 0.8)) * 15.0)), hills(vec2(dot(at.xz, vec2(0.28, -0.96)) * 76.0 + 5.0, dot(at.xz, vec2(0.96, 0.28)) * 15.0))), near = min(tiny, seen(0.03, px));
    vec3 brown = mix(vec3(0.03, 0.019, 0.012), vec3(0.15, 0.088, 0.046), mix(0.25 + 0.35 * fine, smoothstep(0.42, 0.9, needle) * (0.5 + grit), near)) * (0.65 + 0.7 * patch_); brown = mix(brown, vec3(0.045, 0.062, 0.018) * (0.5 + grit), smoothstep(0.58, 0.72, lumps(at.xz * 0.5 + 90.0)) * 0.8);
    c = mix(c, brown, under); bits = mix(bits, vec4(needle * 0.004 * near, 0.0, 0.0, 0.0), under); left *= 1.0 - under; }
  c = mix(c, c * vec3(0.3, 0.42, 0.42), 1.0 - COLOR.r);
  if (small > 0.5) { float crumb = chance(floor(at.xz * 21.0)), other = chance(floor(at.zx * 34.0 + 5.0)); c = mix(c * 1.5, dyed(grass) * (0.35 + 0.9 * crumb) * mix(vec3(1.0), vec3(1.25, 1.1, 0.5), other), 0.75 * close + 0.1); bits.xy = vec2((crumb + other) * 0.03 * tiny, 0.0); }
  // at a river and a lake: earth, and the stones that the water has left there
  if (bank > 0.01) { float grains = lumps(at.xz * 9.0); vec3 lain = cobbled(at.xz, px, grains); c = mix(c, mix(vec3(0.085, 0.066, 0.042) * (0.4 + 1.1 * fine), lain * 1.25, smoothstep(0.75, 0.35, over + (grains - 0.5) * 0.7)), bank); bits = mix(bits, vec4(0.0, 0.05, 0.04, 0.0), bank);" + (Photos.Any ? " on = mixed(on, unworn(), bank * (1.0 - max(max(what.w, trod), max(tilled, snowed))));" : "") + @" }
  // sand: ripples, shells and weed
  float ripple = sin((at.x * 0.6 + at.z + 2.5 * hills(at.xz * 0.6)) * 26.0) * 0.5 + 0.5, round_ = hills(at.xz * 13.0), pebble = smoothstep(0.77, 0.82, round_);
  vec3 strand = dyed(sand) * 0.72 * (0.78 + 0.3 * fine + 0.12 * grit) * mix(vec3(1.0), vec3(0.55, 0.53, 0.5), pebble * close * 0.8); c = mix(c, strand, beach); bits = mix(bits, vec4(ripple * 0.012 * seen(0.1, px), 0.01, 0.0, 1.0), beach);
  // rock, and moss where it is level
  vec3 stone = dyed(rock) * (0.3 + 0.62 * what.x + 0.45 * what.y) * (1.0 - 0.6 * what.z) * mix(vec3(1.08, 0.98, 0.86), vec3(0.92, 1.0, 1.06), patch_);
  stone = mix(stone, vec3(0.07, 0.09, 0.03), smoothstep(0.55, 0.85, up.y + (fine - 0.5) * 0.6) * smoothstep(0.4, 1.6, level) * 0.7);
  c = mix(c, stone, what.w); bits *= 1.0 - what.w; rough = mix(rough, 0.82, what.w);
  c = mix(c, vec3(0.085, 0.05, 0.03) * (0.6 + 0.8 * fine), tilled);
  vec3 earth = dyed(path) * 0.5 * (0.6 + 0.5 * fine + 0.35 * grit) * (1.0 + 0.6 * pebble * close); c = mix(c, earth, trod); bits = mix(bits, vec4(0.0, 0.02, 0.05, 1.0), trod); left *= 1.0 - trod;
  c = mix(c, vec3(0.8, 0.84, 0.9), snowed); bits = mix(bits, vec4(0.0, 0.0, 0.06, 0.0), snowed); left *= 1.0 - snowed;
  float damp = max(1.0 - smoothstep(0.05, mix(0.55, 0.26, fresh), over + (fine - 0.5) * mix(0.3, 0.12, fresh)), wet * 0.9 * up.y); c *= 1.0 - 0.5 * damp; rough = mix(rough, 0.25, damp * 0.85);
  bits.yzw *= vec3(tiny, seen(0.25, px), tiny * pebble); vec2 slope = vec2(0.0); if (bits.y > 0.0) slope += 9.0 * bits.y * tilt(at.xz * 9.0, px * 9.0).xy; if (bits.z > 0.0) slope += 1.7 * bits.z * tilt(at.xz * 1.7, px * 1.7).xy;
  if (bits.w > 0.0) slope += 0.2 * bits.w / sqrt(max(0.01, round_ - 0.76)) * tilt(at.xz * 13.0, px * 13.0).zw; // a stone is round
  vec2 rise = vec2(dFdx(bits.x) + dot(slope, right.xz), dFdy(bits.x) + dot(slope, above.xz)); if (scrub + what.w > 0.0) rise += (vec2(raised(here + right, right, above, how, other_), raised(here + above, right, above, how, other_)) - large) * left * seen(1.2, how.w);
" + Photos.Grain + @"  ALBEDO = c; ROUGHNESS = rough; SPECULAR = 0.35; NORMAL = leant(NORMAL, VERTEX, rise * (1.0 - 0.6 * damp)); }"; } }

        private static string TrueCobble { get { return @"shader_type spatial; render_mode diffuse_burley;
uniform vec3 stone : source_color = vec3(0.68, 0.64, 0.58); uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float wet = 0.0;
varying vec3 at;
" + Noise + Stuff + Photos.Words + @"
void vertex() { at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
vec2 grows(vec2 d) { vec2 side = abs(d); return 0.55 * sign(d) * vec2(step(side.y, side.x), 1.0 - step(side.y, side.x)) + 0.5 * d / (length(d) + 1e-6); } // which way one comes farther from the middle of a stone
void fragment() {
  float px = max(length(dFdx(at.xz)), length(dFdy(at.xz))), close = seen(0.17, px), wide = lumps(at.xz * 0.24), grit = lumps(at.xz * 17.0);
" + (Photos.Has("cobbles") ? Photos.Stones : @"  vec2 p = at.xz * 6.4 + 0.5 * vec2(hills(at.xz * 0.7), hills(at.zx * 0.7 + 9.0)); p.x += 0.5 * mod(floor(p.y), 2.0); vec2 i = floor(p), f = fract(p), id = vec2(0.0), to_one = id, to_two = id; float one = 9.0, two = 9.0;
  for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) {
    vec2 c = vec2(float(a), float(b)); float any = chance(i + c); vec2 d = c + 0.5 + 0.38 * (vec2(any, fract(any * 37.0)) - 0.5) - f; float far = max(abs(d.x), abs(d.y)) * 0.55 + length(d) * 0.5;
    if (far < one) { two = one; to_two = to_one; one = far; to_one = d; id = i + c; } else if (far < two) { two = far; to_two = d; } }
  float gap = two - one, joint = smoothstep(0.02, 0.13, gap), dome = 1.0 - exp(-gap * 5.0), any = chance(id + 3.0);
  vec2 slope = (grows(to_one) - grows(to_two)) * (1.0 - dome) * 0.9 * close; // how each stone is round is reckoned for each pixel. From dFdx four pixels had one slope, and its edge was a stair
") + @"  vec3 c = dyed(stone) * 0.56 * mix(vec3(1.05, 0.98, 0.9), vec3(0.9, 0.97, 1.06), fract(any * 9.0)) * (0.66 + 0.6 * wide) * COLOR.rgb;
" + (Photos.Has("cobbles") ? Photos.Cobbled : @"  c *= mix(0.84, (0.66 + 0.62 * any) * (0.72 + 0.5 * grit) * mix(0.3, 1.0, joint), close);
") + @"  c *= 0.8 + 0.4 * lumps(at.xz * 1.3 + 9.0); // trodden and mended in patches, which is what one sees of it from far away
  c = mix(c, vec3(0.05, 0.065, 0.022), close * (1.0 - joint) * smoothstep(0.45, 0.65, lumps(at.xz * 0.35 + 20.0)) * 0.8);
  float worn_ = smoothstep(0.35, 0.7, lumps(at.xz * 0.5 + 3.0)), pool = smoothstep(0.52, 0.64, lumps(at.xz * 0.38 + 31.0)) * wet, soaked = max(wet * 0.85, pool);
  c *= 1.0 - 0.5 * soaked; c = mix(c, c * 0.5, pool); float rough = mix(mix(0.86, 0.56, worn_ * joint), 0.14, soaked); rough = mix(rough, 0.03, pool);
  float rubbed = hills(at.xz * 34.0) * 0.002 * seen(0.02, px); vec2 rise = vec2(dot(slope, dFdx(at.xz)) + dFdx(rubbed), dot(slope, dFdy(at.xz)) + dFdy(rubbed));
" + (Photos.Has("cobbles") ? Photos.Trodden : "") + @"  ALBEDO = c; ROUGHNESS = rough; SPECULAR = 0.45; NORMAL = leant(NORMAL, VERTEX, rise * (1.0 - 0.94 * pool)); }"; } }

        // The air: what it takes out of the light of the sun on the way through is what the sky shines with. Blue above, pale at its edge, red where the sun goes down.
        private static string Air_ { get { return Above_.Replace("SMALL", Style.Now.Small ? "true" : "false"); } }
        private const string Above_ = @"
uniform vec3 sun; uniform vec3 moon; uniform float dark = 0.0; uniform float now = 0.0;
const vec3 thick = vec3(0.053, 0.118, 0.27);
float way_through(float y) { return 1.0 / (max(y, 0.0) + 0.06 * exp(-max(y, 0.0) * 9.0) + 0.006); }
vec3 comes(float y) { return exp(-(thick + 0.035) * min(38.0, 1.0 / (max(y, 0.0) + 0.035))); }
vec3 heaven(vec3 d, bool clouded) {
  if (SMALL) { // the wall of the room behind the table, out of focus, and its lamp from above
    float y = smoothstep(-0.2, 0.9, d.y), lamp_ = pow(max(dot(d, normalize(vec3(sun.x, max(sun.y, 0.35), sun.z))), 0.0), 5.0), shine_ = mix(1.0, 0.03, dark);
    return mix(mix(vec3(0.5, 0.54, 0.56), vec3(0.2, 0.27, 0.33), y), mix(vec3(0.5, 0.32, 0.2), vec3(0.16, 0.2, 0.33), y), dark) * shine_ + vec3(1.5, 1.3, 1.0) * lamp_ * (1.0 - dark) * 0.9; }
  float near = dot(d, sun), y = max(d.y, 0.0), day = smoothstep(-0.16, 0.12, sun.y); vec3 light = comes(sun.y) * 20.0 * day, lost = 1.0 - exp(-thick * way_through(y) * 0.9);
  float haze = 1.0 - exp(-0.028 * way_through(y)), forward = 0.6 / pow(1.6 - 1.25 * near, 1.5);
  vec3 c = lost * (light * (0.045 + 0.034 * near * near) + vec3(0.1, 0.15, 0.27) * day) * (1.0 - 0.3 * haze) + light * haze * (0.016 + 0.05 * forward);
  c += vec3(0.0045, 0.009, 0.022) * (0.55 + lost * 1.3) * (1.0 - day * 0.5);
  float m = length(d - moon); c += vec3(0.35, 0.45, 0.7) * exp(-m * 7.0) * 0.05 * dark;
  if (!clouded) return c + light * 0.02 * pow(max(near, 0.0), 30.0);
  vec2 cell = vec2(atan(d.x, d.z) * 46.0, asin(clamp(d.y, -1.0, 1.0)) * 60.0), i = floor(cell); float star = chance(i), size = 0.03 + 0.07 * fract(star * 57.0);
  c += vec3(0.9, 0.95, 1.0) * step(0.62, star) * smoothstep(size, size * 0.2, length(fract(cell) - 0.2 - 0.6 * vec2(fract(star * 17.0), fract(star * 31.0)))) * smoothstep(0.35, 1.0, dark) * smoothstep(0.03, 0.4, y) * (0.1 + 0.5 * fract(star * 91.0));
  float round_ = smoothstep(0.0265, 0.0255, m), face = hills(vec2(dot(d, normalize(cross(moon, vec3(0.0, 1.0, 0.0)))), d.y) * 95.0); c = mix(c, vec3(0.95, 0.93, 0.85) * (0.55 + 0.6 * face), round_ * smoothstep(0.1, 0.6, dark));
  c += light * 9.0 * smoothstep(0.99985, 0.99993, near) * day + light * (0.1 * pow(max(near, 0.0), 260.0) + 0.02 * pow(max(near, 0.0), 30.0));
  vec2 q = d.xz / (y + 0.12) * 0.95 + vec2(now * 0.004, 0.0), to = normalize(sun.xz + 1e-4) * 0.16 * (1.1 - sun.y);
  float a = lumps(q) + 0.05 * hills(q * 21.0) - 0.025, b = lumps(q + to), there = smoothstep(0.52, 0.72, a) * smoothstep(0.0, 0.16, y), dense = smoothstep(0.52, 0.86, a), shadow = smoothstep(0.45, 0.85, b);
  vec3 lit_ = light * (0.062 + 0.05 * forward * (1.0 - dense)), shade_ = light * 0.02 + vec3(0.1, 0.13, 0.19) * day + vec3(0.006, 0.01, 0.02);
  vec3 cloud_ = mix(lit_, shade_, clamp(0.15 + 0.85 * shadow * dense + 0.25 * dense, 0.0, 1.0)) + vec3(0.2, 0.28, 0.45) * 0.03 * dark;
  float late = smoothstep(0.3, 0.05, sun.y) * (1.0 - dark * 0.6), glows = dot(light, vec3(0.03, 0.015, 0.0)); // in the evening: rose where the last light comes through at the edge, and grey within
  cloud_ = mix(cloud_, mix(vec3(1.0, 0.45, 0.42) * glows * (0.75 + 0.8 * forward), vec3(0.09, 0.088, 0.118) * (0.4 + 2.2 * glows), clamp(1.25 * dense + 0.35 * shadow, 0.0, 1.0)), late);
  return mix(c, mix(cloud_, c, 0.5 * exp(-y * 9.0)), there * mix(0.93, 0.8, late));
}
";
        private static string TrueHeaven { get { return @"shader_type spatial; render_mode unshaded, fog_disabled, shadows_disabled, cull_disabled;
varying vec3 way;
" + Noise + Rough_ + Air_ + @"
void vertex() { way = mat3(MODEL_MATRIX) * VERTEX; }
void fragment() { ALBEDO = heaven(normalize(way), true); }"; } }

        private static string TrueAbove { get { return @"shader_type sky; uniform float strong = 1.0;
" + Noise + Rough_ + Air_ + @"
void sky() { vec3 d = EYEDIR; vec3 c = heaven(normalize(vec3(d.x, abs(d.y) + 0.002, d.z)), d.y > 0.0); COLOR = (d.y > 0.0 ? min(c, vec3(4.0)) : c * mix(vec3(0.75), vec3(0.3, 0.27, 0.22), smoothstep(0.0, 0.5, -d.y))) / strong; }"; } }

        // Three waters in one shader. The sea has crests that come in and surf where it is shallow. A lake lies still: one sees its bed near the shore, and farther out the
        // bank stands in it upside down. A stream is dark and clear over stones, and white only where it falls. Which of them it is say the colours of its mesh: nothing at
        // all is the sea, black a lake, and a stream says in red how white it is, in green and blue where it flows to, and in alpha how still it has become.
        private static string TrueSea { get { return @"shader_type spatial; render_mode diffuse_burley;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform float now = 0.0; uniform vec3 shallow : source_color; uniform vec3 deep : source_color; uniform vec3 sun = vec3(0.49, 0.74, 0.33);
varying vec3 at; varying vec3 lies; varying float salt; // lies: which way the water itself faces, where it falls. salt: 1 in the sea, 0 in a lake and a stream
" + Noise + Breeze + Stuff + Cobbles + @"
float ripples(vec2 p) { return hills(p * vec2(0.8, 0.32)) * 1.1 + hills(p * vec2(2.1, 0.8) + 9.0) * 0.5 + hills(p * vec2(4.6, 2.0)) * 0.2; }
float crest(vec2 p, vec2 way, float long_, float pace) { float s = sin(dot(p, way) * 6.283 / long_ - now * pace); return 1.0 - abs(s); }
float swell(vec2 p, float near) { vec2 q = p + 1.4 * vec2(hills(p * 0.13), hills(p * 0.13 + 20.0));
  float h = crest(q, vec2(0.84, 0.54), 9.0, 1.1) * 0.13 + crest(q, vec2(0.5, 0.87), 5.3, 1.5) * 0.08 + hills(q * 0.5 - blown.xz * 0.06) * 0.2;
  return h + near * (hills(p * 1.9 - vec2(now * 0.6, now * 0.35)) * 0.075 + hills(p * vec2(4.3, 3.7) + vec2(now * 0.8, -now * 0.9)) * 0.03 + hills(p * 9.1 - now * 1.3) * 0.011); }
// a lake: much says how much of the wind comes down to it there
float stirs(vec2 p, float much, float near) { vec2 q = p + 0.9 * vec2(hills(p * 0.21), hills(p * 0.21 + 20.0));
  return hills(p * 0.3 + now * 0.04) * 0.012 + much * (hills(q * vec2(1.1, 0.7) - blown.xz * 0.1) * 0.045 + near * (hills(q * 2.6 - vec2(now * 0.5, now * 0.3)) * 0.018 + hills(p * 6.1 + vec2(now * 0.7, -now * 0.8)) * 0.006)); }
float runs_over(vec2 p) { return hills(p * vec2(1.1, 0.8)) * 0.1 + hills(p * vec2(2.7, 2.1) + 9.0) * 0.05 + hills(p * 5.9) * 0.018; }
vec3 brewed(vec3 c) { c = dyed(c); float g = dot(c, vec3(0.3, 0.6, 0.1)); return mix(vec3(g * 0.8, g, g * 0.55), c, 0.5); } // no lake is as blue as it is painted: half of it is green and brown
vec3 lies_there(vec2 p) { // how high the bed is, exactly as its two triangles lie, and how much it rises to the right and towards us
  float side = float(textureSize(map, 0).x); vec2 t = (p * fit.x + fit.y) * side - 0.5, i = floor(t), f = t - i; ivec2 k = ivec2(i); bool right = f.x > f.y;
  float a = texelFetch(map, k, 0).r, b = texelFetch(map, k + (right ? ivec2(1, 0) : ivec2(0, 1)), 0).r, d = texelFetch(map, k + 1, 0).r; vec2 rise = right ? vec2(b - a, d - b) : vec2(d - b, b - a);
  return vec3(a + dot(rise, f), rise * fit.x * side); }
void vertex() {
  float said = COLOR.g + COLOR.b; salt = said > 1.9 ? 1.0 : said < 0.1 ? 0.0 : smoothstep(0.5, 0.2, VERTEX.y) * COLOR.a;
  VERTEX.y += 0.07 * sin(now * 0.8) * max(salt, 0.1); at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; lies = NORMAL; }
void fragment() {
  vec2 m = at.xz * fit.x + fit.y; float inside = step(abs(m.x - 0.5), 0.5) * step(abs(m.y - 0.5), 0.5), runs = 1.0 - COLOR.a;
  vec3 ground = lies_there(at.xz), to = at - CAMERA_POSITION_WORLD; float far = length(to), near = exp(-far * 0.012), e = 0.05 + far * 0.0016; to /= far;
  float seam = 0.0, rough = 0.0, shine = 0.0; vec2 lean = vec2(0.0); vec3 c = vec3(0.0);
  float ragged = lumps(at.xz * 0.9 + now * 0.05), slow = hills(at.xz * 0.12), fine = lumps(at.xz * 4.0 - now * 0.12);
  if (salt > 0.001) { // the sea
    float depth = mix(9.0, at.y - 0.07 * sin(now * 0.8) - ground.x, inside), h = swell(at.xz, near); lean = vec2(h - swell(at.xz + vec2(e, 0.0), near), h - swell(at.xz + vec2(0.0, e), near)) / e;
    lean *= mix(0.35, 1.0, smoothstep(0.1, 2.5, depth)) * (0.4 + 0.6 * near);
    // what is below is seen where one looks down through little water, and the light that comes up again is green in a crest
    float through = depth / max(0.15, -to.y); vec3 bed = vec3(0.25, 0.2, 0.13) * (0.75 + 0.5 * hills(at.xz * 1.6 + lean * 2.0));
    bed *= 1.0 + 0.9 * pow(1.0 - abs(hills(at.xz * 2.1 + lean + now * 0.25) * 2.0 - 1.0), 6.0); // light that the waves gather on the sand
    vec3 body = mix(dyed(shallow) * 0.2, dyed(deep) * 0.11, smoothstep(0.5, 6.0, depth)) * vec3(0.75, 1.0, 0.95); c = mix(body, bed, exp(-through * vec3(0.9, 0.42, 0.5)) * 0.8); c += body * 1.2 * smoothstep(0.2, 0.42, h) * near;
    // foam: where it touches, in lines that come in, and torn
    float wash = depth + 0.22 * sin(now * 0.8 + slow * 7.0) + (ragged - 0.5) * 0.55, comes_ = fract(depth * 0.62 + now * 0.09 + slow * 1.3), line = smoothstep(0.72, 0.97, comes_) * smoothstep(1.0, 0.985, comes_);
    seam = max(smoothstep(0.34, 0.06, wash), line * smoothstep(0.38, 0.62, ragged) * smoothstep(2.2, 0.4, depth)); seam *= smoothstep(0.28, 0.56, fine + seam * 0.4); rough = 0.045 + min(0.2, far * 0.0011); shine = 0.5; }
  if (salt < 0.999) { // a lake, or a stream
    float px = max(length(dFdx(at.xz)), length(dFdy(at.xz))), wade = mix(2.2, max(0.0, at.y - ground.x), inside), shore = wade / max(0.05, length(ground.yz)), gone = 0.0; // shore: how many metres it is to the bank
    vec2 q = at.xz - blown.xz * 0.3, bends = vec2(0.0); float breath = smoothstep(0.45, 0.7, hills(q * 0.04 + 30.0) * 0.65 + hills(q * 0.13) * 0.35) * 0.85 + 0.1;
    if (runs < 0.99) { float h = stirs(at.xz, breath, near); bends = vec2(h - stirs(at.xz + vec2(e, 0.0), breath, near), h - stirs(at.xz + vec2(0.0, e), breath, near)) / e * mix(0.4, 1.0, smoothstep(0.05, 0.8, wade)); }
    if (runs > 0.01) { // its waves go along with it and keep their size, and where it falls it leans
      vec2 down = COLOR.gb * 2.0 - 1.0, flow = vec2(UV.x, UV.y - now * 1.3); float here = runs_over(flow), one = 0.06 + far * 0.002; vec2 by = vec2(here - runs_over(flow + vec2(one, 0.0)), here - runs_over(flow + vec2(0.0, one))) / one;
      bends = mix(bends, (vec2(-down.y, down.x) * by.x + down * by.y) * (0.3 + 1.4 * COLOR.r) * (0.35 + 0.65 * near), runs); }
    // light is bent as it leaves the water, so that one sees the bed a little beside where it is
    float level = sqrt(1.0 - dot(to.xz, to.xz) / 1.77), low = mix(wade, 0.62 * (1.0 - exp(-wade * 0.9)), runs); vec2 under = at.xz + (to.xz / (1.33 * level) - bends * 0.4) * low;
    float grain = lumps(under * 2.3), weed = lumps(under * 0.35 + 4.0), net = min(1.0 - abs(hills(under * 1.9 + bends + now * 0.17) * 2.0 - 1.0), 1.0 - abs(hills(under * 1.6 + 11.0 - bends - now * vec2(0.13, 0.19)) * 2.0 - 1.0));
    vec3 bed = vec3(0.19, 0.155, 0.092) * (0.5 + 0.95 * grain); bed = mix(bed, vec3(0.03, 0.042, 0.016) * (0.4 + 1.2 * grain), smoothstep(0.5, 0.68, weed) * smoothstep(0.5, 1.8, low) * 0.8);
    if (runs > 0.01) bed = mix(bed, cobbled(under, px, lumps(under * 9.0)), runs);
    bed *= mix(0.5, 1.0, smoothstep(0.0, 0.22, wade)); // right at the bank it is as dark as the wet earth above it
    bed *= 1.0 + 0.35 * pow(net, 4.0) * smoothstep(0.55, 0.3, low) * smoothstep(0.02, 0.12, low) * seen(0.5, px); // light that the waves gather on it
    vec3 body = mix(brewed(shallow) * 0.07, brewed(deep) * 0.1, smoothstep(0.4, 4.0, wade)); vec3 clear = mix(body, bed, exp(-low * (0.6 + 1.0 / level) * mix(vec3(0.85, 0.42, 0.62), vec3(0.75, 0.62, 1.05), runs)));
    clear *= 1.0 - 0.95 * pow(1.0 - max(0.0, -to.y), 4.0); // at a flat angle nearly nothing comes up out of it any more, and what one sees is the mirror
    // foam. On a lake a hand of it at the shore, here and there. In a stream below each step, torn, and gone after a metre or two
    float torn = 1.0 - abs(lumps(at.xz * 2.9 + now * vec2(0.05, 0.03)) * 2.0 - 1.0), lap = 0.05 + 0.16 * hills(at.xz * 0.4 + now * 0.06);
    gone = smoothstep(lap, lap * 0.2, shore) * smoothstep(0.55, 0.9, torn) * seen(0.3, px) * 0.25 * (1.0 - runs);
    if (runs > 0.01) {
      vec2 w = UV; float much = runs * COLOR.r, hangs = smoothstep(0.93, 0.7, lies.y), lace = smoothstep(0.05, 0.9, much) * 0.75;
      if (much > 0.02 && px < 0.4) { // in the pool white between dark holes, which go along with the water and grow until it is gone; and where it falls it hangs in threads
        float net_ = packed_(vec2(w.x * 4.6 + 0.9 * lumps(w * 2.0), w.y * 3.9 - now * 1.7)).x, thick = 0.5 * (1.0 - min(net_ * 1.7, 1.0)) + 0.6 * lumps(w * vec2(1.9, 1.5) - vec2(0.0, now * 0.8) + 7.0) + 0.3 * lumps(w * vec2(9.0, 8.0) - vec2(0.0, now * 3.1));
        float thread = 0.6 * lumps(vec2(w.x * 6.0 + 0.6 * hills(vec2(w.x, at.y)), at.y * 1.1 + now * 2.6)) + 0.4 * lumps(vec2(w.x * 1.7 + 3.0, at.y * 0.45 + now * 1.1));
        lace = mix(lace, mix(smoothstep(1.14 - 0.84 * much, 1.3 - 0.66 * much, thick), smoothstep(0.66 - 0.4 * much, 0.92 - 0.36 * much, thread), hangs), smoothstep(0.3, 0.1, px)); }
      gone = max(gone, lace * smoothstep(0.02, 0.12, much)); }
    c = mix(clear, c, salt); lean = mix(bends, lean, salt); seam = mix(gone, seam, salt); rough = mix(0.03 + min(0.1, far * 0.0005) + 0.15 * runs * COLOR.r, rough, salt); shine = mix(0.36, shine, salt); }
  vec3 up = normalize(mix(lies / max(lies.y, 0.05), vec3(0.0, 1.0, 0.0), salt)), face = normalize(up + vec3(lean.x, 0.0, lean.y)), back = reflect(to, face);
  if (back.y < 0.03) { back.y = 0.03; face = normalize(mix(face, normalize(normalize(back) - to), (1.0 - salt) * smoothstep(0.85, 0.97, lies.y))); } // at a flat angle the next wave stands before what would be seen below the horizon
  ALBEDO = mix(c, mix(vec3(0.42, 0.45, 0.45), vec3(0.62, 0.66, 0.67), salt), seam * 0.9); ROUGHNESS = mix(rough, 0.9, seam); SPECULAR = shine; NORMAL = normalize((VIEW_MATRIX * vec4(face, 0.0)).xyz); }"; } }

        // ---- the light ----

        private ShaderMaterial _above;
        private static readonly StringName WetName = "wet", UnevenName = "uneven", StrongName = "strong";
        private static ImageTexture _uneven;

        /// <summary>Hills in hills, without a seam where it begins again: red has four sizes of them, green only the largest, of which there are 64 on a side.</summary>
        private static ImageTexture Uneven()
        {
            const int Side = 512;
            float One(int x, int y, int cells, int what)
            {
                float u = x * cells / (float)Side, v = y * cells / (float)Side; int i = (int)u, j = (int)v; float f = u - i, g = v - j;
                f = f * f * (3f - 2f * f); g = g * g * (3f - 2f * g);
                float Any(int a, int b) { return Model.Part(a % cells * 1031 + b % cells, what); }
                return Mathf.Lerp(Mathf.Lerp(Any(i, j), Any(i + 1, j), f), Mathf.Lerp(Any(i, j + 1), Any(i + 1, j + 1), f), g);
            }
            byte[] made = new byte[Side * Side * 4];
            for (int y = 0; y < Side; y++) for (int x = 0; x < Side; x++)
            {
                float hill = One(x, y, 64, 1), all = hill * 0.5f + One(x, y, 128, 2) * 0.27f + One(x, y, 256, 3) * 0.15f + One(x, y, 512, 4) * 0.08f;
                BitConverter.TryWriteBytes(made.AsSpan((y * Side + x) * 4), (Half)all); BitConverter.TryWriteBytes(made.AsSpan((y * Side + x) * 4 + 2), (Half)hill);
            }
            using Image image = Image.CreateFromData(Side, Side, false, Image.Format.Rgh, made);
            image.GenerateMipmaps();
            return ImageTexture.CreateFromImage(image);
        }

        /// <summary>A computer whose graphics are a part of its processor, such as a small laptop: what costs most and is missed least stays away there.</summary>
        internal static bool Modest { get { return RenderingServer.GetVideoAdapterType() == RenderingDevice.DeviceType.IntegratedGpu; } }

        /// <summary>Once: the surfaces, the sky that lights, and the eye that looks.</summary>
        internal void Truly()
        {
            Photos.Load(Modest); if (!Modest) GetViewport().AnisotropicFilteringLevel = Viewport.AnisotropicFiltering.Anisotropy16X; // a path that one looks along is not a smear
            PaintedShader.Code = TruePainted; SoftShader.Code = TrueSoft; GroundShader.Code = TrueGround; CobbleShader.Code = TrueCobble; SkyShader.Code = TrueHeaven; SeaShader.Code = TrueSea;
            Smokes.Shader.Code = Smokes.Shader.Code.Replace("vec3(0.86, 0.85, 0.84) * seen.rgb * lit; ALPHA = seen.a * there;", "vec3(0.5, 0.5, 0.51) * seen.rgb * mix(vec3(dot(lit, vec3(0.34))), lit, 0.3); ALPHA = seen.a * there * 0.6;"); // grey, whatever the hour
            FallShader.Code = FallShader.Code.Replace("alpha = 0.42 * 0.006 / thin + 0.1;", "alpha = 0.16 * 0.006 / thin + 0.05;"); // one hardly sees rain, one sees what it wets
            FallShader.Code = Billows(FallShader.Code);
            _above = new ShaderMaterial { Shader = new Shader { Code = TrueAbove } };
            Crown.Shader.Code = TrueCrown; Crown.SetShaderParameter(TwigsName, _twigs ??= Twigs()); Goes(Crown); HaloShader.Code = TrueHalo;
            _uneven ??= Uneven();
            foreach (Shader one in new[] { PaintedShader, SoftShader, GroundShader, CobbleShader, SkyShader, SeaShader, GrassShader, Crown.Shader, _above.Shader }) Wears(one);
            Air.Sky = new Godot.Sky { SkyMaterial = _above, RadianceSize = Godot.Sky.RadianceSizeEnum.Size128, ProcessMode = Godot.Sky.ProcessModeEnum.Quality };
            Air.TonemapMode = Godot.Environment.ToneMapper.Agx;
            Air.SsaoEnabled = true; Air.SsaoRadius = 1.1f; Air.SsaoIntensity = 2.4f; Air.SsaoPower = 1.5f; Air.SsaoLightAffect = 0.15f;
            Air.SsilEnabled = !Modest; Air.SsilRadius = 4f; Air.SsilIntensity = 1.1f;
            Air.SsrEnabled = !Modest; Air.SsrMaxSteps = 48; Air.SsrFadeIn = 0.1f; Air.SsrFadeOut = 2f; Air.SsrDepthTolerance = 0.4f;
            Sun.LightAngularDistance = 0f; Sun.ShadowBlur = Style.Now.Small ? 3f : 1f; Sun.ShadowOpacity = 1f; // with a size of its own the sun makes dots where a thing is close to its shadow: on a forehead under a hat
            Sun.DirectionalShadowMode = Modest ? DirectionalLight3D.ShadowMode.Parallel2Splits : DirectionalLight3D.ShadowMode.Parallel4Splits;
            if (Modest) GetViewport().Scaling3DScale = 0.7f; // half of the points, and the words that lie over them stay sharp
            else RenderingServer.DirectionalSoftShadowFilterSetQuality(RenderingServer.ShadowQuality.SoftHigh); // the edge of a shadow has no dots
            Light(new Vector3(0.49f, 0.74f, 0.33f), 0f);
        }

        /// <summary>A shader of the true looks reads the noise and the photographs, and one that is made from it later does too.</summary>
        private Shader Wears(Shader one)
        {
            if (_uneven != null) { one.SetDefaultTextureParameter(UnevenName, _uneven); Photos.Give(one); }
            return one;
        }

        /// <summary>Mist in a valley reaches as far as one sees, in long billows that are soft where they touch a slope: its top is no line on the hills.</summary>
        private static string Billows(string code)
        {
            if (!code.Contains("sampler2D behind")) foreach ((string was, string now) in new[] { // once: a scene that begins anew comes here again
                ("uniform int kind; uniform vec3 eye;", "uniform sampler2D behind : hint_depth_texture, filter_nearest, repeat_disable; uniform int kind; uniform vec3 eye;"),
                ("box = vec3(150.0, 1.0, 150.0);", "box = vec3(420.0, 1.0, 420.0);"),
                ("p.y = max(level + (r.y - 0.5) * 2.0 +", "p.y = max(level + (r.y - 0.4) * 5.0 +"),
                ("size = 11.0 + 9.0 * r.x; b *= 0.22; alpha = 0.6; show *= smoothstep(6.0, 22.0, far) * smoothstep(level + 3.0, level - 1.0, ground(p.xz));", "size = 20.0 + 26.0 * r.x; b *= 0.2; alpha = 0.66; show *= smoothstep(16.0, 50.0, far) * smoothstep(level + 4.0, level, ground(p.xz));"),
                ("ALPHA = tint.a * there; ALBEDO = tint.rgb * (kind == 2", "if (kind == 4) { vec4 back = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, textureLod(behind, SCREEN_UV, 0.0).r, 1.0); there *= smoothstep(0.0, 12.0, VERTEX.z - back.z / back.w); }\n  ALPHA = tint.a * there; ALBEDO = tint.rgb * (kind == 2") })
                code = code.Replace(was, now);
            return code;
        }

        /// <summary>After each Hour: the sun as the air lets it through, the sky, and an eye that is used to the dark.</summary>
        internal void Light(Vector3 from, float dark)
        {
            float way = 1f / (Mathf.Max(0f, from.Y) + 0.035f), sun = Mathf.SmoothStep(0.0f, 0.16f, from.Y);
            Color through = new Color(Mathf.Exp(-0.088f * way), Mathf.Exp(-0.153f * way), Mathf.Exp(-0.305f * way));
            float most = Mathf.Max(0.001f, through.R);
            bool night = dark > 0.5f;
            Sun.LightColor = night ? new Color(0.62f, 0.76f, 1f) : new Color(1f, through.G / most, through.B / most).LinearToSrgb();
            Sun.LightEnergy = night ? 0.09f * dark : 4.4f * most * sun * (1f - dark);
            Sun.Visible = Sun.LightEnergy > 0.002f;
            Air.AmbientLightSource = Godot.Environment.AmbientSource.Sky; Air.ReflectedLightSource = Godot.Environment.ReflectionSource.Sky;
            Air.AmbientLightEnergy = _airy = 1f; Air.AmbientLightSkyContribution = 1f;
            Air.AdjustmentEnabled = true; Air.AdjustmentColorCorrection = null; Air.AdjustmentContrast = 1f; Air.AdjustmentSaturation = 1.08f;
            float there = Sun.LightEnergy * from.Y + 3.9f * Mathf.SmoothStep(-0.1f, 0.6f, from.Y) * (1f - dark) * 0.26f; // what comes to the ground: 3.9 at noon
            Air.TonemapExposure = Mathf.Min(2.1f, 0.78f * Mathf.Sqrt(3.9f / Mathf.Max(0.1f, there))); Air.TonemapAgxContrast = 1.4f; Air.TonemapAgxWhite = 8f;
            Air.GlowEnabled = true; Air.GlowHdrThreshold = 1.4f; Air.GlowIntensity = 0.5f; Air.GlowBloom = 0.02f; Air.GlowBlendMode = Godot.Environment.GlowBlendModeEnum.Softlight;
            if (Style.Now.Small) { Sun.LightEnergy = night ? 0.12f : 3f; Sun.LightColor = night ? Sun.LightColor : new Color(1f, 0.94f, 0.85f); Air.FogEnabled = false; }
            Air.FogAerialPerspective = 0.9f; Air.FogDepthCurve = 1.2f;
        }

        /// <summary>The colour of the sky just above its edge and beside the sun, without its clouds: the same sum as in heaven().</summary>
        private static Color Faraway(Vector3 sun)
        {
            float day = Mathf.SmoothStep(-0.16f, 0.12f, sun.Y), through = 1f / (Mathf.Max(0f, sun.Y) + 0.035f), long_ = 1f / (0.06f + 0.06f * Mathf.Exp(-0.54f) + 0.006f), haze = 1f - Mathf.Exp(-0.028f * long_);
            float One(float thick, float blue, float night)
            {
                float light = Mathf.Exp(-(thick + 0.035f) * Mathf.Min(38f, through)) * 20f * day, lost = 1f - Mathf.Exp(-0.9f * thick * long_);
                return lost * (light * 0.045f + blue * day) * (1f - 0.3f * haze) + light * haze * 0.031f + night * (0.55f + lost * 1.3f) * (1f - 0.5f * day);
            }
            return new Color(One(0.053f, 0.1f, 0.0045f), One(0.118f, 0.15f, 0.009f), One(0.27f, 0.27f, 0.022f));
        }

        /// <summary>Rain makes stone dark and the street shine, sooner than it dries again.</summary>
        private void Wets()
        {
            float falls = _chamber == null && _falls[Drops] is Falling rain ? Mathf.Min(1f, rain.Much * 1.6f) : 0f;
            _wet = _wetAt < 0 ? falls : Mathf.MoveToward(_wet, falls, (_ticks - _wetAt) / (falls > _wet ? 600f : 3600f));
            _wetAt = _ticks;
            foreach (ShaderMaterial one in _goes) one.SetShaderParameter(WetName, _wet);
        }
        private float _wet;
        private int _wetAt = -1;

        /// <summary>In a room no sky lights what is there: the window does, and the walls give some of it back.</summary>
        private void Indoor()
        {
            Air.AmbientLightSource = Godot.Environment.AmbientSource.Color; Air.ReflectedLightSource = Godot.Environment.ReflectionSource.Disabled;
            Air.AmbientLightEnergy = Mathf.Lerp(0.5f, 0.14f, _lit); Air.TonemapExposure = Mathf.Lerp(1f, 1.5f, _lit);
            _ray.LightEnergy *= 2.2f;
        }

        private CameraAttributesPractical _lens;

        /// <summary>In each frame of the small world: sharp is whoever is seen largest near the middle, and with nobody there what the middle shows. What is nearer or farther away gets soft.</summary>
        private void Focus()
        {
            _lens ??= new CameraAttributesPractical { DofBlurFarEnabled = true, DofBlurNearEnabled = true, DofBlurAmount = 0.13f };
            Camera.Attributes = _lens;
            Vector2 window = GetViewport().GetVisibleRect().Size, middle = window * new Vector2(0.5f, 0.6f);
            Vector3 eye = Camera.GlobalPosition, way = Camera.ProjectRayNormal(middle);
            float far = 3f, best = 60f;
            while (far < 160f && (eye + way * far).Y > Mathf.Max(0f, High(eye.X + way.X * far, eye.Z + way.Z * far)) + 0.6f) far *= 1.06f;
            foreach (Walker one in _folk)
            {
                if (!IsInstanceValid(one) || !one.IsVisibleInTree() || !Camera.IsPositionInFrustum(one.Crown)) continue;
                float away = eye.DistanceTo(one.Crown), much = away * (1f + 2f * Camera.UnprojectPosition(one.Crown).DistanceTo(middle) / window.Y) * (one is Figure ? 1f : 1.3f);
                if (much < best) (best, far) = (much, away);
            }
            _sharp = Ease.To(_sharp > 0f ? _sharp : far, far, 0.06f);
            _lens.DofBlurFarDistance = _sharp * 1.25f; _lens.DofBlurFarTransition = _sharp * 1.3f; _lens.DofBlurNearDistance = _sharp * 0.72f; _lens.DofBlurNearTransition = _sharp * 0.55f;
        }
        private float _sharp;

        /// <summary>The sky that lights is reckoned anew only when the sun has gone on by half a degree: that is dear, and an hour that goes by changes it in every tick.</summary>
        private void Above(Vector3 sun, Vector3 moon)
        {
            if (_shone.DistanceTo(sun + moon) + Mathf.Abs(_was - Dark) < 0.01f) return;
            _shone = sun + moon; _was = Dark;
            _above.SetShaderParameter(SunName, sun); _above.SetShaderParameter(MoonName, moon); _above.SetShaderParameter(DarkPart, Dark);
            // while the sky is still light the eye sees what it lights: dark green, brown, a red coat. In the night less of it, and there the lamps say what one sees.
            // Godot has no number for that alone: this one makes the sky in the mist as bright again, which the shader takes back
            float strong = Style.Now.Small ? 1f : Mathf.Lerp(1f + 2.2f * (1f - Mathf.SmoothStep(0.05f, 0.4f, sun.Y)), 1.7f, Mathf.SmoothStep(0.72f, 1f, Dark));
            Air.BackgroundEnergyMultiplier = strong; _above.SetShaderParameter(StrongName, strong);
        }
        private Vector3 _shone;
        private float _was = -9f;
    }
}
