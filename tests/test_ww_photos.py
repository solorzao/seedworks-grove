"""Photographs of real rock, bark, planks and ground in the looks that are as real as it gets: Assets/Game/Kit/Photos.cs wears what tools/photos.py lays into a game.

The first class only reads. The second builds the small game of a sketch with pictures that are made here, one of them damaged, one of another size, one without its heights, and starts it in three looks.
The third draws rock and cobbles that wear them. No test uses the network.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run
import photos
from test_ss_real import GROUND, KIT, SCENE, text
from test_ss_water import light, rows
from test_u_sketch_kit import lay

# Pictures of 64 points, which Godot writes itself: squares, half of them four times as bright as the others. The red, green and blue of the bright ones are beside each name
MAKE = '''extends SceneTree
func _initialize() -> void:
	var to: String = OS.get_cmdline_user_args()[0]
	for word in OS.get_cmdline_user_args().slice(1):
		var said := word.split(":")
		DirAccess.make_dir_recursive_absolute(to + "/" + said[0])
		var bright := Color(said[1])
		for what in ["colour", "normal", "arm", "height"]:
			var image := Image.create(int(said[2]), 64, false, Image.FORMAT_RGB8)
			for y in 64:
				for x in int(said[2]):
					var high := (x / 8 + y / 8) % 2 == 0
					var colour := bright if high else bright.srgb_to_linear() * 0.25
					if what == "colour" and not high: colour = Color(colour.r, colour.g, colour.b).linear_to_srgb()
					elif what == "normal": colour = Color(0.3 if x % 8 == 7 else 0.7 if x % 8 == 0 else 0.5, 0.5, 0.9)
					elif what == "arm": colour = Color(1.0 if high else 0.5, 0.8, 0.0)
					elif what == "height": colour = Color.WHITE if high else Color.BLACK
					image.set_pixel(x, y, colour)
			if image.save_jpg(to + "/" + said[0] + "/" + what + ".jpg", 0.95) != OK: push_error(what)
	quit()
'''
GOOD = {"grass": "9fae3c", "pasture": "9fae3c", "rock": "3050e0", "cliffs": "3050e0", "forest": "a08060", "sand": "d0c0a0", "stone": "b0a890", "cobbles": "b0a890", "tiles": "c06040", "planks": "a08058", "bark": "806850", "brick": "c05a40"}

# What the scene of test_ss_real asks for, and then two numbers that only the game itself can say
TELLS = '''
        private static void Tells()
        {
            const System.Reflection.BindingFlags Hidden = System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.Public;
            foreach (string name in new[] { "PaintedShader", "GroundShader", "CobbleShader" })
                GD.Print($"wears {name} {((Shader)typeof(Space).GetField(name, Hidden).GetValue(null)).Code.Contains("photos_seen")}");
            Color game = new Color(0.1f, 0.4f, 0.1f).LinearToSrgb(), met = Photos.HalfWay("grass", game, 1f, 0.5f).SrgbToLinear();
            GD.Print(FormattableString.Invariant($"met {met.R:0.0000} {met.G:0.0000} {met.B:0.0000}"));
            if (!Photos.Has("grass")) return;
            Array all = (Array)typeof(Photos).GetMethod("Listed", Hidden).Invoke(null, null);
            foreach (object one in all)
            {
                string name = (string)one.GetType().GetField("Name").GetValue(one);
                try { typeof(Photos).GetMethod("Develop", Hidden).Invoke(null, new[] { one, 64 }); } catch (System.Reflection.TargetInvocationException) { continue; }
                foreach (string which in new[] { "Seen", "Felt" })
                {
                    byte[] data = ((Image)one.GetType().GetField(which).GetValue(one)).GetData(); // the last four of it are its smallest size: one point for all
                    GD.Print($"{which} {name} {data[^4]} {data[^3]} {data[^2]} {data[^1]}");
                }
            }
        }
'''


class ReadTests(unittest.TestCase):
    def test_the_kit_and_the_table_know_the_same_materials(self):
        names = re.findall(r'"(\w+)"', re.search(r"string\[\] Names = \{(.*?)\}", text("Photos"))[1])
        self.assertEqual(set(names), set(photos.table()["materials"]))

    def test_they_go_into_the_program_and_a_game_without_them_is_built_as_before(self):
        project = (REPO / "templates/godot-game/Game.csproj").read_text(encoding="utf-8")
        self.assertIn("""Include="Assets/Photos/PHOTOS.txt" LogicalName="Text/PHOTOS" Condition="Exists('Assets/Photos/PHOTOS.txt')" />""", project)
        self.assertIn('Include="Assets/Photos/*/*.jpg" LogicalName="Photos/%(RecursiveDir)%(Filename)" />', project)
        self.assertFalse((REPO / "templates/godot-game/Assets/Photos").exists())

    def test_only_the_true_looks_ever_ask_for_them(self):
        """Every other look keeps each of its points: nothing is read before Truly, and without that no colour and no shader changes."""
        loads = [path.stem for path in KIT.glob("*.cs") if "Photos.Load(" in path.read_text(encoding="utf-8")]
        self.assertEqual(loads, ["Surfaces"])
        self.assertIn("Photos.Load(Modest);", text("Surfaces").partition("internal void Truly()")[2].partition("PaintedShader.Code")[0])
        code = text("Photos")
        for words in ('if (!Any || Array.Find(_all, one => one.Name == name) is not Photo photo) return of;', 'if (!Any) return;', 'return Any ? Layers + Looking : "";', "if (!_listed) return;"):
            self.assertIn(words, code)

    def test_no_name_of_theirs_is_one_of_the_shader_they_lie_in(self):
        """Two builders had both called a number "sands", and with photographs there was no ground."""
        kit = text("Surfaces") + text("Foliage") + text("Rails")
        for piece in ("Grounds", "Thing"):
            words = re.search(r'string %s = @"(.*?)\n";' % piece, text("Photos"), re.S)[1]
            names = set(re.findall(r"\b(?:float|bool|vec[234]|Photo) (\w+)(?= =|;)", words)) | set(re.findall(r", (\w+) = ", words))
            self.assertGreater(len(names), 6, piece)
            for name in names - {"on", "painted"}:  # these two are meant: the shader goes on with them
                self.assertNotRegex(kit, r"\b%s\b" % name, piece)

    def test_the_same_game_is_always_the_same_picture(self):
        self.assertNotRegex(text("Photos"), r"\bTIME\b|GD\.Rand|new Random|DateTime")


def dress(game, folder):
    """Made photographs in a game: good ones, and each fault that one can have."""
    to = game / "Assets/Photos"
    to.mkdir()
    (to / ".gdignore").write_text("")
    maker = folder / "maker"
    maker.mkdir()
    (maker / "project.godot").write_text("config_version=5\n", encoding="utf-8")
    (maker / "make.gd").write_text(MAKE, encoding="utf-8")
    wanted = {**GOOD, "path": "b09a80", "snow": "e0e4f0", "plaster": "b0b0b0"}
    ran = subprocess.run([GODOT, "--headless", "--path", str(maker), "--script", str(maker / "make.gd"), "--", str(to),
                          *("%s:%s:%d" % (name, colour, 48 if name == "sand" else 64) for name, colour in wanted.items())], capture_output=True, text=True, timeout=300)
    if len(list(to.glob("*/*.jpg"))) != 4 * len(wanted):
        raise AssertionError(ran.stdout + ran.stderr)
    (to / "stone/height.jpg").unlink()  # not every photograph has one
    half = (to / "path/normal.jpg").read_bytes()
    (to / "path/normal.jpg").write_bytes(half[:len(half) // 2])
    (to / "plaster/arm.jpg").write_bytes(b"<html>not found</html>")
    lines = ["%s: made_here, %s m, %s" % (name, 15.0 if name in ("pasture", "cliffs") else 2.0, 0 if name == "snow" else 1) for name in sorted(wanted)]
    (to / "PHOTOS.txt").write_text("\n".join([*lines, "iron: made_here, 2.0 m, 0.5", "moon: made_here, 2.0 m, 0.5", "words", "cloth: nothing"]) + "\n", encoding="utf-8")


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "there is no Godot here, or dotnet is not installed")
class WornTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        game = lay(cls.folder / "game")
        words = "            _space.Rain(0.5f);\n"
        if SCENE.count(words) != 1:
            raise AssertionError("the scene has changed")
        scene = SCENE.replace(words, words + "            Tells();\n").replace("        /// <summary>How far the lowest point", TELLS + "        /// <summary>How far the lowest point", 1)
        (game / "Assets/Game/SketchView.cs").write_text(scene, encoding="utf-8")
        dress(game, cls.folder)
        wrong = godot_run.prepare(GODOT, game, cls.folder / "made")
        if wrong:
            raise AssertionError(wrong)
        cls.said, cls.wrong = {}, {}
        for style in ("", "real", "model"):
            ran = godot_run.run([GODOT, "--headless", "--path", cls.folder / "made", "--audio-driver", "Dummy", "--fixed-fps", "60", "--quit-after", "60"],
                                cls.folder, 300, also={**godot_run._apart(cls.folder / "home"), "STUDIO_STYLE": style})
            cls.said[style], cls.wrong[style] = ran.out, godot_run.verdict(ran, style or "the toy world")

    def test_a_scene_with_one_of_each_thing_starts_and_no_shader_is_wrong(self):
        self.assertEqual(self.wrong, {"": None, "real": None, "model": None})
        for style in ("real", "model"):
            self.assertEqual(set(re.findall(r"^wears (\w+) True$", self.said[style], re.M)), {"PaintedShader", "GroundShader", "CobbleShader"}, style)

    def test_what_is_damaged_is_left_out_and_said_once(self):
        for style in ("real", "model"):
            self.assertEqual(sorted(re.findall(r"^photos: (.*)$", self.said[style], re.M)),
                             ["iron is left out. There is no colour.jpg.", "path is left out. Its normal.jpg is damaged.", "plaster is left out. Its arm.jpg is damaged."], style)

    def test_the_log_says_which_a_game_needs(self):
        """tools/photos.py lays only those into it. What is asked for and damaged is asked for all the same."""
        for style in ("real", "model"):
            last = re.findall(r"^\[photos\] (.*)$", self.said[style], re.M)[-1].split()
            self.assertEqual(last, sorted(last))
            self.assertEqual(set(last), {"bark", "brick", "cliffs", "forest", "grass", "pasture", "path", "planks", "plaster", "rock", "sand", "stone", "tiles"}, style)

    def test_every_other_look_knows_nothing_of_them(self):
        self.assertNotRegex(self.said[""], r"(?m)^photos: |^\[photos\]|^wears \w+ True$")
        self.assertIn("met 0.1000 0.4000 0.1000", self.said[""])

    def test_the_colour_of_the_game_and_that_of_the_photograph_meet_half_way(self):
        met = [float(n) for n in re.search(r"^met ([\d. ]+)$", self.said["real"], re.M)[1].split()]
        own = [(((int("9fae3c"[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4) * 0.625 for i in (0, 2, 4)]  # half of it is as bright as this, and half a quarter of that
        bright = [0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] for c in (met, (0.1, 0.4, 0.1), own)]
        self.assertAlmostEqual(bright[0], (bright[1] + bright[2]) / 2, delta=0.006)
        self.assertGreater(met[0] / met[1], 0.1 / 0.4 * 1.2)  # it is redder than the game's green, and greener than the photograph
        self.assertLess(met[0] / met[1], own[0] / own[1])

    def test_from_far_away_it_is_as_bright_as_near_and_leans_no_way(self):
        """A photograph only says how each of its grains differs from the mean of them all. That mean is a quarter in light, 137 in the numbers of a picture."""
        seen = {name: [int(n) for n in rest.split()] for name, rest in re.findall(r"^Seen (\w+) ([\d ]+)$", self.said["real"], re.M)}
        felt = {name: [int(n) for n in rest.split()] for name, rest in re.findall(r"^Felt (\w+) ([\d ]+)$", self.said["real"], re.M)}
        self.assertEqual(set(seen), set(GOOD) | {"snow"})
        for name, (red, green, blue, _) in seen.items():
            for colour in (red, green, blue):
                self.assertAlmostEqual(colour, 114 if name == "cliffs" else 137, delta=3, msg=name)  # a cliff is darker: what a game calls rock are its ledges
            self.assertAlmostEqual(felt[name][0], 128, delta=2, msg=name)
            self.assertAlmostEqual(felt[name][1], 128, delta=2, msg=name)


@unittest.skipUnless(GODOT and shutil.which("dotnet") and shutil.which("xvfb-run"), "there is no Godot here, or dotnet or xvfb-run is not installed")
class DrawnTests(unittest.TestCase):
    def test_rock_and_cobbles_wear_them_and_no_four_pixels_share_one_slope(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        game = lay(folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(GROUND, encoding="utf-8")
        dress(game, folder)
        self.assertIsNone(godot_run.prepare(GODOT, game, folder / "made"))
        (folder / "seen").mkdir()
        ran = subprocess.run([shutil.which("xvfb-run"), "-a", "-s", "-screen 0 320x180x24", GODOT, "--path", str(folder / "made"), "--resolution", "320x180", "--audio-driver", "Dummy",
                              "--fixed-fps", "60", "--script", str(REPO / "tools/godot_picture.gd"), "--", f"--picture={folder / 'seen'}.png", f"--each={folder / 'seen'}", "--ticks=10,20"],
                             capture_output=True, text=True, timeout=900, env={**os.environ, "STUDIO_STYLE": "real"})
        self.assertNotRegex(ran.stdout + ran.stderr, r"SHADER ERROR|ERROR:|Unhandled")
        for tick, what in ((20, "cobbles"), (10, "rock")):
            colours = rows(folder / "seen" / f"{tick}.png")
            picture = [[light(colour) for colour in row] for row in colours]
            for way, lines in (("across", picture), ("down", list(zip(*picture)))):
                inside, between = (sum(abs(line[i + 1] - line[i]) for line in lines for i in range(first, len(line) - 2, 2)) for first in (0, 1))
                self.assertGreater(between, len(lines) * len(lines[0]) * 2, what)  # squares, one four times as bright as the other, are seen
                self.assertGreater(inside / between, 0.75, "%s, %s" % (what, way))
        red, _, blue = (sum(colour[i] for row in colours for colour in row) for i in range(3))
        self.assertGreater(blue, red)  # the rock of this photograph is blue, and that of the game is not


if __name__ == "__main__":
    unittest.main()
