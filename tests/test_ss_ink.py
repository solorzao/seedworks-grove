"""Comic and woodcut: lines come from the things and not from the light, dots lie where light becomes shadow, and who walks there is seen at night.
In two dimensions each drawing has a line around it, and the older renderer of Godot draws the same lines as the new one.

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

# A wall, and every eight ticks something else: the wall alone in the light of a lamp, a box of its colour before it, a man before it at night.
# With FLAT it has two dimensions: a card of the colour of the ground, mist and a field that goes on, a man of three such cards, two of them, and a circle that is no drawing
SCENE = '''using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly Color Wall = new Color("c8b48c");
        private Space _space; private Node3D _box; private Figure _man;
        private static readonly bool Flat = OS.GetEnvironment("FLAT") != "";
        protected override void Begin()
        {
            if (Flat) return;
            _space = new Space(); AddChild(_space); _space.Hour(23f);
            _space.Box(new Vector3(60f, 40f, 1f), Wall, new Vector3(0f, 0f, -3f));
            _space.Lamp(new Vector3(-1.5f, 2f, -1f), 4f, new Color("ffc27a"));
            _box = _space.Box(new Vector3(2f, 2f, 2f), Wall, new Vector3(0f, 1f, -1f));
            _man = _space.Figure(Build.Old, 2, coat: new Color("2b3040"));
            _space.Camera.LookAtFromPosition(new Vector3(0f, 1.2f, 5f), new Vector3(0f, 1.2f, -2f), Vector3.Up);
        }
        protected override void Live()
        {
            if (Flat) return;
            _man.Go(Tick >= 16 ? new Vector3(0f, 0f, 1f) : new Vector3(0f, -50f, 0f));
            _box.Visible = Tick >= 8 && Tick < 16;
        }
        protected override void Paint()
        {
            if (!Flat) return;
            DrawRect(Art.Window, Wall);
            if (Tick < 8) Art.Draw("card", new Vector2(480f, 270f));
            else if (Tick < 16) { Art.Draw("mist", new Vector2(300f, 270f)); Art.Draw("field", new Vector2(380f, 400f)); Art.Draw("field", new Vector2(580f, 400f)); }
            else if (Tick < 24) Man(480f);
            else if (Tick < 32) { Man(480f); Man(520f); }
            else DrawCircle(new Vector2(480f, 270f), 90f, new Color("c8502a"), antialiased: true);
        }
        protected override void Write() { }
        private void Man(float x)
        {
            Art.Draw("man-leg", new Vector2(x - 15f, 285f));
            Art.Draw("man-leg", new Vector2(x + 15f, 285f));
            Art.Draw("man-body", new Vector2(x, 270f));
        }
    }
}
'''
DRAWINGS = {
    "card": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-32 -32 64 64"><rect x="-30" y="-30" width="60" height="60" fill="#c8b48c"/></svg>',
    "man-body": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-32 -32 64 64"><rect x="-30" y="-30" width="60" height="60" fill="#c8b48c"/></svg>',
    "man-leg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-12 -2 24 64"><rect x="-10" y="0" width="20" height="45" fill="#c8b48c"/></svg>',
    "field": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -60 200 60"><rect y="-40" width="200" height="40" fill="#c8b48c"/></svg>',
    "mist": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-60 -60 120 120"><defs><radialGradient id="g"><stop offset="0" stop-color="#d4c29c"/>'
            '<stop offset="1" stop-color="#d4c29c" stop-opacity="0"/></radialGradient></defs><circle r="60" fill="url(#g)"/></svg>'}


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

    def test_how_soft_a_copy_of_the_picture_is_says_one_place_for_both_renderers(self):
        """Forward+ blurs the smaller copies of the picture much further than the older renderer. Whoever counts them by hand loses the lines in one of the two."""
        self.assertIn("#if CURRENT_RENDERER == RENDERER_COMPATIBILITY", text("Style"))
        for name in ("ComicStyle", "WoodStyle"):
            self.assertNotRegex(text(name).split("override string Pass")[1].split('"; } }')[0], r"log2\(", name)


@unittest.skipUnless(GODOT, "Godot is not there")
class DrawnTests(unittest.TestCase):
    # the style, FLAT, how Godot draws, and which ticks are looked at
    RUNS = {"flat": ("comic", "1", "forward_plus", (6, 14, 22, 30, 38)), "older": ("comic", "1", "gl_compatibility", (38,)),
            "comic": ("comic", "", "forward_plus", (6, 14, 22)), "wood": ("wood", "", "forward_plus", (6, 14, 22))}

    @classmethod
    def setUpClass(cls):
        cls.done, cls.folder = {}, Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        game = lay(cls.folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(SCENE, encoding="utf-8")
        for name, drawing in DRAWINGS.items():
            (game / "Assets/Art" / (name + ".svg")).write_text(drawing, encoding="utf-8")
        wrong = godot_run.prepare(GODOT, game, cls.folder / "made")
        if wrong:
            raise AssertionError(wrong)

    def seen(self, name, tick):
        """The colours of that tick. A run begins when the first test asks for it: three dimensions take a computer without a graphics card very long."""
        if name not in self.done:
            self.done[name] = self.draw(name, *self.RUNS[name])
        wrong, there = self.done[name]
        if wrong:
            self.fail(wrong)
        if not there:
            self.skipTest("Godot draws in its simpler way here, which has no lines from depth")
        return there[tick]

    def draw(self, name, style, flat, way, ticks):
        """(what is wrong, the colours of each tick). Neither: this computer cannot draw in that way."""
        to = self.folder / name
        to.mkdir()
        ran = godot_run.run([*godot_run._screen(), GODOT, "--path", self.folder / "made", "--resolution", "640x360", "--audio-driver", "Dummy", "--fixed-fps", "60",
                             "--rendering-method", way, "--script", REPO / "tools/godot_picture.gd", "--", "--picture=" + str(to / "all.png"), "--each=" + str(to),
                             "--ticks=" + ",".join(map(str, ticks))], self.folder, 1200, also={**godot_run._apart(self.folder / "home"), "STUDIO_STYLE": style, "FLAT": flat})
        if way == "forward_plus" and " - Compatibility - " in ran.out:
            return None, None
        wrong = godot_run.verdict(ran, name)
        if wrong:
            return wrong + "\n" + ran.out[-3000:] + ran.err[-3000:], None
        return None, {tick: palette.counted(to / (str(tick) + ".png"), 1) for tick in ticks}

    def dark(self, name, tick, under=45):
        return sum(many for colour, many in self.seen(name, tick).items() if max(colour) < under)

    def test_the_light_of_a_lamp_has_no_line_and_a_box_of_the_same_colour_has_one(self):
        self.assertEqual(self.dark("comic", 6), 0)
        self.assertGreater(self.dark("comic", 14), 300)

    def test_a_man_in_a_dark_coat_before_a_dark_wall_has_a_line_around_him(self):
        self.assertGreater(self.dark("comic", 22), 200)

    def test_a_drawing_has_a_line_around_it_whatever_lies_behind(self):
        self.assertGreater(self.dark("flat", 6), 200)
        self.assertEqual(self.dark("flat", 14), 0, "neither mist nor what goes on beyond its picture has one")

    def test_a_figure_of_several_drawings_has_one_line_around_all_of_them(self):
        """The body alone has a line of 240 units. Two legs that do not touch each other make that 360, and if one saw where they are put on, 400."""
        self.assertTrue(1.4 < self.dark("flat", 22) / self.dark("flat", 6) < 1.58, (self.dark("flat", 22), self.dark("flat", 6)))

    def test_of_two_figures_of_one_kind_each_has_its_own_line(self):
        """A third of the one lies behind the other. Around both together it would be 500 units, and with the line between them 590."""
        self.assertGreater(self.dark("flat", 30) / self.dark("flat", 6), 2.27)

    def test_both_renderers_draw_the_same_line(self):
        new, old = self.dark("flat", 38), self.dark("older", 38)
        self.assertGreater(new, 300)
        self.assertTrue(0.7 < new / old < 1.4, (new, old))

    def test_a_woodcut_is_paper_ink_and_few_colours_also_at_night(self):
        for tick in self.RUNS["wood"][3]:
            seen = self.seen("wood", tick)
            whole = sum(seen.values())
            bright = sum(many for colour, many in seen.items() if min(colour) > 125)
            self.assertGreater(self.dark("wood", tick, 75) / whole, 0.1, tick)
            self.assertGreater(bright / whole, 0.1, tick)


if __name__ == "__main__":
    unittest.main()
