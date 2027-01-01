"""The land that the rules walk on: templates/godot-game/Assets/Sim/Land.cs, and tools/godot_run.py land, which shows one from above and answers in words.
.NET plays with a small island, without Godot. Left out where there is no .NET."""
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO

sys.path.insert(0, str(REPO / "tools"))
import godot_run  # noqa: E402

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

        // From anywhere to anywhere, round a wood, houses and posts, in real steps, by somebody who now and then errs.
        Spots houses = new Spots(2600, new Spot(-14 * M, 32 * M), new Spot(-4 * M, 44 * M), new Spot(6 * M, 34 * M)), posts = land.Strew(9, 60, -10, 35, 50, 1, 200);
        Spots[] all = { wood, houses, posts };
        (int, int) Any()
        {
            while (true)
            {
                int ax = chance.NextRange(-95 * M, 95 * M), az = chance.NextRange(-95 * M, 95 * M);
                if (land.Dry(ax, az) && land.Steep(ax, az) < 80 && Array.TrueForAll(all, one => one.Gap(ax, az) >= 0)) return (ax, az);
            }
        }
        int arrived = 0, nowhere = 0, longest = 0; long went = 0; bool alike = true;
        for (int n1 = 0; n1 < 60; n1++)
        {
            (int gx, int gz) = Any(); (int ax, int az) = Any(); int within = n1 % 3 == 0 ? 500 : 2500, step = n1 % 4 == 3 ? 130 : 75, t = 0;
            Land cold = n1 < 3 ? Made(7) : land; // one of whom nobody has asked anything yet
            for (; t < 9000; t++)
            {
                bool can = land.Way(ax, az, gx, gz, within, step, out int dx, out int dz, all);
                if (n1 < 3) alike &= can == cold.Way(ax, az, gx, gz, within, step, out int ex, out int ez, all) && dx == ex && dz == ez;
                if (!can) { nowhere++; break; }
                if (dx == 0 && dz == 0) { if ((long)(gx - ax) * (gx - ax) + (long)(gz - az) * (gz - az) <= (long)within * within) arrived++; break; }
                if (n1 % 5 == 0 && chance.NextInt(100) < 8) dx = -dx;
                land.Walk(ref ax, ref az, dx, dz, all);
                unchecked { went = went * 31 + ax * 7L + az; }
            }
            longest = Math.Max(longest, t);
        }
        Console.WriteLine($"way {arrived} {nowhere} {alike} {longest < 9000} {went}");
        Spots ring = new Spots(1500, Enumerable.Range(0, 24).Select(k => new Spot(-10 * M + 6 * Land.Sin(k * 15), 40 * M + 6 * Land.Sin(k * 15 + 90))).ToArray());
        Console.WriteLine($"shut {land.Way(20 * M, 30 * M, -10 * M, 40 * M, 1000, 75, out _, out _, ring)} {land.Way(-9 * M, 41 * M, -12 * M, 40 * M, 1000, 75, out _, out _, ring)} {land.Way(20 * M, 30 * M, -10 * M, 40 * M, 1000, 75, out _, out _)}");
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
        Console.WriteLine($"wall {past} {back} {still > 300}");

        // A bank that is too steep only for the width of a hand, between two points of the net: whoever took the nearer way would stand before it for ever.
        Land bank = new Land(80, 1207, Land.Isle(0, 0, 160, 6), Land.Hill(-5, -26, 15, 13), Land.Flat(38, -16, 16, 7), Land.Cliff(-10, -7, 43), Land.Bay(-22, -14, 24),
            Land.Bay(-25, 37, 49), Land.Flat(39, 27, 22, 8), Land.Bay(-28, 22, 25), Land.Cliff(-21, -32, 12));
        int kx = -4082, kz = 10867, k1 = 0;
        for (; k1 < 9000 && bank.Way(kx, kz, 16458, -21815, 500, 75, out int dx, out int dz) && (dx != 0 || dz != 0); k1++) bank.Walk(ref kx, ref kz, dx, dz);
        Console.WriteLine($"bank {Math.Abs(kx - 16458) <= 500 && Math.Abs(kz + 21815) <= 500}");

        // Somebody goes on to one place, while others ask for 60 more: their way is not reckoned a second time.
        Land small = new Land(60, 3, Land.Isle(0, 0, 90, 4));
        long anew = 0;
        for (int k = 0; k < 61; k++)
        {
            if (k > 0) small.Way(0, 0, (k % 8 - 4) * 2 * M, (k / 8 + 2) * 2 * M, 1000, 75, out _, out _);
            long before = GC.GetAllocatedBytesForCurrentThread();
            small.Way(0, 0, -15 * M, 0, 1000, 75, out _, out _);
            if (k > 0) anew += GC.GetAllocatedBytesForCurrentThread() - before;
        }
        Console.WriteLine($"kept {anew < 50000} {anew}");

        int sx = -10 * M, sz = 140 * M, top = -9999;
        for (int t = 0; t < 3000; t++) { land.Sail(ref sx, ref sz, t % 900 < 450 ? 40 : -40, -80); top = Math.Max(top, land.Height(sx, sz)); }
        Console.WriteLine($"sail {top <= -700} {sz < 120 * M}");

        bool right = wood.All.Concat(grass.All).All(p => land.Height(p.X, p.Z) >= M && land.Steep(p.X, p.Z) <= 60 && land.FromPath(p.X, p.Z) >= 600);
        bool apart = wood.All.All(a => wood.All.All(b => a.Equals(b) || Math.Abs(a.X - b.X) + Math.Abs(a.Z - b.Z) >= 3 * M / 2));
        Console.WriteLine($"strewn {wood.All.Length > 120} {grass.All.Length > 400} {right} {apart} {wood.All.Select(p => p.Size).Distinct().Count() > 30}");
        // A house, turned: it is solid as far as its walls, and no farther. One slides along it from all sides, and none goes through.
        Spots village = new Spots(0, Spot.House("Hanne", 0, 20 * M, 30, 3, 5000), Spot.Bench("the bench", 9 * M, 26 * M), Spot.Post("the lamp", -6 * M, 26 * M));
        Land field = new Land(200, 3, Land.Isle(0, 0, 160, 3), Land.Flat(0, 20, 60, 2), Land.Path(3, 0, 50, 0, 32, 20, 10, 40, 0));
        Spot home = village.Named("Hanne");
        int through = 0, passed = 0, closest = 9999;
        for (int a = 0; a < 360; a += 3)
        {
            Land.Ahead(a, 12 * M, out int ox, out int oz); Land.Ahead(a + 180, 70, out int dx, out int dz);
            int hx = home.X + ox, hz = home.Z + oz;
            for (int t = 0; t < 700; t++)
            {
                field.Walk(ref hx, ref hz, dx, dz, village);
                home.Beside(0, 0, out int mx, out int mz);
                long ax = hx - mx, az = hz - mz, cos = Land.Sin(120), sin = Land.Sin(30), aside = Math.Abs(ax * cos - az * sin) / M, before = Math.Abs(ax * sin + az * cos) / M;
                if (aside < home.Wide / 2 + 200 && before < home.Deep / 2 + 200) through++;
                closest = Math.Min(closest, (int)Math.Max(aside - home.Wide / 2, before - home.Deep / 2));
            }
            if ((long)(hx - home.X) * -ox + (long)(hz - home.Z) * -oz > 0) passed++;
        }
        village.Before("Hanne", out int bx1, out int bz1);
        bool free = village.Gap(bx1, bz1) >= 0 && village.By(bx1, bz1) == "Hanne" && village.By(bx1 + 9 * M, bz1 + 20 * M) == null;
        home.Beside(home.Door, home.Deep / 2 + 400, out int step1, out int step2);
        Console.WriteLine($"walls {through} {passed > 100} {closest < 360} {free} {home.OnStep(step1, step2)} {home.OnStep(bx1, bz1)}");
        // Before a house on a slope, looking up it and down it: nobody stands in the ground, and the stone is as high as the house has it.
        Land hill = new Land(200, 3, Land.Isle(0, 0, 160, 3), Land.Hill(0, 0, 90, 24));
        Spot up = Spot.House("up", 0, 30 * M, 180, 3), down = Spot.House("down", 0, 30 * M, 0, 3);
        up.Beside(up.Door, up.Deep / 2 + 400, out int ux, out int uz); down.Beside(down.Door, down.Deep / 2 + 400, out int lx, out int lz);
        Console.WriteLine($"stands {hill.Height(ux, uz) > hill.Height(up.X, up.Z) + 250} {hill.Stands(up, ux, uz) == hill.Height(ux, uz)} {hill.Stands(down, lx, lz) == hill.Height(down.X, down.Z) + 250} {hill.Stands(up, 9 * M, 9 * M) == hill.Height(9 * M, 9 * M)}");
        string wrong = "nothing";
        try { village.Named("Hannah"); } catch (ArgumentException e) { wrong = e.Message; }
        Console.WriteLine($"called {wrong}");
        home.Beside(0, 1000, out int fx, out int fz);
        Console.WriteLine($"front {fx > home.X} {fz > home.Z}");

        Spots thick = field.Strew(5, 120, 0, 10, 110, 3, 500, 1, village), lights = field.Beside(3, 3, 0, 10, 90, 15, thick, village);
        bool good = lights.All.Length == 3 && lights.All.All(p => field.Height(p.X, p.Z) >= M && field.FromPath(p.X, p.Z) > 3 * M && thick.Gap(p.X, p.Z) >= 1000 && village.Gap(p.X, p.Z) >= 1000
            && lights.All.All(q => p.Equals(q) || (long)(p.X - q.X) * (p.X - q.X) + (long)(p.Z - q.Z) * (p.Z - q.Z) >= 225L * M * M));
        foreach (Spot light in lights.All) // the way that it looks leads to the path
        {
            bool there = false;
            for (int far = M; far < 18 * M; far += 500) { light.Beside(0, far, out int wx, out int wz); there |= field.FromPath(wx, wz) <= 1500; }
            good &= there;
        }
        string none = "nothing";
        try { field.Beside(3, 30, 0, 10, 40, 15, thick); } catch (InvalidOperationException e) { none = e.Message; }
        Console.WriteLine($"lights {good}");
        Console.WriteLine($"none {none}");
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
        for name in ("Land.cs", "Rng.cs", "Valley.cs", "Streets.cs"):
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

    def test_one_finds_the_way_from_anywhere_to_anywhere_and_it_is_the_same_whoever_has_asked_before(self):
        self.assertEqual(self.said["way"].rsplit(" ", 1), ["60 0 True True", "-1139690655906782890"], "arrived, no way, the same, in time, and the sum of all steps")

    def test_there_is_no_way_through_a_ring_of_stones_but_within_it(self):
        self.assertEqual(self.said["shut"], "False True True")

    def test_one_comes_past_a_house_on_both_sides_and_stands_still_in_a_corner(self):
        self.assertEqual(self.said["wall"], "2 0 True")

    def test_nobody_stands_still_before_a_bank_that_is_steep_for_the_width_of_a_hand(self):
        self.assertEqual(self.said["bank"], "True")

    def test_a_way_that_somebody_is_on_stays_reckoned_while_others_ask_for_many_places(self):
        self.assertTrue(self.said["kept"].startswith("True"), self.said["kept"])

    def test_what_is_strewn_lies_right(self):
        self.assertEqual(self.said["strewn"], "True True True True True")

    def test_a_house_is_solid_as_large_as_it_is_and_one_slides_along_its_walls(self):
        self.assertEqual(self.said["walls"], "0 True True True True False")
        self.assertEqual(self.said["front"], "True True", "turned to the right its front looks to the right")
        self.assertEqual(self.said["called"], "nothing here is called Hannah, only Hanne, the bench, the lamp")

    def test_nobody_stands_in_the_ground_before_a_door_that_looks_uphill(self):
        self.assertEqual(self.said["stands"], "True True True True")

    def test_places_off_the_path_are_found_seen_from_it_and_apart(self):
        self.assertEqual(self.said["lights"], "True")
        self.assertRegex(self.said["none"], "^only [0-9]+ of 30 places are to be found")

    def test_directions_are_whole_numbers(self):
        self.assertEqual(self.said["ahead"], "0 1000 -1000 500")


# A small game of somebody's own, as the rules of any game with a land: nothing in it says anything for the tool.
GAME = """using System;
using System.Collections.Generic;
namespace Game.Sim
{
    public static class Shore
    {
        public static readonly Land Ground = new Land(120, 5, Land.Isle(0, 0, 80, 4), Land.Path(3, 0, 25, 0, -20));
        public static readonly Spots Huts = new Spots(2500, new Spot(0, -6000), new Spot(12000, 4000));
        public static readonly Spots Stones = new Spots(1500, Ring());
        public const int MillX = 0, MillZ = -15000, WellX = -18000, WellZ = 0;
        private static Spot[] Ring()
        {
            Spot[] all = new Spot[24];
            for (int k = 0; k < 24; k++) all[k] = new Spot(WellX + 6 * Land.Sin(k * 15), WellZ + 6 * Land.Sin(k * 15 + 90));
            return all;
        }
    }

    public sealed class Stroll : ISimulation
    {
        public int X, Z, DogX;
        public void Start(Rng rng) { X = 1000; Z = 20000; DogX = 5000; }
        public void Step(IReadOnlyList<Command> commands, Rng rng)
        {
            int dz = 15000, x = 0, z = 0;
            Shore.Ground.Walk(ref DogX, ref dz, 10, 0, Shore.Huts);
            foreach (Command command in commands) if (command.Action == "x") x = command.Value; else if (command.Action == "y") z = command.Value;
            if (x != 0 || z != 0) Shore.Ground.Walk(ref X, ref Z, x * 80, z * 80, Shore.Huts, Shore.Stones);
        }
        public string Validate() { return null; }
        public void Write(StateWriter w) { w.Int("x", X); w.Int("z", Z); w.Int("dog.x", DogX); w.Int("dog.z", 15000); }
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class FromAboveTests(unittest.TestCase):
    """What an agent asks who has to choose a place."""

    @classmethod
    def setUpClass(cls):
        cls.game = Path(tempfile.mkdtemp()) / "game"
        cls.addClassCleanup(shutil.rmtree, cls.game.parent, True)
        shutil.copytree(godot_run.TEMPLATE, cls.game, ignore=godot_run.LEFT_OUT)
        shutil.rmtree(cls.game / "Assets/Sim/Pong")
        factory, land = cls.game / "Assets/Sim/GameFactory.cs", cls.game / godot_run.LAND
        factory.write_text(factory.read_text(encoding="utf-8").replace("using Game.Sim.Pong;\n", "").replace("new PongGame(tuning)", "new Stroll()").replace(
            "PongGame.TuningDefaults()", "new KeyValuePair<string, int>[0]").replace("(string[])PongGame.CounterNames.Clone()", "new string[0]"), encoding="utf-8")
        (cls.game / "Assets/Sim/Stroll.cs").write_text(GAME, encoding="utf-8")
        (cls.game / godot_run.SAMPLE).unlink()
        text = land.read_text(encoding="utf-8")  # a game that began before there was a way
        land.write_text(text[:text.index("        // ---- the way to a place ----")] + text[text.index("        // ---- how it is made ----"):], encoding="utf-8")

    def asked(self, **more):
        said = []
        godot_run.land(self.game, report=said.append, **more)
        return "\n".join(said)

    def test_each_place_that_the_rules_name_is_there_and_how_one_gets_to_it(self):
        lines = {line.split(":")[0]: line for line in self.asked().splitlines()}
        self.assertTrue({"start 1 20", "Huts 1 0 -6", "Huts 2 12 4", "Mill 0 -15", "Well -18 0", "dog 5 15"} <= set(lines), lines)
        self.assertFalse([name for name in lines if name.startswith("Stones")], "many of one thing are drawn, and not named")
        self.assertRegex(lines["Mill 0 -15"], r"m high, \d+ steep, on the path, seen from \d+ of \d+ places on the path, .* \d+(\.\d)? m on foot from start to ")
        self.assertIn("NO WAY there on foot from start", lines["Well -18 0"])
        raw = (self.game / godot_run.SEEN).read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        self.assertGreater(min(struct.unpack(">2I", raw[16:24])), 900, "large enough to read")

    def test_one_asks_for_two_places_by_name_or_in_metres(self):
        said = self.asked(start=["mill"], to=["8", "20.5"], file=self.game.parent / "a.png")
        self.assertRegex(said, r"(?m)^From 0 -15 to 8 20\.5: (3[6-9]|4\d)(\.\d)? m on foot from Mill to 1 m before it, \d+ ticks$")
        self.assertTrue((self.game.parent / "a.png").is_file())
        said = self.asked(to=["-18", "0"])
        self.assertRegex(said, "NO WAY there on foot from start. The nearest place to it that one comes to is .*, [78](\\.\\d)? m away")
        self.assertIn(", INSIDE of something that stands there", self.asked(to=["0", "-7"]))
        self.assertRegex(self.asked(start=["huts", "2"], to=["8", "20.5"]), r"(?m)^From 12 4 to 8 20\.5: 1\d(\.\d)? m on foot from Huts 2 to ")
        with self.assertRaisesRegex(godot_run.Problem, "no place is called `the pub`. Two numbers in metres, such as -15 6, or one of: start, "):
            self.asked(to=["the", "pub"])


if __name__ == "__main__":
    unittest.main()
