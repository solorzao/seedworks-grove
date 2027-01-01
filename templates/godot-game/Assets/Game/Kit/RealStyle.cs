// As real as it gets: what things are made of, a sun and a sky that light them, and a lens (Surfaces.cs). The same as if the world stood on a table: ModelStyle.

namespace Game.Runtime
{
    internal class RealStyle : Style
    {
        internal override bool Real { get { return true; } }
        internal override void Dress(Space space) { space.Truly(); }
        internal override string Pass { get { return Screen + @"
void fragment() {
  vec2 v = SCREEN_UV - 0.5; vec3 c = texture(screen, SCREEN_UV).rgb;
  float grain = chance(floor(FRAGCOORD.xy / max(1.0, unit * 0.8)) + floor(now * 12.0) * 7.0) - 0.5;
  c *= 1.0 - 0.34 * smoothstep(0.35, 0.95, length(v * vec2(1.0, 0.8)) * 1.3); c += grain * 0.022;
  COLOR = vec4(c, 1.0); }"; } }
    }

    /// <summary>The same as a model on a table: painted by hand, and seen through a lens that is near to it.</summary>
    internal sealed class ModelStyle : RealStyle
    {
        internal override bool Small { get { return true; } }
    }
}
