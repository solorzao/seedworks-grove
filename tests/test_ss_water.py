"""Watercolour and paper: a thin line stays one line, nothing swims, the rim leaves the counters alone, and every shape of a drawing is a card.

The first class only reads. The second opens the small game of a sketch in the real Godot, once in each style, and looks at single points.
"""
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run
from test_u_sketch_kit import GAME, lay

KIT = GAME / "Assets/Game/Kit"
CARD = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-50 -50 100 100"><defs><radialGradient id="g"><stop offset="0" stop-color="#fff"/>
<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
<g transform="rotate(90)"><rect x="-40" y="-40" width="80" height="80" fill="#e6c25a"/><circle r="16" fill="#e6c25a" transform="rotate(180)"/></g></svg>"""
GLOW = CARD.replace('fill="#e6c25a"', 'fill="url(#g)"')
VIEW = """
using Godot;

namespace Game.Runtime
{
    /// <summary>A camera that goes along, thin bars on a light wall, a dark corner, a card and a glow that stand in the world.</summary>
    public sealed partial class SketchView : Stage
    {
        protected override void Live() { Look.X = W / 2f + Mathf.Max(0, Tick - 340) * 1.5f; }
        protected override void Paint()
        {
            Fill(new Color("9fc0d8"));
            for (int i = 0; i < 40; i++) DrawRect(new Rect2(20f + 40f * i, 300f, 3f, 90f), new Color("3a2a20"));
            DrawRect(new Rect2(0f, 430f, 1600f, 110f), new Color("1a1a1a"));
            Art.Draw("card", new Vector2(480f, 150f), 0f, new Vector2(2f, 2f));
            Art.Draw("haze", new Vector2(800f, 150f), 0f, new Vector2(2f, 2f));
        }
        protected override void Write() { }
    }
}
"""
PAPER = (252, 248, 240)


def rows(file):
    """The rows of a PNG, each a list of colours."""
    data, at, packed, size = file.read_bytes(), 8, b"", None
    while at < len(data):
        long, kind = struct.unpack(">I4s", data[at:at + 8])
        if kind == b"IHDR":
            size = struct.unpack(">IIBB", data[at + 8:at + 18])
        packed += data[at + 8:at + 8 + long] if kind == b"IDAT" else b""
        at += 12 + long
    wide, high, _, how = size
    many, raw, over, made = {2: 3, 6: 4}[how], zlib.decompress(packed), bytearray(wide * {2: 3, 6: 4}[how]), []
    for y in range(high):
        start = y * (wide * many + 1)
        way, line = raw[start], bytearray(raw[start + 1:start + 1 + wide * many])
        for i in range(len(line)) if way else ():
            a, b, c = line[i - many] if i >= many else 0, over[i], over[i - many] if i >= many else 0
            near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            line[i] = (line[i] + (0, a, b, (a + b) // 2, near)[way]) & 255
        made.append([tuple(line[i:i + 3]) for i in range(0, len(line), many)])
        over = line
    return made


def light(colour):
    return sum(a * b for a, b in zip(colour, (0.299, 0.587, 0.114)))


class ReadTests(unittest.TestCase):
    def test_a_pass_reads_the_picture_at_most_twenty_times(self):
        water = re.search(r"void fragment\(\) \{.*", (KIT / "WaterStyle.cs").read_text(encoding="utf-8"), re.S)[0]
        inside = re.search(r"k < 4; k\+\+.*?i < 4; i\+\+\) \{(.*?)\}", water, re.S)[1]
        self.assertEqual(inside.count("soft("), 1)
        self.assertLessEqual(16 + (water.count("soft(") - 1) + water.count("texture("), 20)
        paper = (KIT / "PaperStyle.cs").read_text(encoding="utf-8")
        self.assertEqual(paper.count("texture("), 1)

    def test_nothing_in_them_goes_by_chance_or_by_the_clock(self):
        for name in ("WaterStyle.cs", "PaperStyle.cs"):
            self.assertNotRegex((KIT / name).read_text(encoding="utf-8"), r"GD\.Rand|new Random|Time\.Get|DateTime|\bTIME\b", name)


@unittest.skipUnless(GODOT and shutil.which("dotnet") and shutil.which("xvfb-run"), "there is no Godot here, or dotnet or xvfb-run is not installed")
class InGodotTests(unittest.TestCase):
    """One build, and one start for each style, in a window of 640 x 360: two points for three units. In two ticks the camera goes two points."""

    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        game = lay(folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(VIEW, encoding="utf-8")
        (game / "Assets/Art/card.svg").write_text(CARD, encoding="utf-8")
        (game / "Assets/Art/haze.svg").write_text(GLOW, encoding="utf-8")
        problem = godot_run.prepare(GODOT, game, folder / "made")
        if problem:
            raise AssertionError(problem)
        cls.seen, cls.said = {}, ""
        for style in ("water", "paper"):
            (folder / style).mkdir()
            ran = subprocess.run([shutil.which("xvfb-run"), "-a", "-s", "-screen 0 640x360x24", GODOT, "--path", str(folder / "made"), "--resolution", "640x360", "--audio-driver",
                                  "Dummy", "--fixed-fps", "60", "--script", str(REPO / "tools/godot_picture.gd"), "--", f"--picture={folder / style}.png", f"--each={folder / style}",
                                  "--ticks=20,340,342,344"], capture_output=True, text=True, timeout=900, env={**os.environ, "STUDIO_STYLE": style})
            cls.said += ran.stdout + ran.stderr
            cls.seen[style] = {tick: rows(folder / style / f"{tick}.png") for tick in (20, 340, 342, 344)}

    def at(self, style, x, y, tick=340):
        """The colour there, in units of the picture, out of nine points around it: the grain of the paper does not count."""
        picture, x, y = self.seen[style][tick], round(x * 2 / 3), round(y * 2 / 3)
        return tuple(sum(picture[y + b][x + a][i] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9 for i in range(3))

    def test_a_thin_bar_is_one_dark_line(self):
        """It became two: the edge was darkened on both of its sides."""
        for y in (315, 345, 375):
            line = [light(colour) for colour in self.seen["water"][340][round(y * 2 / 3)]]
            for bar in range(2, 22):
                middle = round((21.5 + 40 * bar) * 2 / 3)
                near = line[middle - 9:middle + 10]
                dark = [value < (min(near) + max(near)) / 2 for value in near]
                self.assertEqual(sum(1 for a, b in zip([False] + dark, dark) if b and not a), 1, (y, bar, [round(v) for v in near]))

    def test_nothing_swims_when_the_camera_moves(self):
        """What stands in the world looks the same two ticks later, two points further to the left."""
        for style, most in (("water", 9), ("paper", 6)):
            first, later = self.seen[style][342], self.seen[style][344]
            far = [abs(light(first[y][x]) - light(later[y][x - 2])) for y in range(195, 265, 3) for x in range(30, 600)]
            self.assertLess(sum(far) / len(far), 2.5, style)
            self.assertLess(sorted(far)[int(len(far) * 0.98)], most, style)

    def test_the_rim_is_wide_at_first_and_leaves_the_counters_alone_in_play(self):
        rim = [light(self.at("water", x, 9, 20)) for x in range(100, 900, 40)]
        play = [light(self.at("water", x, 16)) for x in range(20, 940, 40)]
        self.assertGreater(sum(rim) / len(rim), 225)
        self.assertLess(max(play), 215, "where the counters stand it is painted")
        self.assertGreater(light(self.at("water", 480, 1.6)), 225, "and the paper is seen all the same")

    def test_what_is_black_is_a_deep_blue(self):
        r, g, b = self.at("water", 480, 490)
        self.assertGreater(b, r + 15)
        self.assertGreater(b, g + 10)

    def test_a_drawing_throws_its_shadow_to_the_right_and_down(self):
        """The card reaches from 400 to 560 and from 70 to 230. It is turned in the drawing: the shadow falls to the same side all the same."""
        ground = light(self.at("paper", 480, 30))
        right, down, left, up = (light(self.at("paper", *place)) for place in ((564, 150), (480, 234), (396, 150), (480, 66)))
        self.assertLess(right, ground - 25)
        self.assertLess(down, ground - 25)
        self.assertLess(max(right, down), min(left, up) - 8)

    def test_a_shape_in_a_drawing_lies_on_the_one_before_it(self):
        """The disc has the colour of the card: without its shadow nobody could tell it. It reaches 32 units around 480, 150.
        It is turned by itself, too: its shadow fell to the other side then."""
        card = light(self.at("paper", 430, 100))
        self.assertLess(light(self.at("paper", 480 + 25, 150 + 24)), card - 15)
        self.assertLess(light(self.at("paper", 480 + 25, 150 + 24)), light(self.at("paper", 480 - 25, 150 - 24)) - 8)
        self.assertGreater(light(self.at("paper", 480, 150)), card - 8)

    def test_light_and_mist_throw_none(self):
        ground = light(self.at("paper", 680, 30))
        self.assertGreater(light(self.at("paper", 884, 150)), ground - 8)
        self.assertGreater(light(self.at("paper", 800, 234)), ground - 8)

    def test_nothing_was_wrong(self):
        self.assertNotRegex(self.said, r"SHADER ERROR|ERROR:|Unhandled")


if __name__ == "__main__":
    unittest.main()
