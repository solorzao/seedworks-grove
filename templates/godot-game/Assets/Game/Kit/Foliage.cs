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

        /// <summary>A spruce, or in the colours of October a larch: boughs in rough floors around a trunk, each a bent card with a picture of its twigs (Sprig), and under it
        /// what hangs from it. Low down where no light comes its twigs are bare, and its roots begin above the ground.</summary>
        internal void Conifer(int number, Color? own, bool far)
        {
            bool larch = own is Color o && o.H > 0.04f && o.H < 0.18f && o.S > 0.35f;
            Color green = own ?? new[] { new Color("37593a"), new Color("41633c"), new Color("30523c"), new Color("4a6334") }[number & 3], bark = larch ? new Color("6b5040") : new Color("5f5549");
            float Any(int what) { return Model.Part(number * 7 + 1, what); }
            Is = Made.Bark; _grain = larch ? 1 : 2; _hang = new Vector4(0f, 0f, 0f, NoBranch);
            if (far) Turned(bark, Vector3.Zero, 0f, new Vector2(0.15f, -0.3f), new Vector2(0.11f, 1f), new Vector2(0.015f, 4.4f));
            else
            {
                Turned(bark, Vector3.Zero, 0.03f, new Vector2(0.25f, -0.3f), new Vector2(0.175f, 0.03f), new Vector2(0.13f, 0.3f), new Vector2(0.105f, 1.3f), new Vector2(0.06f, 2.8f), new Vector2(0.012f, 4.45f));
                for (int i = 0; i < 5; i++)
                {
                    float turn = Mathf.Tau * (i + 0.6f * Any(i + 60)) / 5f, long_ = 0.45f + 0.4f * Any(i + 70); Vector3 way = new Vector3(Mathf.Sin(turn), 0f, Mathf.Cos(turn)), beside = new Vector3(way.Z, 0f, -way.X) * (Any(i + 80) - 0.5f) * 0.3f;
                    Tube(bark.Darkened(0.1f), 0.06f, 0.014f, way * 0.1f + Vector3.Up * 0.13f, way * long_ + beside - Vector3.Up * 0.03f);
                }
            }
            _grain = 2; Is = Made.Needles;
            if (!far) for (int i = 0; i < 11; i++) // what has died in the shade
            {
                float turn = i * 2.4f + Any(i + 90), y = 0.32f + 0.085f * i, long_ = 0.34f + 0.42f * Any(i + 100); Vector3 way = new Vector3(Mathf.Sin(turn), 0.25f * (Any(i + 110) - 0.65f), Mathf.Cos(turn)).Normalized();
                Bough(new Color(0.5f, 0.42f, 0.35f, 0.7f), 3, y, way, long_, 0.42f * long_, Vector3.Up * 0.3f + way, i * 1.9f, -0.03f, 1, i);
            }
            int floors = far ? 8 : 15, n = 0;
            for (int i = 0; i < floors; i++)
            {
                float up = i / (floors - 1f), y = Mathf.Lerp(0.95f, 4.22f, Mathf.Pow(up, 0.94f)) + 0.12f * (Any(i + 120) - 0.5f), r = Mathf.Lerp(1.3f, 0.2f, Mathf.Pow(up, 0.82f)) * (larch ? 0.95f : 1f);
                int around = far ? 6 : up < 0.7f ? 6 : 5;
                Sway = 0.01f + 0.05f * up;
                for (int a = 0; a < around; a++, n++)
                {
                    float turn = Mathf.Tau * (a + 0.5f * (i & 1) + 0.6f * Any(n + 200)) / around, long_ = r * (0.64f + 0.5f * Any(n + 400)), rises = (larch ? Mathf.Lerp(-0.1f, 0.8f, up) : Mathf.Lerp(-0.36f, 0.6f, up)) + 0.24f * (Any(n + 600) - 0.5f);
                    Vector3 way = new Vector3(Mathf.Sin(turn), rises, Mathf.Cos(turn)).Normalized(), flat = new Vector3(Mathf.Sin(turn), 0f, Mathf.Cos(turn)), look = (Vector3.Up * 0.7f + flat).Normalized();
                    Color tone = green.Lightened(0.1f * Any(n + 800) + 0.05f * up); tone.A = 1f;
                    Bough(tone, larch ? 2 : 0, y, way, long_, (larch ? 0.5f : 0.46f) * long_, look, 0.7f * (Any(n + 1000) - 0.5f), larch ? 0.1f : -0.05f, far ? 1 : 2, n);
                    if (larch) { if (!far) Bough(tone, 2, y, (way + Vector3.Up * 0.12f).Normalized(), long_ * 0.85f, 0.42f * long_, (Vector3.Up * 0.2f + flat).Normalized(), 1.35f, 0.08f, 1, n + 3); continue; }
                    if (up > 0.86f) continue;
                    float hangs = (0.5f - 0.24f * up) * (0.75f + 0.5f * Any(n + 1200)); Vector3 side = new Vector3(flat.Z, 0f, -flat.X), root = Vector3.Up * y;
                    if (!far) Hanging(tone.Darkened(0.06f), root + way * long_ * 0.12f, root + way * long_ * 0.98f, hangs, flat * 0.9f + Vector3.Up * 0.3f, n, y, 0.35f);
                    Vector3 out_ = root + way * long_ * (0.58f + 0.24f * Any(n + 1400)), half = (side + flat * 0.5f * (Any(n + 1600) - 0.5f)) * long_ * 0.4f;
                    Hanging(tone, out_ - half, out_ + half, hangs * 0.9f, flat + Vector3.Up * 0.25f, n + 7, y, 0.8f);
                }
            }
            Sway = 0.06f;
            for (int i = 0; i < 2; i++) Bough(green.Lightened(0.08f), larch ? 2 : 0, 4.05f, Vector3.Up, 0.72f, 0.075f, new Vector3(Mathf.Cos(i * 1.57f), 0.5f, Mathf.Sin(i * 1.57f)), i * 1.57f, 0f, 1, i); // its tip
            Sway = 0f; _hang = null;
        }

        /// <summary>A bough from the trunk outwards, so long and to each side so wide, in so many pieces: bends says how far its tip goes up, roll how it is turned around itself.</summary>
        private void Bough(Color color, int kind, float y, Vector3 way, float long_, float wide, Vector3 look, float roll, float bends, int pieces, int own)
        {
            Vector3 side = way.Cross(Mathf.Abs(way.Y) < 0.95f ? Vector3.Up : Vector3.Right).Normalized(), up = side.Cross(way); side = side * Mathf.Cos(roll) + up * Mathf.Sin(roll);
            _hang = new Vector4(way.X * long_ * 0.62f, y + way.Y * long_ * 0.62f, way.Z * long_ * 0.62f, y);
            int first = _points.Count; float turned = (own & 1) == 0 ? 1f : -1f, deep = color.A;
            for (int i = 0; i <= pieces; i++)
            {
                float t = i / (float)pieces; Vector3 at = Vector3.Up * y + way * (0.03f + long_ * t) + Vector3.Up * long_ * (bends * t * t - (pieces > 1 ? 0.10f * Mathf.Sin(Mathf.Pi * t) : 0f));
                color.A = deep * Mathf.Lerp(0.3f, 1f, t);
                for (int k = -1; k <= 1; k += 2) Card(at + side * wide * k, look, color, new Vector2(0.48f + 0.36f * k * turned, 1f - 0.985f * t), kind, own);
            }
            for (int i = 0; i < pieces; i++) _corners.AddRange(new[] { first + 2 * i, first + 2 * i + 1, first + 2 * i + 3, first + 2 * i, first + 2 * i + 3, first + 2 * i + 2 });
        }

        /// <summary>Twigs that hang down from a line, so far.</summary>
        private void Hanging(Color color, Vector3 from, Vector3 to, float far, Vector3 look, int own, float y, float inner)
        {
            Vector3 middle = (from + to) * 0.5f - Vector3.Up * far * 0.3f; _hang = new Vector4(middle.X, middle.Y, middle.Z, y); look = look.Normalized();
            float left = (own & 1) == 0 ? 0.02f : 0.98f, right = 1f - left; int first = _points.Count; Color dark = color;
            dark.A = inner; Card(from, look, dark, new Vector2(left, 0.03f), 1, own); dark.A = 1f; Card(to, look, dark, new Vector2(right, 0.03f), 1, own);
            dark.A = inner * 0.7f; Card(from - Vector3.Up * far, look, dark, new Vector2(left, 0.8f), 1, own); dark.A = 0.8f; Card(to - Vector3.Up * far, look, dark, new Vector2(right, 0.8f), 1, own);
            _corners.AddRange(new[] { first, first + 1, first + 3, first, first + 3, first + 2 });
        }

        /// <summary>A corner of a card, which shows this place of the picture with the twigs.</summary>
        private void Card(Vector3 at, Vector3 look, Color color, Vector2 on, int kind, int own)
        {
            Point(at, look, color);
            _made[^4] = (kind + on.X) / 4f; _made[^3] = on.Y; _made[^2] = own % 97;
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
  size *= smoothstep(0.35, 0.8, h - place.b) * (1.0 - abs(place.a) * (0.6 + 0.4 * step(0.35, any))) * (1.0 - white(vec3(foot.x, h, foot.y))); size *= mix(1.0, smoothstep(0.52, 0.66, bumps(foot * 0.09 + 40.0)), flowers);
  vec3 at = vec3(foot.x, h - 0.02, foot.y) + mat3(MODEL_MATRIX) * VERTEX * size;
  float blows = gust(foot), by = COLOR.r * COLOR.r * 0.11 * size * blows * (0.7 + sin(now * 1.7 + at.x * 0.3 + at.z * 0.22) * 0.6 + sin(now * 3.9 + at.x * 1.3 + any * 6.0) * 0.3);
  VERTEX = (inverse(MODEL_MATRIX) * vec4(at + wind * by - vec3(0.0, 0.6 * by * length(wind), 0.0), 1.0)).xyz;
  vec3 green = sown(color); high_up = COLOR.r; bloom = COLOR.g;
  tint = mix(green, green * vec3(1.55, 1.22, 0.85), smoothstep(0.38, 0.78, wide * 0.6 + patch_ * 0.5)) * (0.7 + 0.7 * fract(any * 7.0 + COLOR.b)); tint = mix(tint, vec3(0.3, 0.23, 0.1), step(0.86, fract(any * 19.0 + COLOR.b)) * 0.7);
  tint = mix(tint, vec3(0.3, 0.13, 0.03), 0.5 * autumn(foot) * any); tint = mix(tint, dyed(flower), COLOR.g); NORMAL = normalize(vec3(0.0, 1.0, 0.0) + 0.45 * NORMAL);
}
void fragment() { NORMAL = normalize(FRONT_FACING ? NORMAL : -NORMAL); ALBEDO = tint * mix(0.3, 1.3, high_up); BACKLIGHT = vec3(0.45, 0.55, 0.18); ROUGHNESS = mix(0.6, 0.35, wet); SPECULAR = 0.3; }"; } }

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

        // ---- needles ----

        private readonly Dictionary<Mesh, Color> _firs = new Dictionary<Mesh, Color>();
        private bool _littered;

        /// <summary>Around the foot of a spruce or a larch lie its needles, and little grass grows there: in the map of the land that is less than nothing where a field is more.</summary>
        private void Needles(Vector3 at, float far)
        {
            if (_places == null) return;
            Photos.Ask("forest");
            int side = _land.Cells + 1; float cell = _land.Cell * 0.001f, half = _land.Wide * 0.0005f;
            for (int j = Math.Max(0, (int)((at.Z - far + half) / cell)); j < side && j * cell - half < at.Z + far; j++)
                for (int i = Math.Max(0, (int)((at.X - far + half) / cell)); i < side && i * cell - half < at.X + far; i++)
                {
                    int n = (j * side + i) * 8 + 6; float was = (float)BitConverter.ToHalf(_places, n), off = new Vector2(i * cell - half - at.X, j * cell - half - at.Z).Length() / far;
                    if (was <= 0f && off < 1f) BitConverter.TryWriteBytes(_places.AsSpan(n), (Half)Mathf.Max(-1f, was - 1.1f * (1f - off)));
                }
            _littered = true;
        }

        /// <summary>Once a tick: what has fallen since the last one.</summary>
        private void Litters()
        {
            if (!_littered) return;
            _littered = false;
            using Image image = Image.CreateFromData(_land.Cells + 1, _land.Cells + 1, false, Image.Format.Rgbah, _places);
            _map.Update(image);
        }

        private static string TrueAfar { get { return @"shader_type spatial; render_mode diffuse_burley, cull_disabled, shadows_disabled;
uniform vec3 color : source_color; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float now = 0.0;
varying vec2 on; varying flat float whose;
" + Noise + Breeze + Painting + Looks + Stuff + @"
void vertex() {
  vec3 foot = MODEL_MATRIX[3].xyz, eye = MAIN_CAM_INV_VIEW_MATRIX[3].xyz; whose = chance(foot.xz); on = vec2(UV.x, 1.0 - UV.y);
  vec2 to = eye.xz - foot.xz; float far = length(to), size = smoothstep(62.0 + 24.0 * whose, 78.0 + 24.0 * whose, far); to /= max(0.1, far);
  vec3 at = foot + vec3(to.y, 0.0, -to.x) * (on.x - 0.5) * length(MODEL_MATRIX[0].xyz) * min(1.0, size * 3.0) + vec3(0.0, on.y * length(MODEL_MATRIX[1].xyz) * size - 0.9, 0.0);
  VERTEX = (inverse(MODEL_MATRIX) * vec4(at, 1.0)).xyz; NORMAL = normalize(inverse(mat3(MODEL_MATRIX)) * vec3(to.x * 0.5, 1.0, to.y * 0.5));
}
void fragment() { // six trees beside each other, each of its own height, ragged where their branches end
  float x = on.x * 6.0, i = floor(x), one = chance(vec2(i, whose * 97.0)), up = on.y / (0.5 + 0.5 * one), side = abs(fract(x) - 0.5 + 0.2 * (one - 0.5)), px = fwidth(x);
  float wide = 0.5 * (1.0 - up) * (0.72 + 0.5 * mix(0.5, fract(up * 9.0 + one * 5.0), seen(0.5, px * 3.0))) + 0.03; if (up > 1.0 || side > wide) discard;
  if (!FRONT_FACING) NORMAL = -NORMAL;
  ALBEDO = dyed(color) * mix(vec3(1.18, 1.0, 0.7), vec3(1.0), smoothstep(0.0, 0.02, color.r - color.g)) * (0.3 + 0.45 * up) * (0.75 + 0.5 * one); ROUGHNESS = 0.9; SPECULAR = 0.1;
}"; } }
        private static readonly Shader AfarShader = new Shader();

        /// <summary>A wood in which one can walk is strewn thin, and from far away its hills would be bare. So around each of its trees more are seen that are only there from seventy metres
        /// on, and so are some where nobody walks: on steep slopes, and on the hills behind the end of the land. They are cards with six trees, two triangles each: a dark carpet with a
        /// ragged edge. Two kinds of trees have patches of their own.</summary>
        private void Afar(Game.Sim.Spots places, Color color)
        {
            List<Transform3D> all = new List<Transform3D>();
            float half = _land.Wide / 2000f, apart = Modest ? 14f : 9f; int many = (int)((half + 190f) / apart), which = _afar++;
            void Six(float x, float z, float high, int n) { all.Add(new Transform3D(Basis.Identity.Scaled(new Vector3(11f + 4f * Model.Part(n, 73), high * (1f + 0.4f * Model.Part(n, 74)), 1f)), new Vector3(x, High(x, z), z))); }
            for (int n = 0; n < places.All.Length * (Modest ? 3 : 5); n++)
            {
                Game.Sim.Spot by = places.All[n % places.All.Length]; float turn = Mathf.Tau * Model.Part(n, 71), off = 3f + 9f * Model.Part(n, 72);
                Six(by.X * 0.001f + off * Mathf.Cos(turn), by.Z * 0.001f + off * Mathf.Sin(turn), 0.045f * by.Size, n);
            }
            for (int j = -many; which < 2 && j <= many; j++)
                for (int i = -many; i <= many; i++)
                {
                    int n = (j + many) * 997 + i + many; float x = (i + Model.Part(n, 75)) * apart, z = (j + Model.Part(n, 76)) * apart;
                    if (Wave(x / 46f + 21f, z / 46f) * 0.7f + Wave(x / 15f, z / 15f + 8f) * 0.3f > 0.5f == (which == 1)) continue;
                    if ((Outside(x, z) > 0f || _land.Steep((int)(x * 1000f), (int)(z * 1000f)) > 60) && High(x, z) > 2f) Six(x, z, 6.2f, n);
                }
            MultiMesh trees = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = new QuadMesh { Size = Vector2.One }, InstanceCount = all.Count };
            for (int n = 0; n < all.Count; n++) trees.SetInstanceTransform(n, all[n]);
            AfarShader.Code = TrueAfar; AfarShader.SetDefaultTextureParameter(UnevenName, _uneven);
            ShaderMaterial material = new ShaderMaterial { Shader = AfarShader }; material.SetShaderParameter(ColorName, color); Goes(material);
            AddChild(new MultiMeshInstance3D { Multimesh = trees, MaterialOverride = material, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off, CustomAabb = new Aabb(-Vector3.One * 5000f, Vector3.One * 10000f) });
        }
        private int _afar; // so many kinds of trees have theirs

        private static string TrueStick { get { return @"shader_type spatial; render_mode diffuse_burley, cull_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform vec3 eye; uniform float square; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float wet = 0.0;
varying vec3 tint; uniform float now = 0.0;
" + Noise + Breeze + Painting + Looks + @"
void vertex() {
  vec2 foot = MODEL_MATRIX[3].xz; foot += square * floor((eye.xz - foot) / square + 0.5); vec4 place = textureLod(map, foot * fit.x + fit.y, 0.0); float any = chance(foot * 31.0);
  vec2 lean = vec2(textureLod(map, (foot + vec2(1.0, 0.0)) * fit.x + fit.y, 0.0).r, textureLod(map, (foot + vec2(0.0, 1.0)) * fit.x + fit.y, 0.0).r) - place.r;
  float size = smoothstep(0.5, 0.36, distance(foot, eye.xz) / square) * step(0.04 + any * 0.5, -place.a) * smoothstep(0.15, 0.3, place.g) * (0.45 + 1.1 * fract(any * 17.0)) * (1.0 - white(vec3(foot.x, place.r, foot.y)));
  vec3 off = mat3(MODEL_MATRIX) * VERTEX * size; VERTEX = (inverse(MODEL_MATRIX) * vec4(vec3(foot.x, place.r + dot(lean, off.xz) + 0.006, foot.y) + off, 1.0)).xyz;
  tint = mix(vec3(0.055, 0.04, 0.03), vec3(0.16, 0.13, 0.1), fract(any * 7.0)) * (0.6 + 0.6 * COLOR.r);
}
void fragment() { ALBEDO = tint; ROUGHNESS = mix(0.9, 0.4, wet); SPECULAR = 0.2; }"; } }

        /// <summary>Dead twigs on the needles around whoever looks: each a bent stick with two or three thinner ones.</summary>
        private void Sticks(int count)
        {
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>(); List<Color> colors = new List<Color>(); List<int> corners = new List<int>();
            void Stick(Vector3 a, Vector3 b, float wide, float thin)
            {
                Vector3 way = (b - a).Normalized(), side = way.Cross(Vector3.Up).Normalized(), up = side.Cross(way);
                for (int k = 0; k < 3; k++)
                {
                    Vector3 one = side * Mathf.Cos(k * 2.094f) + up * Mathf.Sin(k * 2.094f), two = side * Mathf.Cos(k * 2.094f + 2.094f) + up * Mathf.Sin(k * 2.094f + 2.094f);
                    foreach ((Vector3 at, Vector3 look) in new[] { (a + one * wide, one), (b + one * thin, one), (b + two * thin, two), (a + one * wide, one), (b + two * thin, two), (a + two * wide, two) })
                    { points.Add(at); normals.Add(look); colors.Add(new Color(0.5f + 0.5f * look.Y, 0f, 0f)); corners.Add(corners.Count); }
                }
            }
            Vector3 middle = new Vector3(0.02f, 0.016f, 0.03f);
            Stick(new Vector3(-0.2f, 0.004f, 0f), middle, 0.0075f, 0.006f); Stick(middle, new Vector3(0.23f, 0.01f, -0.02f), 0.006f, 0.0025f);
            Stick(middle, new Vector3(0.1f, 0.05f, 0.13f), 0.004f, 0.0018f); Stick(new Vector3(-0.09f, 0.01f, 0.015f), new Vector3(-0.03f, 0.02f, -0.12f), 0.004f, 0.0018f);
            StickShader.Code = TrueStick;
            ShaderMaterial material = new ShaderMaterial { Shader = StickShader };
            material.SetShaderParameter(SquareName, Meadow); Fit(material); _meadows.Add(material); Goes(material);
            MultiMesh many = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = Shape(points, normals, colors, corners), InstanceCount = count };
            Game.Sim.Rng chance = new Game.Sim.Rng(count);
            for (int i = 0; i < count; i++)
                many.SetInstanceTransform(i, new Transform3D(new Basis(Vector3.Up, chance.NextInt(628) * 0.01f), new Vector3(chance.NextInt(5600) * 0.01f, 0f, chance.NextInt(5600) * 0.01f)));
            AddChild(new MultiMeshInstance3D { Multimesh = many, MaterialOverride = material, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off, CustomAabb = new Aabb(-Vector3.One * 5000f, Vector3.One * 10000f) });
        }
        private static readonly Shader StickShader = new Shader();

        /// <summary>Which branches stand in the way of the eye: between it and whom the camera follows they are parted, as by a hand, and right before the lens there are none.
        /// Each twig goes as a whole, back along its branch to the trunk, and each a little sooner or later than the next. The shadows stay as they are.</summary>
        internal const string Opens = @"
float inway(vec3 p, vec3 eye, vec3 whom, float any) { // 0: as it grew, 1: not there
  vec3 to = whom - eye, d = p - eye; float far = length(to); to /= far; float t = dot(d, to);
  float beside = length(d - to * t) * far / max(t, 0.4) + (any - 0.5) * 0.8; // in metres where she is
  return max((1.0 - smoothstep(0.95, 1.8, beside)) * smoothstep(far - 0.05, far - 0.7, t), 1.0 - smoothstep(1.5, 3.3, length(d) + (any - 0.5) * 0.9)); }
float trunk_inway(vec3 foot, float high, vec3 eye, vec3 whom) { // a trunk goes as a whole, too: thinner and thinner
  vec2 to = whom.xz - eye.xz, d = foot.xz - eye.xz; float far = max(0.1, length(to)); to /= far; float t = dot(d, to), y = mix(eye.y, whom.y, t / far) - foot.y;
  float beside = abs(d.x * to.y - d.y * to.x) * far / max(t, 0.4);
  return max((1.0 - smoothstep(0.3, 0.85, beside)) * smoothstep(far - 0.1, far - 0.6, t) * smoothstep(high + 0.3, high - 0.2, y), 1.0 - smoothstep(0.9, 2.2, length(d))) * step(-0.3, t); }
";

        private static string TrueCrown { get { return @"shader_type spatial; render_mode diffuse_burley, cull_disabled, world_vertex_coords;
uniform sampler2D twigs : repeat_disable, filter_linear_mipmap_anisotropic; uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float wet = 0.0; uniform vec4 her = vec4(0.0);
varying vec3 there; varying vec3 onto; varying vec3 n; varying flat vec2 root; varying flat float is;
" + Noise + Breeze + Painting + Looks + Stuff + Photos.Words + Opens + @"
void vertex() {
  onto = CUSTOM0.xyz; is = CUSTOM0.w; vec3 foot = MODEL_MATRIX[3].xyz, at = VERTEX, eye = MAIN_CAM_INV_VIEW_MATRIX[3].xyz; root = foot.xz; n = normalize(NORMAL); there = at;
  float blows = gust(at.xz), by = max(0.0, UV.y) * blows * (0.35 + 0.6 * sin(now * 1.3 + at.x * 0.35 + at.z * 0.2) + 0.4 * sin(now * 2.9 + at.x * 1.1 + at.y * 0.9));
  if (distance(eye, INV_VIEW_MATRIX[3].xyz) < 0.01) { // not for the sun and the lamps: the shadow of a tree stays whole
    vec3 middle = (MODEL_MATRIX * vec4(CUSTOM1.xyz, 1.0)).xyz;
    if (is > 14.5) at.xz = mix(at.xz, foot.xz, min(1.0, 1.35 * her.w * trunk_inway(foot, 4.5 * length(MODEL_MATRIX[1].xyz), eye, her.xyz))); // no line is left of it
    else at = mix(at, CUSTOM1.w < -90.0 ? middle : (MODEL_MATRIX * vec4(0.0, CUSTOM1.w, 0.0, 1.0)).xyz, max(her.w * inway(middle, eye, her.xyz, chance(vec2(onto.z, foot.x * 3.1))), 1.0 - smoothstep(0.4, 1.2, distance(middle, eye))));
  }
  VERTEX = at + wind * by;
}
void fragment() {
  if (!FRONT_FACING) NORMAL = -NORMAL; // a card has two sides, and both take the light as the crown does
  vec3 c = worn_thing(COLOR.rgb, there, root, normalize(n).y, UV.y); c = dyed(linear(c)); float rough, wide = lumps(there.xz * 0.45 + there.y * 0.3); vec3 through = vec3(0.0);
  if (is < 14.5) {
    vec4 t = texture(twigs, onto.xy); if (t.a < 0.5) discard;
    vec3 wood = vec3(0.075, 0.052, 0.036) * (0.5 + t.r); c *= (0.3 + 1.35 * t.r) * (0.75 + 0.5 * wide); c *= mix(vec3(1.18, 1.0, 0.7), vec3(1.0), smoothstep(0.0, 0.02, c.r - c.g)); c = mix(c, wood, t.g); c *= mix(0.16, 1.0, COLOR.a * COLOR.a); // no spruce is as blue as it is painted
    rough = 0.7; through = c * (1.0 - t.g) * vec3(0.9, 0.85, 0.5) * COLOR.a; SPECULAR = 0.12;
  } else { // bark: upright flakes, larger low down, and dark where they part. On one side of it there is moss
    float turn = atan(onto.x, onto.z) * 10.18592, larch = step(0.05, 0.15 - fract(is)), px = length(vec2(length(dFdx(onto)), length(dFdy(onto)))), fine = seen(0.05, px), grit = lumps(vec2(turn * 2.0, onto.y * 90.0));" + Photos.Trunk + @"
    vec2 q = vec2(turn * mix(0.375, 0.25, larch), (onto.y * 9.0 + onto.y * onto.y * 1.4) * mix(1.0, 0.6, larch)); q += 1.5 * (vec2(hills(vec2(turn, onto.y * 11.0)), hills(vec2(turn + 20.0, onto.y * 11.0 + 7.0))) - 0.5); q.x += 0.5 * mod(floor(q.y), 2.0);
    vec2 i = floor(q), f = fract(q); float any = chance(i + root), edge_ = min(min(f.x, 1.0 - f.x), min(f.y, 1.0 - f.y) * 2.2), flake = smoothstep(0.0, 0.2, edge_), h = flake * 0.006 + grit * 0.003;
    c *= mix(0.72, (0.34 + 0.66 * flake) * (0.62 + 0.5 * any) * (0.72 + 0.56 * grit) * (0.85 + 0.3 * f.y), fine) * (0.8 + 0.4 * wide);
    c = mix(c, vec3(0.05, 0.065, 0.03) * (0.5 + grit), smoothstep(0.35, 0.85, dot(normalize(onto.xz + 1e-5), vec2(0.6, -0.8)) * 0.55 + 0.6 * lumps(vec2(turn * 0.25, onto.y * 2.0 + root.x)) + 0.35 * smoothstep(1.2, 0.0, onto.y) - 0.2) * 0.6);
    rough = 0.9; SPECULAR = 0.2; NORMAL = bent(NORMAL, VERTEX, h * fine);
" + Photos.Barked + @"  }
  float soaked = wet * smoothstep(-0.2, 0.8, normalize(n).y + 0.4); c *= 1.0 - 0.4 * soaked; rough = mix(rough, 0.3, soaked * 0.7);
  ALBEDO = c; ROUGHNESS = rough; BACKLIGHT = through;
}"; } }

        /// <summary>What the crowns of needles are drawn with: once for all trees, with both sides of each card.</summary>
        private static readonly ShaderMaterial Crown = new ShaderMaterial { Shader = new Shader() };
        private static readonly StringName TwigsName = "twigs";
        private static ImageTexture _twigs;

        /// <summary>The four twigs beside each other, and each smaller copy of them covers as much as the large one: else a wood would become bare where it is far away.</summary>
        private static ImageTexture Twigs()
        {
            const int Side = Sprig.Side;
            Sprig[] four = new Sprig[4]; System.Threading.Tasks.Parallel.For(0, 4, i => four[i] = new Sprig(i));
            List<byte> made = new List<byte>(Side * Side * 22);
            for (int level = 0, wide = Side * 4, high = Side; ; level++, wide = Math.Max(1, wide / 2), high = Math.Max(1, high / 2))
            {
                byte[] one = new byte[wide * high * 4];
                for (int y = 0; y < high; y++) for (int x = 0; x < wide; x++) four[x / high].Into(one.AsSpan((y * wide + x) * 4), Math.Min(level, Sprig.Levels - 1), x % high, y);
                made.AddRange(one);
                if (wide == 1) break;
            }
            using Image image = Image.CreateFromData(Side * 4, Side, true, Image.Format.Rgba8, made.ToArray());
            return ImageTexture.CreateFromImage(image);
        }

        /// <summary>A tree that has grown, and the same with few large twigs for far away.</summary>
        private Mesh Grown(Trees kind, int number, Color? own)
        {
            ArrayMesh near = Grow(kind, number, own, false).Mesh(), far = Grow(kind, number, own, true).Mesh();
            if (kind == Trees.Fir) { near.SurfaceSetMaterial(0, Crown); far.SurfaceSetMaterial(0, Crown); }
            if (kind == Trees.Fir) _firs[near] = own ?? new Color("37593a");
            _rough[near] = far;
            Coarse.Add(near, near);
            return near;
        }

        private static Model Grow(Trees kind, int number, Color? own, bool far)
        {
            Model m = new Model();
            float Any(int what, float from, float to) { return Mathf.Lerp(from, to, Model.Part(number * 7 + (int)kind, what)); }
            Vector3 Out(int k) { float y = 2f * Model.Part(number, 1000 + k) - 1f, a = Mathf.Tau * Model.Part(number, 3000 + k), r = Mathf.Sqrt(1f - y * y); return new Vector3(Mathf.Cos(a) * r, y, Mathf.Sin(a) * r); }
            Color bark = new Color("5d4a3a"), leaves = own ?? new[] { new Color("5f8a34"), new Color("6f9438"), new Color("4f7c36"), new Color("7f9238") }[number & 3];
            if (kind == Trees.Fir) { m.Conifer(number, own, far); return m; }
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
                m.Is = Made.Bark; m.Turned(bark, Vector3.Zero, 0.15f, new Vector2(0.34f, -0.3f), new Vector2(0.19f, 0.25f), new Vector2(0.14f, 1.3f), new Vector2(0.07f, 3.1f));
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

    /// <summary>A twig, reckoned needle by needle, as large as 0.9 metres: 0 what a spruce holds out flat, 1 what hangs from its boughs, 2 a larch with its tufts, 3 a dead one.
    /// For each point it knows how much of it is covered, how bright it is and whether it is wood, in smaller and smaller copies.</summary>
    internal sealed class Sprig
    {
        internal const int Side = 512, Levels = 10;
        private const float M = Side / 0.9f, Up = -Mathf.Pi / 2f;
        private readonly float[][] _there = new float[Levels][], _tone = new float[Levels][], _wood = new float[Levels][];
        private readonly float[] _more = new float[Levels];
        private readonly int _kind;
        private int _n;

        internal Sprig(int kind)
        {
            _kind = kind;
            for (int i = 0; i < Levels; i++) { int side = Side >> i; _there[i] = new float[side * side]; _tone[i] = new float[side * side]; _wood[i] = new float[side * side]; }
            if (kind == 0) Flat(); else if (kind == 1) Hangs(); else if (kind == 2) Larch(); else Dead(new Vector2(Side * 0.5f, Side * 0.995f), Up, 0.85f, 0.008f, 2);
            Shrinks();
        }

        private float Any() { return Model.Part(_kind * 7919 + 11, _n++); }

        /// <summary>A line from a to b, so many points wide at both ends, and how bright it is there.</summary>
        private void Line(Vector2 a, Vector2 b, float wide, float thin, float from, float to, float wood)
        {
            float r = Math.Max(wide, thin) + 1f; float[] there = _there[0], tone = _tone[0], isWood = _wood[0];
            int left = Math.Max(0, (int)(Math.Min(a.X, b.X) - r)), right = Math.Min(Side - 1, (int)(Math.Max(a.X, b.X) + r)), top = Math.Max(0, (int)(Math.Min(a.Y, b.Y) - r)), low = Math.Min(Side - 1, (int)(Math.Max(a.Y, b.Y) + r));
            float wayX = b.X - a.X, wayY = b.Y - a.Y, q = 1f / Math.Max(1e-6f, wayX * wayX + wayY * wayY);
            for (int y = top; y <= low; y++)
                for (int x = left, i = y * Side + left; x <= right; x++, i++)
                {
                    float px = x + 0.5f - a.X, py = y + 0.5f - a.Y, t = Math.Clamp((px * wayX + py * wayY) * q, 0f, 1f), dx = px - t * wayX, dy = py - t * wayY, w = wide + (thin - wide) * t;
                    float c = Math.Min(1f, w * 0.5f + 0.5f - MathF.Sqrt(dx * dx + dy * dy)) * Math.Min(1f, w);
                    if (c <= 0f) continue;
                    tone[i] += (from + (to - from) * t - tone[i]) * c; isWood[i] += (wood - isWood[i]) * c; there[i] += (1f - there[i]) * c;
                }
        }

        /// <summary>The way of a twig, never quite straight: its places, and where it goes at each.</summary>
        private (Vector2 At, float Way)[] Twig(Vector2 at, float way, float long_, float bend)
        {
            int n = (int)(long_ / 0.012f) + 1; (Vector2, float)[] all = new (Vector2, float)[n + 1]; all[0] = (at, way);
            for (int i = 1; i <= n; i++) { way += bend / n + 0.1f * (Any() - 0.5f); at += new Vector2(Mathf.Cos(way), Mathf.Sin(way)) * (long_ / n * M); all[i] = (at, way); }
            return all;
        }

        private void Stem((Vector2 At, float Way)[] twig, float from, float to, float tone)
        {
            for (int i = 0; i + 1 < twig.Length; i++) Line(twig[i].At, twig[i + 1].At, Mathf.Lerp(from, to, i / (float)(twig.Length - 1)) * M, Mathf.Lerp(from, to, (i + 1) / (float)(twig.Length - 1)) * M, tone, tone, 1f);
        }

        /// <summary>Needles to both sides, which point forward, and the young ones at the tip are lighter.</summary>
        private void Needles((Vector2 At, float Way)[] twig, float long_, float tone, float every)
        {
            int total = twig.Length - 1;
            for (int i = 0; i < total; i++)
            {
                Vector2 a = twig[i].At, step = twig[i + 1].At - a; int many = Math.Max(1, (int)(step.Length() / (every * M)));
                for (int k = 0; k < many * 2; k++)
                {
                    float t = (k / 2 + Any()) / many, along = (i + t) / total, late = Math.Max(0f, along - 0.8f) * 5f, way = twig[i].Way + ((k & 1) == 0 ? 0.95f : -0.95f) * (0.55f + 0.75f * Any()) * (1f - 0.55f * late), l = long_ * M * (0.7f + 0.5f * Any()) * (1f - 0.35f * late), b = tone * (0.55f + 0.75f * Any());
                    Line(a + step * t, a + step * t + new Vector2(Mathf.Cos(way), Mathf.Sin(way)) * l, 1.6f, 1.1f, b * 0.62f, b * (1.1f + 0.25f * along), 0f);
                }
            }
        }

        private void Flat()
        {
            var main = Twig(new Vector2(Side * 0.5f, Side * 0.995f), Up, 0.86f, 0f); Stem(main, 0.009f, 0.003f, 0.5f);
            List<((Vector2 At, float Way)[] Twig, float Long)> all = new List<((Vector2, float)[], float)>();
            for (int i = 4; i < main.Length - 3; i++)
            {
                if (i % 4 > 1) continue;
                float up = i / (float)main.Length, side = (i / 4 + i) % 2 == 0 ? 1f : -1f, l = 0.4f * Mathf.Pow(1f - up, 0.75f) * (0.75f + 0.45f * Any()) * Math.Min(1f, 0.45f + up * 3.2f);
                if (l > 0.04f) all.Add((Twig(main[i].At, main[i].Way + side * (0.95f - 0.25f * up), l, -side * 0.35f), l));
            }
            foreach (var (one, l) in all)
            {
                Stem(one, 0.004f, 0.0016f, 0.5f);
                for (int k = 3; k < one.Length - 2; k += 4)
                {
                    float side = k / 4 % 2 == 0 ? 1f : -1f, small = l * 0.42f * Mathf.Pow(1f - k / (float)one.Length, 0.7f);
                    if (small > 0.03f) { var twig = Twig(one[k].At, one[k].Way + side * 0.8f, small, -side * 0.3f); Needles(twig, 0.017f, 0.62f, 0.0045f); Stem(twig, 0.0022f, 0.0014f, 0.45f); }
                }
            }
            foreach (var (one, _) in all) Needles(one, 0.018f, 0.78f, 0.004f);
            Needles(main, 0.018f, 0.9f, 0.004f);
        }

        private void Hangs()
        {
            float top = Side * 0.04f; List<((Vector2 At, float Way)[] Twig, float Tone)> all = new List<((Vector2, float)[], float)>();
            for (int i = 0; i < 14; i++)
            {
                float u = 0.05f + 0.9f * (i + 0.7f * (Any() - 0.5f)) / 13f, l = (0.22f + 0.6f * Any()) * (0.62f + 0.38f * Mathf.Sin(Mathf.Pi * Math.Min(1f, u * 1.15f + 0.05f))) * 0.95f;
                all.Add((Twig(new Vector2(u * Side, top * (0.3f + 2f * Any())), -Up + 0.35f * (Any() - 0.5f), l, 0.25f * (Any() - 0.5f)), 0.55f + 0.45f * Any()));
            }
            foreach (var (one, tone) in all)
                for (int k = 3; k < one.Length - 3; k += 4)
                {
                    float side = k / 4 % 2 == 0 ? 1f : -1f, small = 0.13f * (1f - k / (float)one.Length) * (0.6f + 0.8f * Any());
                    if (small > 0.025f) Needles(Twig(one[k].At, one[k].Way + side * 0.75f, small, -side * 0.5f), 0.016f, 0.62f * tone, 0.0045f);
                }
            foreach (var (one, tone) in all) { Stem(one, 0.0035f, 0.0016f, 0.4f); Needles(one, 0.0175f, 0.85f * tone, 0.004f); }
        }

        private void Larch()
        {
            var main = Twig(new Vector2(Side * 0.5f, Side * 0.995f), Up, 0.87f, 0f); List<(Vector2 At, float Way)[]> all = new List<(Vector2, float)[]>();
            for (int i = 5; i < main.Length - 3; i += 4)
            {
                float up = i / (float)main.Length, side = i / 4 % 2 == 0 ? 1f : -1f, l = 0.36f * Mathf.Pow(1f - up, 0.7f) * (0.7f + 0.5f * Any()) * Math.Min(1f, 0.5f + up * 3f);
                if (l > 0.05f) all.Add(Twig(main[i].At, main[i].Way + side * (1f - 0.2f * up), l, side * 0.25f));
            }
            foreach (var one in all) Stem(one, 0.0034f, 0.0014f, 0.5f);
            Stem(main, 0.007f, 0.0025f, 0.5f); all.Add(main);
            foreach (var one in all)
                for (int k = 2; k < one.Length; k += 3)
                {
                    if (Any() > 0.9f) continue;
                    Vector2 at = one[k].At + new Vector2(Any() - 0.5f, Any() - 0.5f) * 3f; float tone = 0.62f + 0.4f * Any(), size = 0.021f * M * (0.8f + 0.5f * Any()); // a tuft, soft all around
                    for (int j = 0; j < 22; j++) { float a = Mathf.Tau * (j + Any()) / 22f, l = size * (0.7f + 0.5f * Any()), t = tone * (0.65f + 0.6f * Any()); Line(at, at + new Vector2(Mathf.Cos(a), Mathf.Sin(a) * 0.85f) * l, 1.5f, 1f, t * 0.7f, t * 1.15f, 0f); }
                }
        }

        private void Dead(Vector2 at, float way, float long_, float thick, int deep)
        {
            var twig = Twig(at, way, long_, 0.5f * (Any() - 0.5f)); Stem(twig, thick, thick * 0.35f, 0.5f + 0.2f * Any());
            for (int k = 3; deep > 0 && k < twig.Length - 1; k += deep > 1 ? 4 : 5)
                Dead(twig[k].At, twig[k].Way + (Any() < 0.5f ? -1f : 1f) * (0.5f + 0.6f * Any()), long_ * 0.42f * (1.1f - k / (float)twig.Length), thick * 0.5f, deep - 1);
        }

        /// <summary>The smaller copies. What no twig covers takes the colour of what is beside it, or each needle would have a dark seam.</summary>
        private void Shrinks()
        {
            for (int i = 0; i < Side * Side; i++) { _tone[0][i] *= _there[0][i]; _wood[0][i] *= _there[0][i]; }
            for (int level = 1; level < Levels; level++)
            {
                int side = Side >> level, above = side * 2;
                foreach (float[][] what in new[] { _there, _tone, _wood })
                    for (int y = 0; y < side; y++) for (int x = 0; x < side; x++)
                    { float[] from = what[level - 1]; int i = 2 * y * above + 2 * x; what[level][y * side + x] = (from[i] + from[i + 1] + from[i + above] + from[i + above + 1]) * 0.25f; }
            }
            for (int level = Levels - 1; level >= 0; level--)
            {
                int side = Side >> level; float[] there = _there[level];
                foreach (float[][] what in new[] { _tone, _wood })
                    for (int y = 0; y < side; y++) for (int x = 0; x < side; x++)
                    { int i = y * side + x; what[level][i] = level == Levels - 1 ? what[level][i] / Math.Max(0.001f, there[i]) : what[level][i] + (1f - there[i]) * what[level + 1][y / 2 * (side / 2) + x / 2]; }
            }
            int covered = 0; foreach (float a in _there[0]) if (a >= 0.5f) covered++;
            for (int level = 0; level < Levels; level++) // so much more that as many points as in the large one are seen
            {
                float[] sorted = (float[])_there[level].Clone(); Array.Sort(sorted);
                float edge = sorted[Math.Clamp(sorted.Length - 1 - (int)((long)covered * sorted.Length / (Side * Side)), 0, sorted.Length - 1)];
                _more[level] = level == 0 ? 1f : Math.Clamp(0.5f / Math.Max(0.01f, edge), 1f, 6f);
            }
        }

        internal void Into(Span<byte> to, int level, int x, int y)
        {
            int i = y * (Side >> level) + x; byte One(float v) { return (byte)Math.Clamp((int)(v * 255f + 0.5f), 0, 255); }
            to[0] = One(_tone[level][i]); to[1] = One(_wood[level][i]); to[2] = 0; to[3] = One(_there[level][i] * _more[level]);
        }
    }
}
