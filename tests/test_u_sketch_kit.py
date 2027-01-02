"""What a sketch begins with: templates/sketch, which is laid over the copy of a new game. And the kit that every game has, on which it stands.

The first class only reads. The second lets .NET play the rules and listens to the sounds as numbers, without Godot. The last one
plays the small game in the real Godot, with keys and clicks as a person gives them. Each is left out where its program is not there.
"""
import math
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


DEEP = ("Air.cs", "Bandstand.cs", "Beasts.cs", "Bodies.cs", "Brook.cs", "Clocks.cs", "Foliage.cs", "Folk.cs", "Furniture.cs", "Gauge.cs", "Ground.cs", "Hour.cs", "HouseView.cs", "Indoors.cs", "Lines.cs", "Lives.cs", "Rails.cs", "Ride.cs", "Shapes.cs", "Space.cs", "Surfaces.cs", "Town.cs", "Valley.cs", "Village.cs", "Walls.cs")  # the files of Kit that are for three dimensions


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

    def test_what_the_kit_sounds_like_is_made_only_when_somebody_uses_it(self):
        """The sounds of a train stood among the sounds of every game, and a game without a train heard that its own were much louder than most."""
        for file in sorted((GAME / "Assets/Game/Kit").glob("*.cs")):
            code = re.sub(r"//[^\n]*", "", file.read_text(encoding="utf-8"))
            self.assertEqual(re.findall(r"static readonly float\[\](?:\[\])? [^;]*\bWaves\.\w+\(", code), [], file.name)

    def test_the_page_at_the_head_of_the_stage_names_every_helper_and_the_view_names_the_page(self):
        stage = (GAME / "Assets/Game/Kit/Stage.cs").read_text(encoding="utf-8")
        page = stage[:stage.index("using ")]
        self.assertIn("at the head of Space.cs", page)  # what only a game in three dimensions needs stands on a page of its own
        space = (GAME / "Assets/Game/Kit/Space.cs").read_text(encoding="utf-8").partition("using ")[0]
        self.assertIn("Kit/Stage.cs", (SKETCH / "Assets/Game/SketchView.cs").read_text(encoding="utf-8").partition("using ")[0])
        for file in sorted((GAME / "Assets/Game/Kit").glob("*.cs")):
            text = file.read_text(encoding="utf-8").split("class Backdrop")[0]  # that one is only for Space
            for name in re.findall(r"^        (?:public|protected) (?:static )?(?!override|abstract|readonly|const)[\w.\[\]]+\??(?:\[\])? (\w+)\(", text, re.M):
                with self.subTest(file.name + " " + name):
                    if (file.name, name) not in {("Air.cs", "Step"), ("Dots.cs", "Step"), ("Sounds.cs", "Step"), ("Sounds.cs", "Heard"), ("Waves.cs", "Bytes"), ("Tune.cs", "Wave"), ("Dots.cs", "Draw"), ("Dots.cs", "Clear"), ("Words.cs", "Rounded"), ("Words.cs", "Wide"), ("Waves.cs", "Once"), ("Folk.cs", "Step"), ("Village.cs", "Step"), ("Folk.cs", "Past"), ("Village.cs", "Past"), ("Lives.cs", "Step"), ("Lives.cs", "Past")}:
                        self.assertRegex(space if file.name in DEEP else page, rf"\b{name}\(")
        self.assertLess(max(len(page.splitlines()), len(space.splitlines())), 50)

    def test_the_kit_is_there_once_and_the_sketch_has_none_of_its_own(self):
        self.assertEqual(list(SKETCH.glob("Assets/Game/Kit/*")), [])
        self.assertEqual({path.stem for path in (GAME / "Assets/Game/Kit").glob("*.cs")} - {path.stem for path in (GAME / "Assets/Game/Kit").glob("?*Style.cs")},
                         {"Air", "Band", "Bandstand", "Beasts", "Bodies", "Book", "Brook", "Chart", "Choices", "Clocks", "Dots", "Ease", "Foliage", "Folk", "Front", "Furniture", "Gauge", "Ground", "Hour", "HouseView", "Indoors", "Ink", "Instruments", "Light", "Lines", "Lives", "Marks", "Photos", "PlaceView", "Rails", "Ride", "Rim", "Scene", "Shapes", "Sounds", "Space", "Stage", "Style", "Surfaces", "Town", "Tune", "Valley", "Village", "Walls", "Waves", "Weather", "Words"})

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

    def test_the_face_beside_a_talk_grows_with_its_board(self):
        """After a line of somebody without a face the board is low for some ticks: a whole face would hang out of it, at the foot beyond the picture."""
        words = (GAME / "Assets/Game/Kit/Words.cs").read_text(encoding="utf-8")
        high = re.search(r"Screen\.DrawInto\([^;]*new Rect2\(100f, y - 12f, 148f, ([^)]+)\)", words)
        self.assertEqual(high and high[1], "_high + 4f", "as high as the board, and a little above it")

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
        for (int number = 1; number <= 40; number++)
        {
            Melody theme = new Melody(number);
            Console.WriteLine("theme " + theme);
            Console.WriteLine($"read {new Melody(theme.ToString().Split(',')[0], theme.Key).ToString() == theme.ToString()} {theme.Doubts().Count()} {theme.Key}");
            foreach (Mood mood in Enum.GetValues<Mood>()) Tell(new Tune(mood, number, theme: theme, bars: number % 2 == 0 ? 32 : 16), number, number);
        }
        Say("once", new Melody(4).Wave());
        foreach (string odd in new[] { "1:2 3:2 5:4 | 1:2 3:2 5:3 4", "1:4 2:4 | 3:4 2:2 1:2", "1:2 5:2 1:2 5:2 | 8:4 1:4", "1:2 2:2 3:4 | 2:2 3:2 1:4" }) Console.WriteLine("odd " + string.Join("; ", new Melody(odd).Doubts()));
        foreach (string wrong in new[] { "1:2 3:2", "1:2 do 5:4 | 1:8", "1:16 | 3:16 | 1:16", "1:0 2:8 3:8" }) try { new Melody(wrong); Console.WriteLine("taken " + wrong); } catch (ArgumentException e) { Console.WriteLine("refused " + e.Message); }
        foreach (string written in new[] { "1:2 5:2 4 3 4:2 | 2:3 3 1:4", "5:3 6 5:2 3:2 | r:2 8:2 7 6 5:2 | 4:2 2:2 1:4", "1:2 5:2 4 3 1:2 | r:8" })
            foreach (Mood mood in Enum.GetValues<Mood>()) { Melody mine = new Melody(written, 2); Console.WriteLine("theme " + mine); Tell(new Tune(mood, 3, theme: mine, bars: 32), 99, 99); }
        foreach (Mood mood in Enum.GetValues<Mood>()) Instrument(mood.ToString(), new Tune(mood, 1, 90));
        Instrument("Moment", new Melody(1));
        Bands();
        Say("loop", Waves.Rush()); Say("loop", Waves.Rush(900, 6000)); Say("loop", Waves.Rush(60, 420, 1.3f)); Say("loop", Waves.Hum()); Say("loop", Waves.Hum(113.7f, 7.3f));
        foreach (float[] clack in new[] { Waves.Clack(), Waves.Clack(0.5f), Waves.Clack(0f, 1f) }) Say("once", clack);
        Say("once", Waves.Whistle()); Say("once", Waves.Whistle(900f, 1.6f)); Say("loop", Waves.Squeal()); Say("loop", Waves.Rush(50f, 380f));
    }

    // How far from how it was made a note is played
    sealed class Far : Band.IHeard
    {
        public double Most;
        public long Play(int sample, float later, float pitch, float loud) { Most = Math.Max(Most, Math.Abs(Math.Log2(pitch))); return 1; }
        public void Loud(long voice, float loud) { }
        public void Stop(long voice) { }
    }

    // A band: who comes in does so with a bar, who was wrong is right again, and the tune goes with what runs outside
    static void Bands()
    {
        foreach (Plays who in Enum.GetValues<Plays>())
        {
            Band alone = new Band(Mood.Merry, 7, new Melody(4), who);
            float[] w = alone.Wave();
            double rms = 10 * Math.Log10(w.Average(v => (double)v * v)), best = 0, cents = 0;
            int pitch = who == Plays.Tuba ? 45 : who == Plays.Glockenspiel ? 93 : 69, from = (int)((Band.Silent + 0.2f) * Waves.Rate);
            float[] note = Band.Sampled(who, pitch, 1.6f);
            for (int c = -30; who != Plays.Drum && c <= 30; c += 2)
            {
                double x = 0, y = 0;
                for (int i = 0; i < Waves.Rate; i++) { double turn = Math.Tau * 440 * Math.Pow(2, (pitch - 69 + c / 100.0) / 12) * i / Waves.Rate, soft = 0.5 - 0.5 * Math.Cos(Math.Tau * i / Waves.Rate); x += soft * note[from + i] * Math.Cos(turn); y += soft * note[from + i] * Math.Sin(turn); }
                if (x * x + y * y > best) { best = x * x + y * y; cents = c; }
            }
            Console.WriteLine($"player {who} {rms:0.0} {w.Max(v => Math.Abs(v)):0.00} {cents}");
        }
        Band song = new Band(Mood.Merry, 7, new Melody(4), Plays.Accordion, Plays.Tuba, Plays.Fiddle);
        int bar = (int)Math.Ceiling(4 * 3600.0 / song.Tempo);
        float[] two = song.Record(bar * 12, (b, t) => b.Now(Plays.Fiddle, false)), three = song.Record(bar * 12, (b, t) => b.Now(Plays.Fiddle, t > bar * 1.4)), leaves = song.Record(bar * 12, (b, t) => b.Now(Plays.Fiddle, t > bar * 1.4 && t < bar * 5));
        int differs = Enumerable.Range(0, two.Length).First(i => Math.Abs(two[i] - three[i]) > 0.001f);
        double Apart(float[] a, float[] b, int last) { double sum = 0; int many = Waves.Rate * 4 * 60 / song.Tempo * last; for (int i = a.Length - many; i < a.Length; i++) sum += Math.Abs(a[i] - b[i]); return sum / many; }
        Console.WriteLine($"comes {differs / (double)Waves.Rate * song.Tempo / 60 / 4:0.000} {Apart(two, leaves, 2):0.00000} {Apart(two, three, 2):0.00000}");
        float[] ends = new Band(Mood.Merry, 7, new Melody(4), Plays.Fiddle).Record(bar * 9, (b, t) => b.Now(Plays.Fiddle, t < bar * 3)); // alone, and then nobody
        double Loud(double from, double to) { return Math.Sqrt(ends.Skip((int)(from * bar * Waves.Rate / 60)).Take((int)((to - from) * bar * Waves.Rate / 60)).Average(v => (double)v * v)); }
        Console.WriteLine($"goes {Loud(2, 3):0.00000} {Loud(3.25, 3.5):0.00000} {Loud(3.9, 9):0.00000}");
        float[] right = song.Record(bar * 12), wrong = song.Record(bar * 12, (b, t) => b.Wrong(Plays.Tuba, t < bar * 5 ? 1f : 0f)), always = song.Record(bar * 12, (b, t) => b.Wrong(Plays.Tuba, 1f));
        Console.WriteLine($"wrong {Apart(right, wrong, 2):0.00000} {Apart(right, always, 2):0.00000} {Math.Max(wrong.Max(), -wrong.Min()):0.00}");
        foreach (Plays who in Enum.GetValues<Plays>())
        {
            if (who == Plays.Drum) continue;
            Band one = new Band(Mood.Merry, 7, new Melody(4), who);
            List<int> run = new List<int>();
            one.Record(bar * 7, (b, t) => { b.Wrong(who, t < bar * 5 ? 1f : 0f); if (b.Hear(who).Begins && b.Beat > 22.9f && b.Beat < 23.9f) run.Add(b.Hear(who).Pitch); });
            Far far = new Far();
            one.Begins();
            for (int t = 0; t < bar * 7; t++) { one.Wrong(who, t / bar % 2); one.Step(far); }
            Console.WriteLine($"runs {who} {far.Most * 12:0.0} " + string.Join(" ", run));
        }
        float[] wavers = song.Record(1200, (b, t) => b.Wrong(Plays.Fiddle, t / 7 % 2));
        Console.WriteLine($"wavers {Math.Max(wavers.Max(), -wavers.Min()):0.00}");
        foreach (double fast in new[] { 1.3, 0.9, 2.5, 0.3 }) // times its own pace
        {
            double apart = 0; float pace = 0; int begins = 0;
            song.Record(1200, (b, t) => { double at = t * fast * song.Tempo / 3600; b.Follows((float)at); pace = b.Pace / song.Tempo; if (t > 900) { double part = at * Math.Round(Math.Log2(pace / fast)) switch { 0 => 1, 1 => 2, -1 => 0.5, 2 => 4, _ => 0 } - b.Beat; apart = Math.Max(apart, Math.Abs(part - Math.Round(part))); if (b.Hear(Plays.Tuba).Begins) begins++; } });
            Console.WriteLine($"follows {fast} {pace:0.000} {apart:0.000} {begins}");
        }
        Band all = new Band(Mood.Calm, 3, new Melody(4), Enum.GetValues<Plays>());
        float[] full = all.Wave();
        Console.WriteLine($"full {full.Max(v => Math.Abs(v)):0.00} {Math.Abs(full[0] - full[^1]):0.000} {Enumerable.Range(1, full.Length - 1).Max(i => Math.Abs(full[i] - full[i - 1])):0.000}");
        try { song.Now(Plays.Piano, true); } catch (ArgumentException e) { Console.WriteLine("nobody " + e.Message); }
    }

    // What can be known of a tune without hearing it: how long, its highest note, how many of its steps are small, how many leaps are larger than an octave,
    // how often two notes half a step apart are held against each other, whether its chords are soft ones, and how even it is from bar to bar
    static void Tell(Tune tune, int number, int theme = 0)
    {
        List<Tune.Note> song = tune.Notes.Where(n => n.Voice == Tune.Voice.Song || n.Voice == Tune.Voice.Theme).OrderBy(n => n.At).ToList(), under = tune.Notes.Where(n => n.Voice == Tune.Voice.Chord).ToList();
        int small = 0, wide = 0, rubs = 0, harsh = 0;
        for (int i = 1; i < song.Count; i++) { int step = Math.Abs(song[i].Pitch - song[i - 1].Pitch); if (step <= 4) small++; if (step > 14) wide++; }
        bool Rubs(Tune.Note a, Tune.Note b) { int step = Math.Abs(a.Pitch - b.Pitch) % 12; return step == 1 || step == 11; }
        foreach (Tune.Note n in song) if (n.Long >= 1f) rubs += under.Count(c => c.At <= n.At && n.At < c.At + c.Long && Rubs(n, c));
        foreach (Tune.Note n in under) harsh += under.Count(c => c.At == n.At && (Rubs(n, c) || Math.Abs(n.Pitch - c.Pitch) % 12 == 6));
        float uneven = 0;
        if (number <= 2)
        {
            float[] wave = tune.Wave();
            int bar = wave.Length / tune.Chords.Length;
            double[] loud = Enumerable.Range(0, tune.Chords.Length).Select(b => 10 * Math.Log10(wave.Skip(b * bar).Take(bar).Average(v => (double)v * v))).ToArray();
            uneven = (float)(loud.Max() - loud.Min());
            Say("tune", wave); Say("tune", tune.Wave(true));
        }
        float rest = 0; // the longest that only the chords are heard, in beats
        for (int i = 1; i < song.Count; i++) rest = Math.Max(rest, song[i].At - song[i - 1].At - song[i - 1].Long);
        string notes = string.Join(",", song.Select(n => n.At + ":" + n.Pitch));
        Console.WriteLine($"{(theme > 0 ? "themed " + tune.Key + " " + tune.Chords.Length : "song")} {tune.Mood} {tune.Seconds:0.0} {song.Max(n => n.Pitch)} {small / (song.Count - 1f):0.00} {wide} {rubs} {harsh} {uneven:0.0} {rest} {song.Count * 60 / tune.Seconds:0} {notes}");
    }

    // One held note of an instrument, alone: how many ms until it is at its loudest, how many dB it has lost after 0.4 s, and how strong its overtones are
    static void Instrument(string name, Tune tune)
    {
        tune.Notes.Clear();
        tune.Notes.Add(new Tune.Note { At = 0f, Long = 4f, Pitch = 69, Voice = Tune.Voice.Song });
        float[] wave = tune.Wave();
        int part = Waves.Rate / 100;
        double[] loud = Enumerable.Range(0, 150).Select(i => Math.Sqrt(wave.Skip(i * part).Take(part).Average(v => (double)v * v))).ToArray();
        double Strong(double hz) { double x = 0, y = 0; for (int i = 0; i < 2205; i++) { double turn = Math.Tau * hz * i / Waves.Rate; x += wave[1000 + i] * Math.Cos(turn); y += wave[1000 + i] * Math.Sin(turn); } return Math.Sqrt(x * x + y * y); }
        double most = loud.Take(45).Max(); // before its echo
        Console.WriteLine($"instrument {name} {10 * Array.FindIndex(loud, v => v > most * 0.9)} {20 * Math.Log10(most / loud.Skip(38).Take(4).Average()):0.0} {20 * Math.Log10((Strong(880) + Strong(1320) + Strong(1760) + Strong(2200) + 1e-9) / Strong(440)):0.0} {20 * Math.Log10(Strong(220) / Strong(440) + 1e-9):0.0}");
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
class _Vec(tuple):
    """As much of a shader's vec2, vec3 and vec4 as Ground.cs needs to say what is seen through."""
    def __add__(self, o): return _Vec(a + b for a, b in zip(self, o))
    def __sub__(self, o): return _Vec(a - b for a, b in zip(self, o))
    def __mul__(self, o): return _Vec(a * b for a, b in zip(self, o if isinstance(o, tuple) else (o,) * len(self)))
    def __truediv__(self, o): return self * (1 / o)
    def __getattr__(self, name): return self["xyzw".index(name)] if len(name) == 1 else _Vec(self["xyzw".index(one)] for one in name)


def seen_through(way):
    """Of 1, how much of what lies so far from the middle of the girl (right, up, towards the camera) is holes, by the words of the shader itself."""
    body = re.search(r"float clears\((.*?)\) \{(.*?)\}", (GAME / "Assets/Game/Kit/Ground.cs").read_text("utf-8"), re.S)
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(min(1, max(0, (x - a) / (b - a))))
    down = math.radians(15)  # the camera is 11 m away and looks down so much
    turned = lambda v: _Vec((v[0], v[1] * math.cos(down) - v[2] * math.sin(down), v[1] * math.sin(down) + v[2] * math.cos(down)))
    h = _Vec((0, -1, -11))
    names = {"v": h + turned(way), "h": h, "up": turned((0, 1, 0)), "at": _Vec((0, 0)), "her": _Vec((0, 0, 0, 1)), "solid": 0, "lens": 1, "dot": dot, "max": max,
             "length": lambda a: math.sqrt(dot(a, a)), "smoothstep": smooth, "fract": lambda a: a % 1, "vec2": lambda *a: _Vec(a)}
    for line in " ".join(body.group(2).split()).split(";"):
        if line.strip().startswith("return"):
            return names["gone"]
        what, _, says = line.strip().partition("=")
        names[what.split()[-1]] = eval(says.strip(), {}, names)


class SeenThroughTests(unittest.TestCase):
    def test_a_wall_right_behind_which_she_walks_does_not_hide_her(self):
        for up in (-0.5, 0, 0.6):
            self.assertGreater(seen_through((0, up, 0.3)), 0.99, f"the wall is 0.3 m from her, as near as the rules let her, {up} from her middle")
            self.assertGreater(seen_through((0, up, 0.15)), 0.99, "a window stands out from it")
            self.assertGreater(seen_through((0.2, up + 1, 3)), 0.99, "3 m nearer, on the line to the camera")

    def test_what_is_beside_her_or_behind_her_or_under_her_feet_stays_whole(self):
        for way in ((0, 0, -0.3), (0.5, 1, -0.3), (4, 0, 3), (0, -0.8, 0.5), (0.3, -0.9, 3)):
            self.assertLess(seen_through(way), 0.01, way)


class PlayedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        shutil.copytree(lay(cls.folder / "game") / "Assets/Sim", cls.folder / "try/Sim")
        for name in ("Waves.cs", "Tune.cs", "Band.cs", "Instruments.cs"):
            shutil.copyfile(GAME / "Assets/Game/Kit" / name, cls.folder / "try" / name)
        for name, text in (("Try.csproj", PROJECT), ("Program.cs", PROGRAM)):
            (cls.folder / "try" / name).write_text(text, encoding="utf-8")
        ran = godot_run.completed([shutil.which("dotnet"), "build", "Try.csproj", "-o", "out", *ALSO], cls.folder / "try", 300)
        if ran.returncode == 0:
            ran = godot_run.completed([shutil.which("dotnet"), "out/Try.dll"], cls.folder / "try", 240)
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
        self.assertEqual(len(sounds), 29)
        for kind, seconds, loudest, first, end, step, seam in sounds:
            with self.subTest(kind=kind, seconds=seconds):
                self.assertTrue(0.1 < seconds <= 7 or kind == "once" and 11 < seconds < 12)  # that one is a theme
                self.assertTrue(0.79 < loudest < 0.91)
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
        self.assertEqual(len(waves), 40)
        for seconds, loudest, first, end, step, seam in waves:
            self.assertTrue(0.2 < loudest < 1, loudest)
            self.assertLessEqual(seam, step, "the loop has a seam")

    def test_a_theme_can_be_sung_and_is_known_again(self):
        """By rules that are written here once more, not by those that made it."""
        themes = [" ".join(line[1:]) for line in self.said if line[0] == "theme"][:40]
        self.assertEqual(len({theme.split(",")[0] for theme in themes}), 40, "two of them are the same")
        self.assertGreater(len({theme.split("home is ")[1] for theme in themes[:12]}), 9)
        for theme in themes:
            with self.subTest(theme):
                line = _line(theme)
                steps = [step for _, _, step in line]
                ways = [b - a for a, b in zip(steps, steps[1:])]
                self.assertEqual(sum(abs(way) > 2 for way in ways), 1, "one leap")
                self.assertTrue(4 <= max(steps) - min(steps) <= 9)
                self.assertEqual(steps[-1], 0, "it ends at home")
                bars = [[(at % 8, long) for at, long, _ in line if at // 8 == bar] for bar in range(4)]
                self.assertTrue(bars[0] in bars[1:3], "its rhythm does not come again")
                high = [at for at, _, step in line if step == max(steps)]
                self.assertTrue(8 <= high[0] and high[-1] < 27, "its highest note is not in the middle")
        self.assertEqual({tuple(line[1:3]) for line in self.said if line[0] == "read"}, {("True", "0")})

    def test_the_same_theme_is_found_by_its_steps_and_its_rhythm_in_the_tune_of_each_mood(self):
        said = [line for line in self.said if line[0] in ("theme", "themed")]
        self.assertEqual(sum(line[0] == "themed" for line in said), 215)
        for line in said:
            if line[0] == "theme":
                theme = _line(" ".join(line[1:]))
                continue
            key, bars, mood, seconds, highest, small, wide, rubs, harsh, uneven, rest, often, notes = line[1:]
            with self.subTest(mood=mood, theme=theme, bars=bars):
                tune = []
                for at, pitch in (note.split(":") for note in notes.split(",")):
                    octave, over = divmod(int(pitch) - int(key) - 60, 12)
                    self.assertIn(over, SCALES[mood], "a note that is not in the scale of its mood")
                    tune.append((round(float(at) * 2), octave * 7 + SCALES[mood].index(over)))

                def found(part):
                    return sum([(a - tune[i][0], s - tune[i][1]) for a, s in tune[i:i + len(part)]] == [(at - part[0][0], step - part[0][2]) for at, _, step in part]
                               for i in range(len(tune)))
                whole = found(theme)
                self.assertGreaterEqual(whole, 2 if bars == "16" else 3, "the theme is not in it")
                self.assertGreaterEqual(min(int(note.split(":")[1]) for note in notes.split(",")), 50, "the melody lies in the bass")
                self.assertEqual([step % 7 for _, step in tune[:len(theme)]], [step % 7 for _, _, step in theme], "it does not begin with the theme")
                self.assertGreaterEqual(float(rest), 8, "the melody never rests for two bars")
                self.assertLess(float(often), 90)
                self.assertEqual((wide, rubs, harsh), ("0", "0", "0"))  # nobody sings nearly two octaves at once, nor after a breath
                self.assertLessEqual(int(highest), 86)
                self.assertGreater(float(small), 0.6)
                self.assertTrue((30 if bars == "16" else 60) <= float(seconds) <= 120, seconds)
                self.assertLess(float(uneven), 9)

    def test_a_theme_of_ones_own_is_read_and_what_is_odd_in_it_is_said(self):
        odd = [" ".join(line[1:]) for line in self.said if line[0] == "odd"]
        for said, words in zip(odd, ("does not end at home", "no leap", "leaps 5 times", "stays within four steps")):
            self.assertIn(words, said)
        refused = [" ".join(line[1:]) for line in self.said if line[0] in ("refused", "taken")]
        for said, words in zip(refused, ("has 4 eighths", 'nobody can read "do"', "has 48 eighths", 'nobody can read "1:0"')):
            self.assertIn(words, said)

    def test_each_mood_has_an_instrument_that_one_can_tell_from_the_others(self):
        """By how fast a note begins, how it dies away, how bright it is, and how much lies under it: taken together any two are far apart."""
        all_ = {line[1]: list(map(float, line[2:])) for line in self.said if line[0] == "instrument"}
        self.assertEqual(len(all_), 6)
        for one, (begins, fades, bright, low) in all_.items():
            for other, (begins2, fades2, bright2, low2) in all_.items():
                if one < other:
                    apart = abs(begins - begins2) / 60 + abs(fades - fades2) / 5 + abs(bright - bright2) / 9 + abs(low - low2) / 20
                    self.assertGreater(apart, 1, (one, all_[one], other, all_[other]))

    def test_each_instrument_of_a_band_is_in_tune_and_none_is_louder_than_the_others(self):
        players = {line[1]: list(map(float, line[2:])) for line in self.said if line[0] == "player"}
        self.assertEqual(len(players), 10)
        for who, (loud, most, cents) in players.items():
            with self.subTest(who):
                self.assertTrue(-30 < loud < -15, loud)
                self.assertLess(most, 0.95)
                self.assertLessEqual(abs(cents), 4, "out of tune, in hundredths of a key")
        most, seam, step = next(list(map(float, line[1:])) for line in self.said if line[0] == "full")
        self.assertLess(most, 1, "all ten together are cut off")
        self.assertLessEqual(seam, step)

    def test_who_joins_a_band_comes_in_with_a_bar_and_the_tune_goes_on(self):
        comes, gone, there = next(list(map(float, line[1:])) for line in self.said if line[0] == "comes")
        self.assertAlmostEqual(comes, 2, delta=0.02)
        self.assertEqual(gone, 0, "after somebody has gone it is not the tune that it was without them")
        self.assertGreater(there, 0.01)
        self.assertIn("name it where the band is made", next(" ".join(line) for line in self.said if line[0] == "nobody"))

    def test_who_leaves_a_band_gets_softer_until_nothing_is_heard(self):
        plays, goes, gone = next(list(map(float, line[1:])) for line in self.said if line[0] == "goes")
        self.assertGreater(goes, plays / 10)
        self.assertLess(gone, plays / 30, "the last note is as loud as before once its player has gone")

    def test_who_plays_wrong_is_heard_and_is_right_again(self):
        right, wrong, most = next(list(map(float, line[1:])) for line in self.said if line[0] == "wrong")
        self.assertEqual(right, 0)
        self.assertGreater(wrong, 0.01)
        self.assertLess(most, 1)

    def test_who_becomes_right_runs_up_the_chord_and_does_so_once(self):
        runs = {line[1]: (float(line[2]), list(map(int, line[3:]))) for line in self.said if line[0] == "runs"}
        self.assertEqual(len(runs), 9)
        for who, (far, run) in runs.items():
            with self.subTest(who):
                self.assertLess(far, 1.7, "a note was played so many keys from the one that was made, and sounds like another instrument")
                self.assertEqual((len(run), run), (4, sorted(set(run))))
        self.assertLess(float(next(line[1] for line in self.said if line[0] == "wavers")), 1, "who is wrong and right in turn runs up many times at once")

    def test_a_band_goes_at_the_pace_of_what_runs_outside_and_its_beats_fall_together(self):
        for fast, pace, apart, begins in [list(map(float, line[1:])) for line in self.said if line[0] == "follows"]:
            with self.subTest(fast):
                self.assertAlmostEqual(pace, {1.3: 1.3, 0.9: 0.9, 2.5: 1.25, 0.3: 1.2}[fast], delta=0.02)
                self.assertLess(apart, 0.05)
                self.assertGreater(begins, 3)


SCALES = {"Calm": [0, 2, 4, 5, 7, 9, 11], "Merry": [0, 2, 4, 5, 7, 9, 11], "Mysterious": [0, 2, 3, 5, 7, 9, 10], "Tense": [0, 2, 3, 5, 7, 8, 11], "Sad": [0, 2, 3, 5, 7, 8, 10]}


def _line(theme):
    """Of a theme as it is written: when each note begins, how long it lasts, both in eighths, and its step: 0 is home."""
    at, line = 0, []
    for word in theme.split(",")[0].replace("|", "").split():
        step, _, holds = word.partition(":")
        if step != "r":
            line.append((at, int(holds or 1), int(step) - 1))
        at += int(holds or 1)
    return line


KEYS = """using System;
using System.Collections.Generic;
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
            async Task Offers(Action what, string key, int value)
            {
                int before = Times(key, value);
                for (int i = 0; i < 6; i++)
                {
                    InputSource.Offer("choose", 1, new Rect2(300, 300, 360, 40), Key.Key1, "over"); InputSource.Offer("choose", 2, new Rect2(300, 350, 360, 40), Key.Key2, "over");
                    InputSource.Offer("journal", 1, new Rect2(900, 10, 40, 40), Key.J);
                    if (i == 2) what();
                    await Frames(1);
                }
                Look("what the picture offers is taken once: " + key + " " + value, Times(key, value) == before + 1);
            }
            void Tap(Key key) { Press(key, true); Press(key, false); }
            Mouse(Vector2.Zero); await Frames(2);
            await Offers(() => Tap(Key.Key2), "choose", 2);
            await Offers(() => Tap(Key.Kp1), "choose", 1);
            Vector2 second = window * 0.5f + new Vector2(0, 100) * Mathf.Min(window.X / 960f, window.Y / 540f);
            await Offers(() => Mouse(second), "over", 2);
            await Offers(() => { foreach (bool down in new[] { true, false }) Input.ParseInputEvent(new InputEventMouseButton { ButtonIndex = MouseButton.Left, Pressed = down, Position = second, GlobalPosition = second }); }, "choose", 2);
            await Offers(() => Tap(Key.J), "journal", 1);
            await Offers(() => { foreach (bool down in new[] { true, false }) Input.ParseInputEvent(new InputEventJoypadButton { ButtonIndex = JoyButton.LeftShoulder, Pressed = down }); }, "journal", 1);
            await Frames(3); int chosen = Times("choose", 1); Tap(Key.Key1); await Frames(3);
            Look("and what is gone from the picture is not", Times("choose", 1) == chosen);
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
            Look("many sounds at once are no louder than one", AudioServer.GetBusEffectCount(0) == 1 && AudioServer.BusCount == 4 && AudioServer.GetBusEffect(0, 0) is AudioEffectHardLimiter);
            Sounds sounds = new Sounds(); Root.AddChild(sounds);
            Band band = new Band(Mood.Merry, 7, null, Plays.Tuba, Plays.Drum);
            int notes = 0;
            for (int i = 0; i < 400 || !band.Samples.IsCompleted; i++) { sounds.Sing(band); sounds.Step(); if (band.Hear(Plays.Tuba).Begins) notes++; if (i % 20 == 0) await Frames(1); }
            AudioStreamPlayer plays = (AudioStreamPlayer)sounds.GetChild(0);
            Look("a band is played note by note", notes > 4 && plays.Playing && plays.Stream is AudioStreamPolyphonic && plays.VolumeDb > -20f);
            for (int i = 0; i < 130; i++) { sounds.Sing(null); sounds.Step(); }
            await Frames(2);
            Look("and goes down when nobody wants it any more", sounds.GetChildCount() == 0);
            Tune calm = new Tune(Mood.Calm, 1), sad = new Tune(Mood.Sad, 2);
            for (int i = 0; i < 9000 && sounds.GetChildCount() == 0; i++) { sounds.Sing(calm); sounds.Step(); await Frames(1); }
            bool sings = sounds.GetChildCount() == 1;
            for (int i = 0; i < 9; i++) { sounds.Sing(sad); sounds.Step(); }
            Look("the next tune is made while the one before goes down", sings && sounds.GetChildCount() == 1 && typeof(Tune).GetField("_made", BindingFlags.NonPublic | BindingFlags.Instance).GetValue(sad) != null);
            for (int i = 0; i < 130; i++) { sounds.Sing(null); sounds.Step(); }
            await Frames(2);
            float[] hum = Waves.Hum();
            for (int i = 0; i < 60; i++) { sounds.Loop(hum, 0.5f); sounds.Step(); }
            AudioStreamPlayer loop = (AudioStreamPlayer)sounds.GetChild(0);
            bool heard = loop.VolumeDb > -13f;
            for (int i = 0; i < 60; i++) sounds.Step();
            Look("a loop that nobody names any more goes silent", heard && loop.VolumeDb < -70f);
            sounds.Loop(hum, 0.5f); sounds.Step();
            Look("and begins again", loop.VolumeDb > -70f && sounds.GetChildCount() == 1);

            Land land = new Land(200, 3, Land.Isle(0, 0, 150, 4), Land.Hill(0, 20, 60, 26));
            Space isle = new Space(); Root.AddChild(isle);
            isle.Hour(12f);
            isle.Land(land, Colors.Green, Colors.Wheat, Colors.Gray); isle.Sea(Colors.Aqua, Colors.Blue); isle.Grass(Colors.Green, Colors.Red);
            isle.Strew(land.Strew(1, 40, 0, 0, 120), new BoxMesh());
            OmniLight3D lamp = isle.Lamp(new Vector3(0f, 30f, 20f), 9f, Colors.Orange);
            await Frames(3);
            Look("the land is drawn as high as the rules say", isle.GetChildren().OfType<MeshInstance3D>().Where(one => one.Mesh is ArrayMesh).SelectMany(one => one.Mesh.SurfaceGetArrays(0)[0].AsVector3Array())
                .All(at => Mathf.Abs(at.Y - land.Height(Mathf.RoundToInt(at.X * 1000f), Mathf.RoundToInt(at.Z * 1000f)) / 1000f) < 0.01f));
            bool lit = lamp.Visible; isle.Hour(0f);
            Look("a lamp is lit by itself when it gets dark", !lit && isle.Dark == 1f && lamp.Visible && lamp.LightEnergy > 1f);
            bool free = true;
            for (int i = 0; i < 900; i++) // over the hill and down behind it: the camera comes after her, over the top
            {
                Vector3 her = isle.At(2000, 60000 - i * 120);
                isle.Follow(her);
                Vector3 eye = isle.Camera.Position;
                free &= eye.Y > isle.High(eye.X, eye.Z) + 0.4f;
                for (int k = 1; k < 10; k++) { Vector3 way = (her + Vector3.Up * 1.3f).Lerp(eye, k / 10f); free &= way.Y > isle.High(way.X, way.Z) - 0.3f; }
            }
            Look("the camera never goes into a hill and sees her all the time", free);
            bool told = true;
            foreach ((float tall, float horizon) in new[] { (0.23f, 0.3f), (0.33f, 0.42f) })
            {
                Vector3 her = isle.At(2000, -50000);
                for (int i = 0; i < 400; i++) isle.Follow(her, 0f, tall, horizon);
                await Frames(2);
                float stature = (isle.On(her).Y - isle.On(her + Vector3.Up * 1.5f).Y) / 540f, sky = isle.On(isle.Camera.Position + new Vector3(0f, 0f, -5000f)).Y / 540f;
                GD.Print("she is ", stature, " of the picture high and the horizon is at ", sky);
                told &= Mathf.Abs(stature - tall) < 0.03f && Mathf.Abs(sky - horizon) < 0.02f && isle.On(her).Y < 540f;
            }
            Look("she stands as tall in the picture and the horizon lies where Follow was told", told);
            Spots village = new Spots(0, Spot.House("Hanne", 20000, -20000, 90, 4, 5000), Spot.Bench("the bench", 10000, -20000), Spot.Post("the lamp", 12000, -20000), Spot.Boat("the boat", 0, 95000));
            int had = isle.GetChildCount();
            isle.Build(village);
            Spot home = village.Named("Hanne"); home.Beside(home.Door, home.Deep / 2 + 300, out int stepX, out int stepZ);
            MeshInstance3D drawn = (MeshInstance3D)isle.GetChild(had);
            Aabb walls = drawn.Transform * drawn.Mesh.GetAabb();
            GD.Print("the house is drawn ", walls.Size, " large, and is ", home.Deep, " by ", home.Wide, " in the rules");
            Look("what stands in the rules is built, as large and turned as it is there", isle.GetChildCount() == had + 4 && walls.HasPoint(drawn.Position + new Vector3(home.Deep / 2000f, 1f, 0f))
                && walls.Size.Z > 5f && walls.Size.Z < 6.2f && walls.Size.X > home.Deep / 1000f && walls.Size.X < home.Deep / 1000f + 1.4f);
            Look("and who goes to the door stands on the step before it", Mathf.Abs(isle.At(stepX, stepZ).Y - isle.At(20000, -20000).Y - 0.25f) < 0.01f);
            isle.Night = 1f;
            isle.Free();
            Railway();

            Land valley = new Land(200, 3, Land.Isle(0, 0, 500, 4), Land.Hill(0, -60, 90, 14), Land.Lake(0, -60, 26, 11), Land.River(8, 0, -60, 10, 0, 0, 120), Land.Path(3, -50, 40, 50, 40));
            Space vale = new Space(); Root.AddChild(vale);
            vale.Land(valley, Colors.Green, Colors.Wheat, Colors.Gray); vale.Sea(Colors.Aqua, Colors.Blue); vale.SnowAbove(12f); vale.Autumn(-40f, 0f, 60f); vale.Flowers(40f, 0f, 40f, Colors.Gold, Colors.White);
            vale.Strew(valley.Rows(-50, 70, 30, 30, Land.Downhill, 2000, 1000), vale.CropMesh(Crops.Vine));
            await Frames(3);
            Land.Course river = valley.Rivers[0], bridge = valley.Bridges[0];
            int mid = bridge.X.Length / 2, seen = 0;
            for (int i = 0; i < river.X.Length; i += 10) // each place of the river lies in a ribbon or a lake that is drawn
                if (vale.GetChildren().OfType<MeshInstance3D>().Any(one => one.Mesh is ArrayMesh && one.MaterialOverride is ShaderMaterial && one.Mesh.SurfaceGetArrays(0)[0].AsVector3Array()
                    .Any(at => Mathf.Abs(at.Y - river.High[i] / 1000f) < 0.3f && new Vector2(at.X - river.X[i] / 1000f, at.Z - river.Z[i] / 1000f).Length() < 2f))) seen++;
            Look("a river is drawn where the rules have it", seen >= river.X.Length / 10);
            Look("and it is seen from above", vale.GetChildren().OfType<MeshInstance3D>().Where(one => one.Mesh is ArrayMesh && one.Mesh.SurfaceGetArrays(0)[(int)Mesh.ArrayType.TexUV].VariantType != Variant.Type.Nil && one.Mesh.SurfaceGetArrays(0)[(int)Mesh.ArrayType.Color].VariantType != Variant.Type.Nil)
                .Any(one => { var all = one.Mesh.SurfaceGetArrays(0); Vector3[] at = all[0].AsVector3Array(); int[] of = all[(int)Mesh.ArrayType.Index].AsInt32Array(); return at.All(p => p.Y < 11.1f) && of.Length > 300 && (at[of[1]] - at[of[0]]).Cross(at[of[2]] - at[of[0]]).Y < 0f; }));
            Land cross = new Land(200, 3, Land.Isle(0, 0, 500, 4), Land.Lake(0, 0, 40, 4), Land.River(9, 0, 0, 0, -120), Land.River(9, 0, 0, 120, 0), Land.River(9, 0, 0, 0, 120), Land.River(9, 0, 0, -120, 0));
            Space gates = new Space(); Root.AddChild(gates); gates.Land(cross, Colors.Green, Colors.Wheat, Colors.Gray);
            Look("a river goes on behind the end of the land", cross.Rivers.All(one => { int out_ = Enumerable.Range(0, one.X.Length).First(i => Math.Max(Math.Abs(one.X[i]), Math.Abs(one.Z[i])) > 99000);
                Vector3 at = new Vector3(one.X[out_], 0f, one.Z[out_]) * 0.001f, on = Mathf.Abs(at.X) > Mathf.Abs(at.Z) ? new Vector3(Mathf.Sign(at.X), 0f, 0f) : new Vector3(0f, 0f, Mathf.Sign(at.Z));
                return Enumerable.Range(1, 19).All(k => gates.High(at.X + on.X * 10f * k, at.Z + on.Z * 10f * k) < one.High[^1] / 1000f); }));
            gates.Free();
            Look("who crosses the bridge is above the one in the boat", vale.At(bridge.X[mid], bridge.Z[mid]).Y > vale.Afloat(bridge.X[mid], bridge.Z[mid]).Y + 1.2f);
            float step = 0f, high = 0f;
            for (float at = -99f; at < 99f; at += 0.7f) foreach (Vector3 way in new[] { new Vector3(1f, 0f, at / 100f), new Vector3(-1f, 0f, at / 100f), new Vector3(at / 100f, 0f, 1f), new Vector3(at / 100f, 0f, -1f) })
            {
                float inside = vale.High(way.X * 99.9f, way.Z * 99.9f), outside = vale.High(way.X * 100.1f, way.Z * 100.1f);
                step = Mathf.Max(step, Mathf.Abs(inside - outside)); high = Mathf.Max(high, vale.High(way.X * 500f, way.Z * 500f));
            }
            Look("a land without a sea goes on in hills, without a step at its end", step < 0.5f && high > 15f);
            vale.Free();

            Space space = new Space(); Root.AddChild(space);
            space.Hour(10f);
            Look("by day no window is lit, also when it was night in the world before this one", (float)Space.Painted.GetShaderParameter("night") == 0f);
            space.Glide(Vector3.Zero, new Vector3(0f, 4f, 8f));
            Vector3 aside = new Vector3(5f, 0f, 0f);
            Root.Size = new Vector2I(960, 540); await Frames(3);
            Vector2 wide = space.On(aside);
            Root.Size = new Vector2I(400, 900); await Frames(3);
            Look("a narrow window shows as much of a scene from the left to the right", wide.X < 960f && space.On(aside).DistanceTo(wide) < 1f);
            Figure knocks = space.Figure(Build.Child, 5);
            Vector3 down = default, held = default;
            for (int i = 0; i < 160; i++)
            {
                if (i == 40) { down = knocks.Hand.GlobalPosition; knocks.Reach(); }
                knocks.Go(Vector3.Zero, Vector3.Back * 3f); knocks.Step(i);
                if (i == 75) held = knocks.Hand.GlobalPosition;
            }
            Look("who knocks holds a hand out before them and takes it back", held.Z > 0.25f && held.Y > down.Y + 0.1f && knocks.Hand.GlobalPosition.DistanceTo(down) < 0.12f); // who stands about shifts their weight
            Figure girl = space.Figure(Build.Child, 3);
            float most = 0f, slid = 0f, sunk = 0f;
            Vector3[] were = new Vector3[2];
            for (int i = 0; i < 600; i++) // she walks in a circle, then faster, and then she stands
            {
                float way = i < 300 ? i * 0.035f : i < 500 ? 10.5f + (i - 300) * 0.07f : 24.5f;
                girl.Go(new Vector3(3f * Mathf.Sin(way / 3f), 0f, 3f * Mathf.Cos(way / 3f))); girl.Step(i);
                Vector3[] are = { girl.GetChild<Node3D>(3).GlobalPosition, girl.GetChild<Node3D>(6).GlobalPosition }; // her shoes
                float least = Mathf.Min(new Vector2(are[0].X - were[0].X, are[0].Z - were[0].Z).Length(), new Vector2(are[1].X - were[1].X, are[1].Z - were[1].Z).Length());
                if (i > 5) { slid = Mathf.Max(slid, least); most = Mathf.Max(most, are[0].DistanceTo(were[0])); }
                sunk = Mathf.Min(sunk, Mathf.Min(are[0].Y, are[1].Y));
                were = are;
            }
            GD.Print("a standing foot moved by ", slid, " at most, a stepping one by ", most);
            Look("who walks has always one foot that stands still on the ground", slid < 0.015f && most > 0.06f && sunk >= 0f);
            Look("a closed game that goes on leaves out the steps of long ago, and whoever walked there stands as ever", Ago());
            for (int kind = 0; kind < 4; kind++) Look("so it is with what has gone on for long: " + Long.Kinds[kind], Lasts(kind));
            float off = 0f, drag = 0f, even = 0f;
            foreach (float pace in new[] { 1f, 1.0125f, 0.8134f }) // with the last two she turns around just when one leg is far behind
            {
                Figure climber = space.Figure(Build.Child, 4); climber.Ground = (x, z) => 0.5f * z + 0.1f * Mathf.Sin(x);
                for (int i = 0; i < 700; i++) // up a hill, down again, across it, and then along a jetty above it
                {
                    float way = pace * (i < 300 ? i * 0.045f : 13.5f - Mathf.Min(i - 300, 200) * 0.06f), x = Mathf.Max(0, i - 500) * 0.04f;
                    climber.Go(new Vector3(x, climber.Ground(x, way) + (i < 600 ? 0f : 1f), way)); climber.Step(i);
                    Vector3[] are = { climber.GetChild<Node3D>(3).GlobalPosition, climber.GetChild<Node3D>(6).GlobalPosition };
                    int stands = new Vector2(are[0].X - were[0].X, are[0].Z - were[0].Z).Length() < new Vector2(are[1].X - were[1].X, are[1].Z - were[1].Z).Length() ? 0 : 1;
                    if (i > 5 && i < 600) { drag = Mathf.Max(drag, new Vector2(are[stands].X - were[stands].X, are[stands].Z - were[stands].Z).Length()); off = Mathf.Max(off, Mathf.Abs(are[stands].Y - 0.045f - climber.Ground(are[stands].X, are[stands].Z))); }
                    if (i > 680) even = Mathf.Max(even, Mathf.Abs(are[stands].Y - 0.045f - climber.Position.Y));
                    were = are;
                }
            }
            GD.Print("on a slope a standing foot moved by ", drag, " at most and was ", off, " off the ground, on a jetty ", even);
            Look("who climbs a hill stands on it with each foot, and on a jetty stands even", drag < 0.005f && off < 0.005f && even < 0.035f);
            string Wears(int number, int parts) // the colours of the coat, and with 3 also those of the head: the tails of the coat are a part of their own
            {
                Figure one = space.Figure(Build.Grown, number);
                return string.Join(" ", one.FindChildren("*", "MeshInstance3D", true, false).Take(parts).SelectMany(part => ((MeshInstance3D)part).Mesh.SurfaceGetArrays(0)[(int)Mesh.ArrayType.Color].AsColorArray()).Distinct());
            }
            Look("seven people in a row have seven coats, and no two of thirty are the same", Enumerable.Range(1, 7).Select(n => Wears(n, 1)).Distinct().Count() == 7
                && Enumerable.Range(1, 30).Select(n => Wears(n, 3)).Distinct().Count() == 30);
            Figure sits = space.Figure(Build.Grown, 2, skirt: Colors.Plum);
            for (int i = 0; i < 90; i++) { sits.Go(Vector3.Zero); sits.Sits = 0.45f; sits.Step(i); }
            float hem = sits.GetChild(0).GetChildren().OfType<MeshInstance3D>().Min(part => (part.GlobalTransform * part.Mesh.GetAabb()).Position.Y);
            Look("a skirt does not hang to the ground when she sits", hem > 0.25f);
            int bare = 0;
            float low = 1f;
            foreach (Build build in new[] { Build.Child, Build.Grown, Build.Old })
            {
                Figure wears = space.Figure(build, 2, skirt: Colors.Plum);
                MeshInstance3D skirt = wears.GetChild(0).GetChildren().OfType<MeshInstance3D>().MinBy(part => (part.GlobalTransform * part.Mesh.GetAabb()).Position.Y);
                Vector3[] faces = skirt.Mesh.GetFaces();
                for (int i = 0; i < 240; i++) // she walks, runs, stands, and bends down
                {
                    wears.Go(new Vector3(0f, 0f, i < 80 ? i * 0.035f : 2.8f + Mathf.Min(i - 80, 80) * 0.06f)); if (i == 190) wears.Take(); wears.Step(i);
                    low = Mathf.Min(low, (skirt.GlobalTransform * skirt.Mesh.GetAabb()).Position.Y);
                    Transform3D back = skirt.GlobalTransform.AffineInverse();
                    foreach (int shin in new[] { 2, 5 }) // from the front of each knee one looks at the skirt
                    {
                        Vector3 from = back * (wears.GetChild<Node3D>(shin).GlobalPosition + new Vector3(0f, 0f, 0.06f)), way = back.Basis * Vector3.Back;
                        if (!Enumerable.Range(0, faces.Length / 3).Any(f => Geometry3D.RayIntersectsTriangle(from, way, faces[3 * f], faces[3 * f + 1], faces[3 * f + 2]).VariantType != Variant.Type.Nil)) bare++;
                    }
                }
            }
            GD.Print("a knee came through a skirt ", bare, " times, and the lowest hem was at ", low);
            Look("no knee comes through a skirt, and no skirt goes into the ground", bare == 0 && low >= 0f);
            Figure close = space.Figure(Build.Grown, 2, skirt: Colors.Plum); close.Ground = (x, z) => z > 0.1f ? 3f : 0f;
            for (int i = 0; i < 30; i++) { close.Go(Vector3.Zero, Vector3.Back); close.Step(i); }
            Look("a skirt is not turned over beside a cliff", close.GetChild(0).GetChildren().OfType<MeshInstance3D>().All(part => part.Basis.Y.Y > 0.1f));
            string Paint(int number) // the colours of its walls and its roof
            {
                Color[] Of(string name) { return (Color[])typeof(Space).GetField(name, BindingFlags.NonPublic | BindingFlags.Static).GetValue(null); }
                Model made = new Model(); Space.HouseModel(made, number);
                Color[] all = made.Mesh().SurfaceGetArrays(0)[(int)Mesh.ArrayType.Color].AsColorArray().Distinct().ToArray();
                return string.Join(" ", Of("Walls").Concat(Of("Roofs").Select(tiles => tiles.Darkened(0.12f))).Where(one => all.Any(c => Mathf.Abs(c.R - one.R) + Mathf.Abs(c.G - one.G) + Mathf.Abs(c.B - one.B) < 0.01f)));
            }
            Look("no two of thirty houses in a row are painted the same", Paint(3).Split(' ').Length == 8 && Enumerable.Range(1, 30).Select(Paint).Distinct().Count() == 30);
            Feelings(space);
            Model house = new Model(); Space.HouseModel(house, 3);
            Aabb room = house.Mesh().GetAabb(), other = space.House(Vector3.Zero, 0f, 4).GetChild<Node3D>(0) is MeshInstance3D smoke ? space.Boat(Vector3.Zero, 0f).Mesh.GetAabb() : default;
            Look("a house and a boat are one object each, with no corner that is nowhere", room.Size.Y > 3f && room.Size.Length() < 20f && other.Size.Y > 3f && other.Size.Length() < 20f);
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
            await InTheAir();
            Cards cards = new Cards(); Root.AddChild(cards); await Frames(3);
            foreach ((string what, bool so) in cards.Seen) Look(what, so);
            Look("all of the cards were looked at", cards.Seen.Count == 15);
            cards.Free();
            SimRunner clock = new SimRunner(); Root.AddChild(clock); // from its first tick on: a view that comes later makes up for all that was before, and no picture shows that
            Visit visit = new Visit { Runner = clock }; Root.AddChild(visit);
            while (visit.Ticks < 260) await Frames(1);
            Look("nothing of a room is there before one goes in, and nothing of the land while one is inside", visit.Before && visit.Inside && visit.After);
            Look("the whole room is in the picture, wherever she stands in it", visit.Seen > 0);
            Look("who talks in there is seen from the front, below the board and in the picture", visit.Faces[0].Y > 180f && visit.Faces[1].Y > 180f && visit.Faces.All(at => at.X > 60f && at.X < 900f && at.Y < 500f));
            Look("the wind outside is muffled as long as one is in there", visit.Muffled && AudioServer.GetBusEffectCount(AudioServer.GetBusIndex("Outside")) == 1 && !AudioServer.IsBusEffectEnabled(AudioServer.GetBusIndex("Outside"), 0));
            Look("each piece of furniture is drawn inside of its room, and no larger than it is in the rules", visit.Fits == "");
            if (visit.Fits != "") GD.Print(visit.Fits);
            visit.Free(); clock.Free();
            List<string> once = await Moments(true), twice = await Moments(false);
            Look("two games of the same keys show the same picture in each tick", once.Count > 600 && once.SequenceEqual(twice));
            Press(Key.Enter, true); await Frames(2); Press(Key.Enter, false); await Frames(20);
            Look("and another one begins", game.Phase == Phase.Waiting);
            Settings.Load(OS.GetUserDataDir());
            Best.Take(7);
            Look("its best score is not that of the real game, which has the same folder", Best.Score == 7 && !System.IO.File.Exists(OS.GetUserDataDir() + "/best.txt"));
            Quit(0);
        }
        catch (Exception e) { GD.PrintErr("ERROR: " + e.Message); Quit(1); }
    }

    /// <summary>The name of the game and the board of Talk, tick by tick in one drawing.</summary>
    private sealed partial class Cards : Node2D
    {
        public readonly System.Collections.Generic.List<(string, bool)> Seen = new System.Collections.Generic.List<(string, bool)>();
        private Words _words;
        private float Of(string name) { return (float)typeof(Words).GetField(name, BindingFlags.NonPublic | BindingFlags.Instance).GetValue(_words); }
        private float After { get { return (float)typeof(Words).GetProperty("After", BindingFlags.NonPublic | BindingFlags.Instance).GetValue(_words); } }

        /// <summary>What counts is never covered, whatever stands there, and nothing leaves the picture or jumps.</summary>
        private void Makes()
        {
            Dictionary<int, (Rect2 Box, int Tick)> were = new Dictionary<int, (Rect2, int)>();
            MethodInfo aside = typeof(Words).GetMethod("Aside", BindingFlags.NonPublic | BindingFlags.Instance);
            float jumped = 0f; bool whole = true;
            Rect2 At(int id, Rect2 wanted, int rank = 0)
            {
                Rect2 box = new Rect2(wanted.Position + (Vector2)aside.Invoke(_words, new object[] { id, wanted, rank }), wanted.Size);
                if (were.TryGetValue(id, out (Rect2 Box, int Tick) was) && was.Tick == _words.Tick - 1) jumped = Mathf.Max(jumped, was.Box.Position.DistanceTo(box.Position));
                whole &= new Rect2(0f, 0f, 960f, 540f).Encloses(box);
                were[id] = (box, _words.Tick);
                return box;
            }
            Rect2 talk = new Rect2(84f, 24f, 792f, 156f), hint = new Rect2(300f, 472f, 360f, 40f);
            Anew(); were.Clear();
            bool there = At(1, talk) == talk, free = true, apart = true;
            for (; _words.Tick < 600; _words.Tick++) // a star that goes all over the picture
            {
                Vector2 star = new Vector2(480f + 400f * Mathf.Sin(_words.Tick * 0.011f), 270f + 220f * Mathf.Sin(_words.Tick * 0.017f));
                _words.Clear(star, 50f);
                At(1, talk); At(2, hint);
            }
            for (int i = 0; i < 90; i++, _words.Tick++) // the lamp up on the tower, where the board is
            {
                _words.Clear(new Vector2(480f, 120f), 90f);
                Rect2 one = At(1, talk), two = At(2, hint);
                if (i > 60) { free &= !one.Intersects(new Rect2(390f, 30f, 180f, 180f)) && !two.Intersects(new Rect2(390f, 30f, 180f, 180f)); apart &= !one.Intersects(two); }
            }
            for (int i = 0; i < 90; i++, _words.Tick++) { At(1, talk); At(2, hint); }
            Seen.Add(("nothing that is said lies over what counts", there && free));
            Seen.Add(("a board that makes room covers no other one, and stays whole in the picture", apart && whole));
            Seen.Add(("it glides, and comes back to its place", jumped > 1f && jumped < 70f && At(1, talk) == talk));
            Anew(); were.Clear(); jumped = 0f;
            Rect2 number = new Rect2(14f, 14f, 180f, 78f);
            int over = 0, faced = 0;
            const int Many = 5, Long = 1500;
            for (; _words.Tick < Long; _words.Tick++) // five people who walk past each other, a hint and a number
            {
                _words.Begin(); _words.Number("Vineyard", "207 m", 30f, 40f);
                Rect2[] names = new Rect2[Many + 1], faces = new Rect2[Many];
                Vector2[] heads = Enumerable.Range(0, Many).Select(i => new Vector2(480f + (120f + 60f * i) * Mathf.Sin(_words.Tick * 0.004f * (1f + 0.3f * i) + i), 210f + 22f * (i % 3))).ToArray();
                for (int i = 0; i < Many; i++) _words.Face(faces[i] = new Rect2(heads[i] + new Vector2(-20f, 2f), new Vector2(40f, 44f)));
                names[Many] = At(2, hint, 1);
                for (int i = 0; i < Many; i++) names[i] = At(11 + i, new Rect2(heads[i] - new Vector2(30f, 33f), new Vector2(60f, 25f)), 3);
                System.Collections.IDictionary lies = (System.Collections.IDictionary)typeof(Words).GetField("_lies", BindingFlags.NonPublic | BindingFlags.Instance).GetValue(_words);
                for (int i = 0; i <= Many; i++)
                {
                    object its = lies[i == Many ? 2 : 11 + i];
                    if ((bool)its.GetType().GetField("Crowded").GetValue(its)) { names[i] = default; continue; } // there is no room for it, and it fades
                    for (int k = 0; k < i; k++) if (names[i].Grow(-3f).Intersects(names[k].Grow(-3f))) over++;
                    foreach (Rect2 face in faces) if (names[i].Grow(-4f).Intersects(face.Grow(-4f))) faced++;
                }
            }
            Seen.Add(("names over heads make room for each other (" + over + ") and for faces (" + faced + "), and none jumps (" + jumped + ")", over < Long / 6 && faced < Long / 6 && jumped < 18f)); // of 15 pairs in each tick: only while two pass each other
            Anew();
            List<float> shown = new List<float>();
            for (; _words.Tick < 240; _words.Tick++) // the panel at the end lies over somebody from tick 60 to 120
            {
                _words.Begin(); _words.Name("Hanne", new Vector2(480f, 260f)); _words.Names();
                if (_words.Tick >= 60 && _words.Tick < 120) _words.End("The lamp burns", "12", "", "", "", 60);
                System.Collections.IDictionary all = (System.Collections.IDictionary)typeof(Words).GetField("_names", BindingFlags.NonPublic | BindingFlags.Instance).GetValue(_words);
                shown.Add((float)all["Hanne"].GetType().GetField("Shown").GetValue(all["Hanne"]));
            }
            Seen.Add(("a name that had no room goes, and comes back when there is room again", shown[50] == 1f && shown[115] == 0f && shown[200] == 1f));
            Anew();
            bool stands = true;
            for (int i = 0; i < 400; i++) // whatever a game wears
            {
                Color Any(int what) { return Color.FromHsv(Art.Any(i, what, 1), Art.Any(i, what, 2), Art.Any(i, what, 3)); }
                _words.Board = Any(1); _words.Ink = Any(2); _words.Gold = Any(3);
                Color trough = (Color)typeof(Words).GetProperty("Trough", BindingFlags.NonPublic | BindingFlags.Instance).GetValue(_words);
                stands &= Words.Apart(Words.Seen(_words.Gold, trough), trough) >= 3.5f && Words.Apart(Words.Seen(new Color("ff5a3c"), trough), trough) >= 3.5f;
            }
            Seen.Add(("what is full stands out from its trough, whatever colours a game has", stands));
            Anew();
            _words.Clear(new Vector2(480f, 120f), 90f); _words.Talk("Bruno", "Oh.", 9); _words.Line("a hint", 120f); _words.End("The lamp burns", "", "", "", "", 60);
        }

        private void Anew() { _words = new Words(this); _words.Screen.Begin(new Vector2(Stage.W, Stage.H)); _words.Screen.Bright = true; }

        /// <summary>How many ticks the name is there when somebody begins at this one, and whether a number came before it had gone.</summary>
        private (int There, bool Early) Named(int begins, string name = "The Lantern Fox")
        {
            Anew();
            int there = 0; bool early = false;
            for (; _words.Tick < 900; _words.Tick++)
            {
                _words.Title(name, _words.Tick >= begins && _words.Tick < 600, "a line", 176f); // from 600 on it is a further round, and nobody has begun it
                if (_words.Named > 0f) there = _words.Tick + 1;
                early |= _words.Named > 0f && After > 0f;
            }
            return (there, early || After < 1f);
        }

        public override void _Draw()
        {
            if (Seen.Count > 0) return;
            (int none, bool early) = Named(9999); (int late, bool early2) = Named(150); (int soon, bool early3) = Named(2);
            Seen.Add(("the name of the game goes by itself", none > 200 && none < 360));
            Seen.Add(("it goes when somebody begins", late > 150 && late < 200));
            Seen.Add(("whoever begins at once has read it all the same", soon > 90 && soon < 150));
            Seen.Add(("numbers and hints wait until it has gone, and then they come", !early && !early2 && !early3));
            Named(9999, "The Extraordinarily Long Journey of the Very Small Lantern Fox Through the Winter"); Named(9999, "Donaudampfschifffahrtsgesellschaftskapitaensmuetzenabzeichen");

            Anew();
            const string One = "Oh.", Three = "The night the dark came, I saw a small light climb up to the tower, and it never came down again. It looked just like your lantern, little fox.";
            float most = 0f, before = 0f; bool same = true;
            void Say(string says, int ticks, float y = 24f) { for (int i = 0; i < ticks; i++, _words.Tick++) { _words.Talk("Bruno", says, i / 2, y); if (i > 0) most = Mathf.Max(most, Mathf.Abs(Of("_high") - before)); before = Of("_high"); } }
            Say(One, 30); float one = Of("_high");
            Say(Three, 1); same = Of("_high") == one; Say(Three, 20); float three = Of("_high");
            Say(Three, 100); same &= Of("_high") == three;
            Seen.Add(("the board is as high as its rows", one == 92f && three == 156f));
            Seen.Add(("it does not change while the letters come, and softly from one line to the next", same && most > 1f && most < 12f));
            _words.Talk("Bruno", "", 0); _words.Tick++; Say(One, 1);
            Seen.Add(("a new talk begins with the height of its own first line", Of("_high") == 92f));

            Anew(); _words.Tick = 30; _words.Title("A name", false, "", 176f); _words.Tick = 60; _words.Talk("Bruno", One, 9, 380f);
            _words.Tick = 110; bool stays = _words.Named == 1f; _words.Talk("Bruno", One, 9); _words.Tick = 151;
            Seen.Add(("who speaks at the top has the room of the name, and who speaks below leaves it there", stays && _words.Named == 0f));
            _words.End("The lamp burns", "", "", "", "Space: once more", 60); _words.End("The lamp burns", null, "To be continued", "", "", 3); _words.End("Won", "3", "points", "", "Space", 60);
            Seen.Add(("an end without a number can be drawn", true));
            Makes();
        }
    }

    /// <summary>A whole view, twice: as a closed game comes back, and as it was for whoever saw each tick of it.</summary>
    private bool Lasts(int kind)
    {
        (string Name, Vector3 At)[][] ends = new (string, Vector3)[2][];
        for (int past = 0; past < 2; past++)
        {
            SimRunner runner = new SimRunner { Arguments = System.Array.Empty<string>(), Resting = true }; Root.AddChild(runner);
            Long view = new Long { Runner = runner, Kind = kind }; Root.AddChild(view);
            Action see = runner.Seen;
            if (past == 0) runner.Seen = () => { Ease.Ago = false; see(); };
            runner.Take(new Tape { Seed = 3, Tuning = runner.Tape.Tuning, Ticks = 4000 });
            Camera3D camera = view.Space.Camera;
            ends[past] = view.Space.FindChildren("*", "Node3D", true, false).OfType<Node3D>().Where(one => !camera.IsAncestorOf(one) && one.IsVisibleInTree())
                .Select(one => (one.GetPath().ToString(), one.GlobalPosition)).Append(("the camera looks", -camera.GlobalBasis.Z)).Append(("dark, light", new Vector3(view.Space.Dark, view.Space.Sun.LightEnergy, view.Space.Air.AmbientLightEnergy))).ToArray();
            runner.Free(); view.Free();
        }
        float most = 0f; int worst = 0;
        for (int i = 0; i < ends[0].Length; i++) if (ends[0][i].At.DistanceTo(ends[1][i].At) is float off && off > most) (most, worst) = (off, i);
        if (most > 0.01f) GD.Print(Long.Kinds[kind], ": ", most, " m, ", ends[0][worst], " and now ", ends[1][worst]);
        return ends[0].Length == ends[1].Length && most <= 0.01f;
    }

    /// <summary>For 42 seconds something has gone on that nobody has touched, and then the game was closed.</summary>
    private sealed partial class Long : Stage
    {
        public static readonly string[] Kinds = { "a talk", "an end at which the camera stands still", "a great moment", "a thing that went from hand to hand" };
        public readonly Space Space = new Space();
        public int Kind;
        private Figure _girl, _man, _child;
        private Node3D _loaf;

        protected override void Begin()
        {
            AddChild(Space);
            Space.Land(new Land(200, 3, Land.Isle(0, 0, 150, 4), Land.Hill(0, 20, 60, 26)), Colors.Green, Colors.Wheat, Colors.Gray);
            _girl = Space.Figure(Build.Child, 3); _man = Space.Figure(Build.Old, 4); _child = Space.Figure(Build.Child, 6);
            _child.Position = Space.At(4000, -33000); // nobody gives it a Go
            _loaf = Space.Ball(0.1f, Colors.Brown, Vector3.Zero, _girl.Hand);
        }

        protected override void Live()
        {
            bool over = Tick > 1500;
            int way = Math.Min(Tick, 1500) * 45;
            Vector3 her = Space.At(way / 7 - 2000, 36000 - way), him = Space.At(9000, -32000);
            _girl.Go(her, over ? him : null); _man.Go(him, her);
            if (Kind == 0 && over) { Space.Between(_girl.Head, _man.Head); _girl.Feels = "looks away"; _man.Talks = true; }
            else if (Kind == 2 && over) Space.Show(Space.At(0, 0), 14f);
            else if (Kind != 1) Space.Follow(her, 30f);
            else if (!over) Space.Glide(her, new Vector3(6f, 5f, 2f), 0.01f);
            if (!over) Space.Hour(12f + Tick / 200f);
            _child.Feels = Tick > 1700 ? "waves" : "";
            if (Kind == 3 && Tick == 300) _girl.Gives(_loaf, _man);
            if (Kind == 3 && Tick == 700) _man.Gives(_loaf, _child);
        }

        protected override void Paint() { }
        protected override void Write() { }
    }

    /// <summary>Two go the same way, one of them as in a closed game that goes on: what was long ago is only heard of.</summary>
    private bool Ago()
    {
        Land land = new Land(200, 3, Land.Isle(0, 0, 150, 4), Land.Hill(0, 20, 60, 26));
        string[] ends = new string[2];
        for (int past = 0; past < 2; past++)
        {
            Space space = new Space(); Root.AddChild(space); space.Land(land, Colors.Green, Colors.Wheat, Colors.Gray);
            Figure girl = space.Figure(Build.Child, 3), man = space.Figure(Build.Old, 5);
            Node3D loaf = space.Ball(0.1f, Colors.Brown, Vector3.Zero, man.Hand);
            MethodInfo lives = typeof(Space).GetMethod("Lives", BindingFlags.NonPublic | BindingFlags.Instance);
            for (int i = 1; i <= 4000; i++)
            {
                Ease.Ago = past == 1 && i <= 2800;
                int way = Math.Min(i, 2500) * 30;
                Vector3 her = space.At(way / 3 - 9000, 40000 - way); // over the hill, and there she stands
                girl.Go(her); man.Go(space.At(9000, -30000), face: her); girl.Eyes = man.Head;
                if (i == 1000) man.Gives(loaf, girl);
                if (i == 2000) girl.Take();
                space.Hour(12f + i / 400f);
                space.Follow(her, i < 2000 ? 0f : 90f);
                lives.Invoke(space, new object[] { i });
            }
            Ease.Ago = false;
            Vector3[] all = girl.FindChildren("*", "Node3D", true, false).Concat(man.FindChildren("*", "Node3D", true, false)).OfType<Node3D>().Select(one => one.GlobalPosition)
                .Concat(new[] { space.Camera.Position, girl.Rotation, man.Rotation, space.Camera.Rotation, new Vector3(space.Dark, space.Sun.LightEnergy, 0f) }).ToArray();
            ends[past] = string.Join(" ", all.Select(at => $"{at.X:0.00},{at.Y:0.00},{at.Z:0.00}").Append("holds " + girl.Hand.GetChildCount()));
            space.Free();
        }
        if (ends[0] != ends[1]) { GD.Print(ends[0]); GD.Print(ends[1]); }
        return ends[0] == ends[1] && ends[0].EndsWith("holds 1");
    }

    private async Task<List<string>> Moments(bool look)
    {
        SimRunner runner = new SimRunner(); Root.AddChild(runner);
        Moment m = new Moment { Runner = runner }; Root.AddChild(m);
        void Look(string what, bool so) { if (look) KeysTest.Look(what, so); }
        async Task Until(int tick) { while (m.Ticks < tick) await Frames(1); }
        await Until(20);
        Look("the game begins with what it is about, at once", Mathf.Abs(m.Seen.X - m.Tower.X) < 1f && m.Near < 0.7f && m.Eye.X > 15f && m.Loud == 0f);
        m.Walks = true; await Until(100);
        Look("the first step leads to who walks, and the words come back", m.Seen == Moment.Fox && m.Near == 1f && m.Loud == 1f && m.Eye == m.Behind);
        m.Walks = false; m.Does = 1; await Until(170);
        Look("all that matters is seen, down to the foot of the picture, and numbers and hints are gone", Mathf.IsEqualApprox(m.Near, 0.4f) && Mathf.IsEqualApprox(m.Seen.Y + 270f / m.Near, 540f) && m.Loud == 0f && m.Arrows == 0f);
        Look("what is said stays meanwhile", m.Said == 1f);
        Look("who stands near turns the head to it, and has her own eyes again after it", m.Head().DistanceTo(m.Before) > 0.3f && m.Girl.Eyes == m.Man.Head);
        m.Does = 0; await Until(240);
        Look("and afterwards the camera is back, and so are the words", m.Seen == Moment.Fox && m.Near == 1f && m.Loud == 1f && m.Arrows == 1f && m.Eye == m.Behind && m.Head().DistanceTo(m.Before) < 0.15f); // who stands about never holds quite still
        m.Does = 2; await Until(330);
        Look("in a talk both faces are below the board", m.Faces.All(at => at.X > 100f && at.X < 860f && at.Y > 190f && at.Y < 480f));
        Look("and on a slope as well, with no hill between", m.Eye.Y > m.Isle.High(m.Eye.X, m.Eye.Z) + 0.3f && m.Deep.All(at => at.X > 100f && at.X < 860f && at.Y > 190f && at.Y < 480f));
        m.Does = 3; await Until(420);
        Look("from one moment to the next it glides", m.Farthest < 1.2f);
        m.Does = 0; await Until(640);
        Look("the beginning comes only once", m.Seen == Moment.Fox && m.Eye == m.Behind);
        m.Does = 4; await Until(780);
        Look("of two lines in one tick the last one holds", Mathf.Abs(m.Near - 0.4f) < 0.01f && m.Eye.DistanceTo(m.Only) < 3f);
        List<string> all = m.All;
        m.Free(); runner.Free();
        runner = new SimRunner { TimeScale = 5f }; Root.AddChild(runner); // as in the first frame of a real game: it takes long, and the rules make some steps at once
        m = new Moment { Runner = runner }; Root.AddChild(m);
        await Until(20);
        Look("the game begins with what it is about, too, when its first frame is a slow one", Mathf.Abs(m.Seen.X - m.Tower.X) < 1f && m.Loud == 0f);
        m.Free();
        Still still = new Still { Runner = runner }; Root.AddChild(still);
        await Frames(20);
        Look("in a world of one picture a talk at its edge shows nothing beside it", still.Edge.X > -0.1f && still.Edge.X < 1f && still.Edge.Y > 1.4f);
        still.Free(); runner.Free();
        return all;
    }

    /// <summary>A girl goes into a house, talks with who lives there, and comes out again.</summary>
    private sealed partial class Visit : Stage
    {
        private static readonly Spots Village = new Spots(0, Spot.House("Hanne", 0, 60000, 0, 3));
        private static readonly Chamber Shop = new Chamber("Hanne", 6800, 4600, Trade.Clocks, Chamber.Door(-2500), Chamber.Window(0), Chamber.Stove(700, 270), Chamber.Table(300, 400), Chamber.Shelf(-1000, 90, 1), Chamber.Lamp(300, 400));
        private readonly Indoors _in = new Indoors(Village, Shop);
        private Space _space;
        private Figure _girl, _man;
        private int _x, _z, _turn;
        public bool Before, Inside, After, Muffled;
        public int Seen;
        public Vector2[] Faces = new Vector2[2];
        public string Fits = "";
        public int Ticks { get { return Tick; } }

        protected override void Begin()
        {
            _space = new Space(); AddChild(_space);
            _space.Land(new Land(200, 3, Land.Isle(0, 0, 150, 4)), Colors.Green, Colors.Wheat, Colors.Gray); _space.Build(Village);
            _girl = _space.Figure(Build.Child, 3); _man = _space.Figure(Build.Grown, 4); _space.In(Shop, _man);
            Village.Before("Hanne", out _x, out _z);
            foreach (Spot one in Shop.All.Where(one => one.Is == Built.Stove || one.Is == Built.Table || one.Is == Built.Shelf))
            {
                Model made = new Model(); Space.Furnish(made, one, Shop.Trade);
                Vector3 size = made.Mesh().GetAabb().Size;
                if (size.X > one.Wide / 1000f + 0.3f || size.Z > one.Deep / 1000f + 0.3f || size.Y < 0.5f || size.Y > 3f) Fits += one.Is + " " + size + " ";
            }
        }

        protected override void Live()
        {
            if (Tick == 20) _in.Go("Hanne");
            if (Tick == 200) _in.Go("");
            _in.Goes(ref _x, ref _z, ref _turn);
            if (Tick == 60) (_x, _z) = (-1500, 1500);
            _space.Hour(20f);
            _space.Follow(_space.At(_in, _x, _z), _turn);
            _space.In(_in, _girl);
            _girl.Go(_space.At(_in, _x, _z)); _man.Go(_space.At(Shop, -200, -1000), _girl.Position);
            if (Tick > 110 && Tick < 180) _space.Between(_girl.Head, _man.Head);
        }

        protected override void Paint()
        {
            bool room = _man.IsVisibleInTree();
            if (Tick > 8 && Tick < 20) Before = _space.Visible && !room && _girl.IsVisibleInTree();
            if (Tick > 88 && Tick <= 100) Inside = !_space.Visible && room && _girl.IsVisibleInTree();
            if (Tick > 238) After = _space.Visible && !room && _girl.IsVisibleInTree() && _girl.Position.Z > 50f;
            if (Tick > 88 && Tick <= 100) Muffled = AudioServer.IsBusEffectEnabled(AudioServer.GetBusIndex("Outside"), 0);
            if (Tick > 54 && Tick < 59 || Tick > 103 && Tick < 110)
                foreach (float side in new[] { -3.4f, 3.4f })
                    foreach (Vector3 corner in new[] { new Vector3(side, 0f, 2.3f), new Vector3(side, 2.6f, 2.3f), new Vector3(side, 2.6f, -2.3f) })
                        if (new Rect2(0f, 0f, 960f, 540f).HasPoint(_space.On(corner))) Seen++; else Seen = -9999;
            if (Tick > 168 && Tick < 179) (Faces[0], Faces[1]) = (_space.On(_girl.Head), _space.On(_man.Head));
        }

        protected override void Write() { }
    }

    private void Railway()
    {
        Track line = new Track(4, 40, Track.Stop("here", -130, 0, 30), Track.Via(-60, 10), Track.Via(10, -5), Track.Stop("there", 130, 0, 30));
        Land land = new Land(300, 3, Land.Isle(0, 0, 600, 5), Land.Hill(-50, 5, 60, -14), Land.Hill(40, 0, 90, 36), Land.Rail(line));
        Space way = new Space(); Root.AddChild(way);
        way.Land(land, Colors.Green, Colors.Wheat, Colors.Gray); way.Rails(line); way.Halt(line, "here");
        Wagon coach = way.Coach(line, Colors.Red);
        Figure girl = way.Figure(Build.Child, 3);
        girl.Go(way.At(-120000, 3000)); girl.Step(0);
        coach.Go(20000);
        Vector3 before = girl.GlobalPosition;
        coach.Takes(girl);
        Look("who gets in stands where she stood", girl.GlobalPosition.DistanceTo(before) < 0.01f);
        float off = 0f, low = 9f, wall = 0f, lies = 0f, slips = 0f; bool bridge = false, tunnel = false;
        for (int i = 0; i < 520; i++)
        {
            int at = 20000 + i * 400;
            coach.Go(at); girl.Go(coach.In(700, 1500)); girl.Step(i);
            Track.Place there = line.Car(at, 5600); there.Beside(700, 1500, out int x, out int z);
            if (i > 0) { off = Mathf.Max(off, new Vector2(girl.GlobalPosition.X - x / 1000f, girl.GlobalPosition.Z - z / 1000f).Length()); slips = Mathf.Max(slips, girl.GetChild<Node3D>(3).Position.DistanceTo(before)); }
            before = girl.GetChild<Node3D>(3).Position; // her shoe, as seen in the carriage
            lies = Mathf.Max(lies, Mathf.Abs(coach.Position.Y - there.High / 1000f));
            way.Along(line, at + 5300, 7f, 4f, 2.5f);
            Vector3 eye = way.Camera.Position;
            int near = line.Near((int)(eye.X * 1000f), (int)(eye.Z * 1000f), out int beside);
            bridge |= line.Is(at) == Runs.Bridge; tunnel |= line.Is(at) == Runs.Tunnel;
            bool inside = line.Is(near) == Runs.Tunnel || line.Is(near - 2000) == Runs.Tunnel || line.Is(near + 2000) == Runs.Tunnel; // in its mouth, where the hill is cut open
            if (inside) wall = Mathf.Max(wall, Mathf.Abs(beside / 1000f)); else low = Mathf.Min(low, eye.Y - way.High(eye.X, eye.Z));
        }
        GD.Print("in the carriage ", off, " beside her seat at most; the camera ", low, " over the ground at least, ", wall, " beside the middle of the tunnel");
        Look("who is in a carriage goes along with it, over a bridge and through a tunnel", bridge && tunnel && off < 0.05f && lies < 0.01f && slips < 0.03f);
        Look("the camera beside it is never in a hill or in the wall of a tunnel", low > 0.3f && wall < 2f);
        way.Window(coach, coach.In(-300, 0, 1.25f), coach.In(6000, 800, 1f));
        Look("the camera looks out of its window", way.Camera.GlobalPosition.DistanceTo(coach.World(coach.In(-300, 0, 1.25f))) < 0.01f);
        Look("the hill is open where the tunnel begins", way.GetChildren().OfType<MeshInstance3D>().Any(one => one.MaterialOverride is ShaderMaterial made && made.Shader.Code.Contains("discard")));
        coach.Out(girl);
        Look("and outside she goes by places of the world again", girl.GetParent() == way && girl.Ground != null);
        way.Free();
    }

    private sealed partial class Moment : Stage
    {
        public static readonly Vector2 Fox = new Vector2(700f, 270f);
        public Vector2 Tower = new Vector2(2000f, 200f), Seen;
        public Vector3 Eye, Behind, Before, Only;
        public Vector2[] Faces = new Vector2[2], Deep = new Vector2[2];
        public Space Isle;
        public Figure Girl, Man;
        public float Near, Loud, Arrows, Said, Farthest;
        public bool Walks;
        public int Does;
        public readonly List<string> All = new List<string>();
        public int Ticks { get { return Tick; } }
        public Vector3 Head() { return Neck(Girl).GlobalBasis.Z; }

        protected override void Begin()
        {
            Wide = 5000f;
            Isle = new Space(); AddChild(Isle);
            Isle.Land(new Land(200, 3, Land.Isle(0, 0, 150, 4), Land.Hill(0, 20, 60, 26)), Colors.Green, Colors.Wheat, Colors.Gray);
            Girl = Isle.Figure(Build.Child, 3); Man = Isle.Figure(Build.Grown, 4);
        }

        protected override void Live()
        {
            Glide(Fox, 1f);
            Vector3 her = Isle.At(0, 60000), him = Isle.At(1500, 58500);
            Girl.Go(her, face: him); Man.Go(him, face: her); Girl.Eyes = Man.Head;
            Isle.Glide(her, new Vector3(0f, 4f, 9f), 1f);
            if (Tick < 3) Behind = Isle.Camera.Position;
            Vector2 a = new Vector2(600f, 380f), b = new Vector2(800f, 400f);
            Vector3 eye = Isle.Camera.Position;
            if (Does == 1) { Show(new Vector2(2500f, 300f), 2400f); Isle.Show(Isle.At(40000, 60000, 3f), 60f); }
            else if (Does == 2) { Between(a, b); Isle.Between(Girl.Head, Man.Head); }
            else if (Does == 3) Isle.Show(Man.Head, 5f);
            else if (Does == 4)
            {
                Vector3 far = Isle.At(40000, 60000, 3f);
                Between(a, b); Show(new Vector2(2500f, 300f), 2400f);
                Isle.Between(Girl.Head, Man.Head); Isle.Show(far, 60f, Vector3.Back);
                Only = far + Vector3.Back * 30f / (Mathf.Tan(Mathf.DegToRad(Isle.Fov) * 0.5f) * W / H);
            }
            Open(Tower, 1500f, Walks); Isle.Open(Isle.At(30000, 60000), 20f, Walks);
        }

        protected override void Paint()
        {
            if (Tick > 80 && Tick < 100) Before = Head();
            (Seen, Near, Arrows) = (Look, Zoom, Dots.Loud);
            if (Does == 3) Farthest = Mathf.Max(Farthest, Eye.DistanceTo(Isle.Camera.Position));
            Eye = Isle.Camera.Position;
            Faces[0] = (new Vector2(600f, 380f) - Look) * Zoom + new Vector2(480f, 270f); Faces[1] = (new Vector2(800f, 400f) - Look) * Zoom + new Vector2(480f, 270f);
            if (Does == 2) { Deep[0] = Isle.On(Girl.Head); Deep[1] = Isle.On(Man.Head); }
            if (All.Count < Tick) All.Add(Tick + " " + Look + Zoom + Isle.Camera.Transform + Head());
        }

        protected override void Write()
        {
            Loud = Words.Loud;
            using Art.Aloud stays = new Art.Aloud(Words.Screen);
            Said = Words.Loud;
        }
    }

    private void Feelings(Space space)
    {
        Words words = new Words(_runner.GetParent().FindChildren("*", "Node2D", true, false).OfType<Node2D>().First());
        Look("a face that fits comes first, then the plain one, then none", words.Face("Owl", "looks away") == "talk-owl-looks-away" && words.Face("Owl", "sad") == "talk-owl" && words.Face("Fox", "sad") == "" && words.Face("Owl", "") == "talk-owl");

        float shift = 0f, least = 9f; string alike = "";
        Node3D[] Joints(Figure one) { return one.GetChild(0).GetChildren().OfType<MeshInstance3D>().TakeLast(2).Select(arm => arm.GetChild<Node3D>(0)).Prepend(Neck(one)).ToArray(); } // the head and both forearms
        float[] Stance(string way, Build build, float sits, Holds holds = Holds.Nothing)
        {
            Figure one = space.Figure(build, 6, holds: holds);
            Vector3[] shoes = null;
            for (int i = 0; i < 120; i++)
            {
                one.Go(new Vector3(20f, 0f, 20f)); one.Sits = sits; one.Feels = i < 30 ? "" : way; one.Step(i);
                Vector3[] now = { one.GetChild<Node3D>(3).GlobalPosition, one.GetChild<Node3D>(6).GlobalPosition };
                if (i >= 30 && sits == 0f) for (int k = 0; k < 2; k++) shift = Mathf.Max(shift, now[k].DistanceTo(shoes[k]));
                shoes = now;
            }
            return Joints(one).SelectMany(part => new[] { part.GlobalPosition, 0.3f * part.GlobalBasis.Y, 0.3f * part.GlobalBasis.Z }).SelectMany(at => new[] { at.X, at.Y, at.Z }).ToArray();
        }
        foreach ((Build build, float sits, Holds holds) in new[] { (Build.Child, 0f, Holds.Nothing), (Build.Stout, 0f, Holds.Lantern), (Build.Old, 0.45f, Holds.Nothing) })
        {
            float[][] all = Talk.Ways.Prepend("").Select(way => Stance(way, build, sits, holds)).ToArray();
            for (int a = 0; a < all.Length; a++)
                for (int b = 0; b < a; b++)
                {
                    float far = all[a].Zip(all[b], (x, y) => Mathf.Abs(x - y)).Max();
                    if (far < least) { least = far; alike = build + ", " + Talk.Ways.Prepend("nothing").ElementAt(a) + " and " + Talk.Ways.Prepend("nothing").ElementAt(b); }
                }
        }
        GD.Print("two ways differ by ", least, " at least (", alike, "), and the feet moved by ", shift);
        Look("each way is seen in the body, also of who sits or holds something, and the feet stay where they are", least > 0.1f && shift < 0.001f);
        string wrong = "";
        try { space.Figure(Build.Child, 3).Feels = "cross"; } catch (ArgumentException e) { wrong = e.Message; }
        Look("a way that nobody knows is refused with the names of all", Talk.Ways.All(wrong.Contains));

        Figure gives = space.Figure(Build.Stout, 1, holds: Holds.Lantern), takes = space.Figure(Build.Child, 2);
        Node3D bowl = space.Group(Vector3.Zero, gives);
        float jump = 0f; Vector3 lay = Vector3.Zero;
        for (int i = 0; i < 160; i++)
        {
            gives.Go(new Vector3(40f, 0f, 0f), new Vector3(41.4f, 0f, 0f)); takes.Go(new Vector3(41.4f, 0f, 0f), new Vector3(40f, 0f, 0f));
            if (i == 60) gives.Gives(bowl, takes);
            gives.Step(i); takes.Step(i);
            if (i > 75) jump = Mathf.Max(jump, bowl.GlobalPosition.DistanceTo(lay));
            lay = bowl.GlobalPosition;
        }
        GD.Print("what is given moves by ", jump, " in a tick at most");
        Look("what somebody gives is in the other's hand, and did not jump there", bowl.GetParent() == takes.Hand && bowl.Position.Length() < 0.02f && jump < 0.12f);
        float low = Joints(takes)[1].GlobalPosition.Y;
        for (int i = 160; i < 260; i++) { takes.Go(new Vector3(41.4f, 0f, 0f), new Vector3(40f, 0f, 0f)); takes.Feels = "waves"; takes.Step(i); }
        Look("who was given something waves with the other hand", Joints(takes)[1].GlobalPosition.Y > low + 0.15f);

        Figure stands = space.Figure(Build.Grown, 9), comes = space.Figure(Build.Child, 10);
        stands.Position = new Vector3(60f, 0f, 0f); // nobody gives it a Go
        float lives = 0f, turned = 0f, slips = 0f;
        Node3D head = Joints(stands)[0]; Vector3 was = Vector3.Zero, foot = Vector3.Zero;
        for (int i = 0; i < 900; i++)
        {
            comes.Go(new Vector3(i < 600 ? 70f : 70f - Mathf.Min(8.5f, (i - 600) * 0.05f), 0f, 1.5f));
            stands.Step(i); comes.Step(i);
            if (i == 30) { was = head.GlobalPosition; foot = stands.GetChild<Node3D>(3).GlobalPosition; }
            if (i > 30 && i < 600) lives = Mathf.Max(lives, head.GlobalPosition.DistanceTo(was));
            if (i > 30) slips = Mathf.Max(slips, stands.GetChild<Node3D>(3).GlobalPosition.DistanceTo(foot));
            if (i == 800) turned = head.GlobalBasis.Z.Dot((comes.Head - stands.Head).Normalized());
        }
        GD.Print("who stands about moves the head by ", lives, ", the foot by ", slips, ", and looks at who comes by ", turned);
        Look("who stands about stays where it was put, shifts its weight, and looks at whoever comes near", stands.Position.X == 60f && lives > 0.01f && lives < 0.2f && slips < 0.001f && turned > 0.9f);
    }

    /// What the head turns on: the one part of the body that is no mesh
    private static Node3D Neck(Figure one) { return one.GetChild(0).GetChildren().OfType<Node3D>().First(part => !(part is MeshInstance3D)); }

    private sealed partial class Still : Stage
    {
        public Vector2 Edge; // what is seen at the left of the picture, and how near
        protected override void Live() { Between(new Vector2(40f, 430f), new Vector2(150f, 420f)); }
        protected override void Paint() { Edge = new Vector2(Look.X - W * 0.5f / Zoom, Zoom); }
        protected override void Write() { }
    }

    /// <summary>Snow, rain, mist, steam and dust in three dimensions. A shader that Godot cannot read is an error of the whole test.</summary>
    private async Task InTheAir()
    {
        static T Of<T>(object it, string name) { return (T)it.GetType().GetField(name, BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Instance).GetValue(it); }
        Evening windy = null;
        async Task Lasts() { for (int ends = windy.Ticks + 160; windy.Ticks < ends;) await Frames(1); }
        windy = new Evening { Runner = _runner }; Root.AddChild(windy);
        Space air = new Space(); windy.AddChild(air); air.Hour(22f);
        float Much(int kind) { return Of<float>(Of<Array>(air, "_falls").GetValue(kind), "Much"); }
        Node3D engine = air.Group(Vector3.Zero);
        Trail steam = air.Steam(Vector3.Up, engine), dust = air.Dust(Vector3.Zero, engine);
        air.Foam(Vector3.Zero, engine); air.Spray(Vector3.Zero); air.Sparks(Vector3.Zero); air.Flag(Vector3.Zero, Colors.Red); air.Washing(Vector3.Zero, new Vector3(4f, 0f, 1f));
        air.Lamp(Vector3.Up, 5f, Colors.Orange); air.Roof(new Vector3(2f, 2f, 6f), Vector3.Zero, engine);
        air.Rain(); air.Leaves(); air.Mist(4f); air.Fireflies();
        windy.Each = () => air.Snow();
        Look("what Begin asks for is in the air at once", Much(1) == 1f);
        await Lasts();
        Look("steam rises from what stands still, and dust does not", Of<int>(steam, "_number") > 20 && Of<int>(dust, "_number") == 0);
        Look("it stays, and what Live asks for comes softly", Much(0) > 0.9f && Much(1) == 1f);
        windy.Each = () => engine.Position += new Vector3(0.1f, 0f, 0f);
        await Lasts();
        Look("what Live does not ask for any more goes, and what Begin has asked for stays", Much(0) < 0.05f && Much(1) == 1f);
        Look("it gives off dust as soon as it moves", Of<int>(dust, "_number") > 20);
        windy.Free();
    }

    private sealed partial class Evening : Stage
    {
        public Action Each;
        public bool Dark;
        public Vector2 Near, Away, Moon, There;
        public readonly Material Own = new CanvasItemMaterial();
        public int Ticks { get { return Tick; } }
        public double Blown { get { return Of<double[]>(Weather, "_blown")[0]; } }
        public float Dimmest { get { return Of<float[]>(Of<Light>(this, "_light"), "_red").Min(); } } // of what is still dark: less than nothing turns round
        private static T Of<T>(object it, string name) { return (T)(it is Stage ? typeof(Stage) : it.GetType()).GetField(name, BindingFlags.NonPublic | BindingFlags.Instance).GetValue(it); }
        protected override void Begin() { Material = Own; }
        public void Go(float by) { Look.X += by; }
        protected override void Live() { Each?.Invoke(); }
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
    private static Vector2 _mouse;
    private static void Mouse(Vector2 at) { _mouse = at; Input.ParseInputEvent(new InputEventMouseMotion { Position = at, GlobalPosition = at }); }
    private static void Button(bool down) { Input.ParseInputEvent(new InputEventMouseButton { Position = _mouse, GlobalPosition = _mouse, ButtonIndex = MouseButton.Left, Pressed = down }); }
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
        for name in ("talk-owl", "talk-owl-looks-away"):
            (game / "Assets/Art" / (name + ".svg")).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 148 160"><circle cx="74" cy="80" r="60" fill="#a98"/></svg>', encoding="utf-8")
        self.assertIsNone(godot_run.prepare(GODOT, game, folder / "made"))
        ran = godot_run.windowless(GODOT, folder / "made", "--fixed-fps", "60", "--script", "res://Assets/Tests/KeysTest.cs", timeout=150,
                                   log=folder / "godot.log", also=godot_run._apart(folder / "home"))
        self.assertIsNone(godot_run.verdict(ran, "the game"), ran.out + ran.err)
        self.assertEqual(ran.out.count("\nso: "), KEYS.count("Look(\"") + 3 + 5 + 3 + KEYS.count("Seen.Add(("), ran.out)  # one of them looks at four keys, one at six ways to take what is offered, one at four kinds of a long while


if __name__ == "__main__":
    unittest.main()
