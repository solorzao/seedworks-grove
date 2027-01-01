// Watercolour: thin washes on white paper. Colour gathers at the edge of a wash and is pale inside it, what meets wet runs into each other, and shade is a
// glaze of blue and violet. The sheet has a white rim, wide before the game begins and while it rests, and out of the way while one plays.

using Godot;

namespace Game.Runtime
{
    internal sealed class WaterStyle : Style
    {
        internal override string Pass { get { return Screen + @"
uniform sampler2D wet : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform float rim = 1.0;
uniform vec2 drift = vec2(0.0);
vec3 soft(vec2 uv, float wide) { return textureLod(wet, uv, max(0.0, log2(wide * unit))).rgb; }
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit, u = SCREEN_UV / px, w = u - drift; // u lies still with the paper, w goes along with the world
  vec2 at = SCREEN_UV + (vec2(bumps(w * 0.05), bumps(w * 0.05 + 31.0)) - 0.5) * 4.5 * px; // such long waves that both sides of a thin thing tremble alike
  float all = 0.0; vec3 col = vec3(0.0);
  for (int k = 0; k < 4; k++) { // a brush fills areas: of four squares around the point, that one counts which is most alike in itself
    vec2 side = vec2(k % 2 == 0 ? -1.0 : 1.0, k < 2 ? -1.0 : 1.0) * px; vec3 mean = vec3(0.0), sq = vec3(0.0);
    for (int i = 0; i < 4; i++) { vec3 c = soft(at + side * (0.45 + 1.7 * vec2(float(i % 2), float(i / 2))), 0.9); mean += c; sq += c * c; }
    mean *= 0.25; vec3 v = abs(sq * 0.25 - mean * mean); float much = 1.0 / (1e-7 + pow(v.r + v.g + v.b, 2.0)); all += much; col += mean * much;
  }
  col /= all;
  vec3 near = soft(at, 4.5), far = soft(at, 14.0);
  float pool = cloud(w * 0.016 + 11.0);
  float melts = smoothstep(0.42, 0.62, pool) * (1.0 - smoothstep(0.05, 0.2, distance(col, far)));
  col = mix(col, far, melts * 0.7);
  col = clamp(col + (col - far) * 0.3 * (1.0 - luma(far)), 0.0, 1.0); // in the dark what stands there is told from what is behind it
  float l = luma(col), edge = clamp((luma(near) - l) * 4.2, 0.0, 1.0); // only on the darker side: so a thin line stays one line
  float plain = 1.0 - smoothstep(0.02, 0.2, max(col.r, max(col.g, col.b)) - min(col.r, min(col.g, col.b)));
  vec3 dye = col + vec3(0.07, 0.085, 0.2) * (1.0 - smoothstep(0.0, 0.55, l)) + vec3(-0.015, 0.0, 0.085) * plain * (1.0 - smoothstep(0.55, 0.8, l)); // no grey and no black
  float g = luma(dye); dye = clamp(mix(vec3(g), dye, 1.35), 0.02, 1.0);
  vec3 paper = vec3(0.99, 0.975, 0.945);
  float grain = bumps(u * 0.9) * 0.5 + bumps(u * 1.9 + 9.0) * 0.5;
  float thick = 0.64 + mix(0.55, 0.3, plain) * (pool - 0.5) + 0.55 * edge + 0.22 * (grain - 0.5) * (1.0 - l);
  vec3 on = paper * pow(dye, vec3(clamp(thick, 0.25, 1.6)));
  on = mix(on, paper, smoothstep(0.8, 1.0, l) * 0.7);
  vec2 away = min(u, 1.0 / px - u);
  float in_ = min(away.x, away.y) + (cloud(u * 0.045 + 5.0) - 0.5) * mix(9.0, 42.0, rim) - mix(3.0, 15.0, rim);
  on *= 1.0 - 0.22 * exp(-max(in_ - 2.0, 0.0) * 0.5);
  on = mix(paper, on, smoothstep(0.0, 2.2, in_));
  COLOR = vec4(on * (0.97 + 0.06 * grain), 1.0);
}"; } }

        private static readonly StringName RimName = "rim", DriftName = "drift";
        private float _rests;
        private Vector2 _turned, _was;

        /// <summary>The blotches and the trembling go along with the world, else every edge swims as soon as the camera moves. The paper itself lies still.</summary>
        internal override void Each(ShaderMaterial pass, Stage stage)
        {
            _rests = Mathf.MoveToward(_rests, stage.Runner?.Resting == true ? 1f : 0f, 0.05f);
            pass.SetShaderParameter(RimName, Mathf.Max(Ease.Out(_rests), 1f - Mathf.SmoothStep(150f, 330f, stage.Tick)));
            Vector2 window = stage.GetViewportRect().Size;
            float unit = Mathf.Max(0.001f, Mathf.Min(window.X / Stage.W, window.Y / Stage.H));
            if (stage.GetViewport().GetCamera3D() is Camera3D camera)
            {
                Vector3 turn = camera.GlobalRotation;
                Vector2 now = new Vector2(turn.Y, turn.X);
                _turned += new Vector2(Mathf.Wrap(now.X - _was.X, -Mathf.Pi, Mathf.Pi), now.Y - _was.Y) * (Stage.H / Mathf.DegToRad(camera.Fov));
                _was = now;
            }
            pass.SetShaderParameter(DriftName, stage.Art.Stage.Origin / unit + _turned);
        }
    }
}
