"""Pixel art: the colours come from the game's own picture, every point of the finished picture is one of them and lies in the net, and nothing swims.

The first class only reckons. The second opens the small game of a sketch in the real Godot and looks at single points.
"""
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
import palette
import styles
from test_u_sketch_kit import lay

SKY = (40, 52, 110)


def rgb(line):
    return [tuple(bytes.fromhex(one)) for one in line.split()]


def png(folder, rows, how):
    """A PNG whose rows are packed in one of the five ways that there are."""
    many, over, data = 3, [0] * len(rows[0]) * 3, b""
    for row in rows:
        line = [v for colour in row for v in colour]
        out = []
        for i, v in enumerate(line):
            a, b, c = line[i - many] if i >= many else 0, over[i], over[i - many] if i >= many else 0
            near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            out.append((v - (0, a, b, (a + b) // 2, near)[how]) & 255)
        data, over = data + bytes([how] + out), line
    parts = [(b"IHDR", struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(data)), (b"IEND", b"")]
    file = folder / f"{how}.png"
    file.write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join(struct.pack(">I", len(d)) + n + d + struct.pack(">I", zlib.crc32(n + d)) for n, d in parts))
    return file


def rows(file):
    """Every point of a picture that Godot has saved."""
    wide, = struct.unpack(">I", file.read_bytes()[16:20])
    points = list(palette.points_of(file))
    return [points[n:n + wide] for n in range(0, len(points), wide)]


class PaletteTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_a_game_gets_sixteen_to_thirty_two_colours_and_the_same_ones_each_time(self):
        seen = {(20 + 2 * n, 30 + n, 90 + n): 400 - n for n in range(80)}
        line = palette.palette(seen)
        self.assertTrue(16 <= len(rgb(line)) <= 32, line)
        self.assertEqual(line, palette.palette(dict(reversed(seen.items()))))
        self.assertEqual(len(set(rgb(line))), len(rgb(line)))
        self.assertLessEqual(len(rgb(palette.palette({(r, g, b): 1 for r in range(0, 256, 32) for g in range(0, 256, 32) for b in range(0, 256, 32)}))), 32)

    def test_what_matters_keeps_its_own_colour(self):
        line = palette.palette({SKY: 90000, (44, 57, 118): 50000}, keep=["d9532c", (255, 217, 122)])
        self.assertIn((217, 83, 44), rgb(line))
        self.assertIn((255, 217, 122), rgb(line))

    def test_a_small_lamp_in_a_large_night_has_a_colour_of_its_own(self):
        seen = {(18 + n % 30, 24 + n % 20, 60 + n % 40): 3000 for n in range(200)}
        seen[(255, 204, 92)] = 12
        near = min(max(abs(a - b) for a, b in zip(one, (255, 204, 92))) for one in rgb(palette.palette(seen)))
        self.assertLess(near, 12)

    def test_a_place_in_another_colour_finds_one_for_it(self):
        """The first picture of a game is a blue night. Its second place may be a meadow."""
        found = rgb(palette.palette({(16 + n, 20 + n, 60 + 2 * n): 50 for n in range(60)}))
        self.assertTrue(any(g > r + 30 and g > b + 30 for r, g, b in found), found)
        self.assertTrue(any(r > g + 60 and r > b + 60 for r, g, b in found), found)

    def test_the_colours_of_a_drawing_and_of_a_picture_are_read(self):
        self.assertEqual(palette.drawn('<svg><path fill="#1B2140"/><path stroke="#fff"/><path style="fill:#1b2140"/></svg>'), {(27, 33, 64): 2, (255, 255, 255): 1})
        rows = [[(x * 7 % 256, y * 5 % 256, (x + y) * 3 % 256) for x in range(24)] for y in range(16)]
        wanted = {}
        for y in range(16):
            for x in range(24):
                wanted[rows[y][x]] = wanted.get(rows[y][x], 0) + 1
        for how in range(5):
            self.assertEqual(palette.counted(png(self.folder, rows, how)), wanted, how)

    def test_the_evening_has_darker_colours_of_its_own(self):
        seen = palette.evening({(200, 180, 120): 40, (90, 150, 80): 40})
        self.assertEqual(seen[(200, 180, 120)], 40)
        self.assertEqual(seen[(84, 86, 91)], 20)

    def test_a_small_figure_gets_smaller_points(self):
        self.assertEqual([palette.points(near) for near in (480, 320, 250, 200, 120)], [180, 180, 216, 270, 270])

    def test_the_style_of_a_drawing_says_its_colours_and_the_size_of_its_points(self):
        drawing = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" data-near="100,100,216"><path fill="#123456"/><path fill="#f0a040"/></svg>'
        lines = styles.says("pixel", drawing).splitlines()
        self.assertEqual((lines[0], lines[2]), ("pixel", "points: 250"))
        self.assertIn((240, 160, 64), rgb(lines[1].partition(": ")[2]))
        self.assertEqual(styles.says("water", drawing), "water\n")


VIEW = """
using Godot;

namespace Game.Runtime
{
    /// <summary>A ball that stands, one that goes, a glow, and a large surface that goes over into another colour.</summary>
    public sealed partial class SketchView : Stage
    {
        protected override void Live() { Look.X = W / 2f + Tick * 0.37f; }
        protected override void Paint()
        {
            Fill(new Color("28346e"), new Color("b05a82"));
            Art.Far(0f); Art.Glow(new Vector2(700f, 150f), 150f, new Color("ffd98a")); Art.Far(1f);
            DrawCircle(new Vector2(480f + Look.X - W / 2f, 300f), 40f, new Color("e37a32"));
            for (int i = 0; i < 12; i++) { Art.Place(new Vector2(60f + i * 130f, 440f)); DrawRect(new Rect2(-20f, -30f, 40f, 61f), new Color("3d8b62")); }
            Art.Place(Vector2.Zero);
        }
        protected override void Write() { Words.Number("Stars", "2 / 3", 34, 44); }
    }
}
"""
COLOURS = "12101e 28346e 4a3f78 6a4a78 8a5280 b05a82 c87f84 e37a32 f0b070 ffd98a fffdf0 3d8b62 205040 5a6ab0 9a9fd0 d0c8e0"


@unittest.skipUnless(GODOT and shutil.which("dotnet") and shutil.which("xvfb-run"), "there is no Godot here, or dotnet or xvfb-run is not installed")
class InGodotTests(unittest.TestCase):
    """One start of Godot, several moments of it, in a window of 640 x 360: a point is two pixels wide there."""

    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        game = lay(folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(VIEW, encoding="utf-8")
        (game / "Assets/STYLE.txt").write_text("pixel\npalette: %s\npoints: 120\n" % COLOURS, encoding="utf-8")
        problem = godot_run.prepare(GODOT, game, folder / "made")
        if problem:
            raise AssertionError(problem)
        (folder / "each").mkdir()
        ran = subprocess.run([shutil.which("xvfb-run"), "-a", "-s", "-screen 0 640x360x24", GODOT, "--path", str(folder / "made"), "--resolution", "640x360", "--audio-driver", "Dummy",
                              "--fixed-fps", "60", "--script", str(REPO / "tools/godot_picture.gd"), "--", f"--picture={folder / 'all.png'}", f"--each={folder / 'each'}",
                              "--ticks=40,42,44,46"], capture_output=True, text=True, timeout=600)
        cls.said = ran.stdout + ran.stderr
        cls.pictures = [rows(folder / "each" / f"{tick}.png") for tick in (40, 42, 44, 46)]

    def test_every_point_is_one_of_the_colours_and_lies_in_the_net(self):
        wanted = set(rgb(COLOURS))
        for picture in self.pictures:
            for y in range(120, 360, 3):  # below the words
                for x in range(0, 639, 3):
                    point = {picture[y + b][x + a] for a in range(3) for b in range(3)}
                    self.assertEqual(len(point), 1, (x, y, point))
                    self.assertLessEqual(point, wanted, (x, y))

    def test_a_glow_keeps_to_few_steps(self):
        line = [self.pictures[0][100][x] for x in range(466, 360, -3)]  # from its middle to the left: 700 x 150 of the picture is 466 x 100 of this window
        self.assertLessEqual(len(set(line)), 7, line)
        self.assertGreater(len(set(line)), 2, line)

    def test_things_keep_their_shape_while_the_camera_goes_by(self):
        """Each of the green boards is as wide in the next picture as in this one: none of its edges swims."""
        green, wide = (61, 139, 98), set()
        for picture in self.pictures:
            run = 0
            for x, colour in enumerate(picture[290]):
                if colour == green:
                    run += 1
                elif run:
                    wide |= {run} if x > run else set()  # one that the edge of the window cuts
                    run = 0
        self.assertEqual(len(wide), 1, wide)

    def test_nothing_was_wrong(self):
        self.assertNotRegex(self.said, r"SHADER ERROR|ERROR:|Unhandled")


if __name__ == "__main__":
    unittest.main()
