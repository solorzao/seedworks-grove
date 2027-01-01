// Pixel art: the picture in large square points and few colours, as on an old console. The points lie in a fixed net on the window. Three dimensions are
// drawn that small to begin with, and what is painted in two stands and moves in whole points, so that nothing swims.
// Surfaces are plain. Only where one colour slowly goes over into the next lies a row of both, one beside the other.
//   palette: 0b0d1a 1b2140 ...   in Assets/STYLE.txt: the colours of this game, out of its chosen picture (tools/palette.py)
//   points: 180                  so many points from the top of the picture to its foot: more when the one whom one steers is small. Without it there are
//                                180, and 240 in three dimensions

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    internal sealed class PixelStyle : Style
    {
        private const int Fine = 48; // so many steps of red, green and blue in the table that says what becomes of a colour
        // Out of a town, an island and a railway of the kit, by day, in the evening and at night, for a game that says none of its own
        // (tools/palette.py GLOW: b6aad6 and dcb8c6 lie between the blue of an evening and a flame, and without them the shine of a lamp is a hard disc)
        private const string Otherwise = "12101e 35254c 3a3a22 5f312b 34496b 6f5253 436949 486396 ba4437 916d5d 678a54 9470a4 81809a ae8048 d0806a aa9781 92aad1 "
            + "b6aad6 a4b358 c0b098 e9a272 dcb8c6 a3c78e f2bc6e e5d1ba cadbea ffe58c fffdf0";
        private static readonly StringName FirstName = "first", OtherName = "other", PointsName = "points", DeepName = "deep";
        private readonly int _points = int.TryParse(Say("points", ""), out int said) ? Mathf.Clamp(said, 90, 360) : 0;
        private ImageTexture _first, _other;
        private bool _deep;

        internal override string Pass { get { return Screen + @"
uniform sampler2D first : filter_nearest; uniform sampler2D other : filter_nearest; uniform float points = 180.0; uniform bool deep = false;
vec3 seen(vec2 at, vec2 px, float out_) {
  if (deep) return texture(screen, at).rgb; // it was drawn that small
  vec3 a = texture(screen, at).rgb; vec2 o = px * out_;
  return (a + texture(screen, at + o).rgb + texture(screen, at - o).rgb + texture(screen, at + vec2(o.x, -o.y)).rgb + texture(screen, at + vec2(-o.x, o.y)).rgb) / 5.0;
}
vec3 few(sampler2D from, vec3 c) { ivec3 k = ivec3(clamp(c, 0.0, 1.0) * 47.0 + 0.5); return texelFetch(from, ivec2(k.r + k.b * 48, k.g), 0).rgb; }
float most(vec3 v) { return max(v.r, max(v.g, v.b)); }
float slope(vec3 a, vec3 c, vec3 b) { float x = most(abs(a - c)), y = most(abs(b - c)); return max(x, y) > 0.06 ? 2.0 * min(x, y) : most(abs(a - b)); } // who stands close by on one side does not count, or the dots would go out beside everybody who walks there
void fragment() {
  float cell = max(2.0, floor(unit * 540.0 / points + 0.5)); // as Point() has it
  vec2 px = SCREEN_PIXEL_SIZE, one = px * cell, i = floor(SCREEN_UV / one + 0.001), at = (i + 0.5) * one;
  vec3 c = seen(at, px, cell < 3.0 ? 0.5 : floor(cell * 0.25 + 0.5)), sum = c, side[4], beside[4]; float all = 1.0, rough = 0.0; int n_ = 0;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (x != 0 || y != 0) { // a grain that one hardly sees is gone, an edge stays
    vec3 n = texture(screen, at + vec2(float(x), float(y)) * one).rgb, d = abs(n - c); float far = max(d.r, max(d.g, d.b)), w = max(0.0, 1.0 - far / 0.11);
    sum += n * w; all += w; if (x == 0 || y == 0) { rough = max(rough, far); side[n_++] = n; } }
  float way = max(slope(texture(screen, at - vec2(3.0, 0.0) * one).rgb, c, texture(screen, at + vec2(3.0, 0.0) * one).rgb), slope(texture(screen, at - vec2(0.0, 3.0) * one).rgb, c, texture(screen, at + vec2(0.0, 3.0) * one).rgb));
  bool goes = rough < 0.03 && way > 0.008 && way < 0.1; // from nothing to nothing else is plain, and beyond is an edge
  int also = 0;
  for (int k = 0; k < 4; k++) { beside[k] = few(first, side[k]); if (beside[k] != few(other, side[k])) also++; }
  c = sum / all; goes = goes && also > 2; // a single row of dots would be a dotted line
  vec3 mixed = c; c = goes && mod(i.x + i.y, 2.0) > 0.5 ? few(other, c) : few(first, c);
  float up = min(luma(side[0]), luma(side[3])), along = min(luma(side[1]), luma(side[2])), off = 0.06;
  bool thin = !deep && max(up, along) - luma(mixed) > 0.1; // a dark line that covers only a part of the point is there all the same
  if (thin) c = few(first, 2.0 * mixed - 0.5 * (up > along ? side[0] + side[3] : side[1] + side[2]));
  else if (rough > 0.12) // on an edge lies a mixture of both sides, in a colour of neither: it becomes the one or the other
    for (int a = 0; a < 3; a++) for (int b = a + 1; b < 4; b++) {
      vec3 way_ = side[b] - side[a]; float part = dot(mixed - side[a], way_) / max(0.0001, dot(way_, way_)), by = length(mixed - side[a] - way_ * part);
      if (part > 0.1 && part < 0.9 && by < off && dot(way_, way_) > 0.03) { off = by; c = part < 0.5 ? beside[a] : beside[b]; } }
  if (!thin && !goes && rough < 0.15 && c != beside[0] && c != beside[1] && c != beside[2] && c != beside[3]) // one alone in a surface that is nearly plain is no star and no eye, only a grain
    c = beside[0] == beside[1] || beside[0] == beside[2] || beside[0] == beside[3] ? beside[0] : beside[1] == beside[2] || beside[1] == beside[3] ? beside[1] : beside[2] == beside[3] ? beside[2] : c;
  COLOR = vec4(c, 1.0);
}"; } }

        internal override bool Stepped { get { return true; } }
        internal override Color Line { get { return Colors.Black; } } // which becomes the darkest colour of the game

        private float High { get { return _points > 0 ? _points : _deep ? 240f : 180f; } }

        internal override float Point(Vector2 window) { return Mathf.Max(2f, Mathf.Floor(Mathf.Min(window.X / Stage.W, window.Y / Stage.H) * Stage.H / High + 0.5f)); }

        internal override void Dress(Space space)
        {
            _deep = true; // the size of a point goes by it
            Viewport window = space.GetViewport();
            void Small() { window.Scaling3DScale = 1f / Point(window.GetVisibleRect().Size); }
            window.Scaling3DMode = Viewport.Scaling3DModeEnum.Bilinear;
            window.Msaa3D = Viewport.Msaa.Disabled; // a mixture of two colours on every edge is what this style is not
            window.SizeChanged += Small;
            space.TreeExiting += () => { window.SizeChanged -= Small; window.Scaling3DScale = 1f; };
            Small();
            space.Over(People);
        }

        /// <summary>A dark line around who walks there, one point wide, and a little light on them: so they are told from a wall of their own colour, and at night.</summary>
        private const string People = @"shader_type spatial; render_mode unshaded, fog_disabled, shadows_disabled, depth_test_disabled, depth_draw_never, cull_disabled;
" + Space.Seen + @"
void vertex() { POSITION = vec4(VERTEX.xy, 1.0, 1.0); }
void fragment() {
  vec3 face; float far; vec4 l = lines(SCREEN_UV, VIEWPORT_SIZE, 1.0, INV_PROJECTION_MATRIX, face, far);
  ALBEDO = mix(vec3(0.006, 0.005, 0.012), vec3(0.8, 0.7, 0.6), l.w); ALPHA = mix(l.z * 0.85, 0.08, l.w); }";

        internal override void Each(ShaderMaterial pass, int tick)
        {
            if (_first == null) Table();
            pass.SetShaderParameter(FirstName, _first); pass.SetShaderParameter(OtherName, _other);
            pass.SetShaderParameter(PointsName, High); pass.SetShaderParameter(DeepName, _deep);
        }

        /// <summary>For every colour that can come: the nearest one of the game, and the one that lies beside it where it goes over.</summary>
        private void Table()
        {
            List<Color> colors = new List<Color>();
            foreach (string one in Say("palette", Otherwise).Split(' ', StringSplitOptions.RemoveEmptyEntries)) if (Color.HtmlIsValid(one)) colors.Add(new Color(one));
            if (colors.Count < 2) foreach (string one in Otherwise.Split(' ')) colors.Add(new Color(one));
            Vector3[] looks = new Vector3[colors.Count];
            for (int n = 0; n < looks.Length; n++) looks[n] = Lab(colors[n]);
            byte[] first = new byte[Fine * Fine * Fine * 3], other = new byte[first.Length];
            for (int i = 0; i < Fine * Fine * Fine; i++)
            {
                int r = i % Fine, b = i / Fine % Fine, g = i / Fine / Fine;
                Vector3 its = Lab(new Color(r, g, b) / (Fine - 1f));
                int near = 0;
                for (int n = 1; n < looks.Length; n++) if (its.DistanceSquaredTo(looks[n]) < its.DistanceSquaredTo(looks[near])) near = n;
                int next = near;
                float least = 99f;
                for (int n = 0; n < looks.Length; n++)
                {
                    Vector3 way = looks[n] - looks[near];
                    float far = way.Length(), part = (its - looks[near]).Dot(way) / Mathf.Max(0.00001f, far * far), beside = (its - looks[near] - way * part).Length();
                    if (far < 0.001f || far > 0.18f || part < 0.42f || beside > 0.04f || beside + far * 0.5f >= least) continue;
                    (least, next) = (beside + far * 0.5f, n);
                }
                Put(first, i, colors[near]); Put(other, i, colors[next]);
            }
            (_first, _other) = (Picture(first), Picture(other));
        }

        private static void Put(byte[] to, int i, Color color) { to[3 * i] = (byte)color.R8; to[3 * i + 1] = (byte)color.G8; to[3 * i + 2] = (byte)color.B8; }

        private static ImageTexture Picture(byte[] bytes)
        {
            using Image image = Image.CreateFromData(Fine * Fine, Fine, false, Image.Format.Rgb8, bytes);
            return ImageTexture.CreateFromImage(image);
        }

        /// <summary>How a colour looks (OKLab), and another hue counts more than another brightness: so a glow stays in its own colours.</summary>
        private static Vector3 Lab(Color color)
        {
            Color c = color.SrgbToLinear();
            float l = Mathf.Pow(0.4122f * c.R + 0.5363f * c.G + 0.0514f * c.B, 1f / 3f), m = Mathf.Pow(0.2119f * c.R + 0.6807f * c.G + 0.1074f * c.B, 1f / 3f),
                s = Mathf.Pow(0.0883f * c.R + 0.2817f * c.G + 0.6300f * c.B, 1f / 3f);
            return new Vector3(0.2105f * l + 0.7936f * m - 0.0041f * s, 1.5f * (1.9780f * l - 2.4286f * m + 0.4506f * s), 1.5f * (0.0259f * l + 0.7828f * m - 0.8087f * s));
        }
    }
}
