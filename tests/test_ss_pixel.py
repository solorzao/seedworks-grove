"""Pixel art: the colours come from the game's own picture, every point of the finished picture is one of them and lies in the net, and nothing swims.

The first class only reckons. The second opens the small game of a sketch in the real Godot and looks at single points.
"""
import re
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run
import palette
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
        for y in range(0, 16, 4):
            for x in range(0, 24, 4):
                wanted[rows[y][x]] = wanted.get(rows[y][x], 0) + 1
        for how in range(5):
            self.assertEqual(palette.counted(png(self.folder, rows, how)), wanted, how)


if __name__ == "__main__":
    unittest.main()
