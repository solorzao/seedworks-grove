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
  vec3 six[6] = vec3[](vec3(1.0, 0.16, 0.3), vec3(1.0, 0.55, 0.1), vec3(1.0, 0.9, 0.25),
    vec3(0.2, 1.0, 0.45), vec3(0.1, 0.8, 1.0), vec3(0.85, 0.25, 1.0));
  vec3 like[6] = vec3[](vec3(1.0, 0.0, 0.1), vec3(1.0, 0.42, 0.0), vec3(1.0, 0.85, 0.0),
    vec3(0.25, 1.0, 0.2), vec3(0.0, 0.65, 1.0), vec3(0.65, 0.0, 1.0));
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
  vec4 near = rim(SCREEN_UV, px, 0.0), a = rim(SCREEN_UV, px * 3.0, fine + 1.5),
    b = rim(SCREEN_UV, px * 7.0, fine + 3.0), c = rim(SCREEN_UV, px * 18.0, fine + 4.4);
  vec3 col = vec3(0.016, 0.014, 0.05) + strong(m) * m * 0.13 + m * 0.05;
  col += strong(c.rgb) * c.a * 0.16 + strong(b.rgb) * b.a * 0.22 + strong(a.rgb) * a.a * 0.3;
  float line = smoothstep(0.16, 0.5, near.a);
  col = mix(col, strong(near.rgb) * 0.95 + 0.25 * line, line);
  COLOR = vec4(col + m * smoothstep(0.75, 1.0, luma(m)) * 0.12, 1.0);
}"; } }

        // A lamp shines and lights little, else a white wall beside it would be the brightest thing of all
        internal override string Falls { get { return "(LIGHT_IS_DIRECTIONAL ? d * ATTENUATION : 0.3 * d * ATTENUATION / (0.5 + ATTENUATION))"; } }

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
        private static readonly StringName EndName = "end", DarkName = "dark", SunName = "sun";
        internal const string Code = @"shader_type spatial;
render_mode unshaded, fog_disabled, shadows_disabled, depth_test_disabled, depth_draw_never, cull_disabled;
uniform sampler2D screen : hint_screen_texture, repeat_disable, filter_nearest;
uniform float dark = 0.0; uniform vec3 sun; uniform float end = 1000.0;
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
float shines(vec3 c) { return smoothstep(1.35, 1.7, max(c.r, max(c.g, c.b))); } // a lamp, and no white cloth in the light
" + Space.Seen + NeonStyle.Six + @"
void vertex() { POSITION = vec4(VERTEX.xy, 1.0, 1.0); }
void fragment() {
  float unit = min(VIEWPORT_SIZE.x / 960.0, VIEWPORT_SIZE.y / 540.0);
  vec2 uv = SCREEN_UV, whose = uv, by = max(1.0, round(unit * 0.7)) / VIEWPORT_SIZE;
  vec2 opens = vec2(INV_PROJECTION_MATRIX[0].x, INV_PROJECTION_MATRIX[1].y);
  vec4 mine = textureLod(looks_, uv, 0.0); vec3 face = normalize(mine.xyz * 2.0 - 1.0), ray = vec3((uv * 2.0 - 1.0) * opens, -1.0);
  float here = near_(uv, INV_PROJECTION_MATRIX), most = here, leap = 0.0, turn = 0.0, flat_on = min(-0.03, dot(face, ray));
  for (int i = 0; i < 2; i++) { // both neighbours to the side, then above and below
    vec2 to = i == 0 ? vec2(by.x, 0.0) : vec2(0.0, by.y);
    float a = near_(uv + to, INV_PROJECTION_MATRIX), b = near_(uv - to, INV_PROJECTION_MATRIX);
    if (a > most * 1.01) { most = a; whose = uv + to; } if (b > most * 1.01) { most = b; whose = uv - to; }
    float slope = here * dot(face.xy, 4.0 * to * opens) / flat_on; // what a flat thing that looks this way would have between the two
    leap = max(leap, max(abs(a + b - 2.0 * here) / here, here < 0.004 ? 0.0 : abs(a - b - slope) / min(a, b) * 0.6) / max(here, max(a, b)));
    vec3 next = normalize(textureLod(looks_, uv + to, 0.0).xyz * 2.0 - 1.0), last = normalize(textureLod(looks_, uv - to, 0.0).xyz * 2.0 - 1.0);
    turn = max(turn, 1.0 - min(dot(face, next), dot(face, last)));
  }
  float far = 1.0 / most, rough = whose == uv ? mine.a : textureLod(looks_, whose, 0.0).a;
  float lives = walks_(rough), green = grows_(rough), solid = step(far, end);
  vec3 up = mat3(INV_VIEW_MATRIX) * face, look = normalize(mat3(INV_VIEW_MATRIX) * ray);
  vec3 at = CAMERA_POSITION_WORLD + mat3(INV_VIEW_MATRIX) * ray / here;
  vec3 c = textureLod(screen, whose, 0.0).rgb, tube = strong(c);
  // the sky: deep above, a band of light where it ends, by day a low sun in slices
  float high = max(0.0, look.y), lower = sun.y * 0.45, cut = fract(look.y * 34.0);
  float disc = length(look - normalize(vec3(sun.x, lower, sun.z)));
  vec3 sky = mix(mix(vec3(0.62, 0.07, 0.42), vec3(0.16, 0.05, 0.4), dark), vec3(0.01, 0.008, 0.05), pow(smoothstep(0.0, 0.5, high), 0.5));
  float slices = smoothstep(0.0, 0.12, cut - 0.8 * smoothstep(0.08, -0.14, look.y - lower));
  vec3 glows = mix(vec3(1.5, 0.15, 0.55), vec3(1.6, 1.0, 0.25), smoothstep(-0.13, 0.13, look.y - lower));
  sky = mix(sky, glows, smoothstep(0.15, 0.147, disc) * slices * (1.0 - dark));
  sky += c * dark * smoothstep(0.25, 0.6, luma(c)) * 1.2;
  // the thing itself is dark, and what light it would have tells its sides apart. Who lives shines a little
  vec3 col = vec3(0.008, 0.007, 0.03) + mix(c, tube * luma(c), 0.6) * (0.11 + 0.45 * lives);
  float level = smoothstep(0.9, 0.98, up.y) * (1.0 - green);
  vec2 net = at.xz / 4.0, wide = max(fwidth(net), vec2(1e-4)), line2 = abs(fract(net - 0.5) - 0.5) / wide;
  float mesh = 1.0 - min(1.0, min(line2.x, line2.y) / max(0.8, unit * 0.55));
  col += tube * mesh * smoothstep(0.35, 0.06, max(wide.x, wide.y)) * level * 0.3;
  float line = smoothstep(0.6, 1.2, leap / (0.07 + 0.015 / most));
  line = max(line, smoothstep(0.03, 0.22, turn) * smoothstep(75.0, 30.0, far)) * (1.0 - 0.9 * green);
  // what lies flat mirrors what stands on it: the ray goes straight over the picture, and one part of a metre is even along it
  vec3 back_ = reflect(normalize(ray), mat3(VIEW_MATRIX) * vec3(0.0, 1.0, 0.0));
  if (level > 0.3 && solid > 0.5 && line < 0.5 && back_.z < -0.05) {
    vec2 ends = back_.xy / (-back_.z * opens) * 0.5 + 0.5; float before = 0.0, was = 0.0, hit = 0.0;
    for (int i = 1; i < 6; i++) {
      float s = pow(float(i) / 5.5, 1.3); vec2 p = mix(uv, ends, s);
      if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0) break;
      float there = near_(p, INV_PROJECTION_MATRIX), over = there - here * (1.0 - s);
      if (there > here * 1.03) continue; // it stands before the place that mirrors
      if (over > here * 0.02) { hit = mix(was, s, clamp(-before / max(1e-6, over - before), 0.0, 1.0)); break; }
      before = over; was = s;
    }
    if (hit > 0.0) {
      vec2 p = mix(uv, ends, hit); vec3 m = textureLod(screen, p, 0.0).rgb;
      float a = near_(p + by * 1.2, INV_PROJECTION_MATRIX), b = near_(p - by * 1.2, INV_PROJECTION_MATRIX);
      float l = smoothstep(0.03, 0.1, abs(a - b) / max(a, b));
      float much = level * mix(0.2, 0.75, pow(max(0.0, 1.0 - abs(look.y)), 3.0)) * step(1.0 / max(a, b), end);
      col += (strong(m) * (min(1.0, luma(m)) * 0.1 + l * 0.8) + m * shines(m) * 0.6) * much;
    }
  }
  col = mix(col, tube * 1.25, line);
  col += c * shines(c);
  vec3 mist = mix(vec3(0.3, 0.04, 0.26), vec3(0.06, 0.03, 0.17), dark);
  ALBEDO = mix(sky, mix(mist, col, mix(exp(-far * 0.006), 1.0, line * 0.35)), solid);
}";
        public Space Space;
        public ShaderMaterial Made;

        /// <summary>After the Hour: the same white light at all hours, so that a colour stays the same colour. Only the sky knows the hour.</summary>
        public override void _Process(double delta)
        {
            Made.SetShaderParameter(EndName, Space.Camera.Far * 0.93f);
            Made.SetShaderParameter(DarkName, Space.Dark); Made.SetShaderParameter(SunName, Space.Sun.GlobalBasis.Z);
            Space.Sun.LightColor = Colors.White; Space.Sun.LightEnergy = 0.7f;
            Space.Air.AmbientLightColor = Colors.White; Space.Air.AmbientLightEnergy = 0.6f; Space.Air.FogEnabled = false;
            Space.Air.AdjustmentEnabled = false; Space.Air.GlowEnabled = true; Space.Air.GlowHdrThreshold = 0.45f;
            Space.Air.GlowIntensity = 0.9f; Space.Air.GlowBloom = 0.05f;
            Space.Air.GlowBlendMode = Environment.GlowBlendModeEnum.Additive;
        }
    }
}
