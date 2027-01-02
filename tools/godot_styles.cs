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
// One with "timed" makes no picture: its view runs at that width, and nothing waits for the screen. tools/speed.py reads what comes of it: first "@ times <how many
// of these there are>", then "@ begins <the number of this program>" before the second that counts, and behind it "@ timed <how quickly it ran, as JSON>". That is
// only where a graphics card draws: the processor says nothing about one, and passes these over. STUDIO_CARD=<name> pretends a card, for the studio's own tests.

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
        private const int Stays = 200; // milliseconds: whoever listens looks every tenth of a second, and what this program has worked can be seen only while it is there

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
                await ToSignal(this, SceneTree.SignalName.ProcessFrame); // so the first of them begins in the same moment of a turn as the others
                _words = Its("StudioWords.gd");
                using JsonDocument jobs = JsonDocument.Parse(File.ReadAllText(file));
                if (_card != "") GD.Print("@ times " + jobs.RootElement.EnumerateArray().Count(IsTimed));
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
            if (IsTimed(job)) await Times(view, to);
            else
            {
                await Turn(view, Frames);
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
            if (IsTimed(job)) { await Times(_scene, job.GetProperty("to").GetString()); return; }
            await Turn(_scene, _scene.FindWorld3D().Environment is { } air && (air.SdfgiEnabled || air.VolumetricFogEnabled || air.SsrEnabled || air.SsilEnabled) ? Grows : Frames);
            using Image image = _scene.GetTexture().GetImage();
            Save(image, wide, job.GetProperty("most").GetInt32(), job.GetProperty("to").GetString());
        }

        /// <summary>So many turns of Godot's loop, and in each of them it draws this view once. The loop draws nothing by itself while the window lies behind others on a Mac,
        /// and there is always a browser: that is where the person waits for these pictures.</summary>
        private async Task Turn(SubViewport view, int many = 1)
        {
            for (; many > 0; many--)
            {
                await ToSignal(this, SceneTree.SignalName.ProcessFrame);
                bool seen = DisplayServer.WindowCanDraw();
                view.RenderTargetUpdateMode = seen ? SubViewport.UpdateMode.Always : SubViewport.UpdateMode.Once; // once: now and then the loop draws even then
                if (!seen) RenderingServer.ForceDraw(false, 1.0 / 60.0);
            }
        }

        private static bool IsTimed(JsonElement job) { return job.TryGetProperty("timed", out _); }

        /// <summary>How many pictures a second this view shows here, by the clock: so with all that the processor and the card have to do for one. That is a second, and it begins
        /// when the view runs as quickly as it will (godot_settled.gd). tools/godot_picture.gd does the same in a game itself.</summary>
        private async Task Times(SubViewport view, string to)
        {
            RefCounted settled = Its("StudioSettled.gd");
            Stopwatch clock = Stopwatch.StartNew();
            do await Turn(view); while (!settled.Call("drawn", Time.GetTicksUsec()).AsBool());
            double after = clock.Elapsed.TotalSeconds;
            GD.Print("@ begins " + OS.GetProcessId());
            int drawn = 0;
            for (clock.Restart(); clock.Elapsed.TotalSeconds < 1.0; drawn++) await Turn(view);
            GD.Print("@ timed " + JsonSerializer.Serialize(new Dictionary<string, object>
            {
                ["to"] = to, ["fps"] = Math.Round(drawn / clock.Elapsed.TotalSeconds, 1), ["settled"] = Math.Round(after, 1),
                ["window"] = new[] { view.Size.X, view.Size.Y }, ["card"] = _card, ["computer"] = OS.GetProcessorName(),
            }));
            OS.DelayMsec(Stays);
        }

        /// <summary>What a file of the studio's own does that lies beside this one.</summary>
        private static RefCounted Its(string file) { return (RefCounted)ResourceLoader.Load<GDScript>("res://Assets/Game/" + file).New(); }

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
