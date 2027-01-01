// An old woodcut: cuts of one dark ink that are broad where it is dark, rough paper that shows through, and two more colours printed a hair beside the lines.
// What is dark is judged by its surroundings, so a night has light and shade, too. Who walks there keeps nearly free of cuts, with a seam of paper around.
// In three dimensions the cuts lie on the things: level around a tree and along a wall and a roof, across the ground. So they stay there when the camera moves.
// Their distance on the picture is always about the same: as one goes nearer, new ones grow between the old.

using Godot;

namespace Game.Runtime
{
    internal sealed class WoodStyle : Style
    {
        private static readonly StringName DeepName = "deep";
        private bool _deep;

        // gap: units of the picture from one cut to the next. print: the two colours under the ink, from the colour that is there
        private const string Cutting = @"
const float gap = 4.0; const vec3 black = vec3(0.11, 0.1, 0.13); const vec3 sheet = vec3(0.95, 0.905, 0.815);
vec3 print_(vec3 c) { float most = max(c.r, max(c.g, c.b)), full = (most - min(c.r, min(c.g, c.b))) / max(most, 0.12), leans = (c.r - c.b) / max(most, 0.12);
  vec3 ochre = mix(vec3(0.9, 0.67, 0.36), vec3(0.83, 0.42, 0.28), smoothstep(0.3, 0.6, (c.r - c.g) / max(most, 0.12))), blue = vec3(0.6, 0.71, 0.72);
  return mix(mix(sheet, ochre, smoothstep(0.26, 0.42, leans)), blue, (1.0 - smoothstep(-0.2, 0.02, leans)) * smoothstep(0.1, 0.25, full)); }
float shade_(float here, float around) { float by = here / max(0.02, here + around); return clamp(0.48 * (1.0 - here) + 0.54 * (1.0 - smoothstep(0.3, 0.68, by)) - 0.05, 0.0, 1.0); }
";

        internal override string Pass { get { return Screen.Replace("filter_linear;", "filter_linear_mipmap;") + Cutting + @"
uniform float deep = 0.0;
vec3 at(vec2 uv, float blur) { return textureLod(screen, uv, blur).rgb; }
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit, u = FRAGCOORD.xy / unit;
  float paper = 0.965 + 0.05 * cloud(u * 0.3) - 0.03 * smoothstep(0.62, 0.8, bumps(u * vec2(0.9, 0.12)));
  vec3 m = at(SCREEN_UV, 0.0);
  if (deep < 0.5) {
    float fine = level_(1.3), near = level_(7.9), mid = level_(9.1); vec2 p = px * 1.25;
    vec3 a = at(SCREEN_UV - p, fine), b = at(SCREEN_UV + vec2(p.x, -p.y), fine), c = at(SCREEN_UV + vec2(-p.x, p.y), fine), d = at(SCREEN_UV + p, fine);
    vec3 x = b + d - a - c, y = c + d - a - b, mean = (a + b + c + d) * 0.25;
    float here = luma(mean), around = luma(at(SCREEN_UV, level_(36.0))), form = luma(at(SCREEN_UV, mid));
    float edge = sqrt(dot(x, x) + dot(y, y)) / (0.3 + around);
    vec3 e = at(SCREEN_UV - px * vec2(4.0, 0.0), near), f = at(SCREEN_UV + px * vec2(4.0, 0.0), near), g = at(SCREEN_UV - px * vec2(0.0, 4.0), near), h = at(SCREEN_UV + px * vec2(0.0, 4.0), near);
    float wide = (length(f - e) + length(h - g)) / (0.25 + around), than = (here - form) / (0.2 + form); // a flake of snow is no wide edge
    float free = smoothstep(0.2, 0.6, wide) * smoothstep(-0.12, 0.05, than); // on the lighter side of an edge
    float dark = shade_(here, around) * (1.0 - 0.75 * free);
    vec2 w = u + look; // on the world, as far as the camera moves it
    float lies = w.y + w.x * 0.1 + (bumps(w * 0.014) - 0.5) * 18.0 + (bumps(w * 0.045 + 9.0) - 0.5) * 5.0 + form * 16.0;
    dark *= 0.86 + 0.28 * bumps(w * vec2(0.05, 0.3));
    float cut = (0.5 - abs(fract(lies / gap) - 0.5)) * 2.0, soft = 1.3 / (gap * unit);
    float ink = smoothstep(-soft, soft, dark - cut) * smoothstep(0.02, 0.1, dark);
    float cross_ = (0.5 - abs(fract((w.x - w.y * 0.45 + form * 20.0) / (gap * 1.3)) - 0.5)) * 2.0;
    ink = max(ink, smoothstep(-soft, soft, (dark - 0.66) * 1.6 - cross_) * smoothstep(0.66, 0.7, dark));
    ink = max(ink, 1.0 - smoothstep(0.06, 0.16, luma(m) / (0.02 + around))); // the line of a drawing has no gaps
    float thin = (max(min(luma(e), luma(f)), min(luma(g), luma(h))) - here) / (0.2 + form); // a mouth: small, but with light on both sides of it
    float tiny = smoothstep(0.3, 0.9, than); // a flake of snow or a star: paper, without a rim
    ink = max(ink * (1.0 - tiny), smoothstep(0.24, 0.5, edge) * max(smoothstep(0.12, 0.26, wide), smoothstep(0.1, 0.35, thin)));
    m = mix(print_(at(SCREEN_UV + px * vec2(1.4, 0.9), fine)), black, ink);
    m = mix(m, sheet, tiny * (1.0 - ink));
  }
  float inked = 1.0 - smoothstep(0.15, 0.5, luma(m));
  COLOR = vec4(mix(m * paper, m + 0.05 * (chance(floor(u * 1.5)) - 0.3), inked), 1.0);
}"; } }

        private const string Cuts = @"shader_type spatial; render_mode unshaded, fog_disabled, shadows_disabled, depth_test_disabled, depth_draw_never, cull_disabled;
uniform sampler2D scene : hint_screen_texture, repeat_disable, filter_linear_mipmap;
" + Space.Seen + Cutting + Space.Noise + @"
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
vec3 shown(vec3 c) { return pow(clamp(c, 0.0, 1.0), vec3(0.4545)); }
void vertex() { POSITION = vec4(VERTEX.xy, 1.0, 1.0); }
void fragment() {
  float unit = min(VIEWPORT_SIZE.x / 960.0, VIEWPORT_SIZE.y / 540.0); vec2 px = unit / VIEWPORT_SIZE;
  vec3 face; float far; vec4 l = lines(SCREEN_UV, VIEWPORT_SIZE, 1.7, INV_PROJECTION_MATRIX, face, far);
  vec3 ray = vec3((SCREEN_UV * 2.0 - 1.0) * vec2(INV_PROJECTION_MATRIX[0].x, INV_PROJECTION_MATRIX[1].y), -1.0);
  bool sky = far * length(ray) > 0.94 / part_(0.0, INV_PROJECTION_MATRIX);
  if (sky) { face = -normalize(ray); far = 1.0 / length(ray); } // a ball around the eye
  vec3 up = normalize((INV_VIEW_MATRIX * vec4(face, 0.0)).xyz), p = ray * far, at = (INV_VIEW_MATRIX * vec4(p, sky ? 0.0 : 1.0)).xyz;
  // Which way the cuts go, and how fast that runs along on the picture
  vec3 along = abs(up.y) > 0.86 && !sky ? vec3(0.3, 0.0, 0.954) : vec3(0.0, 1.0, 0.0), seen = (VIEW_MATRIX * vec4(along, 0.0)).xyz;
  vec2 one = 2.0 * vec2(INV_PROJECTION_MATRIX[0].x, INV_PROJECTION_MATRIX[1].y) / VIEWPORT_SIZE * far;
  float turned = min(-0.06, dot(face, ray));
  vec3 dx = vec3(one.x, 0.0, 0.0) - ray * one.x * face.x / turned, dy = vec3(0.0, one.y, 0.0) - ray * one.y * face.y / turned;
  float runs = max(0.000001, length(vec2(dot(seen, dx), dot(seen, dy)))), often = -log2(gap * unit * runs), level = floor(often), between = smoothstep(0.1, 0.9, often - level);
  float lies = dot(at, along) * exp2(level), wide = gap * unit * exp2(often - level);

  vec3 c = shown(textureLod(scene, SCREEN_UV, 0.7).rgb);
  float here = luma(c), around = luma(shown(textureLod(scene, SCREEN_UV, 5.5).rgb)), dark = shade_(here, around) * (1.0 - 0.6 * l.w);
  dark *= 0.84 + 0.32 * bumps(sky ? at.xz * 9.0 : at.xz * 2.3 + at.y * 1.7);
  float first = 0.5 * dark / (1.0 + between), cut = abs(fract(lies) - 0.5), ink = smoothstep(-0.65, 0.65, (first - 0.5 + cut) * wide) * smoothstep(0.1, 0.6, first * wide), more = smoothstep(-0.65, 0.65, (first * between - cut) * wide) * smoothstep(0.1, 0.6, first * between * wide);
  ink = max(ink, more) * smoothstep(0.03, 0.12, dark);
  ink = max(ink, smoothstep(0.86, 0.95, dark));
  ink *= 1.0 - l.z * (1.0 - l.w); // a seam of paper around who walks there
  ink = max(ink, max(max(l.x * (1.0 - l.z * (1.0 - l.w)), l.y * 0.85), l.z * l.w));
  float round_ = luma(shown(textureLod(scene, SCREEN_UV, 3.2 + log2(unit)).rgb)); // eyes, a mouth
  ink = max(ink, l.w * smoothstep(0.3, 0.5, (round_ - luma(shown(textureLod(scene, SCREEN_UV, 0.0).rgb))) / max(round_, 0.05)));
  vec3 print = print_(shown(textureLod(scene, SCREEN_UV + px * vec2(1.4, 0.9), 0.7).rgb));
  print = mix(print, sheet, l.z * (1.0 - l.w));
  ALBEDO = pow(mix(print, black, ink), vec3(2.2)); }";

        internal override float Outline { get { return 2f; } }
        internal override Color Ink { get { return new Color("05040a"); } }

        internal override void Dress(Space space) { _deep = space.Over(Cuts) != null; }

        internal override void Each(ShaderMaterial pass, int tick) { pass.SetShaderParameter(DeepName, _deep ? 1f : 0f); }
    }
}
