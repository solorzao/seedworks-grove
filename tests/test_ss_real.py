"""As real as it gets, and a photographed miniature: every shader of the kit has its true one, and without these styles nothing knows of them.

The first class only reads the kit. The second builds the small game of a sketch with a scene in which there is one of each kind of thing, and looks at its pictures.
"""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run
import palette
from test_u_sketch_kit import lay

KIT = REPO / "templates/godot-game/Assets/Game/Kit"

# One of each kind of thing on a land with a shore, beside each other before the camera
SCENE = '''using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public static class Shore { public static readonly Land Land = new Land(120, 5, Game.Sim.Land.Isle(0, 0, 60, 4), Game.Sim.Land.Path(3, -20, -10, 20, -10)); public static readonly Spots Wood = Land.Strew(1, 12, 0, -14, 30); }
    public sealed partial class SketchView : Stage
    {
        private Space _space; private Figure _man;
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space); _space.Hour(HOUR);
            Color grass = new Color("86ab55");
            _space.Land(Shore.Land, grass, new Color("dccb9c"), new Color("9a8f8c")); _space.Sea(new Color("7fd0c4"), new Color("2b7fa6")); _space.Grass(grass, Colors.Gold);
            _space.Strew(Shore.Wood, _space.TreeMesh(Trees.Round, 0));
            foreach (Trees kind in new[] { Trees.Round, Trees.Fir, Trees.Birch }) _space.Tree(_space.At(-9000 + 2500 * (int)kind, -4000), kind, 1);
            _space.House(_space.At(4000, -3000), 0f, 3); _space.Post(_space.At(0, 2000)); _space.Boat(new Vector3(0f, 0f, 45f), 20f);
            _space.Ball(0.5f, Colors.Tomato, _space.At(-2000, 3000, 0.5f)); _space.Animal(Beast.Dog).Go(_space.At(-3000, 4000));
            _man = _space.Figure(Build.Old, 2, coat: new Color("2b3040"));
            _space.Rain(0.5f);
        }
        protected override void Live()
        {
            _man.Go(_space.At(0, 4000));
            _space.Camera.LookAtFromPosition(new Vector3(-2f, 8f, 17f), new Vector3(-1f, 4f, -2f), Vector3.Up);
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''


def text(name):
    return (KIT / (name + ".cs")).read_text(encoding="utf-8")


class ReadTests(unittest.TestCase):
    def test_whoever_chooses_sees_them_for_three_dimensions_and_is_told_that_a_drawing_cannot_become_real(self):
        listed = json.loads((REPO / "catalog/styles.json").read_text(encoding="utf-8"))
        for name, made in (("real", "RealStyle"), ("model", "ModelStyle")):
            self.assertIn('["%s"] = () => new %s()' % (name, made), text("Style"))
            self.assertEqual(listed[name]["for"], "deep")
        self.assertIn("A flat drawing cannot become real.", " ".join(listed["real"]["draw"]))

    def test_without_these_styles_no_surface_is_changed(self):
        self.assertIn("internal virtual bool Real { get { return false; } }", text("Style"))
        for path in KIT.glob("*.cs"):
            code = path.read_text(encoding="utf-8")
            if path.stem not in ("Surfaces", "Foliage"):
                self.assertNotRegex(code, r"Shader\.Code = (?!TrueGrass)", path.stem)
            if path.stem != "RealStyle":
                self.assertNotIn(".Truly()", code, path.stem)
        self.assertIn("if (Style.Now.Real) Remember(at, color);", text("Shapes"))
        self.assertIn("if (!Style.Now.Real) { Pebble(color, at, size, rough, number, fine); return; }", text("Foliage"))  # a bush is the round lump it was
        self.assertIn("if (Style.Now.Real) GrassShader.Code = TrueGrass;", text("Ground"))

    def test_no_surface_is_a_photograph_and_the_same_tick_is_the_same_picture(self):
        code = text("Surfaces") + text("Foliage")
        self.assertEqual(set(re.findall(r"uniform sampler2D (\w+)", code)), {"map", "uneven"})  # the heights of the land, and one that is reckoned
        self.assertIn("using Image image = Image.CreateFromData(Side, Side, false, Image.Format.Rgh, made);", code)
        self.assertNotRegex(code, r"\bTIME\b|GD\.Rand|new Random|DateTime")

    def test_what_is_there_in_the_shader_of_the_kit_is_there_in_the_true_one(self):
        """A hole for a tunnel is cut into the shader of the ground by these words, and what stands before her is seen through."""
        code = text("Surfaces")
        ground = code.partition("string TrueGround")[2].partition("string TrueCobble")[0]
        for words in ("void fragment() {", "varying vec3 at;", "worn(c, at)", "white(at)"):
            self.assertIn(words, ground)
        for name in ("TruePainted", "TrueSoft"):
            self.assertIn('" + Clear + @"', code.partition("string " + name)[2][:4200], name)

    def test_the_pass_reads_the_picture_once(self):
        self.assertEqual(text("RealStyle").count("texture(screen"), 1)


@unittest.skipUnless(GODOT, "Godot is not there")
class DrawnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        game = lay(cls.folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(SCENE.replace("HOUR", "Tick < 20 ? 15f : 22f").replace("_space.Hour(Tick < 20 ? 15f : 22f);", "_space.Hour(15f);", 1)
                                                        .replace("_man.Go(", "_space.Hour(Tick < 20 ? 15f : 22f); _man.Go("), encoding="utf-8")
        wrong = godot_run.prepare(GODOT, game, cls.folder / "made")
        if wrong:
            raise AssertionError(wrong)
        cls.seen = {}
        for style in ("", "real", "model"):
            to = cls.folder / (style or "toy")
            to.mkdir()
            ran = godot_run.run([*godot_run._screen(), GODOT, "--path", cls.folder / "made", "--resolution", "480x270", "--audio-driver", "Dummy", "--fixed-fps", "60",
                                 "--script", REPO / "tools/godot_picture.gd", "--", "--picture=" + str(to / "all.png"), "--each=" + str(to), "--ticks=12,30"],
                                cls.folder, 900, also={**godot_run._apart(cls.folder / "home"), "STUDIO_STYLE": style})
            wrong = godot_run.verdict(ran, style)
            if wrong:  # a shader that Godot cannot read stands here, too
                raise AssertionError(wrong + "\n" + ran.out[-3000:] + ran.err[-3000:])
            cls.seen[style] = [palette.counted(to / (str(tick) + ".png"), 1) for tick in (12, 30)]

    def test_godot_reads_every_shader_and_each_style_is_a_picture_of_its_own(self):
        for moment in range(2):
            self.assertEqual(len({str(sorted(self.seen[style][moment].items())) for style in self.seen}), 3)

    def test_a_surface_is_never_one_plain_colour(self):
        """In the toy world one colour covers a wall. What is true has thousands of them, by day."""
        for style in ("real", "model"):
            seen = self.seen[style][0]
            self.assertLess(max(seen.values()) / sum(seen.values()), 0.05, style)
            self.assertGreater(len(seen), 2 * len(self.seen[""][0]), style)

    def test_at_night_it_is_darker_and_not_black(self):
        for style in ("real", "model"):
            day, night = [sum(sum(colour) * many for colour, many in seen.items()) / sum(seen.values()) / 3 for seen in self.seen[style]]
            self.assertLess(night, 0.7 * day, style)
            self.assertGreater(night, 12, style)


if __name__ == "__main__":
    unittest.main()
