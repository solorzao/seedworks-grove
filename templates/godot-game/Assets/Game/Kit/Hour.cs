// The hour of the day in three dimensions. One line in Live, or once in Begin:  _space.Hour(17.5f);
// It sets where the sun stands and its colour, the light from everywhere, the sky with its clouds, the mist, stars and moon, and how much everything shines
// that shines by itself: _space.Soft(color, 1f) and every Lamp are dark at noon and bright at night. The sun rises at 6 and is gone at 20, the evening is red
// from 18 on. Count the hour in the rules, as they count everything: 12 + Played / 3600f is an hour for a minute of play. _space.Dark is 0 by day and 1 at night.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        // What every painted thing takes from the hour: clouds whose shadows wander over the land with the wind, and edges that catch the light of the sky.
        private static string Painting { get { return Folding + Style.Now.Light + Shades; } }
        // lies: which way a surface looks at this point, as the eye sees it. FOLD: how wide a triangle of the sea is, in metres; 0 without any.
        private static string Folding { get { return Style.Now.Folded ? Folds : "const float FOLD = 0.0;\nvec3 lies(vec3 face, vec3 seen) { return face; }\nvec2 middle(vec2 p) { return p; }\n"; } }
        private static string Whole { get { return Style.Now.Folded ? "flat " : ""; } } // one value for a whole triangle
        private const string Folds = @"
const float FOLD = 1.5;
vec3 lies(vec3 face, vec3 seen) { vec3 lie = normalize(cross(dFdx(seen), dFdy(seen))); return dot(lie, seen) > 0.0 ? -lie : lie; }
vec2 knot(vec2 i) { return vec2(i.x + i.y * 0.5, i.y * 0.8660254); } // triangles in rows, a side is 1
vec2 middle(vec2 p) { vec2 q = vec2(p.x - p.y * 0.5773503, p.y * 1.1547005), i = floor(q), f = q - i; return knot(i) + (f.x + f.y > 1.0 ? vec2(1.0, 0.5773503) : vec2(0.5, 0.2886751)); }
";
        private const string Shades = @"
uniform float clouds = 0.0; uniform vec3 rim = vec3(0.0);
vec3 cloudy(vec3 p) { vec2 q = (p.xz - sun.xz / max(0.35, sun.y) * p.y - blown.xz) * 0.02;
  return mix(vec3(1.0), vec3(0.38, 0.5, 0.74), clouds * smoothstep(0.53, 0.63, bumps(q) * 0.72 + bumps(q * 2.7) * 0.28)); }
vec3 edge(vec3 face, vec3 to, float high) { float e = 1.0 - clamp(dot(face, to), 0.0, 1.0); return FOLD > 0.0 ? vec3(0.0) : rim * e * e * e * (0.55 + 0.45 * high); }
";
        // A lamp reaches a little round the corner, and lays some of its own colour on what it lights: else a warm lamp on green grass is olive.
        private static string Lamps { get { return @"
void light() {
  float d = clamp(dot(NORMAL, LIGHT), 0.0, 1.0);
  if (!LIGHT_IS_DIRECTIONAL) { d = 0.3 + 0.7 * d; SPECULAR_LIGHT += d * ATTENUATION * LIGHT_COLOR * 0.035; }
  DIFFUSE_LIGHT += " + Style.Now.Falls + @" * LIGHT_COLOR / PI;
}"; } }
        private static readonly Shader HaloShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, blend_add, depth_draw_never, shadows_disabled, cull_disabled, fog_disabled, skip_vertex_transform;
varying vec3 c;
void vertex() {
  vec3 p = (VIEW_MATRIX * vec4(MODEL_MATRIX[3].xyz, 1.0)).xyz; float size = MODEL_MATRIX[1].x;
  p *= 1.0 - min(0.5, 0.35 * size / max(0.1, length(p))); // nearer to the eye, so that no wall behind it cuts it off
  c = MODEL_MATRIX[0].xyz * smoothstep(0.5, 3.0, -p.z); VERTEX = p + vec3(VERTEX.xy * size, 0.0); NORMAL = vec3(0.0, 0.0, 1.0);
}
void fragment() { float there = max(0.0, 1.0 - length(UV * 2.0 - 1.0)); ALBEDO = c * (0.5 * there * there + 0.9 * pow(there, 6.0)); }" };
        // As real as it gets the shine is in the air around the lamp: as much of it is seen as lies between there and what stands behind, and who stands before it stays clear.
        private const string TrueHalo = @"shader_type spatial; render_mode unshaded, blend_add, depth_draw_never, depth_test_disabled, shadows_disabled, cull_disabled, fog_disabled, skip_vertex_transform;
uniform sampler2D deep : hint_depth_texture, filter_nearest, repeat_disable;
varying flat vec3 c; varying flat vec4 lamp; varying flat vec2 how;
void vertex() {
  lamp = vec4((VIEW_MATRIX * vec4(MODEL_MATRIX[3].xyz, 1.0)).xyz, MODEL_MATRIX[1].x * 1.6); c = MODEL_MATRIX[0].xyz * smoothstep(0.5, 3.0, -lamp.z);
  how = vec2(max(0.13, 2.6 * length(lamp.xyz) / (PROJECTION_MATRIX[1][1] * VIEWPORT_SIZE.y)), MODEL_MATRIX[1].y); // how large its glass is, and never smaller than a point of the picture. How hazy the air is
  VERTEX = lamp.xyz + vec3(VERTEX.xy * lamp.w * 1.15, 0.0); NORMAL = vec3(0.0, 0.0, 1.0);
}
void fragment() {
  vec3 to = normalize(VERTEX); vec4 p = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, textureLod(deep, SCREEN_UV, 0.0).r, 1.0);
  float near = dot(lamp.xyz, to), beside = max(0.0, dot(lamp.xyz, lamp.xyz) - near * near), all = lamp.w * lamp.w, edge_ = max(0.0, 1.0 - beside / all), behind = length(p.xyz / p.w) - near;
  float glass = 1.0 + beside / (how.x * how.x), half_ = sqrt(max(0.0, all - beside)), h = sqrt(beside + 0.04); glass = 3.0 * smoothstep(-0.3, -0.1, behind) / (glass * glass);
  float air = 0.35 / h * exp(-1.1 * h) * (atan(clamp(behind, -0.12 * half_, half_) / h) + atan(0.12 * half_ / h)); // it thins out with the distance from the lamp, and ends nowhere
  ALBEDO = c * (glass + how.y * air) * edge_ * edge_;
}";
        private static readonly Shader SkyShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, fog_disabled, shadows_disabled, cull_disabled;
uniform vec3 top : source_color; uniform vec3 edge : source_color; uniform vec3 shine : source_color; uniform vec3 cloud : source_color;
uniform vec3 sun; uniform vec3 moon; uniform float dark = 0.0; uniform float now = 0.0;
varying vec3 way;
" + Noise + Folding + @"
void vertex() { way = mat3(MODEL_MATRIX) * VERTEX; }
void fragment() {
  vec3 d = normalize(way); float near = dot(d, sun); vec2 step_ = vec2(atan(d.x, d.z) * 3.8197186, asin(d.y) * 4.0); // 24 triangles around
  if (FOLD > 0.0) step_ = middle(step_);
  float up = max(0.0, FOLD > 0.0 ? sin(step_.y / 4.0) : d.y);
  vec3 c = mix(edge, top, pow(smoothstep(0.0, 0.85, up), 0.62));
  c = mix(c, shine, (pow(max(0.0, near * 0.5 + 0.5), 7.0) * 0.55 * exp(-up * 3.5) + pow(max(0.0, near), 40.0) * 0.5) * (1.0 - dark));
  vec2 cell = vec2(atan(d.x, d.z) * 26.0, asin(d.y) * 34.0), i = floor(cell); // stars, and some of them twinkle
  float star = chance(i), size = 0.05 + 0.11 * fract(star * 57.0);
  c += vec3(0.95, 0.97, 1.0) * step(0.7, star) * smoothstep(size, size * 0.3, length(fract(cell) - 0.2 - 0.6 * vec2(fract(star * 17.0), fract(star * 31.0))))
    * smoothstep(0.35, 1.0, dark) * smoothstep(0.03, 0.3, up) * (0.75 + 0.25 * sin(now * 2.0 + star * 90.0));
  float m = length(d - moon), bite = length(d - normalize(moon + vec3(0.022, 0.014, 0.0)));
  c += vec3(0.55, 0.65, 0.9) * exp(-m * 9.0) * 0.28 * dark;
  c = mix(c, vec3(1.0, 0.97, 0.86), smoothstep(0.047, 0.044, m) * (0.25 + 0.75 * smoothstep(0.036, 0.041, bite)) * smoothstep(0.1, 0.6, dark));
  c = mix(c, mix(shine, vec3(1.0, 1.0, 0.94), 0.75) * 1.15, smoothstep(0.99885, 0.99915, near) * (1.0 - dark));
  vec2 p = d.xz / (max(0.0, d.y) + 0.16) * 1.1; if (FOLD > 0.0) p = middle(p * 4.0) / 4.0; p.x += now * 0.006;
  float soft = bumps(p) * 0.52 + bumps(p * 2.1 + 5.0) * 0.27 + bumps(p * 4.3 + 9.0) * 0.14 + bumps(p * 8.7) * 0.07;
  float there = smoothstep(0.5, 0.66, soft) * smoothstep(0.02, 0.2, up) * 0.85;
  c = mix(c, mix(cloud, shine, 0.55 * pow(max(0.0, near * 0.5 + 0.5), 5.0) * (1.0 - dark)) * (0.88 + 0.16 * smoothstep(0.55, 0.8, soft)), there * (1.0 - 0.45 * dark));
  ALBEDO = c; }" };

        // hour, and then: the sky at its top, at its edge, the shine around the sun, clouds, the light and how strong, the light from everywhere and how strong
        private static readonly (float At, Color Top, Color Edge, Color Shine, Color Cloud, Color Light, float Strong, Color All, float Much)[] Day =
        {
            (0f, new Color("0f1d4a"), new Color("2f5680"), new Color("3b5f88"), new Color("3c5480"), new Color("a4c4ff"), 0.42f, new Color("6a98d4"), 0.46f),
            (4.8f, new Color("13234f"), new Color("3c5c88"), new Color("4a6a90"), new Color("465c88"), new Color("a4c4ff"), 0.38f, new Color("6a98d4"), 0.46f),
            (5.8f, new Color("3b5390"), new Color("d79a9c"), new Color("ff9d6c"), new Color("c9a0b4"), new Color("ffb084"), 0f, new Color("9fa4dc"), 0.8f),
            (7f, new Color("5487c6"), new Color("f6cfae"), new Color("ffc48c"), new Color("ffe3cc"), new Color("ffd0a0"), 0.72f, new Color("b9c3e6"), 0.47f),
            (9.5f, new Color("468fd2"), new Color("cfe7ee"), new Color("fff2d2"), new Color("ffffff"), new Color("fff0d4"), 0.84f, new Color("c6dcff"), 0.42f),
            (15f, new Color("3f8bd0"), new Color("cde6ef"), new Color("fff2d2"), new Color("ffffff"), new Color("fff2d8"), 0.86f, new Color("c6dcff"), 0.42f),
            (17.2f, new Color("4a89c8"), new Color("f0dcc0"), new Color("ffd79a"), new Color("fff0dc"), new Color("ffd696"), 1.02f, new Color("b8c8f2"), 0.45f),
            (18.6f, new Color("4f6eae"), new Color("ffb784"), new Color("ff8f4e"), new Color("ffbfa0"), new Color("ffae6c"), 1.06f, new Color("a8a8dc"), 0.52f),
            (19.4f, new Color("3c4a88"), new Color("e9826e"), new Color("ff6a3c"), new Color("c87c90"), new Color("ff9460"), 0.7f, new Color("9690d4"), 0.68f),
            (20f, new Color("26367a"), new Color("9a6c9a"), new Color("c86a68"), new Color("76609a"), new Color("ff8a58"), 0f, new Color("8a94dc"), 0.86f),
            (21.2f, new Color("12214f"), new Color("3a5684"), new Color("4a6a90"), new Color("445886"), new Color("a4c4ff"), 0.36f, new Color("6a98d4"), 0.47f),
            (24f, new Color("0f1d4a"), new Color("2f5680"), new Color("3b5f88"), new Color("3c5480"), new Color("a4c4ff"), 0.42f, new Color("6a98d4"), 0.46f),
        };

        /// <summary>0 by day, 1 at night, for everything that is to be seen or heard only then.</summary>
        public float Dark { get; private set; }

        internal float Now { get { return _hour < 0f ? 10.15f : _hour; } } // for a clock

        private const int MostOnWater = 12, MostHalos = 48;
        private MultiMesh _halos;
        private GradientTexture1D _grade;
        private readonly List<ShaderMaterial> _goes = new List<ShaderMaterial>(); // what moves with the ticks and takes the light of the hour
        private readonly List<(OmniLight3D Lamp, float Strong)> _lamps = new List<(OmniLight3D, float)>();
        private ShaderMaterial _heaven;
        private MeshInstance3D _dome;
        private float _hour = -1f; // none was told yet
        private bool _stale, _unlit; // _unlit: that hour was told long ago, and nobody has seen its light yet
        private int _seen = -1;
        private static readonly StringName NowName = "now", SunName = "sun", MoonName = "moon", TopName = "top", EdgeName = "edge", ShineName = "shine", CloudName = "cloud", LitName = "lit",
            DarkPart = "dark", LampAt = "lamp_at", LampColor = "lamp_color", LampsName = "lamps", CloudsName = "clouds", RimName = "rim";

        /// <summary>The hour from 0 to 24, and on from there: 25 is one at night. It looks the same for the same hour, whatever was before.</summary>
        public void Hour(float hour)
        {
            hour = Mathf.PosMod(hour, 24f);
            if (_heaven == null)
            {
                _heaven = new ShaderMaterial { Shader = SkyShader };
                Goes(_heaven);
                Air.BackgroundMode = Environment.BGMode.Color;
                _dome = Put(new SphereMesh { Radius = 1f, Height = 2f, RadialSegments = 24, Rings = 12 }, _heaven, Vector3.Zero, Camera, false);
            }
            if (Mathf.Abs(hour - _hour) < 0.0005f && !_stale) return;
            Dark = hour > 12f ? Mathf.SmoothStep(18.3f, 20.4f, hour) : 1f - Mathf.SmoothStep(5f, 6.6f, hour);
            _hour = hour; _stale = _unlit = Ease.Ago;
            if (_unlit) return;
            _dome.Scale = Vector3.One * Camera.Far * 0.96f;
            int n = 1;
            while (n < Day.Length - 1 && Day[n].At < hour) n++;
            var a = Day[n - 1]; var b = Day[n];
            float t = Mathf.Clamp((hour - a.At) / (b.At - a.At), 0f, 1f);
            Color edge = a.Edge.Lerp(b.Edge, t), light = a.Light.Lerp(b.Light, t), all = a.All.Lerp(b.All, t), top = a.Top.Lerp(b.Top, t), shine = a.Shine.Lerp(b.Shine, t);
            float strong = Mathf.Lerp(a.Strong, b.Strong, t), much = Mathf.Lerp(a.Much, b.Much, t);

            float day = (hour - 5.8f) / 14.2f, night = Mathf.PosMod(hour - 20f, 24f) / 9.8f;
            Vector3 sun = Arc(Mathf.Clamp(day, -0.02f, 1.02f), 58f, 1.3f, 0.8f, -0.2f), moon = Arc(Mathf.Clamp(night, 0f, 1f), 40f, 0.7f, -0.9f, 0f);
            Vector3 from = day > 0f && day < 1f ? sun : moon; // one lamp is both: it is out when they change
            from = new Vector3(from.X, Mathf.Max(from.Y, 0.09f), from.Z).Normalized();
            Sun.LookAtFromPosition(from * 50f, Vector3.Zero, Vector3.Up);
            Sun.LightColor = light; Sun.LightEnergy = strong; Sun.Visible = strong > 0.005f;
            Air.AmbientLightColor = all; Air.AmbientLightEnergy = _airy = much; Air.FogLightColor = edge; Air.BackgroundColor = edge;

            Color lit = light.SrgbToLinear() * strong * 0.62f + all.SrgbToLinear() * much;
            if (_above != null) { Color far = Faraway(sun); lit = (far / Mathf.Max(0.001f, far.Luminance)).Lerp(Colors.White, 0.3f) * lit.Luminance; Air.FogLightColor = (far / Mathf.Max(far.R, Mathf.Max(far.G, far.B))).LinearToSrgb(); } // mist has the colour of the sky at its edge
            Vector3 painted = (from + Vector3.Up * 0.5f).Normalized();
            float shades = Mathf.Lerp(0.85f * Mathf.Min(1f, strong), 0.4f, Dark);
            Color rim = edge.SrgbToLinear() * Mathf.Lerp(0.32f, 0.55f, Dark);
            Grade(top.Lerp(edge, 0.25f), light, strong);
            foreach (ShaderMaterial one in _goes)
            {
                one.SetShaderParameter(CloudsName, shades); one.SetShaderParameter(RimName, new Vector3(rim.R, rim.G, rim.B));
                one.SetShaderParameter(LitName, new Vector3(lit.R, lit.G, lit.B));
                bool flat = one == _sea || one == _heaven;
                one.SetShaderParameter(SunName, flat ? (one == _sea ? from : sun) : painted);
                if (!flat) continue;
                one.SetShaderParameter(TopName, top); one.SetShaderParameter(EdgeName, edge);
                one.SetShaderParameter(ShineName, one == _sea ? light * Mathf.Min(1f, strong * 1.6f) : shine);
                one.SetShaderParameter(CloudName, a.Cloud.Lerp(b.Cloud, t)); one.SetShaderParameter(MoonName, moon); one.SetShaderParameter(DarkPart, Dark);
            }
            Shine();
            Dusk(Dark);
            if (_above != null) { Light(from, Dark); Above(sun, moon); }
            Daylight(); // and in the room where one is
        }

        /// <summary>The whole picture takes on the hour, as a painter mixes one colour into all the others: the dark is never black but the colour of the sky,
        /// and the light parts lean to the colour of the sun.</summary>
        private void Grade(Color sky, Color light, float strong)
        {
            if (_grade == null)
            {
                _grade = new GradientTexture1D { Width = 256, Gradient = new Gradient { Offsets = new[] { 0f, 0.4f, 1f }, Colors = new[] { Colors.Black, Colors.Gray, Colors.White } } };
                Air.AdjustmentEnabled = true; Air.AdjustmentColorCorrection = _grade;
                Air.GlowEnabled = true; Air.GlowHdrThreshold = 1f; Air.GlowIntensity = 0.7f; Air.GlowBloom = 0f; Air.GlowBlendMode = Environment.GlowBlendModeEnum.Screen;
            }
            float most = Mathf.Max(sky.R, Mathf.Max(sky.G, sky.B)), deep = Mathf.Lerp(0.08f, 0.15f, Dark) / Mathf.Max(0.01f, most), lean = 0.16f * Mathf.Min(1f, strong);
            Vector3 low = new Vector3(sky.R, sky.G, sky.B) * deep, one = Vector3.One, sun = new Vector3(light.R, light.G, light.B);
            Vector3 middle = one * 0.4f + (low * 0.35f + (low - one * low.Dot(one) / 3f) * 0.5f) * (0.3f + 0.7f * Dark) + (sun - one * sun.Dot(one) / 3f) * lean;
            _grade.Gradient.Colors = new[] { new Color(low.X, low.Y, low.Z), new Color(middle.X, middle.Y, middle.Z), Colors.White };
        }

        private void Goes(ShaderMaterial one) { _goes.Add(one); _stale = true; }

        /// <summary>For the other parts of Space: how dark it has become.</summary>
        partial void Dusk(float dark);

        private static Vector3 Arc(float part, float highest, float round, float side, float beside)
        {
            float turn = part * Mathf.Pi, up = Mathf.Sin(turn), high = Mathf.DegToRad(highest) * Mathf.Sign(up) * Mathf.Pow(Mathf.Abs(up), round);
            return (new Vector3(Mathf.Cos(turn), 0f, side * up + beside).Normalized() * Mathf.Cos(high) + Vector3.Up * Mathf.Sin(high)).Normalized();
        }

        private void Shine()
        {
            foreach (KeyValuePair<(Color, float), Material> one in _soft)
                if (one.Key.Item2 > 0f) ((ShaderMaterial)one.Value).SetShaderParameter(GlowName, one.Key.Item2 * (0.1f + 1.3f * Dark));
            _lamps.RemoveAll(one => !IsInstanceValid(one.Lamp)); // somebody with a lantern in the hand has gone
            foreach ((OmniLight3D lamp, float strong) in _lamps) { lamp.LightEnergy = strong * Dark; lamp.Visible = Dark > 0.02f; }
        }

        private static float Wider { get { return Style.Now.Real ? 1.5f : 1f; } } // the light of a real lamp ends more gently

        /// <summary>A lamp in the scene, that lights what is within so many metres of it. Once there is an Hour it is lit by itself as it gets dark.
        /// As many as you like, but not more than eight within reach of each other.</summary>
        public OmniLight3D Lamp(Vector3 at, float far, Color color, float strong = 2f, Node3D under = null)
        {
            OmniLight3D made = new OmniLight3D { Position = at, OmniRange = far * Wider, LightColor = color, LightEnergy = strong,
                DistanceFadeEnabled = true, DistanceFadeBegin = 90f + far, DistanceFadeLength = 30f };
            (under ?? this).AddChild(made);
            _lamps.Add((made, strong)); _stale = true;
            return made;
        }

        /// <summary>In each frame: waves, wind and stars go by the ticks of the view, and the nearest lamps lie on the water.</summary>
        private void Moves()
        {
            if (_stale && _hour >= 0f) Hour(_hour); // something was made since
            if (_above != null) Air.FogAerialPerspective = 0.9f; // whatever a scene says of its mist: as real as it gets, that has the colour of the sky behind it
            Vector3 eye = Camera.GlobalPosition;
            Vector3 ahead = eye - Camera.GlobalBasis.Z * Meadow * 0.3f; // most of the meadow lies where it is seen
            foreach (ShaderMaterial one in _meadows) one.SetShaderParameter(EyeName, ahead);
            int tick = (GetParent() as Stage)?.Tick ?? 0;
            if (tick == _seen) return;
            _seen = tick;
            Clearing(tick);
            if (Style.Now.Small) Focus();
            foreach (ShaderMaterial one in _goes) one.SetShaderParameter(NowName, tick / 60f);
            Floating(eye);
            if (_lamps.Count == 0) return;
            _lamps.RemoveAll(one => !IsInstanceValid(one.Lamp));
            if (_lamps.Count > MostOnWater) _lamps.Sort((a, b) => a.Lamp.GlobalPosition.DistanceSquaredTo(eye).CompareTo(b.Lamp.GlobalPosition.DistanceSquaredTo(eye)));
            int many = Dark > 0.02f ? Mathf.Min(MostOnWater, _lamps.Count) : 0;
            Vector3[] places = new Vector3[MostOnWater], colors = new Vector3[MostOnWater];
            for (int i = 0; i < many; i++)
            {
                OmniLight3D lamp = _lamps[i].Lamp; Color color = lamp.LightColor.SrgbToLinear() * Mathf.Min(1.4f, lamp.LightEnergy * 0.6f);
                places[i] = lamp.GlobalPosition; colors[i] = new Vector3(color.R, color.G, color.B);
            }
            _sea?.SetShaderParameter(LampAt, places); _sea?.SetShaderParameter(LampColor, colors); _sea?.SetShaderParameter(LampsName, many);
            foreach (ShaderMaterial one in _floats) { one.SetShaderParameter(LampAt, places); one.SetShaderParameter(LampColor, colors); one.SetShaderParameter(LampsName, many); }
            Halos();
        }

        /// <summary>How much haze is in the air there, which is what a lamp can light: nearly nothing on a clear evening, and 1 in thick mist.</summary>
        private float Hazy(Vector3 at)
        {
            float all = 30f * Air.FogDensity / Mathf.Max(1f, Air.FogDepthEnd) + 0.5f * (_falls[Drops]?.Much ?? 0f);
            if (_falls[Mists] is Falling mist) all += 0.6f * mist.Much * (1f - Mathf.SmoothStep(mist.Level, mist.Level + 3f, at.Y));
            if (Air.FogHeightDensity > 0f) all += 1f - Mathf.Exp(Mathf.Min(0f, (at.Y - Air.FogHeight) * Air.FogHeightDensity));
            return Mathf.Clamp(all, 0.05f, 1f);
        }

        /// <summary>A soft shine in the air around the nearest lamps.</summary>
        private void Halos()
        {
            if (_hour < 0f) return;
            if (_halos == null)
            {
                _halos = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = Flat, InstanceCount = MostHalos };
                AddChild(new MultiMeshInstance3D { Multimesh = _halos, MaterialOverride = new ShaderMaterial { Shader = HaloShader }, CustomAabb = Everywhere,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off, SortingOffset = 10f });
            }
            int many = 0;
            for (int i = 0; i < _lamps.Count && many < MostHalos; i++)
            {
                (OmniLight3D lamp, float strong) = _lamps[i];
                if (!lamp.IsVisibleInTree() || lamp.LightEnergy < 0.02f) continue;
                Color color = lamp.LightColor.SrgbToLinear() * lamp.LightEnergy * 0.3f; Vector3 at = lamp.GlobalPosition;
                if (Style.Now.Real && Air.FogEnabled) color *= 1f - 0.8f * Mathf.Min(1f, Air.FogDensity * Mathf.SmoothStep(Air.FogDepthBegin, Mathf.Max(Air.FogDepthBegin + 1f, Air.FogDepthEnd), at.DistanceTo(Camera.GlobalPosition))); // what mist swallows
                _halos.SetInstanceTransform(many++, new Transform3D(new Basis(new Vector3(color.R, color.G, color.B), new Vector3(0.5f + lamp.OmniRange * 0.28f / Wider, Style.Now.Real ? Hazy(at) : 1f, 0f), Vector3.Back), at));
            }
            _halos.VisibleInstanceCount = many;
        }
    }
}
