// The style of the whole game: pixel art, comic, watercolour ... The person has chosen it before anything was built, out of pictures of their own idea, and
// Assets/STYLE.txt says which one it is. Only their click writes that file (tools/styles.py). Without it the game is drawn as the kit does it by itself.
// Nobody who builds a view has to think of it: paint the world with the kit's calls, and everything in it takes the style, in two dimensions and in three.
//
// A style is a class of its own, in a file of its own, and says only what is different in it:
//   Pass      a shader over the finished picture, before the words come: Screen is its head
//   Light     how painted things in three dimensions take the light: tone, facing and reach, as they stand in Plain
//   Falls     the same for each point of the window, for who draws light with dots or strokes
//   Dress     once, in three dimensions: the sun, the air, space.Lines(ink, 1.6f) around things (Lines.cs)
//   Cut       a drawing of Assets/Art, before Godot draws it
//   Shadow    what each drawing throws on what lies behind it, in two dimensions: a colour, or nothing
//   Line      a dark line around each thing in two dimensions, one point wide (Point): a colour, or nothing
//   Outline   the same for ink: so many units wide at most, of this Ink, made once and one for all parts of a figure (Rim.cs)
//   Each      in every frame: numbers that the pass needs. Its is the view that it lies over, and Drift how far the world has moved there
//   Point     pixels of the window in whose steps painted things stand and move, or 0 for none; Stepped: letters and boards have hard edges, too
//   Deep      the pass for a view with three dimensions, where it is another one
//   Folded    shapes are made of few triangles, and each of them is flat and has one colour

using System;
using System.Collections.Generic;
using System.IO;
using Godot;

namespace Game.Runtime
{
    public class Style
    {
        private static readonly Dictionary<string, Func<Style>> All = new Dictionary<string, Func<Style>>
        {
            ["pixel"] = () => new PixelStyle(), ["comic"] = () => new ComicStyle(), ["water"] = () => new WaterStyle(), ["wood"] = () => new WoodStyle(),
            ["paper"] = () => new PaperStyle(),
            ["facets"] = () => new FacetsStyle(), ["neon"] = () => new NeonStyle(),
            ["real"] = () => new RealStyle(), ["model"] = () => new ModelStyle(),
        };

        /// <summary>What Assets/STYLE.txt says: in its first line which style, and below it "name: value".</summary>
        private static readonly Dictionary<string, string> Said = new Dictionary<string, string>();

        /// <summary>The style of this game. STUDIO_STYLE shows it in another one, for the studio's pictures: what the file says, with ; for a new line.</summary>
        public static Style Now { get; private set; } = Chosen();

        /// <summary>The code of a canvas_item shader that is laid over the finished picture, or "".</summary>
        internal virtual string Pass { get { return ""; } }

        /// <summary>The pass over a view in three dimensions: the same, if the style does not say otherwise.</summary>
        internal virtual string Deep { get { return Pass; } }

        /// <summary>Every triangle is flat and has one colour, and shapes are made of few.</summary>
        internal virtual bool Folded { get { return false; } }

        /// <summary>How painted things take the light, in the language of Godot's shaders.</summary>
        internal virtual string Light { get { return Plain; } }

        /// <summary>Is everything made of something: stone, wood, glass ... (Surfaces.cs)?</summary>
        internal virtual bool Real { get { return false; } }
        internal virtual bool Small { get { return false; } } // and is it all a model on a table?

        /// <summary>How much of one lamp, or of the sun, comes here: d says how a surface is turned to it, ATTENUATION how near it is and what stands before it.</summary>
        internal virtual string Falls { get { return "reach(d * ATTENUATION)"; } }

        internal virtual string Cut(string svg) { return svg; }
        internal virtual Color Shadow { get { return Colors.Transparent; } }
        internal virtual Color Line { get { return Colors.Transparent; } }
        internal virtual float Outline { get { return 0f; } }
        internal virtual Color Ink { get { return Colors.Black; } }

        internal Stage Its;
        private Vector2 _turned, _was;

        /// <summary>How far the world has moved on the picture, in its units. What a pass paints goes along with it, else it swims as soon as the camera moves.</summary>
        internal Vector2 Drift()
        {
            if (Its?.Art == null) return Vector2.Zero;
            Vector2 window = Its.GetViewportRect().Size;
            if (Its.GetViewport().GetCamera3D() is Camera3D camera)
            {
                Vector3 turn = camera.GlobalRotation;
                Vector2 now = new Vector2(turn.Y, turn.X);
                _turned += new Vector2(Mathf.Wrap(now.X - _was.X, -Mathf.Pi, Mathf.Pi), now.Y - _was.Y) * (Stage.H / Mathf.DegToRad(camera.Fov));
                _was = now;
            }
            return Its.Art.Stage.Origin / Mathf.Max(0.001f, Mathf.Min(window.X / Stage.W, window.Y / Stage.H)) + _turned;
        }

        internal virtual void Dress(Space space) { }
        internal virtual void Each(ShaderMaterial pass, int tick) { }
        internal virtual float Point(Vector2 window) { return 0f; }
        internal virtual bool Stepped { get { return false; } }

        /// <summary>tone: how light becomes dark, from 0 to 1. facing: which way a surface looks, in the world. reach: how much of a lamp or of the sun is there.</summary>
        protected const string Plain = @"
float tone(float t) { return t; }
vec3 facing(vec3 way, vec3 seen, mat4 back) { return way; }
float reach(float much) { return much; }
";

        /// <summary>The head of a pass. unit: pixels of the window for one of the picture of 960 x 540. now: the ticks of the view in seconds.
        /// look: how far the camera of a flat world has moved, in units of the picture. What adds it to its place lies on the world and not on the window.
        /// level_: which of the smaller copies of the picture is so soft, in units. Forward+ blurs each of them more than twice as far as the older renderer
        /// does (measured at a hard edge), so a pass that counts them itself draws other lines on an old graphics card than on a new one.</summary>
        protected const string Screen = @"shader_type canvas_item; render_mode unshaded;
uniform sampler2D screen : hint_screen_texture, repeat_disable, filter_linear; uniform float unit = 2.0; uniform float now = 0.0; uniform vec2 look = vec2(0.0);
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
const float spread_ = 1.3;
#else
const float spread_ = 0.26;
#endif
float level_(float wide) { return 0.5 * log2(1.0 + spread_ * wide * wide * unit * unit); }
float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
float chance(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float bumps(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(chance(i), chance(i + vec2(1.0, 0.0)), f.x), mix(chance(i + vec2(0.0, 1.0)), chance(i + vec2(1.0, 1.0)), f.x), f.y); }
float cloud(vec2 p) { return bumps(p) * 0.5 + bumps(p * 2.03 + 7.0) * 0.25 + bumps(p * 4.1 + 3.0) * 0.15 + bumps(p * 8.3 + 1.0) * 0.1; }
";

        /// <summary>A line of Assets/STYLE.txt, or what stands behind it here.</summary>
        protected static string Say(string name, string otherwise) { return Said.TryGetValue(name, out string value) ? value : otherwise; }

        /// <summary>Another style while the program runs, as a STYLE.txt says it: one start of Godot makes the studio's pictures of all styles (tools/styles.py).</summary>
        internal static void Wear(string text) { Now = Read(text, ""); }

        private static Style Chosen()
        {
            using Stream file = typeof(Style).Assembly.GetManifestResourceStream("Text/STYLE");
            using TextReader reader = file == null ? new StringReader("") : new StreamReader(file);
            return Read(reader.ReadToEnd(), OS.GetEnvironment("STUDIO_STYLE").Replace(';', '\n'));
        }

        /// <summary>shown: says it once more, and counts where it says something else.</summary>
        private static Style Read(string text, string shown)
        {
            string name = "";
            Said.Clear();
            foreach (string one in new[] { text, shown })
            {
                if (one.Trim() == "") continue;
                string[] lines = one.Split('\n');
                name = lines[0].Trim();
                foreach (string line in lines) if (line.IndexOf(':') > 0) Said[line.Substring(0, line.IndexOf(':')).Trim()] = line.Substring(line.IndexOf(':') + 1).Trim();
            }
            return All.TryGetValue(name, out Func<Style> made) ? made() : new Style();
        }
    }

    /// <summary>The pass of the style, over everything that was drawn before it, in a window of any shape.</summary>
    internal sealed partial class Over : Node2D
    {
        private static readonly StringName UnitName = "unit", NowName = "now", LookName = "look";
        public string Pass;
        private ShaderMaterial _pass;

        public override void _Ready()
        {
            _pass = new ShaderMaterial { Shader = new Shader { Code = Pass } };
            Material = _pass;
        }

        public override void _Process(double delta) { QueueRedraw(); }

        public override void _Draw()
        {
            Vector2 window = GetViewportRect().Size;
            int tick = (GetParent() as Stage)?.Tick ?? 0;
            _pass.SetShaderParameter(UnitName, Mathf.Max(0.001f, Mathf.Min(window.X / Stage.W, window.Y / Stage.H)) * GetViewportTransform().Scale.X);
            _pass.SetShaderParameter(NowName, tick / 60f);
            _pass.SetShaderParameter(LookName, (GetParent() as Stage)?.CameraWent ?? Vector2.Zero);
            Style.Now.Its = GetParent() as Stage;
            Style.Now.Each(_pass, tick);
            DrawRect(new Rect2(Vector2.Zero, window), Colors.White);
        }
    }
}
