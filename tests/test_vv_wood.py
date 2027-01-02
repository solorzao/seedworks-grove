"""A wood at dusk, as real as it gets: whoever one steers is seen behind a tree, and no tree consists of dots; the glow of a lantern lies behind who carries it;
and under a sky that is still light a wood is dark green and brown, and not black.

The first class only reads the kit. The second builds the small game of a sketch with a scene of its own, and counts the points of its pictures.
"""
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run
import palette
from test_ss_real import text
from test_u_sketch_kit import lay

TICKS = {"alone": 34, "behind a tree": 70, "glow": 106, "dusk": 142, "night": 178}
SCENE = '''using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly Land Flat = new Land(160, 3, Land.Isle(0, 0, 500, 3));
        private Space _space; private Figure _her; private Node3D _before, _light; private readonly System.Collections.Generic.List<Node3D> _wood = new System.Collections.Generic.List<Node3D>();
        private Vector3 On(float x, float z) { return new Vector3(x, _space.High(x, z), z); }
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space);
            _space.Land(Flat, new Color("8f8049"), new Color("a8977a"), new Color("77736f"), new Color("8a7a66"));
            _her = _space.Figure(Build.Grown, 3, coat: new Color("b5322b"), holds: Holds.Lantern);
            _before = _space.Tree(On(0.15f, 3f), Trees.Fir, 2);
            for (int i = 0; i < 40; i++) _wood.Add(_space.Tree(On(-14f + 0.7f * i, -9f - i * 7 % 11), Trees.Fir, i));
        }
        protected override void Live()
        {
            int part = Tick / 36;
            _before.Visible = part == 1;
            foreach (Node3D one in _wood) one.Visible = part >= 3;
            _space.Hour(part < 2 ? 12f : part < 4 ? 19.5f : 23.5f);
            _her.Go(On(0f, 0f), On(-3f, -1f));
            _space.Follow(On(0f, 0f), 0f, 0.4f, 0.3f);
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''


def red(colour):
    return colour[0] > 50 and colour[0] > 1.7 * colour[1] and colour[0] > 1.7 * colour[2]


class ReadTests(unittest.TestCase):
    def test_only_as_real_as_it_gets_an_opening_is_no_dots(self):
        """The other looks keep each point of their pictures."""
        said = re.search(r"static string Clear \{ get \{ return (.*?); \} \}", text("Ground"), re.S)[1]
        real, _, other = said.partition("Style.Now.Real")[2].partition(" : ")
        self.assertNotIn("FRAGCOORD", real)
        self.assertEqual(other.strip(), '"FRAGCOORD.xy) > 0.0) discard;")')

    def test_the_count_of_holes_finds_a_coat_that_is_seen_through_dots(self):
        coat, tree = (170, 40, 36), (20, 30, 18)
        whole, dots = (Picture(rows=[[coat if 280 <= x < 340 and 120 <= y < 240 and not (dotted and (x + y) % 2) else tree for x in range(640)] for y in range(360)]) for dotted in (False, True))
        self.assertEqual(whole.many(red), 60 * 120)
        self.assertEqual(whole.holes(), 0)
        self.assertGreater(dots.holes(), 0.5 * dots.many(red))

    def test_a_twig_goes_as_a_whole_and_never_from_the_shadow(self):
        crown = text("Foliage").partition("string TrueCrown")[2].partition('}"; } }')[0]
        vertex, _, points = crown.partition("void fragment()")
        self.assertIn("if (distance(eye, INV_VIEW_MATRIX[3].xyz) < 0.01) {", vertex)
        self.assertIn("inway(middle, eye, her.xyz,", vertex)  # all four corners of a twig ask for the same place
        self.assertNotIn("FRAGCOORD", points)
        self.assertNotIn("her", re.findall(r"\w+", points))

    def test_every_line_that_the_mist_of_this_look_changes_is_there_to_be_changed(self):
        """Billows() swaps lines in the shader for what falls and floats. One that somebody has rewritten since would stay as it is, without a word."""
        lines = re.findall(r'\(("(?:[^"\\]|\\.)*"), "(?:[^"\\]|\\.)*"\)', text("Surfaces").partition("static string Billows(")[2].partition("return code;")[0])
        self.assertGreater(len(lines), 3)
        for was in lines:
            self.assertEqual(text("Air").count(was[1:-1]), 1, was)

    def test_a_lamp_far_away_is_a_point_and_its_shine_ends_nowhere(self):
        """A disc with a rim is what one saw: the glass itself is small, and the air around it shines as much as it is hazy."""
        halo = text("Hour").partition("string TrueHalo")[2].partition('}";')[0]
        glass = float(re.search(r"how = vec2\(max\(([\d.]+), ", halo)[1])
        self.assertLess(glass, 0.3)
        self.assertIn("how.y * air", halo)
        self.assertIn("exp(-1.1 * h)", halo)

    def test_far_hills_are_wooded_and_where_one_walks_nothing_stands_in_the_way(self):
        """A wood to walk in is strewn thin. The tops that fill it from far away are not there within sixty metres, and only such a wood gets them."""
        afar = text("Foliage").partition("string TrueAfar")[2].partition('}"; } }')[0]
        none, _ = map(float, re.search(r"size = smoothstep\(([\d.]+) \+ [\d.]+ \* \w+, ([\d.]+) \+", afar).groups())
        self.assertGreaterEqual(none, 60)
        self.assertIn("if (_land != null && _firs.TryGetValue(mesh, out Color needles))", text("Ground"))  # only the trees of this look are in that list
        self.assertIn("if (places.All.Length >= 30) Afar(places, needles);", text("Ground"))
        self.assertEqual(text("Foliage").count("_firs[near] = "), 1)
        self.assertIn("_firs[near] = ", text("Foliage").partition("Mesh Grown(")[2].partition("\n        }\n")[0])

    def test_a_tree_is_drawn_by_the_shader_for_trees_only_as_real_as_it_gets(self):
        self.assertIn("if (Style.Now.Real) return _trees[(kind, number, own)] = Grown(kind, number, own);", text("Village"))
        self.assertEqual(len(re.findall(r"Crown\.Shader\.Code = |HaloShader\.Code = ", text("Surfaces").partition("internal void Truly()")[2].partition("internal void Light(")[0])), 2)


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
        for style in ("toy", "real"):
            to = cls.folder / style
            to.mkdir()
            ran = godot_run.run([*godot_run._screen(), GODOT, "--path", cls.folder / "made", "--resolution", "640x360", "--audio-driver", "Dummy", "--fixed-fps", "60",
                                 "--script", REPO / "tools/godot_picture.gd", "--", "--picture=" + str(to / "all.png"), "--each=" + str(to), "--ticks=" + ",".join(str(t) for t in TICKS.values())],
                                cls.folder, 900, also={**godot_run._apart(cls.folder / "home"), "STUDIO_STYLE": style})
            wrong = godot_run.verdict(ran, style)
            if "Forward+" not in ran.out:
                raise unittest.SkipTest("Godot draws in its simpler way here, which has no depth to read")
            if wrong:
                raise AssertionError(wrong + "\n" + ran.out[-3000:] + ran.err[-3000:])
            cls.seen[style] = {name: Picture(to / (str(tick) + ".png")) for name, tick in TICKS.items()}

    def test_whoever_one_steers_is_seen_behind_a_tree_and_not_through_dots(self):
        seen = self.seen["real"]
        self.assertGreater(seen["alone"].many(red), 800)
        self.assertGreater(seen["behind a tree"].many(red), 0.85 * seen["alone"].many(red))
        self.assertLess(seen["behind a tree"].holes(), 0.02 * seen["behind a tree"].many(red))

    def test_the_coat_of_who_carries_a_lantern_keeps_its_red_in_the_glow(self):
        seen = self.seen["real"]
        self.assertGreater(seen["glow"].many(red), 0.6 * seen["alone"].many(red))

    def test_under_the_evening_sky_a_wood_is_not_black_and_at_night_it_is_darker(self):
        dusk, night = (self.seen["real"][name].wood() for name in ("dusk", "night"))
        self.assertGreater(dusk, 16)  # 21 when this was written. Before, the dark parts of the same wood were half as light, in three pictures of a game
        self.assertLess(night, dusk)


class Picture:
    def __init__(self, png=None, rows=None):
        points = [] if rows else list(palette.points_of(png))
        self.rows = rows or [points[y * 640:y * 640 + 640] for y in range(360)]

    def many(self, such):
        """How many of the points in the middle, where she stands, are such ones."""
        return sum(such(colour) for row in self.rows[60:] for colour in row[200:440])

    def holes(self):
        """Points in her coat that are not hers, each alone among those that are: what is seen through dots has hundreds of them."""
        rows = self.rows
        return sum(not red(rows[y][x]) and red(rows[y - 1][x]) + red(rows[y + 1][x]) + red(rows[y][x - 1]) + red(rows[y][x + 1]) >= 3 for y in range(60, 359) for x in range(200, 440))

    def wood(self):
        """How bright the trees behind her are, of 255: the darkest half of what is beside her, above the ground."""
        there = sorted(max(colour) for row in self.rows[90:150] for colour in row[:200] + row[440:])
        return sum(there[:len(there) // 2]) / (len(there) // 2)


if __name__ == "__main__":
    unittest.main()
