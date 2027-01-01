"""Comic and woodcut: lines come from the things and not from the light, dots lie where light becomes shadow, and who walks there is seen at night.

The first class only reads the kit. The second builds the small game of a sketch with a scene of its own, and counts the points of its pictures.
"""
import os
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
SHADER = re.compile(r'@"(.*?)"(?=;| \+| ?\))', re.S)

# A wall, and every eight ticks something else: the wall alone in the light of a lamp, a box of its colour before it, a man before it at night
SCENE = '''using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly Color Wall = new Color("c8b48c");
        private Space _space; private Node3D _box; private Figure _man;
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space); _space.Hour(23f);
            _space.Box(new Vector3(60f, 40f, 1f), Wall, new Vector3(0f, 0f, -3f));
            _space.Lamp(new Vector3(-1.5f, 2f, -1f), 4f, new Color("ffc27a"));
            _box = _space.Box(new Vector3(2f, 2f, 2f), Wall, new Vector3(0f, 1f, -1f));
            _man = _space.Figure(Build.Old, 2, coat: new Color("2b3040"));
            _space.Camera.LookAtFromPosition(new Vector3(0f, 1.2f, 5f), new Vector3(0f, 1.2f, -2f), Vector3.Up);
        }
        protected override void Live()
        {
            _man.Go(Tick >= 16 ? new Vector3(0f, 0f, 1f) : new Vector3(0f, -50f, 0f));
            _box.Visible = Tick >= 8 && Tick < 16;
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''


def text(name):
    return (KIT / (name + ".cs")).read_text(encoding="utf-8")


class ReadTests(unittest.TestCase):
    def test_the_lines_know_nothing_of_the_colours_so_the_edge_of_a_light_has_none(self):
        page = text("Lines")
        self.assertIn("hint_depth_texture", page)
        self.assertIn("hint_normal_roughness_texture", page)
        self.assertNotIn("hint_screen_texture", page)

    def test_who_walks_there_and_the_grass_say_it_to_the_lines(self):
        for name, mark in (("Space", "Marked"), ("Shapes", "Marked"), ("Ground", "Meadowy")):
            self.assertRegex(text(name), r'" \+ %s \+ @?" ' % mark, name)
        self.assertIn("SetInstanceShaderParameter(SolidName, 1f)", text("Shapes"))

    def test_without_the_picture_of_depth_a_style_goes_by_colours(self):
        """Godot draws with OpenGL where there is no Vulkan. A shader that it cannot read would lie over the whole scene."""
        self.assertIn('if (RenderingServer.GetCurrentRenderingMethod() != "forward_plus") return null;', text("Lines"))
        self.assertIn("_deep = space.Lines(", text("ComicStyle"))
        self.assertIn("_deep = space.Over(Cuts) != null", text("WoodStyle"))

    def test_the_same_tick_is_the_same_picture(self):
        for name in ("Lines", "ComicStyle", "WoodStyle"):
            self.assertNotRegex(" ".join(SHADER.findall(text(name))), r"\bTIME\b", name)

    def test_the_cuts_of_a_flat_world_go_along_with_its_camera(self):
        self.assertIn("vec2 w = u + look;", text("WoodStyle"))
        self.assertIn("_pass.SetShaderParameter(LookName, (GetParent() as Stage)?.Moved", text("Style"))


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
        for style in ("comic", "wood"):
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

    def dark(self, style, moment, under):
        return sum(many for colour, many in self.seen[style][moment].items() if max(colour) < under)

    def test_the_light_of_a_lamp_has_no_line_and_a_box_of_the_same_colour_has_one(self):
        self.assertEqual(self.dark("comic", 0, 45), 0)
        self.assertGreater(self.dark("comic", 1, 45), 300)

    def test_a_man_in_a_dark_coat_before_a_dark_wall_has_a_line_around_him(self):
        self.assertGreater(self.dark("comic", 2, 45), 200)

    def test_a_woodcut_is_paper_ink_and_few_colours_also_at_night(self):
        for moment in range(3):
            seen = self.seen["wood"][moment]
            whole = sum(seen.values())
            bright = sum(many for colour, many in seen.items() if min(colour) > 125)
            self.assertGreater(self.dark("wood", moment, 75) / whole, 0.1, moment)
            self.assertGreater(bright / whole, 0.1, moment)


if __name__ == "__main__":
    unittest.main()
