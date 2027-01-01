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
        private static readonly Shader SkyShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, fog_disabled, shadows_disabled, cull_disabled;
uniform vec3 top : source_color; uniform vec3 edge : source_color; uniform vec3 shine : source_color; uniform vec3 cloud : source_color;
uniform vec3 sun; uniform vec3 moon; uniform float dark = 0.0; uniform float now = 0.0;
varying vec3 way;
" + Noise + @"
void vertex() { way = mat3(MODEL_MATRIX) * VERTEX; }
void fragment() {
  vec3 d = normalize(way); float up = max(0.0, d.y), near = dot(d, sun);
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
  vec2 p = d.xz / (up + 0.16) * 1.1 + vec2(now * 0.006, 0.0);
  float soft = bumps(p) * 0.52 + bumps(p * 2.1 + 5.0) * 0.27 + bumps(p * 4.3 + 9.0) * 0.14 + bumps(p * 8.7) * 0.07;
  float there = smoothstep(0.5, 0.66, soft) * smoothstep(0.02, 0.2, up) * 0.85;
  c = mix(c, mix(cloud, shine, 0.55 * pow(max(0.0, near * 0.5 + 0.5), 5.0) * (1.0 - dark)) * (0.88 + 0.16 * smoothstep(0.55, 0.8, soft)), there * (1.0 - 0.45 * dark));
  ALBEDO = c; }" };

        // hour, and then: the sky at its top, at its edge, the shine around the sun, clouds, the light and how strong, the light from everywhere and how strong
        private static readonly (float At, Color Top, Color Edge, Color Shine, Color Cloud, Color Light, float Strong, Color All, float Much)[] Day =
        {
            (0f, new Color("0c1538"), new Color("27386b"), new Color("3b5080"), new Color("32436f"), new Color("a4bdff"), 0.34f, new Color("6c86cf"), 0.34f),
            (4.8f, new Color("101b42"), new Color("34457a"), new Color("4a5a8c"), new Color("3c4c7c"), new Color("a4bdff"), 0.3f, new Color("6c86cf"), 0.34f),
            (5.8f, new Color("3b5390"), new Color("d79a9c"), new Color("ff9d6c"), new Color("c9a0b4"), new Color("ffb084"), 0f, new Color("9a9fd0"), 0.42f),
            (7f, new Color("5487c6"), new Color("f6cfae"), new Color("ffc48c"), new Color("ffe3cc"), new Color("ffd0a0"), 0.75f, new Color("b9c3e6"), 0.46f),
            (9.5f, new Color("468fd2"), new Color("cfe7ee"), new Color("fff2d2"), new Color("ffffff"), new Color("fff0d4"), 1f, new Color("cfe0ff"), 0.5f),
            (15f, new Color("3f8bd0"), new Color("cde6ef"), new Color("fff2d2"), new Color("ffffff"), new Color("fff2d8"), 1.05f, new Color("cfe0ff"), 0.5f),
            (17.2f, new Color("4a89c8"), new Color("f0dcc0"), new Color("ffd79a"), new Color("fff0dc"), new Color("ffdca4"), 1.05f, new Color("c4cdf0"), 0.47f),
            (18.6f, new Color("4f6eae"), new Color("ffb784"), new Color("ff8f4e"), new Color("ffbfa0"), new Color("ffae6c"), 1f, new Color("a8a8dc"), 0.46f),
            (19.4f, new Color("3c4a88"), new Color("e9826e"), new Color("ff6a3c"), new Color("c87c90"), new Color("ff8a58"), 0.4f, new Color("8a8cc8"), 0.44f),
            (20f, new Color("232f66"), new Color("94648a"), new Color("c05e5e"), new Color("6c5688"), new Color("ff8a58"), 0f, new Color("7480c0"), 0.4f),
            (21.2f, new Color("0f1a44"), new Color("32427a"), new Color("4a5a8c"), new Color("3a4878"), new Color("a4bdff"), 0.28f, new Color("6c86cf"), 0.35f),
            (24f, new Color("0c1538"), new Color("27386b"), new Color("3b5080"), new Color("32436f"), new Color("a4bdff"), 0.34f, new Color("6c86cf"), 0.34f),
        };

        /// <summary>0 by day, 1 at night, for everything that is to be seen or heard only then.</summary>
        public float Dark { get; private set; }

        internal float Now { get { return _hour < 0f ? 10.15f : _hour; } } // for a clock

        private const int MostOnWater = 12;
        private readonly List<ShaderMaterial> _goes = new List<ShaderMaterial>(); // what moves with the ticks and takes the light of the hour
        private readonly List<(OmniLight3D Lamp, float Strong)> _lamps = new List<(OmniLight3D, float)>();
        private ShaderMaterial _heaven;
        private MeshInstance3D _dome;
        private float _hour = -1f; // none was told yet
        private bool _stale, _unlit; // _unlit: that hour was told long ago, and nobody has seen its light yet
        private int _seen = -1;
        private static readonly StringName NowName = "now", SunName = "sun", MoonName = "moon", TopName = "top", EdgeName = "edge", ShineName = "shine", CloudName = "cloud", LitName = "lit",
            DarkPart = "dark", LampAt = "lamp_at", LampColor = "lamp_color", LampsName = "lamps";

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
            Vector3 painted = (from + Vector3.Up * 0.5f).Normalized();
            foreach (ShaderMaterial one in _goes)
            {
                bool flat = one == _sea || one == _heaven;
                one.SetShaderParameter(SunName, flat ? (one == _sea ? from : sun) : painted);
                if (!flat) continue;
                one.SetShaderParameter(TopName, top); one.SetShaderParameter(EdgeName, edge);
                one.SetShaderParameter(ShineName, one == _sea ? light * Mathf.Min(1f, strong * 1.6f) : shine);
                one.SetShaderParameter(LitName, new Vector3(lit.R, lit.G, lit.B));
                one.SetShaderParameter(CloudName, a.Cloud.Lerp(b.Cloud, t)); one.SetShaderParameter(MoonName, moon); one.SetShaderParameter(DarkPart, Dark);
            }
            Shine();
            Dusk(Dark);
            Daylight(); // and in the room where one is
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

        /// <summary>A lamp in the scene, that lights what is within so many metres of it. Once there is an Hour it is lit by itself as it gets dark.
        /// As many as you like, but not more than eight within reach of each other.</summary>
        public OmniLight3D Lamp(Vector3 at, float far, Color color, float strong = 2f, Node3D under = null)
        {
            OmniLight3D made = new OmniLight3D { Position = at, OmniRange = far, LightColor = color, LightEnergy = strong,
                DistanceFadeEnabled = true, DistanceFadeBegin = 90f + far, DistanceFadeLength = 30f };
            (under ?? this).AddChild(made);
            _lamps.Add((made, strong)); _stale = true;
            return made;
        }

        /// <summary>In each frame: waves, wind and stars go by the ticks of the view, and the nearest lamps lie on the water.</summary>
        private void Moves()
        {
            if (_stale && _hour >= 0f) Hour(_hour); // something was made since
            Vector3 eye = Camera.GlobalPosition;
            Vector3 ahead = eye - Camera.GlobalBasis.Z * Meadow * 0.3f; // most of the meadow lies where it is seen
            foreach (ShaderMaterial one in _meadows) one.SetShaderParameter(EyeName, ahead);
            int tick = (GetParent() as Stage)?.Tick ?? 0;
            if (tick == _seen) return;
            _seen = tick;
            Clearing(tick);
            foreach (ShaderMaterial one in _goes) one.SetShaderParameter(NowName, tick / 60f);
            if (_sea == null || _lamps.Count == 0) return;
            _lamps.RemoveAll(one => !IsInstanceValid(one.Lamp));
            if (_lamps.Count > MostOnWater) _lamps.Sort((a, b) => a.Lamp.GlobalPosition.DistanceSquaredTo(eye).CompareTo(b.Lamp.GlobalPosition.DistanceSquaredTo(eye)));
            int many = Dark > 0.02f ? Mathf.Min(MostOnWater, _lamps.Count) : 0;
            Vector3[] places = new Vector3[MostOnWater], colors = new Vector3[MostOnWater];
            for (int i = 0; i < many; i++)
            {
                OmniLight3D lamp = _lamps[i].Lamp; Color color = lamp.LightColor.SrgbToLinear() * Mathf.Min(1.4f, lamp.LightEnergy * 0.6f);
                places[i] = lamp.GlobalPosition; colors[i] = new Vector3(color.R, color.G, color.B);
            }
            _sea.SetShaderParameter(LampAt, places); _sea.SetShaderParameter(LampColor, colors); _sea.SetShaderParameter(LampsName, many);
        }
    }
}
