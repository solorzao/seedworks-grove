// Trees and grass as they grow, for the styles that are as real as it gets: a crown is some hundred twigs, each a small card on which the shader draws leaves, and a
// meadow is thousands of bent blades. Who builds a view calls Tree, TreeMesh and Grass as ever.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>What hangs from the edge of an awning: round, or as real as it gets a piece of cloth.</summary>
        internal void Scallop(Color color, Vector3 at, Vector3 size)
        {
            if (!Style.Now.Real) { Pebble(color, at, size, 0f, 0, 1); return; }
            Vector2[] line = new Vector2[11];
            for (int i = 0; i < 9; i++) line[i] = new Vector2(-Mathf.Cos(Mathf.Pi * i / 8f) * size.X * 0.97f, -Mathf.Sin(Mathf.Pi * i / 8f) * size.Y * 0.8f);
            line[9] = new Vector2(size.X * 0.97f, size.Y); line[10] = new Vector2(-size.X * 0.97f, size.Y);
            Cut(color, at, 0.014f, 0.003f, line);
        }

        /// <summary>Something that grows: a round lump, or as real as it gets a handful of twigs or petals where its skin would be.</summary>
        internal void Bush(Color color, Vector3 at, Vector3 size, float rough, int number, int fine = 2)
        {
            if (!Style.Now.Real) { Pebble(color, at, size, rough, number, fine); return; }
            Made was = Is; Is = Made.Leaves;
            float wide = (size.X + size.Y + size.Z) / 3f, leaf = Mathf.Clamp(wide * 0.36f, 0.05f, 0.11f);
            int many = Mathf.Clamp((int)(2.6f * wide * wide / (leaf * leaf)), 9, 64);
            for (int i = 0; i < many; i++)
            {
                float y = 1f - 1.7f * (i + 0.5f) / many, turn = i * 2.4f + number, r = Mathf.Sqrt(1f - y * y), own = Part(number * 31 + i, 8);
                Vector3 way = new Vector3(Mathf.Cos(turn) * r, y, Mathf.Sin(turn) * r), side = way.Cross(new Vector3(Part(i, 9) - 0.5f, 1.2f, Part(i, 10) - 0.5f)).Normalized(), up = side.Cross((way + Vector3.Up * 0.5f).Normalized()).Normalized();
                float s = leaf * (0.8f + 0.6f * own);
                Twig(color.Darkened(0.3f * (1f - y) * 0.5f).Lightened(0.1f * own), at + way * size * (0.72f + 0.3f * own), (way + Vector3.Up * 0.3f).Normalized(), side * s, up * s);
            }
            Is = was;
        }
    }

    public sealed partial class Space
    {
        private static string TrueGrass { get { return @"shader_type spatial; render_mode diffuse_burley, cull_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform vec3 eye; uniform float square; uniform float flowers = 0.0;
uniform vec3 color : source_color; uniform vec3 flower : source_color; uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float wet = 0.0;
varying vec3 tint; varying float high_up; varying float bloom;
" + Noise + Breeze + Painting + Looks + Stuff + @"
float high(vec2 p) { return textureLod(map, p * fit.x + fit.y, 0.0).r; }
void vertex() {
  vec2 foot = MODEL_MATRIX[3].xz; foot += square * floor((eye.xz - foot) / square + 0.5);
  float h = high(foot), wide = bumps(foot * 0.045), patch_ = bumps(foot * 0.19 + 7.0), any = chance(foot * 31.0);
  float steep = length(vec2(high(foot + vec2(1.5, 0.0)) - h, high(foot + vec2(0.0, 1.5)) - h)) / 1.5; vec4 place = textureLod(map, foot * fit.x + fit.y, 0.0);
  float size = smoothstep(0.5, 0.3, distance(foot, eye.xz) / square) * smoothstep(1.2, 1.7, h) * smoothstep(0.75, 0.5, steep) * smoothstep(0.1, 0.9, place.g) * (0.45 + 1.1 * patch_) * (0.55 + 0.9 * any);
  size *= smoothstep(0.35, 0.8, h - place.b) * (1.0 - place.a) * (1.0 - white(vec3(foot.x, h, foot.y))); size *= mix(1.0, smoothstep(0.52, 0.66, bumps(foot * 0.09 + 40.0)), flowers);
  vec3 at = vec3(foot.x, h - 0.02, foot.y) + mat3(MODEL_MATRIX) * VERTEX * size;
  float blows = gust(foot), by = COLOR.r * COLOR.r * 0.11 * size * blows * (0.7 + sin(now * 1.7 + at.x * 0.3 + at.z * 0.22) * 0.6 + sin(now * 3.9 + at.x * 1.3 + any * 6.0) * 0.3);
  VERTEX = (inverse(MODEL_MATRIX) * vec4(at + wind * by - vec3(0.0, 0.6 * by * length(wind), 0.0), 1.0)).xyz;
  vec3 green = sown(color); high_up = COLOR.r; bloom = COLOR.g;
  tint = mix(green, green * vec3(1.55, 1.22, 0.85), smoothstep(0.38, 0.78, wide * 0.6 + patch_ * 0.5)) * (0.7 + 0.7 * fract(any * 7.0 + COLOR.b)); tint = mix(tint, vec3(0.3, 0.23, 0.1), step(0.86, fract(any * 19.0 + COLOR.b)) * 0.7);
  tint = mix(tint, vec3(0.3, 0.13, 0.03), 0.5 * autumn(foot) * any); tint = mix(tint, dyed(flower), COLOR.g); NORMAL = normalize(vec3(0.0, 1.0, 0.0) + 0.45 * NORMAL);
}
void fragment() { NORMAL = normalize(FRONT_FACING ? NORMAL : NORMAL); ALBEDO = tint * mix(0.3, 1.15, high_up); BACKLIGHT = ALBEDO * vec3(0.9, 0.95, 0.4); ROUGHNESS = mix(0.6, 0.35, wet); SPECULAR = 0.3; }"; } }

        /// <summary>Blades of a meadow into these lists: thin, in three pieces, each with its own way to lean.</summary>
        private static void Blades(Action<Vector3, Vector3, float, float, float> point, int blossoms)
        {
            for (int i = 0; i < 9; i++)
            {
                float turn = i * 2.4f, high = 0.17f + 0.2f * ((i * 5) % 9) / 9f, off = 0.03f + 0.026f * i, shade = (i * 0.37f) % 1f;
                Vector3 way = new Vector3(Mathf.Cos(turn), 0f, Mathf.Sin(turn)), side = new Vector3(-way.Z, 0f, way.X).Rotated(Vector3.Up, i * 1.1f) * 0.0085f, foot = way * off;
                Vector3 On(float t) { return foot + way * (0.16f * t * t) * (0.5f + shade) + Vector3.Up * high * (t - 0.16f * t * t); }
                for (int k = 0; k < 2; k++)
                {
                    float a = 0.5f * k, b = a + 0.5f; Vector3 wa = side * (1f - 0.45f * a), wb = side * (b > 0.9f ? 0f : 0.78f), look = way + side * 30f;
                    point(On(a) - wa, look, a, 0f, shade); point(On(a) + wa, look, a, 0f, shade); point(On(b) + wb, look, b, 0f, shade);
                    if (k == 0) { point(On(a) - wa, look, a, 0f, shade); point(On(b) + wb, look, b, 0f, shade); point(On(b) - wb, look, b, 0f, shade); }
                }
                for (int k = 0; k < 6 * blossoms * (i % 3 == 0 ? 1 : 0); k++)
                {
                    Vector3 tip = On(1f), a = new Vector3(Mathf.Cos(k * 1.047f), 0.3f, Mathf.Sin(k * 1.047f)) * 0.03f, b = new Vector3(Mathf.Cos(k * 1.047f + 0.8f), 0.3f, Mathf.Sin(k * 1.047f + 0.8f)) * 0.03f;
                    point(tip, Vector3.Up, 1f, 0.7f, shade); point(tip + a, Vector3.Up, 1f, 1f, shade); point(tip + b, Vector3.Up, 1f, 1f, shade);
                }
            }
        }

        /// <summary>A tree that has grown, and the same with few large twigs for far away.</summary>
        private Mesh Grown(Trees kind, int number, Color? own)
        {
            Mesh near = Grow(kind, number, own, false).Mesh();
            _rough[near] = Grow(kind, number, own, true).Mesh();
            Coarse.Add(near, near);
            return near;
        }

        private static Model Grow(Trees kind, int number, Color? own, bool far)
        {
            Model m = new Model();
            float Any(int what, float from, float to) { return Mathf.Lerp(from, to, Model.Part(number * 7 + (int)kind, what)); }
            Vector3 Out(int k) { float y = 2f * Model.Part(number, 1000 + k) - 1f, a = Mathf.Tau * Model.Part(number, 3000 + k), r = Mathf.Sqrt(1f - y * y); return new Vector3(Mathf.Cos(a) * r, y, Mathf.Sin(a) * r); }
            Color bark = new Color("5d4a3a"), leaves = own ?? new[] { new Color("5f8a34"), new Color("6f9438"), new Color("4f7c36"), new Color("7f9238") }[number & 3];
            if (kind == Trees.Fir)
            {
                Color green = own ?? new[] { new Color("37593a"), new Color("41633c"), new Color("30523c"), new Color("4a6334") }[number & 3];
                m.Is = Made.Wood; m.Turned(bark, Vector3.Zero, 0.03f, new Vector2(0.17f, -0.3f), new Vector2(0.11f, 0.5f), new Vector2(0.06f, 2.6f), new Vector2(0.012f, 4.5f)); m.Is = Made.Needles;
                int floors = far ? 8 : 17, around = far ? 6 : 9;
                for (int i = 0; i < floors; i++)
                {
                    float up = i / (float)(floors - 1), y = 0.55f + 3.95f * Mathf.Pow(up, 0.9f), r = Mathf.Lerp(1.3f, 0.16f, Mathf.Pow(up, 0.85f));
                    m.Sway = 0.01f + 0.05f * up;
                    for (int a = 0; a < around; a++)
                    {
                        float turn = Mathf.Tau * (a + 0.5f * (i & 1) + 0.5f * Model.Part(number, i * 20 + a)) / around, long_ = r * (0.72f + 0.45f * Model.Part(number, i * 20 + a + 500)), hangs = Mathf.Lerp(-0.42f, 0.35f, up) + 0.2f * (Model.Part(number, i * 20 + a + 800) - 0.5f);
                        Vector3 way = new Vector3(Mathf.Sin(turn), hangs, Mathf.Cos(turn)).Normalized(), side = way.Cross(Vector3.Up).Normalized(), look = (Vector3.Up * 0.75f + way).Normalized();
                        Color tone = green.Lightened(0.1f * Model.Part(number, i * 20 + a + 900) + 0.05f * up);
                        for (int k = 0; k < (far ? 1 : 2); k++)
                            m.Twig(tone, new Vector3(0f, y, 0f) + way * long_ * 0.5f, look, (side * Mathf.Cos(k * 1.25f - 0.3f) + side.Cross(way) * Mathf.Sin(k * 1.25f - 0.3f)) * (far ? 0.55f : 0.4f) * (0.35f + 0.65f * long_), way * long_ * 0.52f);
                    }
                }
                return m;
            }
            List<(Vector3 At, Vector3 Size)> clumps = new List<(Vector3, Vector3)>();
            bool birch = kind == Trees.Birch;
            if (birch)
            {
                m.Is = Made.Paint; m.Tube(new Color("d8d4c8"), 0.1f, 0.03f, new Vector3(0f, -0.3f, 0f), new Vector3(0.05f, 1.2f, 0f), new Vector3(Any(1, -0.15f, 0.15f), 3.9f, 0.05f));
                m.Is = Made.Wood; for (int i = 0; i < 14; i++) m.Pebble(new Color("2c2622"), new Vector3(0.02f + 0.07f * Mathf.Sin(i * 2.1f), 0.1f + 0.19f * i, 0.07f * Mathf.Cos(i * 2.1f)), new Vector3(0.045f, 0.018f, 0.04f), 0.1f, i, 1);
                leaves = leaves.Lerp(new Color("8a9a3a"), 0.35f);
                for (int i = 0; i < 9; i++) { float turn = i * 2.4f + Any(3, 0f, 6f), off = 0.52f - 0.045f * i; clumps.Add((new Vector3(off * Mathf.Cos(turn), 1.75f + 0.28f * i, off * Mathf.Sin(turn)), new Vector3(0.48f, 0.55f, 0.48f) * (1f - 0.045f * i))); }
            }
            else
            {
                m.Is = Made.Wood; m.Turned(bark, Vector3.Zero, 0.15f, new Vector2(0.34f, -0.3f), new Vector2(0.19f, 0.25f), new Vector2(0.14f, 1.3f), new Vector2(0.07f, 3.1f));
                for (int i = 0; i < 9; i++)
                {
                    float turn = i * 2.4f + 0.7f * Model.Part(number, i), off = Any(i + 20, 0.8f, 1.15f) * (i < 4 ? 1.1f : 0.9f); Vector3 end = new Vector3(Mathf.Sin(turn) * off, i < 4 ? Any(i + 3, 1.35f, 1.75f) : Any(i + 3, 2.1f, 3f), Mathf.Cos(turn) * off);
                    m.Tube(bark, 0.06f, 0.02f, new Vector3(0f, 0.8f + 0.11f * i, 0f), end * new Vector3(0.5f, 0.8f, 0.5f), end); clumps.Add((end, new Vector3(1.1f, 0.85f, 1.1f) * Any(i + 8, 0.58f, 0.86f)));
                }
                clumps.Add((new Vector3(Any(31, -0.25f, 0.25f), 3.35f, Any(32, -0.25f, 0.25f)), new Vector3(0.9f, 0.7f, 0.9f))); clumps.Add((new Vector3(Any(30, -0.2f, 0.2f), 2.5f, 0f), new Vector3(1.15f, 0.9f, 1.15f)));
            }
            m.Is = Made.Leaves; m.Sway = 0.045f;
            Vector3 middle = new Vector3(0f, birch ? 2.7f : 2.2f, 0f);
            int each = far ? 11 : birch ? 62 : 78, n = 0;
            float size = (far ? 0.42f : 0.2f) * (birch ? 0.8f : 1f);
            foreach ((Vector3 at, Vector3 wide) in clumps)
                for (int i = 0; i < each; i++, n++)
                {
                    Vector3 way = Out(n), there = at + way * wide * Mathf.Lerp(0.55f, 1.05f, Mathf.Sqrt(Model.Part(number, 5000 + n))), look = (way * 0.55f + (there - middle).Normalized() * 0.6f + Vector3.Up * 0.25f).Normalized();
                    Vector3 right = Out(n + 7000).Cross(way).Normalized(), up = right.Cross(way.Lerp(Out(n + 9000), 0.45f)).Normalized(); float s = size * (0.75f + 0.6f * Model.Part(number, 6000 + n));
                    float deep = Mathf.Clamp((there - middle).Length() / (birch ? 1.25f : 1.6f) + 0.25f * way.Y, 0.35f, 1f); // dark within and below
                    m.Twig(leaves.Darkened(0.75f * (1f - deep)).Lightened(0.09f * Model.Part(number, 6500 + n)), there, look, right * s, up * s);
                }
            return m;
        }
    }
}
