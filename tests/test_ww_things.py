"""As real as it gets, a thing is made of what it is: a door is painted boards and no hedge, a wooden post wood and no brass pipe, a boulder no masonry.

The first class only reads the kit. The second builds the small game of a sketch, which makes one of each of these things without a window and says what its points are made of.
"""
import re
import shutil
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from studio_case import GODOT
import godot_run
from test_ss_real import text
from test_u_sketch_kit import lay

SHUTTERS = ("3f7a86", "7a9a5b", "b04a42", "47598a", "d29a3a")
BROWNS = ("8a6244", "a98a68", "7a5a44", "6b4a38", "5a4636", "4a3a30", "4b3425", "3b2a1e", "6b4329", "2e211c")
PAINTS = ("2f4438", "37503f", "4a1f1c", "1d2d42", "7a9a5b", "b04a42")  # somebody's own door or cart in these, also in dark ones
GREYS = ("7d7a76", "9a9a96", "6f6c68")

SCENE = '''using System;
using System.Collections.Generic;
using System.Reflection;
using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly BindingFlags Any = BindingFlags.Static | BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        private Space _space;

        /// <summary>For each colour that a thing was given: what its points are made of, and how many they are.</summary>
        private static void Tells(string name, Mesh mesh)
        {
            Godot.Collections.Array all = mesh.SurfaceGetArrays(0);
            Color[] colors = (Color[])all[(int)Mesh.ArrayType.Color]; SortedDictionary<string, int> found = new SortedDictionary<string, int>(StringComparer.Ordinal);
            float[] made = all[(int)Mesh.ArrayType.Custom0].VariantType == Variant.Type.Nil ? Array.Empty<float>() : (float[])all[(int)Mesh.ArrayType.Custom0];
            for (int i = 0; i < colors.Length; i++)
            {
                string key = colors[i].ToHtml(false) + " " + (made.Length == 0 ? "Nothing" : ((Made)(int)(made[4 * i + 3] + 0.02f)).ToString());
                found[key] = found.GetValueOrDefault(key) + 1;
            }
            foreach ((string key, int many) in found) GD.Print($"made {name} {key} {many}");
        }

        protected override void Begin()
        {
            _space = new Space(); AddChild(_space);
            string[] shutters = { "SHUTTERS" }, browns = { "BROWNS" }, paints = { "PAINTS" }, greys = { "GREYS" };
            for (int i = 0; i < 5; i++)
            {
                Model house = new Model(); Space.HouseModel(house, i, 4.6f, 2); Tells("house" + i, house.Mesh());
                Model large = new Model(), small = new Model();
                typeof(Space).GetMethod("TownWindow", Any).Invoke(null, new object[] { large, small, Vector3.Zero, new Color(shutters[i]), 4, true, 0.62f, 1.05f }); Tells("window" + i, small.Mesh()); Tells("pane" + i, large.Mesh());
                large = new Model(); small = new Model();
                typeof(Space).GetMethod("ShopFront", Any).Invoke(_space, new object[] { large, small, Spot.House("the bakery", 0, 0, 0, i), 5f, 2f, 1f }); Tells("shop" + i, large.Mesh()); Tells("shopdoor" + i, small.Mesh());
                Tells("boat" + i, _space.Boat(Vector3.Zero, 0f, null, new Color(shutters[i])).Mesh);
            }
            foreach (string one in browns) { Model post = new Model(); post.Turned(new Color(one), Vector3.Zero, 0.02f, new Vector2(0.075f, 0f), new Vector2(0.055f, 2.15f)); Tells("post", post.Mesh()); }
            foreach (string one in paints) { Model cart = new Model(); cart.Block(new Color(one), Vector3.Zero, Vector3.One); Tells("cart", cart.Mesh()); }
            foreach (string one in greys)
            {
                Model stone = new Model(); stone.Pebble(new Color(one), Vector3.Zero, Vector3.One * 0.4f, 0.1f); Tells("boulder", stone.Mesh());
                Model wall = new Model(); wall.Block(new Color(one), Vector3.Zero, new Vector3(3f, 1f, 0.4f)); Tells("wall", wall.Mesh());
            }
            Model lamp = new Model(); typeof(Space).GetMethod("PostModel", Any).Invoke(null, new object[] { lamp }); Tells("lamp", lamp.Mesh());
            Color green = new Color("6c9650");
            Model bush = new Model(); bush.Bush(green, Vector3.Zero, Vector3.One * 0.4f, 0.12f, 3); Tells("bush", bush.Mesh());
            Model lump = new Model(); lump.Pebble(green, Vector3.Zero, Vector3.One * 0.4f, 0.12f, 3); Tells("lump", lump.Mesh());
            Model blade = new Model(); blade.Leaf(green, 0.03f, Vector3.Zero, Vector3.Up * 0.2f, new Vector3(0.1f, 0.4f, 0f)); Tells("blade", blade.Mesh());
            Model reed = new Model { Sway = 0.05f }; reed.Tube(green, 0.02f, 0.01f, Vector3.Zero, Vector3.Up); Tells("reed", reed.Mesh());
            Model sail = new Model(); sail.Cloth(green, 0.2f, Vector3.Zero, Vector3.Right, new Vector3(1f, 1f, 0f), Vector3.Up); Tells("sail", sail.Mesh());
        }

        protected override void Live() { }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''.replace("SHUTTERS", '", "'.join(SHUTTERS)).replace("BROWNS", '", "'.join(BROWNS)).replace("PAINTS", '", "'.join(PAINTS)).replace("GREYS", '", "'.join(GREYS))


class ReadTests(unittest.TestCase):
    def test_the_numbers_that_shaders_and_photographs_read_stay_and_a_new_material_comes_at_the_end(self):
        names = re.findall(r"\b([A-Z]\w+)\b(?= = -1,|,|\s*//|\s*\})", re.sub(r"//.*", "", text("Surfaces").partition("internal enum Made")[2].partition("}")[0] + "}"))
        self.assertEqual(names, ["Guessed", "Paint", "Plaster", "Stone", "Tile", "Wood", "Iron", "Glass", "Green", "Cloth", "Skin", "Leaves", "Needles", "Hair", "Eye", "Worn", "Bark", "Painted", "Rock"])
        painted = text("Surfaces").partition("string TruePainted")[2].partition('}"; } }')[0]
        for number in (16, 17):
            self.assertIn("} else if (what == %d.0) {" % number, painted)

    def test_whoever_begins_with_boards_says_where_they_end(self):
        """Without that the pane behind a frame and the wall beside a door would be painted boards, too."""
        for name in ("Village", "Town"):
            last = {}
            for who, ends in re.findall(r"\b(\w+)\.Boards\((null)?", text(name)):
                last[who] = bool(ends)
            self.assertEqual(set(last.values()), {True}, name)


@unittest.skipUnless(GODOT, "Godot is not there")
class MadeOfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        game = lay(cls.folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(SCENE, encoding="utf-8")
        wrong = godot_run.prepare(GODOT, game, cls.folder / "made")
        if wrong:
            raise AssertionError(wrong)
        cls.made = cls.start("real")

    @classmethod
    def start(cls, style):
        """Thing, then colour, then of what, then how many points."""
        ran = godot_run.run([GODOT, "--headless", "--path", cls.folder / "made", "--audio-driver", "Dummy", "--fixed-fps", "60", "--quit-after", "3"], cls.folder, 300,
                            also={**godot_run._apart(cls.folder / "home"), "STUDIO_STYLE": style})
        wrong = godot_run.verdict(ran, style)
        if wrong:
            raise AssertionError(wrong)
        made = defaultdict(lambda: defaultdict(dict))
        for name, colour, what, many in re.findall(r"^made (\w+) (\w+) (\w+) (\d+)$", ran.out, re.M):
            made[name][colour][what] = int(many)
        return made

    def test_doors_shutters_shops_and_boats_are_painted_boards_in_each_of_the_five_colours(self):
        for i, colour in enumerate(SHUTTERS):
            for thing in ("house", "window", "boat"):
                with self.subTest(thing=thing, colour=colour):
                    self.assertEqual(set(self.made[thing + str(i)][colour]), {"Painted"})
            self.assertEqual([what for of in self.made["shopdoor%d" % i].values() for what in of].count("Painted"), 2)  # the door, and what is white
            self.assertEqual([of["Painted"] for of in self.made["shop%d" % i].values() if "Painted" in of], [24])  # the front, which is one block, and neither its glass nor its awning
            self.assertEqual(set(what for of in self.made["pane%d" % i].values() for what in of), {"Glass"})
            self.assertNotIn("Green", {what for of in self.made["house%d" % i].values() for what in of})

    def test_brown_is_wood_also_a_dark_one_and_iron_is_grey(self):
        for colour in BROWNS:
            self.assertEqual(set(self.made["post"][colour]), {"Wood"}, colour)
        self.assertEqual(set(self.made["lamp"]["3a3f4a"]), {"Iron"})
        for colour in PAINTS:
            self.assertEqual(set(self.made["cart"][colour]), {"Paint"}, colour)

    def test_a_boulder_is_no_masonry_and_a_wall_is(self):
        for colour in GREYS:
            self.assertEqual((set(self.made["boulder"][colour]), set(self.made["wall"][colour])), ({"Rock"}, {"Stone"}), colour)

    def test_what_grows_is_green_and_a_green_sail_is_cloth(self):
        self.assertEqual({what for of in self.made["bush"].values() for what in of}, {"Leaves"})
        for thing, what in (("lump", "Green"), ("blade", "Green"), ("reed", "Green"), ("sail", "Cloth")):
            self.assertEqual(set(self.made[thing]["6c9650"]), {what}, thing)

    def test_the_other_looks_are_not_asked_what_a_thing_is_made_of(self):
        self.assertEqual({what for thing in self.start("").values() for of in thing.values() for what in of}, {"Nothing"})


if __name__ == "__main__":
    unittest.main()
