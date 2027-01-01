"""What a sketch begins with: templates/sketch, which is laid over the copy of a new game. And the kit that every game has, on which it stands.

The first class only reads. The second lets .NET play the rules and listens to the sounds as numbers, without Godot. The last one
plays the small game in the real Godot, with keys and clicks as a person gives them. Each is left out where its program is not there.
"""
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run

GAME, SKETCH = REPO / "templates" / "godot-game", REPO / "templates" / "sketch"
AWAY = [line for line in (SKETCH / "AWAY.txt").read_text(encoding="utf-8").splitlines() if line]
ALSO = ["-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false"]


def lay(to):
    """The template as a sketch begins with it."""
    away = {GAME / name for name in AWAY}
    shutil.copytree(GAME, to, ignore=lambda folder, names: {n for n in names if Path(folder) / n in away} | set(godot_run.LEFT_OUT(folder, names)))
    shutil.copytree(SKETCH / "Assets", to / "Assets", dirs_exist_ok=True)
    return to


class LaidTests(unittest.TestCase):
    def test_what_goes_away_is_in_the_template_and_nothing_names_it_afterwards(self):
        for name in AWAY:
            self.assertTrue((GAME / name).exists(), name)
            self.assertFalse(Path(name).is_absolute() or ".." in name or "\\" in name, name)
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        made = lay(folder / "game")
        left = [path.relative_to(made).as_posix() for path in made.rglob("*.cs") if "SimTests" not in path.parts and "Pong" in path.name + re.sub(
            r"//.*", "", path.read_text(encoding="utf-8"))]
        self.assertEqual(left, [])
        godot_run._with_tape(made)  # a recorded game can be shown in it, else it raises

    def test_godots_own_files_are_not_in_it(self):
        self.assertEqual([path.name for path in SKETCH.rglob("*") if path.is_file() and path.suffix not in (".cs", ".svg", ".txt")], [])

    def test_what_starts_the_game_is_that_of_the_template(self):
        """The rest of it is laid over as it is. When somebody changes the template's, this says that the sketch's has to follow."""
        self.assertEqual((SKETCH / "Assets/Game/Boot.cs").read_text(encoding="utf-8"),
                         (GAME / "Assets/Game/Boot.cs").read_text(encoding="utf-8").replace("PongView", "SketchView"))
        for name in ("InputSource.cs", "SimRunner.cs", "Frame.cs"):
            self.assertFalse((SKETCH / "Assets/Game" / name).exists(), name + " is one file for the sketch and the real game")

    def test_the_rules_keep_to_whole_numbers(self):
        for name in ("Sketch.cs", "StandIn.cs"):
            text = re.sub(r"//.*", "", (SKETCH / "Assets/Sim" / name).read_text(encoding="utf-8"))
            self.assertNotRegex(text, r"\b(float|double|decimal|Random|DateTime|Stopwatch|Godot)\b", name)
        self.assertLess(len((SKETCH / "Assets/Sim/Sketch.cs").read_text(encoding="utf-8").splitlines()), 80)

    def test_chance_is_at_hand_and_the_stand_in_begins_the_round_by_itself(self):
        """Who wrote the tower of pancakes had sixty rounds that never began: without HERE nobody pressed the first key."""
        self.assertIn("private void Play(int x, int y, Rng rng)", (SKETCH / "Assets/Sim/Sketch.cs").read_text(encoding="utf-8"))
        before = (SKETCH / "Assets/Sim/StandIn.cs").read_text(encoding="utf-8").partition("// HERE")[0]
        self.assertIn("if (g.Phase == Phase.Waiting) { doing.Add(new Command(1, ", before)

    def test_the_page_at_the_head_of_the_stage_names_every_helper_and_the_view_names_the_page(self):
        stage = (GAME / "Assets/Game/Kit/Stage.cs").read_text(encoding="utf-8")
        page = stage[:stage.index("using ")]
        self.assertIn("Kit/Stage.cs", (SKETCH / "Assets/Game/SketchView.cs").read_text(encoding="utf-8").partition("using ")[0])
        for file in sorted((GAME / "Assets/Game/Kit").glob("*.cs")):
            text = file.read_text(encoding="utf-8").split("class Backdrop")[0]  # that one is only for Space
            for name in re.findall(r"^        (?:public|protected) (?:static )?(?!override|abstract|readonly|const)[\w.\[\]]+\??(?:\[\])? (\w+)\(", text, re.M):
                with self.subTest(file.name + " " + name):
                    if (file.name, name) not in {("Dots.cs", "Step"), ("Sounds.cs", "Step"), ("Sounds.cs", "Heard"), ("Waves.cs", "Bytes"), ("Tune.cs", "Wave"), ("Dots.cs", "Draw"), ("Dots.cs", "Clear"), ("Words.cs", "Rounded"), ("Words.cs", "Wide"), ("Waves.cs", "Once")}:
                        self.assertRegex(page, rf"\b{name}\(")
        self.assertLess(len(page.splitlines()), 50)

    def test_the_kit_is_there_once_and_the_sketch_has_none_of_its_own(self):
        self.assertEqual(list(SKETCH.glob("Assets/Game/Kit/*")), [])
        self.assertEqual({path.stem for path in (GAME / "Assets/Game/Kit").glob("*.cs")},
                         {"Dots", "Ease", "Light", "Sounds", "Space", "Stage", "Tune", "Waves", "Weather", "Words"})

    def test_the_words_lie_above_the_scene_in_three_dimensions(self):
        """Godot draws the scene after the first layer whose number is at least this one. With -5 and no layer -5 the words were behind it."""
        space = (GAME / "Assets/Game/Kit/Space.cs").read_text(encoding="utf-8")
        for words in ("private const int Behind = -10;", "BackgroundCanvasMaxLayer = Behind,", "new CanvasLayer { Layer = Behind }"):
            self.assertIn(words, space)

    def test_the_hills_reach_to_every_edge_of_a_window_of_any_shape(self):
        """In a window of 400 by 900 the sky came again below them, and in one of 3000 by 700 they were cut off on both sides."""
        hills, view = (SKETCH / "Assets/Art/hills.svg").read_text(encoding="utf-8"), (SKETCH / "Assets/Game/SketchView.cs").read_text(encoding="utf-8")
        left, top, wide, high = map(int, re.search('viewBox="([^"]+)"', hills)[1].split())
        self.assertIn(f"{{ {2 * left + 1}f, {2 * (left + wide) - 1}f }}) Art.Draw(\"hills\", new Vector2(side, 0f), 0f, new Vector2(-1f, 1f))", view)
        self.assertRegex(view, rf'DrawRect\(.*\b{top + high - 10}f.*"{re.findall("stop-color=.#(.{6})", hills)[-1]}"')

    def test_nothing_in_the_panel_at_the_end_is_wider_than_the_panel(self):
        words = (GAME / "Assets/Game/Kit/Words.cs").read_text(encoding="utf-8")
        panel = words[words.index("public void End("):words.index("public void Rounded(")]
        self.assertEqual(re.findall(r"Say\((\w+), x, [^,]+, \d", panel), [], "a size of its own, whatever stands there")
        self.assertEqual(len(re.findall(r"= Fits\(", panel)), 5)

    def test_its_pictures_have_nothing_that_godot_leaves_out(self):
        for path in (SKETCH / "Assets/Art").glob("*.svg"):
            svg = ET.fromstring(path.read_text(encoding="utf-8"))
            self.assertEqual({part.tag.rpartition("}")[2] for part in svg.iter()} & {"text", "filter", "image", "style", "script"}, set(), path.name)
            self.assertEqual((len(svg.get("viewBox").split()), svg.get("width")), (4, None), path.name)


PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup>
</Project>
"""
PROGRAM = """using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Game.Runtime;
using Game.Sim;

static class Program
{
    static void Main()
    {
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        for (int hand = 0; hand < 3; hand++)
            for (int seed = 1; seed <= 20; seed++)
            {
                World world = GameFactory.CreateWorld(seed), again = GameFactory.CreateWorld(seed);
                Rng chance = new Rng(seed);
                int end = -1, points = 0; bool won = false;
                while (world.Tick < 5000 && (end < 0 || StandIn.Over(world.Sim)))
                {
                    List<Command> doing = new List<Command>();
                    StandIn.Play(world.Sim, world.Tick, hand, chance, doing);
                    world.Step(doing); again.Step(doing);
                    if (end < 0 && StandIn.Over(world.Sim)) { end = world.Tick; won = StandIn.Won(world.Sim); points = StandIn.Points(world.Sim); }
                }
                Console.WriteLine($"round {hand} {end} {won} {points} {!StandIn.Over(world.Sim)} {world.StateHash() == again.StateHash()}");
            }
        Say("once", Waves.Tone(330, 520)); Say("once", Waves.Chime()); Say("once", Waves.Knock()); Say("once", Waves.Knock(70, 0.3f));
        Say("once", Waves.Noise()); Say("once", Waves.Noise(2.4f, 0.02f)); Say("once", Waves.Noise(0.2f, 0.8f)); Say("once", Waves.Tune(0.14f, 523, 659, 784));
        Say("once", Waves.Whoosh()); Say("once", Waves.Splash()); Say("once", Waves.Step()); Say("once", Waves.Sparkle());
        Say("loop", Waves.Heart()); Say("loop", Waves.Heart(133)); Say("loop", Waves.Crickets()); Say("loop", Waves.Birds());
        foreach (Mood mood in Enum.GetValues<Mood>()) for (int number = 1; number <= 30; number++) Tell(new Tune(mood, number), number);
        Console.WriteLine("same " + (new Tune(Mood.Sad, 4).ToString() == new Tune(Mood.Sad, 4).ToString() && new Tune(Mood.Sad, 4, 100, 2).ToString().Contains("D minor, 100 beats")));
        Say("loop", Waves.Rush()); Say("loop", Waves.Rush(900, 6000)); Say("loop", Waves.Rush(60, 420, 1.3f)); Say("loop", Waves.Hum()); Say("loop", Waves.Hum(113.7f, 7.3f));
    }

    // What can be known of a tune without hearing it: how long, its highest note, how many of its steps are small, how many leaps are larger than an octave,
    // how often two notes half a step apart are held against each other, whether its chords are soft ones, and how even it is from bar to bar
    static void Tell(Tune tune, int number)
    {
        List<Tune.Note> song = tune.Notes.Where(n => n.Voice == Tune.Voice.Song).OrderBy(n => n.At).ToList(), under = tune.Notes.Where(n => n.Voice == Tune.Voice.Chord).ToList();
        int small = 0, wide = 0, rubs = 0, harsh = 0;
        for (int i = 1; i < song.Count; i++) { int step = Math.Abs(song[i].Pitch - song[i - 1].Pitch); if (step <= 4) small++; if (step > 14) wide++; }
        bool Rubs(Tune.Note a, Tune.Note b) { int step = Math.Abs(a.Pitch - b.Pitch) % 12; return step == 1 || step == 11; }
        foreach (Tune.Note n in song) if (n.Long >= 1f) rubs += under.Count(c => c.At <= n.At && n.At < c.At + c.Long && Rubs(n, c));
        foreach (Tune.Note n in under) harsh += under.Count(c => c.At == n.At && (Rubs(n, c) || Math.Abs(n.Pitch - c.Pitch) % 12 == 6));
        float uneven = 0;
        if (number <= 2)
        {
            float[] wave = tune.Wave();
            int bar = wave.Length / 16;
            double[] loud = Enumerable.Range(0, 16).Select(b => 10 * Math.Log10(wave.Skip(b * bar).Take(bar).Average(v => (double)v * v))).ToArray();
            uneven = (float)(loud.Max() - loud.Min());
            Say("tune", wave); Say("tune", tune.Wave(true));
        }
        float rest = 0; // the longest that only the chords are heard, in beats
        for (int i = 1; i < song.Count; i++) rest = Math.Max(rest, song[i].At - song[i - 1].At - song[i - 1].Long);
        string notes = string.Join(",", song.Select(n => n.At + ":" + n.Pitch));
        Console.WriteLine($"song {tune.Mood} {tune.Seconds:0.0} {song.Max(n => n.Pitch)} {small / (song.Count - 1f):0.00} {wide} {rubs} {harsh} {uneven:0.0} {rest} {song.Count * 60 / tune.Seconds:0} {notes}");
    }

    static void Say(string kind, float[] w)
    {
        float step = 0;
        for (int i = 1; i < w.Length; i++) step = Math.Max(step, Math.Abs(w[i] - w[i - 1]));
        float end = w.Skip(w.Length - 20).Max(v => Math.Abs(v));
        Console.WriteLine($"{kind} {w.Length / (float)Waves.Rate:0.000} {w.Max(v => Math.Abs(v)):0.000} {Math.Abs(w[0]):0.0000} {end:0.0000} {step:0.0000} {Math.Abs(w[0] - w[^1]):0.0000}");
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class PlayedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        shutil.copytree(lay(cls.folder / "game") / "Assets/Sim", cls.folder / "try/Sim")
        for name in ("Waves.cs", "Tune.cs"):
            shutil.copyfile(GAME / "Assets/Game/Kit" / name, cls.folder / "try" / name)
        for name, text in (("Try.csproj", PROJECT), ("Program.cs", PROGRAM)):
            (cls.folder / "try" / name).write_text(text, encoding="utf-8")
        ran = godot_run.completed([shutil.which("dotnet"), "build", "Try.csproj", "-o", "out", *ALSO], cls.folder / "try", 300)
        if ran.returncode == 0:
            ran = godot_run.completed([shutil.which("dotnet"), "out/Try.dll"], cls.folder / "try", 60)
        if ran.returncode:
            raise AssertionError(ran.stdout + ran.stderr)
        cls.said = [line.split() for line in ran.stdout.splitlines()]

    def test_every_round_ends_another_one_begins_and_a_recorded_game_plays_again_the_same_way(self):
        rounds = [line[1:] for line in self.said if line[0] == "round"]
        self.assertEqual(len(rounds), 60)
        for hand, end, won, points, begun, same in rounds:
            self.assertTrue(int(end) > 0 and begun == "True" and same == "True", (hand, end, begun, same))

    def test_who_plays_better_gets_more_and_somebody_clumsy_wins_sometimes(self):
        def of(hand, what):
            return sorted(int(line[4]) if what == "points" else line[3] == "True" for line in self.said if line[:2] == ["round", str(hand)])
        middle = [of(hand, "points")[10] for hand in range(3)]
        self.assertTrue(middle[0] < middle[1] < middle[2], middle)
        self.assertTrue(0 < sum(of(0, "won")) < 20, of(0, "won"))
        self.assertEqual(sum(of(2, "won")), 20)

    def test_no_sound_is_louder_than_the_others_and_none_clicks(self):
        sounds = [(line[0], *map(float, line[1:])) for line in self.said if line[0] in ("once", "loop")]
        self.assertEqual(len(sounds), 21)
        for kind, seconds, loudest, first, end, step, seam in sounds:
            with self.subTest(kind=kind, seconds=seconds):
                self.assertTrue(0.1 < seconds <= 7)
                self.assertAlmostEqual(loudest, 0.8, 2)
                if kind == "once":
                    self.assertLess(max(first, end), 0.02)
                else:
                    self.assertLessEqual(seam, step, "from its end to its beginning it jumps further than ever in between")

    def test_a_tune_keeps_to_what_somebody_who_knows_music_would_do(self):
        songs = [line[1:] for line in self.said if line[0] == "song"]
        self.assertEqual((len(songs), len({song[-1] for song in songs})), (150, 150), "two of them are the same")
        for mood, seconds, highest, small, wide, rubs, harsh, uneven, rest, often, _ in songs:
            with self.subTest(mood):
                self.assertTrue(30 <= float(seconds) <= 60, seconds)
                self.assertLessEqual(int(highest), 86)  # 1175 Hz
                self.assertGreater(float(small), 0.6, "it leaps about")
                self.assertEqual((wide, rubs, harsh), ("0", "0", "0"))
                self.assertLess(float(uneven), 6)
                self.assertGreaterEqual(float(rest), 8, "the melody never rests for two bars, and after five minutes it gets on one's nerves")
                self.assertLess(float(often), 90, "so many notes of the melody in a minute")
        self.assertIn(["same", "True"], self.said)
        waves = [list(map(float, line[1:])) for line in self.said if line[0] == "tune"]
        self.assertEqual(len(waves), 20)
        for seconds, loudest, first, end, step, seam in waves:
            self.assertTrue(0.2 < loudest < 1, loudest)
            self.assertLessEqual(seam, step, "the loop has a seam")


KEYS = """using System;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Game.Runtime;
using Game.Sim;
using Godot;

public sealed partial class KeysTest : SceneTree
{
    private SimRunner _runner;
    public override void _Initialize() { Run(); }

    private async void Run()
    {
        try
        {
            Root.AddChild(GD.Load<PackedScene>("res://Assets/Scenes/Boot.tscn").Instantiate());
            await Frames(3);
            _runner = Root.FindChildren("*", "", true, false).OfType<SimRunner>().Single();
            Sketch game = (Sketch)_runner.World.Sim;
            Look("waits", game.Phase == Phase.Waiting && !Sent("x"));
            Mouse(new Vector2(0, 0)); await Frames(3);
            Vector2 window = Root.GetVisibleRect().Size;
            Mouse(window * 0.5f); await Frames(3);
            Look("the middle of the window is that of the picture", Sent("point_x", 480) && Sent("point_y", 270));
            Button(true); Button(false); await Frames(4); // shorter than a frame
            Look("a quick click counts once, and that it was let go", Times("click", 1) == 1 && Times("click", 0) == 1);
            Press(Key.Space, true); Press(Key.Space, false); await Frames(4);
            Look("so does a quick key", Times("act", 1) == 1 && Times("again", 1) == 1);
            foreach ((Key key, string action, int value) in new[] { (Key.Left, "x", -1), (Key.D, "x", 1), (Key.Up, "y", -1), (Key.S, "y", 1) })
            {
                int before = Times(action, value);
                Press(key, true); await Frames(4); Press(key, false); await Frames(2);
                Look("held " + key, Times(action, value) - before >= 3);
            }
            Look("the first key has begun the round", game.Phase == Phase.Playing);
            Press(Key.Right, true); await Frames(2); InputSource.IgnoreHeldKeys(); await Frames(2);
            int there = Times("x", 1); await Frames(4);
            Look("keys of a bug report are left out", Times("x", 1) == there);
            Press(Key.Right, false);
            while (game.Phase != Phase.Over && _runner.World.Tick < 2000) await Frames(1);
            await Frames(60);
            Look("the round is over", game.Phase == Phase.Over);

            AudioStreamPlayer[] voices = Root.FindChildren("*", "AudioStreamPlayer", true, false).OfType<AudioStreamPlayer>().ToArray();
            _runner.Paused = true; await Frames(2);
            Look("its sounds stand still with the game", voices.Any(voice => voice.StreamPaused));
            _runner.Paused = false; await Frames(2);
            Look("and go on with it", voices.All(voice => !voice.StreamPaused));
            Look("many sounds at once are no louder than one", AudioServer.GetBusEffectCount(0) == 1 && AudioServer.BusCount == 3 && AudioServer.GetBusEffect(0, 0) is AudioEffectHardLimiter);
            Sounds sounds = new Sounds(); Root.AddChild(sounds);
            float[] hum = Waves.Hum();
            for (int i = 0; i < 60; i++) { sounds.Loop(hum, 0.5f); sounds.Step(); }
            AudioStreamPlayer loop = (AudioStreamPlayer)sounds.GetChild(0);
            bool heard = loop.VolumeDb > -13f;
            for (int i = 0; i < 60; i++) sounds.Step();
            Look("a loop that nobody names any more goes silent", heard && loop.VolumeDb < -70f);
            sounds.Loop(hum, 0.5f); sounds.Step();
            Look("and begins again", loop.VolumeDb > -70f && sounds.GetChildCount() == 1);

            Space space = new Space(); Root.AddChild(space);
            space.Glide(Vector3.Zero, new Vector3(0f, 4f, 8f));
            Vector3 aside = new Vector3(5f, 0f, 0f);
            Root.Size = new Vector2I(960, 540); await Frames(3);
            Vector2 wide = space.On(aside);
            Root.Size = new Vector2I(400, 900); await Frames(3);
            Look("a narrow window shows as much of a scene from the left to the right", wide.X < 960f && space.On(aside).DistanceTo(wide) < 1f);
            space.Free(); sounds.Free();

            Evening evening = new Evening { Runner = _runner }; Root.AddChild(evening); await Frames(3);
            Vector2 near = evening.Near, far = evening.Away, moon = evening.Moon;
            Look("nothing of the night is there when nobody asks for it, and what the view has set for itself stays", evening.Material == evening.Own);
            Look("however late the first snow is drawn, its wind has blown from the beginning", evening.Ticks > 60 && Mathf.Abs(evening.Blown + 0.6 * evening.Ticks) < 0.01);
            evening.Dark = true; evening.Go(100f); await Frames(3);
            Look("what lies far away goes along with the camera by only its part", evening.Moon.DistanceTo(moon) < 0.01f
                && Mathf.Abs((evening.Away - far).X / (evening.Near - near).X - 0.3f) < 0.001f && evening.Near.X < near.X);
            Look("a lamp is lit, and the night has gone when nobody asks for it any more", evening.Material != evening.Own);
            Look("two lamps that are too strong make no dark spot where they meet", evening.Dimmest >= 0f);
            Look("Lamp and Bright leave the place where it is", evening.There == new Vector2(70f, 80f));
            evening.Dark = false; await Frames(3);
            Look("and the day is as it was", evening.Material == evening.Own);
            evening.Free();
            Press(Key.Enter, true); await Frames(2); Press(Key.Enter, false); await Frames(20);
            Look("and another one begins", game.Phase == Phase.Waiting);
            Settings.Load(OS.GetUserDataDir());
            Best.Take(7);
            Look("its best score is not that of the real game, which has the same folder", Best.Score == 7 && !System.IO.File.Exists(OS.GetUserDataDir() + "/best.txt"));
            Quit(0);
        }
        catch (Exception e) { GD.PrintErr("ERROR: " + e.Message); Quit(1); }
    }

    private sealed partial class Evening : Stage
    {
        public bool Dark;
        public Vector2 Near, Away, Moon, There;
        public readonly Material Own = new CanvasItemMaterial();
        public int Ticks { get { return Tick; } }
        public double Blown { get { return Of<double[]>(Weather, "_blown")[0]; } }
        public float Dimmest { get { return Of<float[]>(Of<Light>(this, "_light"), "_red").Min(); } } // of what is still dark: less than nothing turns round
        private static T Of<T>(object it, string name) { return (T)(it is Stage ? typeof(Stage) : it.GetType()).GetField(name, BindingFlags.NonPublic | BindingFlags.Instance).GetValue(it); }
        protected override void Begin() { Material = Own; }
        public void Go(float by) { Look.X += by; }
        protected override void Live() { }
        protected override void Paint()
        {
            if (Dark) { Night(Colors.DarkBlue); Art.Place(new Vector2(70f, 80f)); Lamp(new Vector2(500f, 300f), 200f, Colors.Orange, 1.5f); Art.Bright = true; Art.Bright = false; There = Art.There.Origin; }
            Art.Far(0f); Moon = Art.Stage.Origin;
            Art.Far(0.3f); Away = Art.Stage.Origin; Ground(x => 300f + 0.1f * x, Colors.White, Colors.Gray); Art.Row("hills", 0f); Art.Strew(new[] { "star", "dot" }, 7, 90f, x => 300f);
            if (Tick > 0) Weather.Snow();
            Weather.Rain(); Weather.Leaves(); Weather.Sparks(); Weather.Fireflies(); Weather.Mist(400f); Near = Art.Stage.Origin;
        }
        protected override void Write() { Words.Line("as bright as ever"); }
    }

    private async Task Frames(int many) { for (int i = 0; i < many; i++) await ToSignal(this, SceneTree.SignalName.ProcessFrame); }
    private int Times(string action, int value) { return _runner.Tape.Entries.Count(e => e.Command.Action == action && e.Command.Value == value); }
    private bool Sent(string action, int? value = null) { return _runner.Tape.Entries.Any(e => e.Command.Action == action && (value == null || e.Command.Value == value)); }
    private static void Look(string what, bool so) { if (!so) throw new Exception("not so: " + what); GD.Print("so: " + what); }
    private static void Press(Key key, bool down) { Input.ParseInputEvent(new InputEventKey { PhysicalKeycode = key, Keycode = key, Pressed = down }); }
    private static void Mouse(Vector2 at) { Input.ParseInputEvent(new InputEventMouseMotion { Position = at, GlobalPosition = at }); }
    private static void Button(bool down) { Input.ParseInputEvent(new InputEventMouseButton { ButtonIndex = MouseButton.Left, Pressed = down }); }
}
"""


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "there is no Godot here, or dotnet is not installed")
class InGodotTests(unittest.TestCase):
    def test_it_is_played_with_keys_and_mouse_from_the_first_round_to_the_second(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        game = lay(folder / "a game")
        (game / "Assets/Tests").mkdir()
        (game / "Assets/Tests/KeysTest.cs").write_text(KEYS, encoding="utf-8")
        self.assertIsNone(godot_run.prepare(GODOT, game, folder / "made"))
        ran = godot_run.windowless(GODOT, folder / "made", "--fixed-fps", "60", "--script", "res://Assets/Tests/KeysTest.cs", timeout=60,
                                   log=folder / "godot.log", also=godot_run._apart(folder / "home"))
        self.assertIsNone(godot_run.verdict(ran, "the game"), ran.out + ran.err)
        self.assertEqual(ran.out.count("\nso: "), KEYS.count("Look(\"") + 3, ran.out)  # one of them looks at four keys


if __name__ == "__main__":
    unittest.main()
