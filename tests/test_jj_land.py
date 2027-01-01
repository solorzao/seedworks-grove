"""The land that the rules walk on: templates/godot-game/Assets/Sim/Land.cs. .NET plays with a small island, without Godot. Left out where there is no .NET."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO

SIM = REPO / "templates/godot-game/Assets/Sim"
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><LangVersion>9.0</LangVersion><TreatWarningsAsErrors>true</TreatWarningsAsErrors></PropertyGroup>
</Project>
"""
PROGRAM = """using System;
using System.Linq;
using Game.Sim;

static class Program
{
    const int M = Land.M;
    static Land Made(int number)
    {
        return new Land(300, number, Land.Isle(0, 0, 200, 5), Land.Hill(40, -40, 100, 24), Land.Bay(-10, 95, 70), Land.Cliff(70, -95, 60),
            Land.Flat(-10, 40, 40, 2), Land.Flat(40, -40, 16, 27), Land.Path(3, -10, 40, 20, 30, 50, 5, 22, -18, 24, -38, 40, -40));
    }

    static void Main()
    {
        Land land = Made(7), again = Made(7), other = Made(8);
        Spots wood = land.Strew(5, 200, -50, -20, 90), grass = land.Strew(6, 500, 0, 0, 200, 0, 0);
        long sum = 0, same = 0, differs = 0; int leap = 0, wet = 0;
        for (int z = -150 * M; z <= 150 * M; z += 1370)
            for (int x = -150 * M; x <= 150 * M; x += 1370)
            {
                int high = land.Height(x, z);
                unchecked { sum = sum * 31 + high; }
                if (high == again.Height(x, z)) same++; else same = -99999999;
                if (high != other.Height(x, z)) differs++;
                leap = Math.Max(leap, Math.Abs(high - land.Height(x + 10, z)));
                if (Math.Max(Math.Abs(x), Math.Abs(z)) > 148 * M && high > -M) wet++;
            }
        foreach (Spot tree in wood.All) unchecked { sum = sum * 31 + tree.X + tree.Z * 7L + tree.Size; }
        Console.WriteLine($"sum {sum}");
        Console.WriteLine($"same {same > 0} {differs > 5000} leap {leap} dry at the rim {wet}");
        Console.WriteLine($"harbour {land.Height(-10 * M, 50 * M)} hill {land.Height(40 * M, -40 * M)} bay {land.Height(-10 * M, 95 * M)} far {land.Height(900 * M, 0)}");

        // On the path one comes to the top, and it is nowhere too steep.
        int[] way = { 20, 30, 50, 5, 22, -18, 24, -38, 40, -40 };
        int px = -10 * M, pz = 40 * M, n = 0, ticks = 0;
        while (n < way.Length && ticks++ < 20000)
        {
            int dx = way[n] * M - px, dz = way[n + 1] * M - pz, far = Math.Max(1, Math.Max(Math.Abs(dx), Math.Abs(dz)));
            if (far < 6 * M) { n += 2; continue; }
            land.Walk(ref px, ref pz, 70 * dx / far, 70 * dz / far, wood);
        }
        Console.WriteLine($"top {n == way.Length} {land.Height(px, pz) > 20 * M}");

        // Half an hour in all directions: never in the sea, in a tree or on what is too steep.
        Rng chance = new Rng(3);
        int x1 = -10 * M, z1 = 40 * M, moved = 0, amiss = 0, turn = 0, least = 0, near = 9999, steep = 0;
        for (int t = 0; t < 108000; t++)
        {
            if (t % 120 == 0) turn = chance.NextInt(360);
            Land.Ahead(turn, 75, out int dx, out int dz);
            int bx = x1, bz = z1;
            if (land.Walk(ref x1, ref z1, dx, dz, wood)) moved++;
            long gx = x1 - bx, gz = z1 - bz;
            if (gx * gx + gz * gz > 77 * 77) amiss++;
            least = Math.Min(least, land.Height(x1, z1)); near = Math.Min(near, wood.Gap(x1, z1));
            if (land.Height(x1, z1) > 300) steep = Math.Max(steep, land.Steep(x1, z1));
        }
        Console.WriteLine($"walk {moved > 90000} {amiss} {least >= -500} {near >= 0} {steep <= 85}");

        // Straight at a tree, a little beside its middle: one comes past it.
        Spots one = new Spots(700, new Spot(-10 * M, 30 * M));
        int tx = -10 * M + 30, tz = 40 * M;
        for (int t = 0; t < 400; t++) land.Walk(ref tx, ref tz, 0, -70, one);
        Console.WriteLine($"past {tz < 25 * M}");

        // Straight at a house 30 cm beside its middle, on both sides: past it, too. Into a corner between two: there one stands still and does not tremble.
        int past = 0, back = 0, still = 0;
        foreach (int beside in new[] { -300, 300 })
        {
            int hx = -10 * M + beside, hz = 40 * M;
            for (int t = 0; t < 600; t++) land.Walk(ref hx, ref hz, 0, -70, new Spots(3600, new Spot(-10 * M, 30 * M)));
            if (hz < 25 * M) past++;
        }
        Spots corner = new Spots(3600, new Spot(-14 * M, 30 * M), new Spot(-7 * M, 30 * M));
        int cx = -10 * M, cz = 40 * M, last = 0;
        for (int t = 0; t < 600; t++)
        {
            int wasx = cx;
            if (!land.Walk(ref cx, ref cz, 0, -70, corner)) still++;
            if (t > 300 && (cx - wasx) * last < 0) back++;
            last = cx - wasx;
        }
        Console.WriteLine($"house {past} {back} {still > 300}");

        int sx = -10 * M, sz = 140 * M, top = -9999;
        for (int t = 0; t < 3000; t++) { land.Sail(ref sx, ref sz, t % 900 < 450 ? 40 : -40, -80); top = Math.Max(top, land.Height(sx, sz)); }
        Console.WriteLine($"sail {top <= -700} {sz < 120 * M}");

        bool right = wood.All.Concat(grass.All).All(p => land.Height(p.X, p.Z) >= M && land.Steep(p.X, p.Z) <= 60 && land.FromPath(p.X, p.Z) >= 600);
        bool apart = wood.All.All(a => wood.All.All(b => a.Equals(b) || Math.Abs(a.X - b.X) + Math.Abs(a.Z - b.Z) >= 3 * M / 2));
        Console.WriteLine($"strewn {wood.All.Length > 120} {grass.All.Length > 400} {right} {apart} {wood.All.Select(p => p.Size).Distinct().Count() > 30}");
        Console.WriteLine($"ahead {Land.Sin(0)} {Land.Sin(90)} {Land.Sin(-90)} {Land.Sin(30)}");
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class LandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in ("Land.cs", "Rng.cs"):
            shutil.copy(SIM / name, folder)
        (folder / "land.csproj").write_text(PROJECT, encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        done = subprocess.run(["dotnet", "run", "--project", str(folder / "land.csproj")], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        cls.said = dict(line.split(" ", 1) for line in done.stdout.splitlines())

    def test_it_is_the_same_on_every_computer_and_another_number_is_another_land(self):
        self.assertEqual(self.said["sum"], "-370528820046971792", "the land of every game that there is has changed: only on purpose")
        self.assertTrue(self.said["same"].startswith("True True"), self.said["same"])

    def test_it_is_smooth_and_ends_in_the_sea(self):
        words = self.said["same"].split()
        self.assertLess(int(words[3]), 60, "more than 6 up on 1 is a crack in the ground")
        self.assertEqual(words[-1], "0")

    def test_each_part_of_the_page_does_what_it_says(self):
        words = self.said["harbour"].split()
        harbour, hill, bay, far = int(words[0]), int(words[2]), int(words[4]), int(words[6])
        self.assertTrue(1700 < harbour < 2300, harbour)
        self.assertTrue(26000 < hill < 28000, hill)
        self.assertLess(bay, -2000)
        self.assertLess(far, -5000)

    def test_a_path_leads_up_the_hill(self):
        self.assertEqual(self.said["top"], "True True")

    def test_who_walks_about_for_half_an_hour_is_never_in_the_sea_in_a_tree_or_on_a_cliff(self):
        self.assertEqual(self.said["walk"], "True 0 True True True")

    def test_one_slides_past_a_tree_and_a_boat_stays_on_the_water(self):
        self.assertEqual((self.said["past"], self.said["sail"]), ("True", "True True"))

    def test_one_comes_past_a_house_on_both_sides_and_stands_still_in_a_corner(self):
        self.assertEqual(self.said["house"], "2 0 True")

    def test_what_is_strewn_lies_right(self):
        self.assertEqual(self.said["strewn"], "True True True True True")

    def test_directions_are_whole_numbers(self):
        self.assertEqual(self.said["ahead"], "0 1000 -1000 500")


if __name__ == "__main__":
    unittest.main()
