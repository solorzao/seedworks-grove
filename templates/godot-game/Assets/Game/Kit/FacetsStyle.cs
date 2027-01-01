// Low poly: everything is folded out of few flat triangles, each in one colour, and the sky and the waves are folded, too.
// The shapes themselves have fewer corners (Folded), so it is also the style that asks least of a computer.

namespace Game.Runtime
{
    internal sealed class FacetsStyle : Style
    {
        internal override bool Folded { get { return true; } }

        internal override string Light { get { return @"
float tone(float t) { return clamp((t - 0.5) * 1.25 + 0.5, 0.0, 1.0); }
vec3 facing(vec3 way, vec3 seen, mat4 back) { return normalize(mat3(back) * lies(way, seen)); }
float reach(float much) { return much; }
"; } }

        internal override void Dress(Space space) { space.Sun.ShadowBlur = 2.4f; }
    }
}
