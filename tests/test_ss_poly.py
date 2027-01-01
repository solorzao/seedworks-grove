"""Low poly and neon lines: a triangle has one colour, what is steered is told from the ground by day and at night, and neither asks much of a computer.

The first class only reads the kit. The second builds the small game of a sketch with a scene of its own, and counts the points of its pictures.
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
from test_ss_ink import SHADER, text
from test_u_sketch_kit import lay

# A ball alone in its first picture. In the second a box before a wall of its own colour, at noon, and in the third the same at night
SCENE = '''using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly Color Wall = new Color("3f9a52");
        private Space _space; private Node3D _ball, _box, _wall;
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space); _space.Hour(12f);
            _ball = _space.Ball(2f, new Color("d8603c"), new Vector3(0f, 1.2f, 0f));
            _wall = _space.Box(new Vector3(60f, 40f, 1f), Wall, new Vector3(0f, 0f, -3f));
            _box = _space.Box(new Vector3(2f, 2f, 2f), Wall, new Vector3(0f, 1f, -1f));
            _space.Camera.LookAtFromPosition(new Vector3(0f, 1.2f, 5f), new Vector3(0f, 1.2f, -2f), Vector3.Up);
        }
        protected override void Live()
        {
            _ball.Visible = Tick < 8; _box.Visible = _wall.Visible = Tick >= 8;
            _space.Hour(Tick < 16 ? 12f : 23f);
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''


class ReadTests(unittest.TestCase):
    def test_whoever_chooses_sees_them_and_the_kit_can_draw_them(self):
        listed = json.loads((REPO / "catalog/styles.json").read_text(encoding="utf-8"))
        for name, made, where in (("facets", "FacetsStyle", "deep"), ("neon", "NeonStyle", "both")):
            self.assertIn('["%s"] = () => new %s()' % (name, made), text("Style"))
            self.assertEqual(listed[name]["for"], where)

    def test_a_triangle_of_the_land_has_one_colour_where_things_are_folded_and_else_nothing_is_different(self):
        self.assertIn('private static string Whole { get { return Style.Now.Folded ? "flat " : ""; } }', text("Hour"))
        self.assertIn('varying " + Whole + "vec3 at;', text("Ground"))
        self.assertIn("vec3 lies(vec3 face, vec3 seen) { return face; }", text("Hour"))
        self.assertIn("Folded { get { return false; } }", text("Style"))

    def test_the_same_tick_is_the_same_picture(self):
        for name in ("FacetsStyle", "NeonStyle"):
            self.assertNotRegex(" ".join(SHADER.findall(text(name))), r"\bTIME\b", name)

    def test_neon_reads_the_picture_at_most_twenty_times_for_each_point(self):
        flat = re.search(r"string Pass .*?void fragment.*?\n}\"", text("NeonStyle"), re.S)[0]
        self.assertEqual(flat.count("textureLod("), 4)  # in rim
        self.assertLessEqual(4 * flat.count("rim(SCREEN_UV") + flat.count("texture(screen, SCREEN_UV)"), 20)

    def test_an_old_graphics_card_finds_the_lines_in_the_finished_picture(self):
        self.assertIn('Deep { get { return _tubes == null ? Pass : ""; } }', text("NeonStyle"))
        self.assertIn("_tubes = space.Over(Tubes.Code);", text("NeonStyle"))


@unittest.skipUnless(GODOT, "Godot is not there")
class DrawnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        game = lay(cls.folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(SCENE, encoding="utf-8")
        wrong = godot_run.prepare(GODOT, game, cls.folder / "made")
        if wrong:
            raise AssertionError(wrong)
        cls.seen = {}
        for style in ("toy", "facets", "neon"):
            to = cls.folder / style
            to.mkdir()
            ran = godot_run.run([*godot_run._screen(), GODOT, "--path", cls.folder / "made", "--resolution", "640x360", "--audio-driver", "Dummy", "--fixed-fps", "60",
                                 "--script", REPO / "tools/godot_picture.gd", "--", "--picture=" + str(to / "all.png"), "--each=" + str(to), "--ticks=6,14,30"],
                                cls.folder, 400, also={**godot_run._apart(cls.folder / "home"), "STUDIO_STYLE": style})
            wrong = godot_run.verdict(ran, style)
            if "Forward+" not in ran.out:
                raise unittest.SkipTest("Godot draws in its simpler way here, which has no lines from depth")
            if wrong:
                raise AssertionError(wrong + "\n" + ran.out[-3000:] + ran.err[-3000:])
            cls.seen[style] = [palette.counted(to / (str(tick) + ".png"), 1) for tick in (6, 14, 30)]

    def test_a_folded_ball_is_made_of_few_plain_faces(self):
        def most(style):  # how much of the ball its ten largest colours are
            ball = {colour: many for colour, many in self.seen[style][0].items() if colour[0] > colour[2] + 25}
            return sum(sorted(ball.values())[-10:]) / sum(ball.values())
        self.assertGreater(most("facets"), 0.6)
        self.assertLess(most("toy"), 0.4)

    def test_in_neon_things_are_dark_and_their_edges_shine_by_day_and_at_night(self):
        for moment in (1, 2):
            seen = self.seen["neon"][moment]
            whole = sum(seen.values())
            self.assertGreater(sum(many for colour, many in seen.items() if max(colour) < 90) / whole, 0.6, moment)
            self.assertGreater(sum(many for colour, many in seen.items() if colour[1] > 200), 300, moment)
        self.assertEqual(sum(many for colour, many in self.seen["toy"][1].items() if colour[1] > 235), 0)


if __name__ == "__main__":
    unittest.main()
