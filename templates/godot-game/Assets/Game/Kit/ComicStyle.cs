// Ink and comic: black outlines, light in a few steps, and a net of dots where it is dark.

namespace Game.Runtime
{
    internal sealed class ComicStyle : Style
    {
        internal override string Pass { get { return Screen + @"
uniform float line = 1.15;
uniform float dots = 5.0;
vec3 at(vec2 uv) { return texture(screen, uv).rgb; }
void fragment() {
  vec2 p = SCREEN_PIXEL_SIZE * unit * line;
  vec3 a = at(SCREEN_UV + p * vec2(-1.0, -1.0)), b = at(SCREEN_UV + p * vec2(0.0, -1.0)), c = at(SCREEN_UV + p * vec2(1.0, -1.0));
  vec3 d = at(SCREEN_UV + p * vec2(-1.0, 0.0)), m = at(SCREEN_UV), e = at(SCREEN_UV + p * vec2(1.0, 0.0));
  vec3 f = at(SCREEN_UV + p * vec2(-1.0, 1.0)), g = at(SCREEN_UV + p * vec2(0.0, 1.0)), h = at(SCREEN_UV + p * vec2(1.0, 1.0));
  vec3 x = (c + 2.0 * e + h) - (a + 2.0 * d + f), y = (f + 2.0 * g + h) - (a + 2.0 * b + c);
  float edge = sqrt(dot(x, x) + dot(y, y));
  float ink = smoothstep(0.42, 0.8, edge);
  vec3 flat_ = (a + b + c + d + m * 4.0 + e + f + g + h) / 12.0;
  float l = luma(flat_);
  float bands = 4.0, k = l * bands, step_ = (floor(k) + smoothstep(0.42, 0.58, fract(k))) / bands;
  vec3 tone = flat_ * ((step_ + 0.12) / max(l + 0.06, 0.05));
  float gray = luma(tone); tone = clamp(mix(vec3(gray), tone, 1.35), 0.0, 1.0);
  vec2 q = FRAGCOORD.xy / (unit * dots); q = mat2(vec2(0.7071, 0.7071), vec2(-0.7071, 0.7071)) * q;
  float there = length(fract(q) - 0.5), dark = 1.0 - smoothstep(0.1, 0.62, l);
  float dot_ = smoothstep(0.08, -0.08, there - 0.62 * sqrt(dark) * 0.72);
  vec3 col = mix(tone * 1.1 + 0.03, tone * 0.62 * vec3(0.85, 0.85, 1.05), dot_ * 0.85);
  col = mix(col, vec3(0.06, 0.05, 0.1), ink);
  COLOR = vec4(col * vec3(1.0, 0.985, 0.94), 1.0);
}"; } }

        internal override string Light { get { return @"
float tone(float t) { return t < 0.46 ? 0.18 : t < 0.78 ? 0.68 : 1.0; }
vec3 facing(vec3 way, vec3 seen, mat4 back) { return way; }
float reach(float much) { return much < 0.08 ? 0.0 : much < 0.35 ? 0.3 : much < 0.8 ? 0.7 : 1.0; }
"; } }
    }
}
