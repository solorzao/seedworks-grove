// Paper cut-outs: every shape of a drawing is cut from coloured card and lies over the one before it, with a little air between. Card shows its light edge
// where it was cut, and throws a soft shadow, always to the right and down. What is larger or nearer throws it farther. In three dimensions things are folded.
//
// An SVG is rewritten before Godot draws it (Cut), for nobody can find the single shapes in a finished picture. Under each whole drawing Art lays
// one more shadow (Shadow).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Linq;
using Godot;

namespace Game.Runtime
{
    internal sealed class PaperStyle : Style
    {
        private const float Solid = 0.85f; // what lets more through than this is light or mist, and no card

        internal override Color Shadow { get { return new Color(0.07f, 0.04f, 0.16f, 0.46f); } }

        internal override string Pass { get { return Screen + @"
uniform vec2 drift = vec2(0.0);
float card(vec2 p) { return bumps(p * 1.1) * 0.45 + bumps(mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p * 2.3 + 7.0) * 0.55; }
void fragment() {
  vec2 w = SCREEN_UV / (SCREEN_PIXEL_SIZE * unit) - drift;
  vec3 c = texture(screen, SCREEN_UV).rgb; float l = luma(c);
  float high = card(w), slope = high - card(w + vec2(0.35, 0.25)), fibre = smoothstep(0.8, 0.95, bumps(vec2(w.x * 0.16 + w.y * 0.3, w.y * 1.5 - w.x * 0.6)));
  c = c * (1.0 + 0.07 * slope + 0.035 * (high - 0.5) + 0.05 * (bumps(w * 0.03) - 0.5)) + 0.012 * slope + 0.02 * fibre;
  COLOR = vec4(mix(c, vec3(0.99, 0.96, 0.9), 0.035), 1.0);
}"; } }

        internal override string Light { get { return @"
float tone(float t) { return t < 0.4 ? 0.22 : t < 0.62 ? 0.46 : t < 0.84 ? 0.72 : 0.95; }
vec3 facing(vec3 way, vec3 seen, mat4 back) { vec3 flat_ = normalize(cross(dFdx(seen), dFdy(seen))); return (back * vec4(dot(flat_, seen) > 0.0 ? -flat_ : flat_, 0.0)).xyz; }
float reach(float much) { return much; }
"; } }

        internal override void Dress(Space space) { space.Sun.ShadowBlur = 0.7f; space.Sun.ShadowOpacity = 0.9f; }

        private static readonly StringName DriftName = "drift";

        internal override void Each(ShaderMaterial pass, int tick) { pass.SetShaderParameter(DriftName, Drift()); }

        // ------------------------------------------------------------ one drawing, cut into its shapes
        private static readonly XNamespace Svg = "http://www.w3.org/2000/svg";
        private static readonly HashSet<string> Shapes = new HashSet<string> { "path", "rect", "circle", "ellipse", "polygon", "polyline", "line" };
        private static readonly string[] Looks = { "fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity", "stroke-linejoin", "opacity", "style", "class", "id", "filter" };
        private static readonly Regex Steps = new Regex(@"[a-zA-Z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", RegexOptions.Compiled);
        private static readonly Regex Moves = new Regex(@"(\w+)\s*\(([^)]*)\)", RegexOptions.Compiled);

        internal override string Cut(string svg)
        {
            XDocument all;
            try { all = XDocument.Parse(svg, LoadOptions.PreserveWhitespace); }
            catch (XmlException) { return svg; } // whoever draws it says what is wrong with it
            HashSet<string> thin = new HashSet<string>(); // colours that end in nothing
            foreach (XElement one in all.Descendants().Where(e => e.Name.LocalName.EndsWith("Gradient")))
                if (one.Elements().Any(stop => Number(Look(stop, "stop-opacity"), 1f) < Solid)) thin.Add((string)one.Attribute("id") ?? "");
            bool grows;
            do // one may take its colours from another
            {
                grows = false;
                foreach (XElement one in all.Descendants().Where(e => e.Name.LocalName.EndsWith("Gradient") && !e.Elements().Any()))
                    if (one.Attributes().FirstOrDefault(a => a.Name.LocalName == "href") is XAttribute from && thin.Contains(from.Value.TrimStart('#'))) grows |= thin.Add((string)one.Attribute("id") ?? "");
            } while (grows);
            Lay(all.Root, Transform2D.Identity, "black", "none", 1f, 1f, thin, All(all.Root));
            return all.ToString(SaveOptions.DisableFormatting);
        }

        private static void Lay(XElement under, Transform2D there, string fill, string stroke, float wide, float seen, HashSet<string> thin, float whole)
        {
            foreach (XElement one in under.Elements().ToList())
            {
                string kind = one.Name.LocalName;
                if (kind == "defs" || kind == "clipPath" || kind == "mask" || kind == "symbol" || kind == "text" || kind == "image") continue;
                if (Look(one, "filter") is string blurred && blurred != "none" || Look(one, "mask") != null) continue; // soft things are light, or a shadow of the drawing's own
                string its = Look(one, "fill") ?? fill, line = Look(one, "stroke") ?? stroke;
                float thick = Number(Look(one, "stroke-width"), wide), much = seen * Number(Look(one, "opacity"), 1f);
                Transform2D here = there * Moved((string)one.Attribute("transform"));
                if (here.Determinant() == 0f) continue; // nothing of it is seen
                if (kind == "g" || kind == "svg") { Lay(one, here, its, line, thick, much, thin, whole); continue; }
                if (!Shapes.Contains(kind) || much < Solid) continue;
                bool filled = Card(its, Look(one, "fill-opacity"), thin) && kind != "line", drawn = Card(line, Look(one, "stroke-opacity"), thin);
                if (!filled && !drawn) continue;
                float by = Mathf.Max(0.0001f, here.Scale.X), size = Size(one, kind) * by;
                if (size >= whole) continue; // the ground of the whole drawing, such as a sky: it has no edge that one sees
                size = Mathf.Min(size, 400f);
                float air = Mathf.Clamp((filled ? size : thick * by * 2f) * 0.05f, 0.3f, 4.5f);
                // A shape may be turned by itself. Its shadow lies outside of that, and so falls to the same side as all others
                Vector2 off = there.AffineInverse().BasisXform(new Vector2(0.75f, 0.5f) * air);
                XElement shadow = new XElement(Svg + "g", new XAttribute("transform", "translate(" + Text(off.X) + " " + Text(off.Y) + ")"));
                int rings = air < 0.8f ? 2 : 7; // so many together look soft, and cost less than a blur
                for (int i = 0; i < rings; i++) shadow.Add(Copy(one, filled, (drawn ? thick : 0f) + (i + 0.5f) / rings * 4f * air / by, "#140c28", 1f - Mathf.Pow(0.56f, 1f / rings)));
                one.AddBeforeSelf(shadow);
                if (filled && !drawn) one.AddAfterSelf(Copy(one, false, Mathf.Clamp(size * 0.014f, 0.25f, 1.2f) / by, "#fffaf0", 0.42f));
            }
        }

        private static float All(XElement root)
        {
            float[] box = Numbers((string)root.Attribute("viewBox"));
            return box.Length == 4 ? Mathf.Min(box[2], box[3]) - 1f : float.MaxValue;
        }

        private static XElement Copy(XElement one, bool filled, float wide, string color, float seen)
        {
            XElement made = new XElement(one);
            foreach (string look in Looks) made.Attribute(look)?.Remove();
            made.Elements().Remove();
            made.Add(new XAttribute("fill", filled ? color : "none"), new XAttribute("stroke", color), new XAttribute("stroke-width", Text(wide)),
                new XAttribute("stroke-linejoin", "round"), new XAttribute("opacity", Text(seen)));
            return made;
        }

        private static bool Card(string color, string opacity, HashSet<string> thin)
        {
            if (color == "none" || color == "transparent" || Number(opacity, 1f) < Solid) return false;
            return !color.StartsWith("url(") || !thin.Contains(color.Substring(4).TrimEnd(')').Trim('"', '\'', '#'));
        }

        private static string Look(XElement one, string name)
        {
            string style = (string)one.Attribute("style");
            if (style != null)
                foreach (string part in style.Split(';'))
                    if (part.Split(':', 2) is { Length: 2 } two && two[0].Trim() == name) return two[1].Trim();
            return (string)one.Attribute(name);
        }

        private static float Number(string text, float otherwise)
        {
            if (text == null) return otherwise;
            float by = text.EndsWith("%") ? 0.01f : 1f;
            return float.TryParse(text.TrimEnd('%', 'p', 'x'), NumberStyles.Float, CultureInfo.InvariantCulture, out float number) ? number * by : otherwise;
        }

        private static string Text(float number) { return number.ToString("0.###", CultureInfo.InvariantCulture); }

        private static float[] Numbers(string text) { return Steps.Matches(text ?? "").Select(m => Number(m.Value, 0f)).ToArray(); }

        private static Transform2D Moved(string text)
        {
            Transform2D all = Transform2D.Identity;
            foreach (Match one in Moves.Matches(text ?? ""))
            {
                float[] n = Numbers(one.Groups[2].Value);
                float N(int i, float otherwise = 0f) { return i < n.Length ? n[i] : otherwise; }
                Vector2 around = new Vector2(N(1), N(2));
                all *= one.Groups[1].Value switch
                {
                    "translate" => new Transform2D(0f, new Vector2(N(0), N(1))),
                    "scale" => new Transform2D(new Vector2(N(0, 1f), 0f), new Vector2(0f, N(1, N(0, 1f))), Vector2.Zero),
                    "rotate" => new Transform2D(0f, around) * new Transform2D(Mathf.DegToRad(N(0)), Vector2.Zero) * new Transform2D(0f, -around),
                    "matrix" => new Transform2D(new Vector2(N(0, 1f), N(1)), new Vector2(N(2), N(3, 1f)), new Vector2(N(4), N(5))),
                    _ => Transform2D.Identity,
                };
            }
            return all;
        }

        /// <summary>The shorter side of a shape, about: of a curve the points count that hold it.</summary>
        private static float Size(XElement one, string kind)
        {
            float Its(string name) { return Number((string)one.Attribute(name), 0f); }
            if (kind == "circle") return 2f * Its("r");
            if (kind == "ellipse") return 2f * Mathf.Min(Its("rx"), Its("ry"));
            if (kind == "rect") return Mathf.Min(Its("width"), Its("height"));
            Vector2 at = Vector2.Zero, least = Vector2.Inf, most = -Vector2.Inf, begun = Vector2.Zero;
            void Now(Vector2 place) { at = place; least = least.Min(place); most = most.Max(place); }
            if (kind != "path")
            {
                float[] n = Numbers((string)one.Attribute("points"));
                for (int i = 1; i < n.Length; i += 2) Now(new Vector2(n[i - 1], n[i]));
            }
            else
            {
                string[] steps = Steps.Matches((string)one.Attribute("d") ?? "").Select(m => m.Value).ToArray();
                char what = 'M';
                for (int i = 0; i < steps.Length;)
                {
                    if (char.IsLetter(steps[i][0])) what = steps[i++][0];
                    char upper = char.ToUpperInvariant(what);
                    if (upper == 'Z') { at = begun; continue; }
                    int takes = upper switch { 'H' => 1, 'V' => 1, 'S' => 4, 'Q' => 4, 'C' => 6, 'A' => 7, _ => 2 };
                    if (i + takes > steps.Length) break;
                    float[] n = steps.Skip(i).Take(takes).Select(text => Number(text, 0f)).ToArray();
                    i += takes;
                    Vector2 from = char.IsLower(what) ? at : Vector2.Zero;
                    if (upper == 'H') Now(new Vector2(from.X + n[0], at.Y));
                    else if (upper == 'V') Now(new Vector2(at.X, from.Y + n[0]));
                    else if (upper == 'A') Now(from + new Vector2(n[5], n[6]));
                    else for (int k = 0; k < takes; k += 2) Now(from + new Vector2(n[k], n[k + 1]));
                    if (upper == 'M') { begun = at; what = what == 'm' ? 'l' : 'L'; }
                }
            }
            Vector2 size = most - least;
            return float.IsFinite(size.X + size.Y) ? Mathf.Min(size.X, size.Y) : 1f;
        }
    }
}
