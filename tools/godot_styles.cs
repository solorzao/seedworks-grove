// Pictures of a game that does not exist yet, in several styles: `python tools/styles.py show` lays this file into a project with the template's kit.
//
// Controls: C7 (what an agent has made is looked at). Principle: P5: the code that draws a game draws these, so they promise nothing else.
// It is in no game, and in no finished program.
//
//   godot --path <project> --fixed-fps 60 --script res://Assets/Game/StudioStyles.cs -- --jobs=<file.json>
//
// The file is a list of pictures to make: {"style": what a STYLE.txt says, "svg": the drawing without its words, "said": its words alone, "words": what
// Godot has to write into them (tools/letters.py), "box": the part of it that is seen, "evening": true or false, "lamps": [[x, y, how far]], "wide": points of the
// finished picture, "most": bytes, "to": the file}. With "view" in place of a drawing it is the class Scene that was laid beside this one, in three
// dimensions: it is built once, and looks at View to see which camera is asked for. With "sheet": rows of files that are laid beside each other.
// It says "@ made <file>" of each, and "@ cannot <file>" of one that Godot cannot read.
//
// One with "timed": <seconds> makes no picture: its view runs for a second in a window of that width, and nothing waits for the screen. It may take so many seconds
// until the card is ready for it. tools/speed.py reads what comes of it: first "@ times <the seconds of all of these>", then "@ begins" before each second that may
// be the one that counts, and after it "@ timed <how quickly it ran, as JSON>". That is only where a graphics card draws: the processor says nothing about one, and
// passes these over. STUDIO_CARD=<name> pretends a card, for the studio's own tests.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Godot;

namespace Game.Runtime
{
    public sealed partial class StudioStyles : SceneTree
    {
        private const int Frames = 3, Settles = 40, Grows = 16; // for a picture; the ticks until all in a scene stands still; and frames for a light that gets right in many
        private const int Few = 4; // frames at least that say how quickly a view runs, else nobody can tell whether the card is ready for it
        private const double Warms = 0.4, Counts = 1.0, Rests = 0.15; // seconds of a view that is timed: until it is at home in its new size, those that count, and until whoever listens has looked at the clock

        /// <summary>Which view of a scene is asked for: whole, evening or near.</summary>
        public static string View { get; private set; } = "whole";

        private RefCounted _words;
        private int _finer; // a picture is drawn so many times larger than it is shown, but not where the processor draws
        private string _card = ""; // the graphics card that draws, or nothing
        private SubViewport _scene;

        public override void _Initialize() { _ = Go(); }

        private async Task Go()
        {
            int code = 1;
            try
            {
                string file = Array.Find(OS.GetCmdlineUserArgs(), one => one.StartsWith("--jobs=")).Substring(7);
                RenderingServer.SetDefaultClearColor(Colors.Black);
                string card = RenderingServer.GetVideoAdapterName();
                bool draws = Pulse.IsCard(card, RenderingServer.GetVideoAdapterType() == RenderingDevice.DeviceType.Cpu); // Windows calls its own program a card
                _finer = draws ? 2 : 1;
                _card = OS.GetEnvironment("STUDIO_CARD");
                if (_card == "" && draws) _card = card;
                RenderingServer.ViewportSetActive(Root.GetViewportRid(), false);
                _words = (RefCounted)ResourceLoader.Load<GDScript>("res://Assets/Game/StudioWords.gd").New();
                using JsonDocument jobs = JsonDocument.Parse(File.ReadAllText(file));
                if (_card != "") GD.Print("@ times " + jobs.RootElement.EnumerateArray().Sum(job => Longest(job)));
                foreach (JsonElement job in jobs.RootElement.EnumerateArray())
                {
                    if (IsTimed(job) && _card == "") continue;
                    if (job.TryGetProperty("sheet", out JsonElement rows)) Sheet(rows, job.GetProperty("wide").GetInt32(), job.GetProperty("to").GetString());
                    else if (job.TryGetProperty("view", out JsonElement view)) await Look(job, view.GetString());
                    else await Make(job);
                }
                code = 0;
            }
            catch (Exception e) { GD.PushError("styles: " + e); }
            Quit(code);
        }

        private async Task Make(JsonElement job)
        {
            string to = job.GetProperty("to").GetString();
            int wide = job.GetProperty("wide").GetInt32() * (IsTimed(job) ? 1 : _finer);
            Style.Wear(job.GetProperty("style").GetString());
            SimRunner runner = new SimRunner();
            Stage stage = Drawing(job, wide / Stage.W, runner);
            if (stage == null) { GD.Print("@ cannot " + to); runner.Free(); return; }
            stage.Runner = runner;
            SubViewport view = new SubViewport { Size = new Vector2I(wide, wide * 9 / 16), OwnWorld3D = true, RenderTargetUpdateMode = SubViewport.UpdateMode.Always };
            Root.AddChild(runner);
            view.AddChild(stage);
            Root.AddChild(view);
            if (IsTimed(job)) await Times(view, to, Longest(job));
            else
            {
                await Drawn(Frames);
                using Image image = view.GetTexture().GetImage();
                Save(image, wide / _finer, job.GetProperty("most").GetInt32(), to);
            }
            view.QueueFree();
            runner.QueueFree();
        }

        /// <summary>One view of the scene. All of them, and all pictures of one start, are in one style: what three dimensions are painted with is made only once.</summary>
        private async Task Look(JsonElement job, string view)
        {
            int wide = job.GetProperty("wide").GetInt32();
            if (_finer == 1) wide = Math.Min(wide, 960); // where the processor draws, a view of a scene takes a minute and more
            Vector2I size = new Vector2I(wide, wide * 9 / 16) * (IsTimed(job) ? 1 : _finer);
            View = view;
            if (_scene == null)
            {
                Style.Wear(job.GetProperty("style").GetString());
                SimRunner runner = new SimRunner();
                Stage stage = (Stage)Activator.CreateInstance(Type.GetType("Game.Runtime.Scene", true));
                stage.Runner = runner;
                _scene = new SubViewport { Size = size, OwnWorld3D = true };
                Root.AddChild(runner);
                _scene.AddChild(stage);
                Root.AddChild(_scene);
            }
            _scene.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
            if (_scene.Size != size) _scene.Size = size;
            for (int i = 0; i < Settles; i++) await ToSignal(this, SceneTree.SignalName.ProcessFrame);
            _scene.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
            if (IsTimed(job)) { await Times(_scene, job.GetProperty("to").GetString(), Longest(job)); return; }
            await Drawn(_scene.FindWorld3D().Environment is { } air && (air.SdfgiEnabled || air.VolumetricFogEnabled || air.SsrEnabled || air.SsilEnabled) ? Grows : Frames);
            using Image image = _scene.GetTexture().GetImage();
            Save(image, wide, job.GetProperty("most").GetInt32(), job.GetProperty("to").GetString());
        }

        private async Task Drawn(int frames)
        {
            for (int i = 0; i < frames; i++) await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        }

        private static int Longest(JsonElement job) { return job.TryGetProperty("timed", out JsonElement seconds) ? seconds.GetInt32() : 0; }

        private static bool IsTimed(JsonElement job) { return Longest(job) > 0; }

        /// <summary>How many pictures a second this view shows here: the time of whole frames by the clock, with everything that the processor and the card have to do for
        /// one. The first ones do not count, for with them the card makes ready what it needs for a look, and one can take as long as a hundred later ones. So a second
        /// counts when nothing was made ready in it and its frames stayed as quick as they were. Else the next one may, for as long as there is time. (tools/godot_picture.gd
        /// does the same in a game itself.)</summary>
        private async Task Times(SubViewport view, string to, int longest)
        {
            Stopwatch all = Stopwatch.StartNew();
            await Goes(Warms, 1, all, longest);
            bool ready;
            string said;
            do
            {
                double after = all.Elapsed.TotalSeconds;
                ulong made = Made();
                GD.Print("@ begins");
                TimeSpan worked = System.Environment.CpuUsage.TotalTime;
                List<double> took = await Goes(Counts, Few, all, longest);
                double share = Pulse.Percent((System.Environment.CpuUsage.TotalTime - worked).TotalSeconds, took.Sum(), System.Environment.ProcessorCount);
                ready = Made() == made && Even(took);
                said = JsonSerializer.Serialize(new Dictionary<string, object>
                {
                    ["to"] = to, ["fps"] = Math.Round(took.Count / took.Sum(), 1), ["frames"] = took.Count, ["ready"] = ready, ["after"] = Math.Round(after, 1),
                    ["cpu"] = Math.Round(share, 1), ["window"] = new[] { view.Size.X, view.Size.Y }, ["card"] = _card, ["computer"] = OS.GetProcessorName(),
                });
            }
            while (!ready && all.Elapsed.TotalSeconds + Counts < longest);
            GD.Print("@ timed " + said);
            await Goes(Rests, 1, all, longest);
        }

        /// <summary>Draws as many frames as fit into so many seconds, and `few` at least, but no more when `all` of it would take too long. Returns how long each took.</summary>
        private async Task<List<double>> Goes(double most, int few, Stopwatch all, double longest)
        {
            List<double> took = new List<double>();
            for (double sum = 0.0; ;)
            {
                long began = Stopwatch.GetTimestamp();
                await Drawn(1);
                took.Add(Stopwatch.GetElapsedTime(began).TotalSeconds);
                sum += took[^1];
                if (sum + sum / took.Count > most && took.Count >= few || all.Elapsed.TotalSeconds + took[^1] > longest) return took;
            }
        }

        /// <summary>Did these frames stay about as quick as they were? One half of them says it of the other.</summary>
        private static bool Even(List<double> took)
        {
            double first = took.Take(took.Count / 2).Sum(), last = took.Skip((took.Count + 1) / 2).Sum();
            return first > 0.0 && Math.Max(first, last) < 1.5 * Math.Min(first, last);
        }

        /// <summary>How many times something had to be made ready until now with which the card draws.</summary>
        private static ulong Made()
        {
            return new[] { RenderingServer.RenderingInfo.PipelineCompilationsCanvas, RenderingServer.RenderingInfo.PipelineCompilationsMesh, RenderingServer.RenderingInfo.PipelineCompilationsSurface,
                RenderingServer.RenderingInfo.PipelineCompilationsDraw, RenderingServer.RenderingInfo.PipelineCompilationsSpecialization }.Aggregate(0UL, (sum, one) => sum + RenderingServer.GetRenderingInfo(one));
        }

        private static void Sheet(JsonElement rows, int wide, string to)
        {
            const int Gap = 6;
            int high = wide * 9 / 16, across = 0, down = rows.GetArrayLength();
            foreach (JsonElement row in rows.EnumerateArray()) across = Math.Max(across, row.GetArrayLength());
            using Image sheet = Image.CreateEmpty(across * (wide + Gap) - Gap, down * (high + Gap) - Gap, false, Image.Format.Rgb8);
            sheet.Fill(Colors.Gray);
            for (int y = 0; y < down; y++)
                for (int x = 0; x < rows[y].GetArrayLength(); x++)
                {
                    using Image one = new Image();
                    if (!File.Exists(rows[y][x].GetString()) || one.Load(rows[y][x].GetString()) != Error.Ok) continue;
                    one.Convert(Image.Format.Rgb8);
                    float by = Mathf.Min(wide / (float)one.GetWidth(), high / (float)one.GetHeight()); // one of a window of another shape stands in the middle
                    one.Resize(Mathf.RoundToInt(one.GetWidth() * by), Mathf.RoundToInt(one.GetHeight() * by), Image.Interpolation.Lanczos);
                    sheet.BlitRect(one, new Rect2I(Vector2I.Zero, one.GetSize()), new Vector2I(x * (wide + Gap), y * (high + Gap)) + (new Vector2I(wide, high) - one.GetSize()) / 2);
                }
            File.WriteAllBytes(to, sheet.SavePngToBuffer());
            GD.Print("@ made " + to);
        }

        private static void Save(Image image, int wide, int most, string to)
        {
            image.Convert(Image.Format.Rgb8);
            byte[] bytes = null;
            for (; bytes == null || bytes.Length > most && wide > 320; wide = wide * 7 / 128 * 16) // one that is full of fine lines does not get light enough, and gets smaller
            {
                using Image shown = (Image)image.Duplicate();
                shown.Resize(wide, wide * 9 / 16, Image.Interpolation.Lanczos);
                bytes = null;
                for (float good = 0.92f; good > 0.3f && (bytes == null || bytes.Length > most); good -= 0.06f) bytes = shown.SaveWebpToBuffer(true, good);
            }
            File.WriteAllBytes(to + ".new", bytes);
            File.Move(to + ".new", to, true); // whoever looks at the old one sees all of it
            GD.Print("@ made " + to);
        }

        private Stage Drawing(JsonElement job, float sharp, SimRunner runner)
        {
            JsonElement box = job.GetProperty("box"), lamps = job.GetProperty("lamps");
            StudioDrawing made = new StudioDrawing();
            made.Seen = new Rect2(box[0].GetSingle(), box[1].GetSingle(), box[2].GetSingle(), box[2].GetSingle() * Stage.H / Stage.W);
            made.World = Drawn(Style.Now.Cut(job.GetProperty("svg").GetString()), sharp);
            if (made.World == null) { made.Free(); return null; }
            if (job.GetProperty("evening").GetBoolean()) made.Dark = Mathf.Clamp(1.4f * Bright(made.World) - 0.2f, 0.1f, 0.78f);
            string said = job.GetProperty("said").GetString();
            if (said != "") made.Said = Drawn(_words.Call("with_words", said, Json.ParseString(job.GetProperty("words").GetRawText())).AsString(), sharp);
            foreach (JsonElement lamp in lamps.EnumerateArray()) made.Lamps.Add(new Vector3(lamp[0].GetSingle(), lamp[1].GetSingle(), lamp[2].GetSingle()));
            return made;
        }

        /// <summary>How bright a drawing is, 0 to 1: one that is a night already gets only a little darker.</summary>
        private static float Bright(Texture2D drawing)
        {
            using Image small = drawing.GetImage();
            small.Resize(16, 9, Image.Interpolation.Trilinear);
            float all = 0f;
            for (int i = 0; i < 144; i++) all += small.GetPixel(i % 16, i / 16).Luminance;
            return all / 144f;
        }

        private static ImageTexture Drawn(string svg, float sharp)
        {
            using Image image = new Image();
            if (image.LoadSvgFromString(svg, sharp) != Error.Ok || image.IsEmpty()) return null;
            image.FixAlphaEdges();
            return ImageTexture.CreateFromImage(image);
        }
    }

    /// <summary>A drawing as a game of two dimensions shows it: its words on the page in front.</summary>
    internal sealed partial class StudioDrawing : Stage
    {
        private static readonly Color Dusk = new Color("3d4fa8"), Flame = new Color("ffc27a"), Core = new Color("fff0c0");

        public Texture2D World, Said;
        public Rect2 Seen;
        public float Dark;
        public readonly List<Vector3> Lamps = new List<Vector3>();

        protected override void Live() { }

        protected override void Paint()
        {
            if (Dark > 0f) Night(Dusk, Dark);
            Art.Place(Vector2.Zero);
            DrawTextureRect(World, new Rect2(0f, 0f, W, H), false);
            float near = W / Seen.Size.X;
            foreach (Vector3 lamp in Lamps)
            {
                Vector2 at = (new Vector2(lamp.X, lamp.Y) - Seen.Position) * near;
                Lamp(at, lamp.Z * near, Flame, 1f, 0f);
                Art.Glow(at, lamp.Z * near * 0.2f, Core); // a window that is dark by day shines now
            }
        }

        protected override void Write()
        {
            if (Said == null) return;
            Words.Screen.Place(Vector2.Zero);
            DrawTextureRect(Said, new Rect2(0f, 0f, W, H), false);
        }
    }
}
