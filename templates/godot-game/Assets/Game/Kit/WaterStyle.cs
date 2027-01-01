// Watercolour: soft areas with darker edges on rough paper, and a white rim that is never quite straight.

namespace Game.Runtime
{
    internal sealed class WaterStyle : Style
    {
        internal override string Pass { get { return Screen + @"
uniform float brush = 4.0;
uniform float rim = 1.0;
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit, u = FRAGCOORD.xy / unit;
  vec2 wob = (vec2(cloud(u * 0.035), cloud(u * 0.035 + 31.0)) - 0.5) * 9.0 + (vec2(cloud(u * 0.16 + 3.0), cloud(u * 0.16 + 71.0)) - 0.5) * 2.6;
  vec2 at = SCREEN_UV + wob * px;
  vec3 mean[4] = { vec3(0.0), vec3(0.0), vec3(0.0), vec3(0.0) }; vec3 sq[4] = { vec3(0.0), vec3(0.0), vec3(0.0), vec3(0.0) };
  vec2 side[4] = { vec2(-1.0, -1.0), vec2(1.0, -1.0), vec2(-1.0, 1.0), vec2(1.0, 1.0) };
  for (int k = 0; k < 4; k++) for (int y = 0; y < 4; y++) for (int x = 0; x < 4; x++) {
    vec3 c = texture(screen, at + side[k] * vec2(float(x), float(y)) * (brush / 3.0) * px).rgb; mean[k] += c; sq[k] += c * c; }
  float least = 99.0; vec3 col = vec3(0.0);
  for (int k = 0; k < 4; k++) { mean[k] /= 16.0; vec3 v = abs(sq[k] / 16.0 - mean[k] * mean[k]); float s = v.r + v.g + v.b; if (s < least) { least = s; col = mean[k]; } }
  vec2 o = px * 1.6;
  vec3 gx = texture(screen, at + vec2(o.x, 0.0)).rgb - texture(screen, at - vec2(o.x, 0.0)).rgb, gy = texture(screen, at + vec2(0.0, o.y)).rgb - texture(screen, at - vec2(0.0, o.y)).rgb;
  float edge = smoothstep(0.06, 0.42, sqrt(dot(gx, gx) + dot(gy, gy)));
  float l = luma(col);
  vec3 paper = vec3(0.985, 0.965, 0.925);
  float pool = cloud(u * 0.02 + 11.0), grain = cloud(u * 0.55) * 0.6 + chance(floor(u * 1.3)) * 0.4;
  vec3 dye = pow(max(col, vec3(0.02)), vec3(0.78)); // thin colour lets the paper through
  float g = luma(dye); dye = mix(vec3(g), dye, 1.3);
  float thick = 0.72 + 0.34 * (pool - 0.5) * 2.0 + 0.5 * edge + 0.16 * (grain - 0.5);
  vec3 on = paper * pow(clamp(dye, 0.02, 1.0), vec3(clamp(thick, 0.2, 1.7)));
  vec2 v = SCREEN_UV * vec2(960.0, 540.0), away = min(v, vec2(960.0, 540.0) - v);
  float border = min(away.x, away.y) + (cloud(u * 0.045 + 5.0) - 0.5) * 44.0 * rim;
  on = mix(paper, on, smoothstep(3.0, 20.0, border + 20.0 * (1.0 - rim)));
  on *= 0.965 + 0.07 * grain;
  COLOR = vec4(on, 1.0);
}"; } }
    }
}
