// Ink and comic: large plain colours, light in a few steps, black lines around things, and a net of dots only where light becomes shadow.
// In three dimensions the lines come from the shape of things (Lines.cs) and the dots lie in the light of each lamp. A drawing has neither:
// there both come out of the finished picture, which is looked at a little blurred, so that a snowflake gets no rim.

using Godot;

namespace Game.Runtime
{
    internal sealed class ComicStyle : Style
    {
        private static readonly StringName DeepName = "deep";
        private bool _deep;

        // A net of dots that turns into a plain area as much goes from 0 to 1. It lies still on the window.
        private const string Net = @"
float net(vec2 spot_, float much_) { vec2 q_ = mat2(vec2(0.7071, 0.7071), vec2(-0.7071, 0.7071)) * spot_;
  return smoothstep(-0.07, 0.07, much_ * 0.84 - 0.07 - length(fract(q_) - 0.5)); }
";

        internal override string Pass { get { return Screen.Replace("filter_linear;", "filter_linear_mipmap;") + Net + @"
uniform float deep = 0.0; uniform float line = 1.0; uniform float dots = 5.2;
vec3 at(vec2 uv, float blur) { return textureLod(screen, uv, blur).rgb; }
float step_at(vec2 uv, vec2 p, float blur, out vec4 l) { // how large a step of colour is here. One in the dark counts as much as one in the light
  vec3 a = at(uv - p, blur), c = at(uv + vec2(p.x, -p.y), blur), f = at(uv + vec2(-p.x, p.y), blur), h = at(uv + p, blur), x = c + h - a - f, y = f + h - a - c;
  l = vec4(luma(a), luma(c), luma(f), luma(h)); // beside what is black, such as the line of a drawing, there is no other line
  float black = min(min(l.x, l.y), min(l.z, l.w)) / max(0.02, max(max(l.x, l.y), max(l.z, l.w)));
  return smoothstep(0.1, 0.26, black) * sqrt(dot(x, x) + dot(y, y)) / (0.3 + dot(l, vec4(0.25))); }
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit;
  vec3 m = at(SCREEN_UV, 0.0);
  float ink = 0.0;
  if (deep < 0.5) {
    vec4 by; ink = smoothstep(0.34, 0.62, step_at(SCREEN_UV, px * line * 1.5, level_(1.6), by));
    float wide = step_at(SCREEN_UV, px * 4.5, level_(7.9), by), far = luma(at(SCREEN_UV, level_(7.9))), here = luma(at(SCREEN_UV, level_(1.7)));
    float dark = (max(min(by.x, by.w), min(by.y, by.z)) - here) / (0.2 + far); // a mouth is small, too, but there is light on both sides of it
    ink *= max(smoothstep(0.18, 0.38, wide), smoothstep(0.1, 0.35, dark)); // a flake of snow is no step for who looks from further away
    ink *= 1.0 - smoothstep(0.38, 0.55, (here - far) / (0.2 + far)); // and beside something else it stays whole
    float l = pow(luma(m), 0.75), k = l * 4.5, step_ = (floor(k) + net(FRAGCOORD.xy / (unit * dots), smoothstep(0.34, 0.66, fract(k)))) / 4.5;
    m *= pow(step_ + 0.1, 1.333) / max(pow(l, 1.333), 0.04);
  }
  else m = pow(m, vec3(1.0 + 0.45 * smoothstep(0.35, 0.8, luma(m)))); // daylight in three dimensions is pale
  float gray = luma(m);
  m = mix(vec3(gray), m, 1.16 + 0.1 * deep);
  m = mix(m, m * m * (3.0 - 2.0 * m), 0.45) * vec3(1.02, 1.0, 0.96) + vec3(0.0, 0.0, 0.02);
  ink = max(ink, 1.0 - smoothstep(0.02, 0.06, gray));
  COLOR = vec4(mix(clamp(m, 0.0, 1.0), vec3(0.06, 0.05, 0.1), ink), 1.0);
}"; } }

        internal override string Light { get { return Net + @"
float tone(float t) { return 0.24 + 0.44 * smoothstep(0.43, 0.46, t) + 0.32 * smoothstep(0.79, 0.82, t); }
vec3 facing(vec3 way, vec3 seen, mat4 back) { return way; }
float reach(float much) { return much; }
float halves(float much_, bool sun_, vec2 spot_, vec2 window_) {
  if (sun_) return 0.6 * smoothstep(0.06, 0.1, much_) + 0.4 * smoothstep(0.4, 0.43, much_); // it shines on a whole wall alike, which would be all dots
  spot_ /= min(window_.x / 960.0, window_.y / 540.0) * 5.2;
  return 0.6 * net(spot_, smoothstep(0.05, 0.17, much_)) + 0.4 * net(spot_, smoothstep(0.42, 0.66, much_)); }
"; } }
        internal override string Falls { get { return "halves(d * ATTENUATION, LIGHT_IS_DIRECTIONAL, FRAGCOORD.xy, VIEWPORT_SIZE)"; } }

        internal override float Outline { get { return 2.5f; } }
        internal override Color Ink { get { return new Color("05040a"); } }

        internal override void Dress(Space space) { _deep = space.Lines(new Color("0f0d1a"), 1.5f); }

        internal override void Each(ShaderMaterial pass, int tick) { pass.SetShaderParameter(DeepName, _deep ? 1f : 0f); }
    }
}
