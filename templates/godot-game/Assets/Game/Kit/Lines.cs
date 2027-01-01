// Lines around things in three dimensions, as somebody with a pen draws them. A style asks for them in its Dress:  space.Lines(ink, 1.6f);
// They come from how far away things are and which way they look, never from colours: so a lamp's light has no line, and a figure in the dark has one.
// They are thick around things and thickest around who walks there, thin where two sides meet, and none on grass or on what is far away. They are drawn
// before smoke, snow and the shine of lamps. Whoever needs more than lines takes Seen, the same knowledge, into a shader of its own, and Over lays it there.

using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        /// <summary>Which mark a painted thing leaves for the lines, where nobody sees it: in the roughness of a surface that does not shine.</summary>
        internal const string Marked = "ROUGHNESS = 1.0 - 0.5 * solid;", Meadowy = "ROUGHNESS = 0.9;";

        /// <summary>For a shader over the whole scene. line.x: around things, line.y: where two sides meet, line.z: around who walks there, line.w: 1 on them.
        /// 19 readings. wide: in units of the picture of 960 x 540.</summary>
        internal const string Seen = @"
uniform sampler2D deep_ : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D looks_ : hint_normal_roughness_texture, repeat_disable, filter_nearest;
float part_(float depth, mat4 back) { vec4 p = back * vec4(0.0, 0.0, depth, 1.0); return max(0.0001, -p.w / p.z); } // one part of a metre, which is even on a flat thing
float near_(vec2 uv, mat4 back) { return part_(textureLod(deep_, uv, 0.0).r, back); }
float walks_(float rough) { return smoothstep(0.72, 0.6, rough); }
float grows_(float rough) { return smoothstep(0.84, 0.88, rough) * smoothstep(0.96, 0.92, rough); }
vec4 lines(vec2 uv, vec2 window, float wide, mat4 back, out vec3 face, out float far) {
  vec2 px = min(window.x / 960.0, window.y / 540.0) / window;
  vec2 ring[4] = { vec2(1.0, 0.0), vec2(0.0, 1.0), vec2(0.707, 0.707), vec2(0.707, -0.707) };
  vec4 mine = textureLod(looks_, uv, 0.0); face = normalize(mine.xyz * 2.0 - 1.0);
  float here = near_(uv, back), most = here, around = 0.0; far = 1.0 / here;
  vec2 opens = vec2(back[0].x, back[1].y); float turned = min(-0.03, dot(face, vec3((uv * 2.0 - 1.0) * opens, -1.0)));
  vec2 sides[4]; float slope[4]; for (int i = 0; i < 4; i++) { vec2 by = max(vec2(1.0), round(abs(ring[i]) * px * wide * window)) * sign(ring[i]) / window; // whole points, or both sides are not equally far
    sides[i] = vec2(near_(uv + by, back), near_(uv - by, back)); most = max(most, max(sides[i].x, sides[i].y));
    slope[i] = here * dot(face.xy, 4.0 * by * opens) / turned; } // what a flat thing that looks this way would have between the two
  for (int i = 0; i < 4; i++) { float leap = abs(sides[i].x + sides[i].y - 2.0 * here) / here / most, whole = here < 0.004 ? 0.0 : abs(sides[i].x - sides[i].y - slope[i]) / min(sides[i].x, sides[i].y) / most;
    around += max(smoothstep(0.7, 1.3, leap / (0.16 + 0.02 / most)), smoothstep(0.7, 1.3, whole / (0.5 + 0.06 / most))); } // whole: right on an edge, where the point itself is half this and half that
  float meets = 0.0, they = 0.0, me = walks_(mine.a), green = grows_(mine.a);
  for (int i = 0; i < 2; i++) for (int k = -1; k <= 1; k += 2) {
    vec3 other = textureLod(looks_, uv + ring[i] * float(k) * px * max(0.5, wide * 0.4), 0.0).xyz * 2.0 - 1.0; meets += smoothstep(0.25, 0.6, 1.0 - dot(face, normalize(other)));
    vec4 next = textureLod(looks_, uv + ring[i + 2] * float(k) * px * wide * 1.45, 0.0); they += abs(walks_(next.a) - me); green = max(green, grows_(next.a)); }
  float gone = 1.0 - smoothstep(45.0, 120.0, 1.0 / most), thin = 0.5 * smoothstep(8.0, 50.0, 1.0 / most);
  return vec4(clamp(around * 0.62 - thin, 0.0, 1.0) * (1.0 - green) * gone, clamp(meets * 0.6 - thin * 1.6, 0.0, 1.0) * (1.0 - green) * gone, clamp(they * 0.6 - thin * 0.5, 0.0, 1.0) * gone, me);
}
";
        private const string LinesCode = @"shader_type spatial; render_mode unshaded, fog_disabled, shadows_disabled, depth_test_disabled, depth_draw_never, cull_disabled;
uniform vec3 ink : source_color; uniform float broad = 1.6;
" + Seen + @"
void vertex() { POSITION = vec4(VERTEX.xy, 1.0, 1.0); }
void fragment() {
  vec3 face; float far; vec4 l = lines(SCREEN_UV, VIEWPORT_SIZE, broad, INV_PROJECTION_MATRIX, face, far);
  ALBEDO = ink; ALPHA = max(max(l.x, l.y * 0.8), l.z); }";
        private static readonly StringName InkPart = "ink", WidePart = "broad";

        /// <summary>For a style: lines in this colour around everything, so many units of the picture wide. False where there can be none, see Over.</summary>
        internal bool Lines(Color ink, float wide = 1.6f)
        {
            ShaderMaterial made = Over(LinesCode);
            made?.SetShaderParameter(InkPart, ink); made?.SetShaderParameter(WidePart, wide);
            return made != null;
        }

        /// <summary>For a style: a shader over the whole scene, before smoke, snow and the shine of the lamps come. On a computer with an old graphics card
        /// Godot draws in a simpler way, which does not know how things look: there is none then (null), and the style goes by the colours of the picture.</summary>
        internal ShaderMaterial Over(string code)
        {
            if (RenderingServer.GetCurrentRenderingMethod() != "forward_plus") return null;
            ShaderMaterial made = new ShaderMaterial { Shader = new Shader { Code = code }, RenderPriority = (int)Material.RenderPriorityMin };
            AddChild(new MeshInstance3D { Mesh = new QuadMesh { Size = new Vector2(2f, 2f) }, MaterialOverride = made, CustomAabb = Everywhere,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            return made;
        }
    }
}
