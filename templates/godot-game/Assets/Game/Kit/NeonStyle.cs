// Neon lines: a dark world in which the edges of things are tubes of light, in a few strong colours, with a haze around them. There is no day in it.
// In two dimensions the edges are found in the finished picture. In three they come from how far away things are and which way they look,
// the land carries a net of light, and what lies flat mirrors what stands on it.

using Godot;

namespace Game.Runtime
{
    internal sealed class NeonStyle : Style
    {
        /// <summary>strong: the nearest of six colours, so that two things of one colour shine alike. What has none shines like ice.</summary>
        internal const string Six = @"
vec3 strong(vec3 c) {
  float most = max(c.r, max(c.g, c.b)), least = min(c.r, min(c.g, c.b));
  vec3 h = (c - least) / max(0.02, most - least), sum = vec3(0.0); float all = 0.0;
  vec3 six[6] = vec3[](vec3(1.0, 0.16, 0.3), vec3(1.0, 0.55, 0.1), vec3(1.0, 0.9, 0.25), vec3(0.2, 1.0, 0.45), vec3(0.1, 0.8, 1.0), vec3(0.85, 0.25, 1.0));
  vec3 like[6] = vec3[](vec3(1.0, 0.0, 0.1), vec3(1.0, 0.42, 0.0), vec3(1.0, 0.85, 0.0), vec3(0.25, 1.0, 0.2), vec3(0.0, 0.65, 1.0), vec3(0.65, 0.0, 1.0));
  for (int i = 0; i < 6; i++) { vec3 d = h - like[i]; float w = exp(-dot(d, d) * 9.0); sum += six[i] * w; all += w; }
  return mix(vec3(0.5, 0.8, 1.0), sum / max(0.0001, all), smoothstep(0.1, 0.34, (most - least) / max(0.08, most)));
}
";

        // One thin line, and the same edge in three softer copies of the picture: that is the haze. 17 readings.
        internal override string Pass { get { return Screen + @"
uniform sampler2D soft : hint_screen_texture, repeat_disable, filter_linear_mipmap;
" + Six + @"
vec4 rim(vec2 uv, vec2 by, float lod) {
  vec3 a = textureLod(soft, uv - vec2(by.x, 0.0), lod).rgb, b = textureLod(soft, uv + vec2(by.x, 0.0), lod).rgb;
  vec3 c = textureLod(soft, uv - vec2(0.0, by.y), lod).rgb, d = textureLod(soft, uv + vec2(0.0, by.y), lod).rgb, x = b - a, y = d - c;
  vec4 by_ = vec4(luma(a), luma(b), luma(c), luma(d)) + 0.02;
  return vec4((a * by_.x + b * by_.y + c * by_.z + d * by_.w) / (by_.x + by_.y + by_.z + by_.w), sqrt(dot(x, x) + dot(y, y)));
}
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit; float fine = log2(unit);
  vec3 m = texture(screen, SCREEN_UV).rgb;
  vec4 near = rim(SCREEN_UV, px, 0.0), a = rim(SCREEN_UV, px * 3.0, fine + 1.5), b = rim(SCREEN_UV, px * 7.0, fine + 3.0), c = rim(SCREEN_UV, px * 18.0, fine + 4.4);
  vec3 col = vec3(0.016, 0.014, 0.05) + strong(m) * m * 0.13 + m * 0.05;
  col += strong(c.rgb) * c.a * 0.16 + strong(b.rgb) * b.a * 0.22 + strong(a.rgb) * a.a * 0.3;
  float line = smoothstep(0.16, 0.5, near.a);
  col = mix(col, strong(near.rgb) * 0.95 + 0.25 * line, line);
  COLOR = vec4(col + m * smoothstep(0.75, 1.0, luma(m)) * 0.12, 1.0);
}"; } }

        private ShaderMaterial _tubes;

        // Without what Over needs, on an old graphics card, the lines come from the picture as in two dimensions
        internal override string Deep { get { return _tubes == null ? Pass : ""; } }

        internal override void Dress(Space space)
        {
            _tubes = space.Over(Tubes.Code);
            if (_tubes != null) space.AddChild(new Tubes { Space = space, Made = _tubes });
        }
    }

    /// <summary>The lines in three dimensions, drawn after all that is solid and before smoke, rain and the shine of lamps.</summary>
    internal sealed partial class Tubes : Node
    {
        private static readonly StringName EndName = "end", UnitName = "unit", DarkName = "dark", SunName = "sun";
        internal const string Code = @"shader_type spatial; render_mode unshaded, depth_test_disabled, depth_draw_never, shadows_disabled, cull_disabled, fog_disabled;
uniform sampler2D screen : hint_screen_texture, repeat_disable, filter_nearest; uniform sampler2D depths : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D ways : hint_normal_roughness_texture, repeat_disable, filter_nearest;
uniform float unit = 2.0; uniform float dark = 0.0; uniform vec3 sun; uniform float end = 1000.0;
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
" + NeonStyle.Six + @"
float mark(vec2 uv) { float r = texture(ways, uv).a; return (r > 0.5 ? 1.0 - r : r) * 255.0 / 127.0; } // what Space.Marked has left there
vec3 way(vec2 uv) { return normalize(texture(ways, uv).rgb * 2.0 - 1.0); }
void vertex() { POSITION = vec4(VERTEX.xy, 1.0, 1.0); }
void fragment() {
  vec2 uv = SCREEN_UV, px = unit * 0.6 / VIEWPORT_SIZE;
  vec2 to[4] = vec2[](vec2(px.x, 0.0), vec2(-px.x, 0.0), vec2(0.0, px.y), vec2(0.0, -px.y));
  float d = texture(depths, uv).r, nearest = d, bend = 0.0, turn = 0.0; vec2 whose = uv;
  float four[4]; vec3 n = way(uv);
  for (int i = 0; i < 4; i++) {
    float there = texture(depths, uv + to[i]).r; four[i] = there;
    if (there > nearest * 1.02) { nearest = there; whose = uv + to[i]; }
    turn = max(turn, 1.0 - dot(n, way(uv + to[i])));
  }
  bend = max(abs(four[0] + four[1] - 2.0 * d), abs(four[2] + four[3] - 2.0 * d)) / max(nearest, 1e-7); // on a plane this is 0, however flat one looks along it
  vec4 eye = INV_PROJECTION_MATRIX * vec4(uv * 2.0 - 1.0, max(nearest, 1e-7), 1.0); eye.xyz /= eye.w; float far = length(eye.xyz);
  vec3 at = (INV_VIEW_MATRIX * vec4(eye.xyz, 1.0)).xyz, up = mat3(INV_VIEW_MATRIX) * n, look = normalize(mat3(INV_VIEW_MATRIX) * eye.xyz);
  float solid = step(far, end), marked = mark(whose), walks = smoothstep(0.72, 0.6, marked), green = smoothstep(0.84, 0.88, marked) * smoothstep(0.96, 0.92, marked), haze = exp(-far * 0.006);
  vec3 c = texture(screen, whose).rgb, tube = strong(c);
  // the sky: deep above, and a band of light where it ends
  float high = max(0.0, look.y);
  vec3 sky = mix(mix(vec3(0.75, 0.1, 0.5), vec3(0.2, 0.05, 0.42), dark), vec3(0.012, 0.01, 0.06), pow(smoothstep(0.0, 0.55, high), 0.45));
  float disc = length(look - sun), cut = fract(look.y * 42.0), stripe = smoothstep(0.02, 0.2, cut - 0.75 * smoothstep(0.1, -0.12, look.y - sun.y));
  sky = mix(sky, mix(vec3(1.5, 0.2, 0.5), vec3(1.6, 1.0, 0.25), smoothstep(-0.13, 0.13, look.y - sun.y)), smoothstep(0.135, 0.132, disc) * stripe * (1.0 - dark));
  sky += c * dark * smoothstep(0.25, 0.6, luma(c)) * 1.2;
  // the thing itself, dark, and the light that it would have by day tells its sides apart
  vec3 col = vec3(0.01, 0.009, 0.035) + mix(c, tube * luma(c), 0.6) * 0.13;
  float flat_ = smoothstep(0.86, 0.97, up.y);
  vec2 net = at.xz / 4.0, wide = max(fwidth(net), vec2(1e-4)), by = abs(fract(net - 0.5) - 0.5) / wide;
  float mesh = (1.0 - min(1.0, min(by.x, by.y) / (unit * 0.55))) * smoothstep(0.35, 0.08, max(wide.x, wide.y)) * flat_;
  col += tube * mesh * 0.35;
  col += mix(c, tube * luma(c), 0.3) * 0.3 * walks; // who lives shines a little by themselves
  float line = max(smoothstep(0.02, 0.07, bend), smoothstep(0.12, 0.45, turn) * smoothstep(70.0, 30.0, far)) * (1.0 - 0.85 * green);
  col = mix(col, tube * 1.25, line);
  col += c * smoothstep(0.9, 1.6, max(c.r, max(c.g, c.b))); // what shines by itself
  vec3 mist = mix(vec3(0.32, 0.05, 0.3), vec3(0.07, 0.03, 0.18), dark);
  col = mix(mist, col, mix(haze, 1.0, line * 0.35));
  ALBEDO = mix(sky, col, solid);
}";
        public Space Space;
        public ShaderMaterial Made;

        /// <summary>After the Hour: by day and by night the same white light, so that a colour stays the same colour, and only the sky knows the hour.</summary>
        public override void _Process(double delta)
        {
            Vector2 window = GetViewport().GetVisibleRect().Size;
            Made.SetShaderParameter(UnitName, Mathf.Max(0.001f, Mathf.Min(window.X / Stage.W, window.Y / Stage.H)));
            Made.SetShaderParameter(EndName, Space.Camera.Far * 0.93f);
            Made.SetShaderParameter(DarkName, Space.Dark); Made.SetShaderParameter(SunName, Space.Sun.GlobalBasis.Z);
            Space.Sun.LightColor = Colors.White; Space.Sun.LightEnergy = 0.7f;
            Space.Air.AmbientLightColor = Colors.White; Space.Air.AmbientLightEnergy = 0.6f; Space.Air.FogEnabled = false;
            Space.Air.AdjustmentEnabled = false; Space.Air.GlowEnabled = true; Space.Air.GlowHdrThreshold = 0.45f; Space.Air.GlowIntensity = 0.9f; Space.Air.GlowBloom = 0.05f;
            Space.Air.GlowBlendMode = Environment.GlowBlendModeEnum.Additive;
        }
    }
}
