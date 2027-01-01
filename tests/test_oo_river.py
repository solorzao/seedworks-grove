"""Rivers, lakes, bridges, fords and fields on the land of the rules: templates/godot-game/Assets/Sim/Valley.cs, without Godot. Left out where there is no .NET."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO
from test_jj_land import PROJECT, SIM

PROGRAM = """using System;
using System.Linq;
using Game.Sim;

static class Program
{
    const int M = Land.M;
    static readonly int[] Way = { 0, -110, 20, -70, -16, -30, 8, 10, -20, 60, 0, 130 };
    static Land Made(params Land.Part[] more)
    {
        return new Land(360, 5, more.Concat(new[] { Land.Path(3, 50, 40, 0, 36, -50, 40, -60, 0, 0, -12, 50, -14), Land.Isle(0, 0, 900, 3), Land.Hill(-80, -60, 120, 26), Land.Hill(80, 20, 120, 22),
            Land.Hill(0, -100, 160, 20), Land.Bay(0, 170, 110) }).ToArray());
    }
    static string Wrong(Func<Land> make) { try { make(); return "nothing"; } catch (InvalidOperationException e) { return e.Message; } }

    static void Main()
    {
        Land land = Made(Land.Ford(0, -12, 9), Land.River(9, Way), Land.Lake(0, -110, 40, 17)), again = Made(Land.Ford(0, -12, 9), Land.River(9, Way), Land.Lake(0, -110, 40, 17));
        Land.Course river = land.Rivers[0], bridge = land.Bridges[0];
        int up = 0, leaps = 0, shallow = 0, above = 0, differs = 0, last = 99 * M;
        for (int i = 0; i < river.X.Length; i++)
        {
            int water = land.Water(river.X[i], river.Z[i]), deep = water - land.Bed(river.X[i], river.Z[i]);
            bool ford = Math.Abs(river.X[i]) < 12 * M && Math.Abs(river.Z[i] + 12 * M) < 12 * M;
            if (i > 0 && river.High[i] > river.High[i - 1]) up++;
            if (water > last + 30) leaps++;
            if (deep < 900 && !ford) shallow++;
            last = water;
            for (int side = -12 * M; side <= 12 * M; side += 24 * M) // no water stands above the land beside it
                if (!river.Still[i] && water > 500 && land.FromWater(river.X[i] + side, river.Z[i]) > 2 * M && !land.Dry(river.X[i] + side, river.Z[i])) above++;
        }
        for (int z = -170 * M; z < 170 * M; z += 1730) for (int x = -170 * M; x < 170 * M; x += 1730) if (land.Height(x, z) != again.Height(x, z) || land.Water(x, z) != again.Water(x, z)) differs++;
        Console.WriteLine($"river {up} {leaps} {shallow} {above} {differs} begins {river.High[0]} ends {river.High[^1]} {river.Still[^1]}");
        int dry = 0; // the lake is round and deep, and holds its water
        for (int a = 0; a < 360; a += 10) { if (land.Dry(12 * Land.Sin(a), -110 * M + 12 * Land.Sin(a + 90))) dry++; if (!land.Dry(32 * Land.Sin(a), -110 * M + 32 * Land.Sin(a + 90)) && a != 0) dry++; }
        Console.WriteLine($"lake {land.Water(0, -110 * M)} {land.Bed(0, -110 * M) < 14 * M} {dry < 4}");

        // On foot: over the bridge, through the ford, and never into deep water anywhere else.
        string Goes(int x, int z, int toX, int toZ)
        {
            x *= M; z *= M; toX *= M; toZ *= M; int deepest = 0; bool planks = false;
            for (int t = 0; t < 9000; t++)
            {
                if (!land.Way(x, z, toX, toZ, 1500, 75, out int dx, out int dz)) return "no way";
                if (dx == 0 && dz == 0) return $"there {deepest} {planks}";
                land.Walk(ref x, ref z, dx, dz);
                deepest = Math.Max(deepest, land.Water(x, z) - land.Height(x, z)); planks |= land.Height(x, z) > land.Bed(x, z) + M;
            }
            return "never";
        }
        Console.WriteLine($"bridge {Goes(50, 40, -50, 40)}");
        Console.WriteLine($"ford {Goes(40, -14, -50, -4)}");
        int beside = 0, slid = 0, through = 0;
        for (int i = 20; i < river.X.Length - 60; i += 7)
        {
            int x = river.X[i] + 14 * M, z = river.Z[i]; // straight at the river: one slides along it and stays dry
            if (Math.Abs(z + 12 * M) < 16 * M || Math.Abs(z - 36 * M) < 12 * M || land.Steep(x, z) > 80) continue;
            for (int t = 0; t < 300; t++) land.Walk(ref x, ref z, -70, 20);
            beside++; if (land.Water(x, z) - land.Height(x, z) <= 500) slid++;
            if (x < river.X[i] - 8 * M && Math.Abs(z + 12 * M) > 16 * M && Math.Abs(z - 36 * M) > 12 * M) through++;
        }
        Console.WriteLine($"bank {beside > 10} {slid == beside} {through}");
        int mid = bridge.X.Length / 2, bx = bridge.X[mid], bz = bridge.Z[mid]; // off the middle of the bridge nobody falls: there is a railing
        for (int t = 0; t < 200; t++) land.Walk(ref bx, ref bz, 0, 70);
        Console.WriteLine($"railing {land.Height(bx, bz) > land.Water(bx, bz) + M || land.Dry(bx, bz)}");
        int sx = river.X[^40], sz = river.Z[^40], far = sz; // a boat goes up the river, and under the bridge
        for (int i = river.X.Length - 40; i > 150; i--) for (int t = 0; t < 20; t++) land.Sail(ref sx, ref sz, Math.Clamp(river.X[i] - sx, -90, 90), Math.Clamp(river.Z[i] - sz, -90, 90));
        Console.WriteLine($"boat {sz < bridge.Z[mid] - 8 * M}");
        int ends = 0;
        for (int a = 0; a < 360; a += 15)
        {
            Land.Ahead(a, 75, out int dx, out int dz); int x = 60 * M, z = 70 * M;
            for (int t = 0; t < 6000; t++) land.Walk(ref x, ref z, dx, dz);
            if (Math.Max(Math.Abs(x), Math.Abs(z)) >= land.Wide / 2 - 500) ends++;
        }
        Console.WriteLine($"end {ends}");

        Spots vines = land.Rows(70, 30, 40, 30, Land.Downhill, 2000, 1000, 300), apples = land.Rows(-60, 70, 40, 40, 20, 6000, 5000, 300), all = land.Rows(0, 20, 120, 120, 0, 3000, 1000, 0);
        Spot one = vines.All[0];
        bool even = vines.All.All(p => { int dx = p.X - one.X, dz = p.Z - one.Z; long cos = Land.Sin(one.Turn + 90), sin = Land.Sin(one.Turn); long right = ((dx * cos - dz * sin) / M % 2000 + 2000) % 2000, on = ((dx * sin + dz * cos) / M % 1000 + 1000) % 1000;
            return (right < 200 || right > 1800) && (on < 200 || on > 800); });
        Land.Ahead(180 - one.Turn, 8 * M, out int ax, out int az);
        bool right = all.All.All(p => land.Dry(p.X, p.Z) && land.FromPath(p.X, p.Z) >= 900 && land.FromWater(p.X, p.Z) >= 3 * M);
        Console.WriteLine($"rows {vines.All.Length > 300} {even} {Math.Abs(land.Height(70 * M + ax, 30 * M + az) - land.Height(70 * M - ax, 30 * M - az)) > 2 * M} {right} {apples.All.Length > 30} {vines.Every}");
        Spots wood = land.Strew(3, 400, 0, 0, 300);
        Console.WriteLine($"wood {wood.All.Length > 200} {wood.All.All(p => land.Dry(p.X, p.Z) && land.FromPath(p.X, p.Z) > 0)}");
        Land high = new Land(500, 11, Land.Isle(0, 0, 1600, 3), Land.Hill(-70, -190, 200, 62), Land.Hill(70, -200, 200, 70), Land.Hill(0, -130, 150, 16), Land.Bay(-10, 285, 150),
            Land.Lake(4, -128, 44, 19), Land.River(9, 4, -128, 14, -80, -18, -40, 6, 10, -22, 60, -6, 110, -14, 170, -12, 235));
        int runs = 0, wet = 0, top = high.Lakes[0].High[0];
        bool In(int x, int z) { return high.Water(x, z) > top - 60 && high.Bed(x, z) < top; }
        for (int x = -60 * M; x < 70 * M; x += M) for (int z = -190 * M; z < -70 * M; z += M)
        {
            if (!In(x, z) || high.Bed(x, z) > top - 200) continue;
            wet++;
            foreach ((int dx, int dz) in new[] { (M, 0), (-M, 0), (0, M), (0, -M) }) if (!In(x + dx, z + dz) && high.Dry(x + dx, z + dz) && high.Bed(x + dx, z + dz) < top - 200) runs++;
        }
        Console.WriteLine($"rim {wet > 700} {runs}");
        Land over = new Land(300, 3, Land.Isle(0, 0, 1400, 8), Land.River(9, -160, 0, 160, 0)); // from edge to edge, where there is no sea
        int bx2 = 0, bz2 = 0;
        for (int t = 0; t < 9000; t++) over.Sail(ref bx2, ref bz2, 70, 0);
        Console.WriteLine($"over {over.Rivers[0].High.Min() > 5 * M} {over.Water(149 * M, 0) > 5 * M} {bx2 > 100 * M && bx2 <= 150 * M}");
        Land.Part[] steep = { Land.Isle(0, 0, 1400, 5), Land.Hill(-90, -110, 200, 60), Land.Hill(110, -60, 200, 45), Land.Hill(140, 60, 160, 24), Land.Lake(-90, -120, 30, 40), Land.Lake(30, 30, 70, 6),
            Land.River(6, -90, -120, -60, -70, -20, -40, 20, -10, 30, 40), Land.River(7, 130, 40, 90, 70, 60, 90, 20, 100, 30, 40) };
        Land alone = new Land(420, 23, steep), with = new Land(420, 23, steep.Append(Land.Path(3, 60, 130, 90, 100, 110, 50, 100, 0)).ToArray());
        int cut = 0, wall = 0;
        for (int j = 0; j <= with.Cells; j++) for (int i = 0; i <= with.Cells; i++) if (alone.Corner(i, j) >= alone.WaterAt(i, j) && with.Corner(i, j) < with.WaterAt(i, j)) cut++;
        foreach (Land.Course stream in alone.Rivers) for (int i = 1; i < stream.High.Length; i++) wall = Math.Max(wall, stream.High[i - 1] - stream.High[i]);
        Console.WriteLine($"steep {with.Bridges.Count} {cut} {wall}");
        Console.WriteLine($"nowhere {Wrong(() => Made(Land.River(9, 0, -110, 20, -60)))}");
        Console.WriteLine($"uphill {Wrong(() => Made(Land.Lake(0, -110, 40, 17), Land.Lake(0, 60, 30, 2), Land.River(9, 0, 60, 20, -40, 0, -110)))}");
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class RiverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in ("Land.cs", "Rng.cs", "Valley.cs", "Streets.cs"):
            shutil.copy(SIM / name, folder)
        (folder / "river.csproj").write_text(PROJECT, encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        done = subprocess.run(["dotnet", "run", "--project", str(folder / "river.csproj")], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        cls.said = dict(line.split(" ", 1) for line in done.stdout.splitlines())

    def test_a_river_only_ever_falls_is_nowhere_too_shallow_and_lies_in_the_land(self):
        self.assertEqual(self.said["river"], "0 0 0 0 0 begins 17000 ends 0 True", "up, leaps, too shallow, above its banks, not the same again")

    def test_a_lake_in_the_hills_holds_its_water(self):
        self.assertEqual(self.said["lake"], "17000 True True")

    def test_no_water_of_a_lake_stands_over_lower_dry_land_where_its_river_falls_away(self):
        self.assertEqual(self.said["rim"], "True 0")

    def test_a_path_crosses_the_river_on_a_bridge_and_through_a_ford(self):
        self.assertEqual(self.said["bridge"], "there 0 True", "how deep she went, and was she on the planks")
        self.assertRegex(self.said["ford"], "^there [1-5][0-9][0-9] False$")

    def test_one_slides_along_a_deep_bank_and_nobody_falls_off_a_bridge(self):
        self.assertEqual(self.said["bank"], "True True 0")
        self.assertEqual(self.said["railing"], "True")

    def test_a_boat_goes_up_the_river_and_under_the_bridge(self):
        self.assertEqual(self.said["boat"], "True")

    def test_nobody_walks_over_the_end_of_a_land_without_a_sea(self):
        self.assertEqual(self.said["end"], "0")

    def test_a_river_goes_over_the_edge_as_high_as_the_land_is_and_a_boat_stays(self):
        self.assertEqual(self.said["over"], "True True True")

    def test_a_path_cuts_no_bank_and_a_steep_river_is_no_wall_of_water(self):
        bridges, cut, wall = map(int, self.said["steep"].split())
        self.assertEqual((bridges, cut), (1, 0))
        self.assertLess(wall, 1000)

    def test_a_field_has_even_rows_down_the_slope_and_leaves_paths_and_water_free(self):
        self.assertEqual(self.said["rows"], "True True True True True 1000")
        self.assertEqual(self.said["wood"], "True True")

    def test_a_river_that_cannot_be_says_why(self):
        self.assertRegex(self.said["nowhere"], "^the river ends on dry land at [0-9]+, -60: let it go on")
        self.assertRegex(self.said["uphill"], "^the river would have to flow uphill .* up to 17 metres")


if __name__ == "__main__":
    unittest.main()
