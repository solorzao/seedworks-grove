"""Water as real as it gets: a stream is dark over its stones and white only where it falls, a lake lies still, the sea keeps its surf, and every other look keeps its own.

The first class only reads the kit. The second builds the small game of a sketch with a stream, a lake and a bay, and looks at single points of its pictures.
"""
import math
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

SCENE = '''using System;
using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly Land Valley = new Land(300, 5, Land.Isle(0, 0, 900, 4), Land.Hill(-60, -70, 190, 46), Land.Hill(70, -95, 110, 24), Land.Bay(0, 190, 150), Land.Lake(70, 30, 70, 5), Land.River(8, -60, -60, -30, -20, -10, 30, 0, 120));
        private Space _space;
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space);
            _space.Land(Valley, new Color("7fae52"), new Color("e0cfa0"), new Color("8d8a86"));
            _space.Sea(new Color("4fb3b0"), new Color("1d5f86"));
            _space.Hour(15f);
            Land.Course river = Valley.Rivers[0];
            foreach (Node one in _space.GetChildren())
                if (one is MeshInstance3D { MaterialOverride: ShaderMaterial { Shader: { } shader } } water && water.Mesh is ArrayMesh mesh && shader == (Shader)typeof(Space).GetField("SeaShader", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static).GetValue(null))
                {
                    Godot.Collections.Array all = mesh.SurfaceGetArrays(0); Vector3[] at = all[(int)Mesh.ArrayType.Vertex].AsVector3Array(); Color[] of = all[(int)Mesh.ArrayType.Color].AsColorArray();
                    if (of.Length == 0) { GD.Print("lake plain"); continue; }
                    if (Array.TrueForAll(of, c => c == Colors.Black)) { GD.Print("lake black"); continue; }
                    float high = -1f, falls = 0f; // how far the water stands above the rules', and how far it falls within a step
                    for (int i = 0; i < at.Length; i++)
                    {
                        int near = 0; float best = 1e9f;
                        for (int k = 0; k < river.X.Length; k++) { float d = new Vector2(at[i].X - river.X[k] * 0.001f, at[i].Z - river.Z[k] * 0.001f).LengthSquared(); if (d < best) (best, near) = (d, k); }
                        if (best < 1f) high = Mathf.Max(high, at[i].Y - river.High[Math.Max(0, near - 2)] * 0.001f);
                        if (best < 1f) falls = Mathf.Max(falls, river.High[near] * 0.001f - at[i].Y);
                    }
                    float white = 0f, whole = 0f; int[] corners = all[(int)Mesh.ArrayType.Index].AsInt32Array(); // how much of its surface is white: the points lie close together where it falls, so they do not count alike
                    for (int i = 0; i < corners.Length; i += 3)
                    {
                        int a = corners[i], b = corners[i + 1], c = corners[i + 2]; float size = (at[b] - at[a]).Cross(at[c] - at[a]).Length();
                        whole += size; if (of[a].R + of[b].R + of[c].R > 0.9f) white += size;
                    }
                    GD.Print($"river {at.Length} {high:0.00} {falls:0.00} {100f * white / whole:0}");
                }
        }
        protected override void Live()
        {
            Land.Course river = Valley.Rivers[0]; Vector3 On(int i, float above) { return new Vector3(river.X[i], river.High[i] + above * 1000f, river.Z[i]) * 0.001f; }
            if (Tick < 20) _space.Camera.LookAtFromPosition(On(46, 5f), On(22, 0f), Vector3.Up);
            else _space.Camera.LookAtFromPosition(new Vector3(70f, 9.5f, 72f), new Vector3(70f, 5f, 20f), Vector3.Up);
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''


def shader(name):
    return text("Surfaces").partition("string True" + name)[2].partition('}"; } }')[0]


class ReadTests(unittest.TestCase):
    def test_only_as_real_as_it_gets_a_stream_has_steps_and_a_bank_has_stones(self):
        """The other looks keep the ribbon, the lake without colours and the map that they had."""
        valley = text("Valley")
        self.assertIn("if (Style.Now.Real) Brook(river); else Ribbon(river);", valley)
        self.assertIn("if (Style.Now.Real) Banks(lake);", valley)
        self.assertIn("Style.Now.Real ? new List<Color>() : null;", valley)
        self.assertIn("any && Style.Now.Real && n < level.Length", valley)
        for name in ("Brook(", "Banks(", "new Stones(", "Sedge("):
            for path in (REPO / "templates/godot-game/Assets/Game/Kit").glob("*.cs"):
                if path.stem not in ("Brook", "Valley"):
                    self.assertNotIn(name, path.read_text(encoding="utf-8"), path.stem)

    def test_the_sea_keeps_its_surf_and_a_lake_has_none(self):
        sea, _, fresh = shader("Sea").partition("if (salt > 0.001)")[2].partition("if (salt < 0.999)")
        self.assertIn("comes_ = fract(depth * 0.62 + now * 0.09", sea)
        self.assertNotIn("comes_", fresh)
        self.assertIn("said < 0.1 ? 0.0", shader("Sea"))  # black, as the mesh of a lake is

    def test_the_ground_and_the_stones_know_the_same_places_for_sand(self):
        """One is reckoned in the shader and one for the meshes, and where they differed a beach would lie full of boulders."""
        def numbers(code):
            return sorted(float(n) for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?=f?\b)", code))
        ground = shader("Ground").partition("float sandy(vec2 p, float path_) {")[2].partition("}")[0]
        stones = text("Brook").partition("float Sandy(float x, float z)")[2].partition("return ")
        body = re.sub(r"_land\.FromPath\(.*?\)\) \* 0\.001f", "", stones[0]) + stones[2].partition(";")[0]
        self.assertEqual(numbers(ground), numbers(body))

    def test_the_sedge_is_the_meadow_without_its_distance_from_the_water(self):
        words = re.search(r'TrueGrass\.Replace\("([^"]+)", "1\.0"\)', text("Brook"))[1]
        self.assertEqual(text("Foliage").partition("string TrueGrass")[2].partition('}"; } }')[0].count(words), 1)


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
        cls.seen, cls.said = {}, {}
        for style, ticks in (("toy", "2"), ("real", "14,34")):  # of the plain one only the meshes are asked
            to = cls.folder / style
            to.mkdir()
            ran = godot_run.run([*godot_run._screen(), GODOT, "--path", cls.folder / "made", "--resolution", "480x270", "--audio-driver", "Dummy", "--fixed-fps", "60",
                                 "--script", REPO / "tools/godot_picture.gd", "--", "--picture=" + str(to / "all.png"), "--each=" + str(to), "--ticks=" + ticks],
                                cls.folder, 900, also={**godot_run._apart(cls.folder / "home"), "STUDIO_STYLE": style})
            wrong = godot_run.verdict(ran, style)
            if "Forward+" not in ran.out:
                raise unittest.SkipTest("Godot draws in its simpler way here, which has no depth to read")
            if wrong or "SHADER ERROR" in ran.out + ran.err:
                raise AssertionError(str(wrong) + "\n" + ran.out[-3000:] + ran.err[-3000:])
            cls.said[style] = ran.out
            cls.seen[style] = [list(palette.points_of(to / (str(tick) + ".png"))) for tick in ticks.split(",")]

    def test_a_stream_falls_from_pool_to_pool_and_never_stands_above_the_water_of_the_rules(self):
        plain = re.search(r"river (\d+) ([-\d.]+) ([-\d.]+) (\d+)", self.said["toy"])
        real = re.search(r"river (\d+) ([-\d.]+) ([-\d.]+) (\d+)", self.said["real"])
        self.assertLess(float(real[2]), 0.1)
        self.assertGreater(float(real[3]), 0.2)  # a pool lies so much lower than the slope above it
        self.assertLess(int(real[4]), 30)  # and only a part of it is white
        self.assertGreater(int(real[1]), int(plain[1]))
        self.assertIn("lake plain", self.said["toy"])
        self.assertIn("lake black", self.said["real"])

    def test_nothing_in_the_water_is_as_bright_as_a_cloud_and_most_of_it_is_dark(self):
        def light(colour):
            return 0.3 * colour[0] + 0.6 * colour[1] + 0.1 * colour[2]
        lake = [light(c) for c in self.seen["real"][1][480 * 150:]]
        self.assertLess(sorted(lake)[int(0.995 * len(lake))], 190)
        stream = sorted(light(c) for y in range(112, 248) for c in self.seen["real"][0][y * 480 + 150:y * 480 + 330])
        self.assertLess(stream[len(stream) // 2], 120)
        self.assertGreater(stream[int(0.97 * len(stream))], 120)  # there it falls


if __name__ == "__main__":
    unittest.main()
