// An old woodcut: lines of one dark ink that grow thicker where it is dark, and one more colour for what is warm.

namespace Game.Runtime
{
    internal sealed class WoodStyle : Style
    {
        internal override string Pass { get { return Screen + @"
uniform float gap = 4.4;
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit, u = FRAGCOORD.xy / unit;
  vec3 c = vec3(0.0); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) c += texture(screen, SCREEN_UV + vec2(float(x), float(y)) * 1.1 * px).rgb; c /= 9.0;
  float l = smoothstep(0.03, 0.9, luma(c));
  vec2 o = px * 1.1;
  vec3 gx = texture(screen, SCREEN_UV + vec2(o.x, 0.0)).rgb - texture(screen, SCREEN_UV - vec2(o.x, 0.0)).rgb, gy = texture(screen, SCREEN_UV + vec2(0.0, o.y)).rgb - texture(screen, SCREEN_UV - vec2(0.0, o.y)).rgb;
  float edge = smoothstep(0.16, 0.36, sqrt(dot(gx, gx) + dot(gy, gy)));
  float lx = dot(gx, vec3(0.333)), ly = dot(gy, vec3(0.333));
  float wave = (cloud(u * 0.02) - 0.5) * 26.0 + luma(c) * 10.0; // the cuts follow the forms a little
  float line = abs(fract((u.y + wave + u.x * 0.12) / gap) - 0.5) * 2.0;
  float cross_ = abs(fract((u.x - u.y * 0.35 + wave) / (gap * 1.15)) - 0.5) * 2.0;
  float soft = 1.1 / (gap * unit);
  float ink = smoothstep(-soft * 2.0, soft * 2.0, (1.0 - l) * 1.18 - line - 0.05);
  ink = max(ink, smoothstep(-soft * 2.0, soft * 2.0, (0.42 - l) * 2.3 - cross_));
  ink = max(ink, edge);
  ink = max(ink, smoothstep(0.14, 0.09, l));
  ink *= smoothstep(0.96, 0.86, l + edge * -0.5);
  float warm = smoothstep(0.07, 0.22, c.r - c.b) * smoothstep(0.35, 0.65, luma(c));
  vec3 paper = vec3(0.945, 0.9, 0.81) * (0.97 + 0.05 * cloud(u * 0.3)), dark = vec3(0.1, 0.1, 0.15);
  vec3 second = mix(paper, vec3(0.91, 0.62, 0.3), warm * 0.85); // one more block, for what is warm and bright
  COLOR = vec4(mix(second, dark, ink * (0.93 + 0.07 * chance(floor(u * 1.7)))), 1.0);
}"; } }
    }
}
