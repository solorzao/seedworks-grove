"""Comic and woodcut: lines come from the things and not from the light, dots lie where light becomes shadow, and who walks there is seen at night.

This only reads the kit. Nothing here looks at a picture yet.
"""
import re
import unittest

from studio_case import REPO

KIT = REPO / "templates/godot-game/Assets/Game/Kit"
SHADER = re.compile(r'@"(.*?)"(?=;| \+| ?\))', re.S)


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
        self.assertIn("_pass.SetShaderParameter(LookName, (GetParent() as Stage)?.CameraWent", text("Style"))

    def test_how_soft_a_copy_of_the_picture_is_says_one_place_for_both_renderers(self):
        """Forward+ blurs the smaller copies of the picture much further than the older renderer. Whoever counts them by hand loses the lines in one of the two."""
        self.assertIn("#if CURRENT_RENDERER == RENDERER_COMPATIBILITY", text("Style"))
        for name in ("ComicStyle", "WoodStyle"):
            self.assertNotRegex(text(name).split("override string Pass")[1].split('"; } }')[0], r"log2\(", name)


if __name__ == "__main__":
    unittest.main()
