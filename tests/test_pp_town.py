"""A town on the land of the rules: templates/godot-game/Assets/Sim/Streets.cs, without Godot. Left out where there is no .NET."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_jj_land import PROJECT, SIM

PROGRAM = """using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;

static class Program
{
    const int M = Land.M;
    static Streets Made(params Streets.Part[] more)
    {
        return new Streets(7, more.Concat(new[] { Streets.Market("the market", 0, 8, 28, 20, 9), Streets.Square("the quay", 0, 66, 64, 9, 2),
            Streets.Street(5, -10, 64, -13, 42, -6, 12), Streets.Street(3, 18, 64, 23, 46, 14, 32, 11, 14), Streets.Street(4, 10, 6, 34, 4, 50, 12),
            Streets.Terrace(4, 6, 0, 20, -20, 46, -18), Streets.Shop("the bakery", -14, 12), Streets.Tower("the clock tower", 14, 0) }).ToArray());
    }
    static Land On(params Streets[] towns)
    {
        return new Land(300, 7, new[] { Land.Isle(0, -50, 260, 4), Land.Hill(0, -95, 240, 34), Land.Bay(0, 128, 110) }.Concat(towns.Select(Land.Town)).Append(Land.Path(3, 50, 12, 80, 0)).ToArray());
    }
    static string Wrong(Action make) { try { make(); return "nothing"; } catch (Exception e) { return e.Message; } }

    static void Main()
    {
        Streets town = Made(), same = Made(); Land land = On(town), again = On(same), bare = On();
        Spot[] homes = town.Houses.All; int into = 0, apart = 0, paved = 0;
        for (int i = 0; i < homes.Length; i++)
        {
            for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++)
            {
                homes[i].Beside(a * (homes[i].Wide / 2 - 150), b * (homes[i].Deep / 2 - 150), out int x, out int z);
                if (town.On(x, z, out _)) paved++;
                for (int k = 0; k < homes.Length; k++) if (k != i && homes[k].From(x, z) < -150) into++;
            }
            if (!homes.Where((other, k) => k != i).Any(other => { homes[i].Beside(homes[i].Wide / 2 + 100, 0, out int x, out int z); homes[i].Beside(-homes[i].Wide / 2 - 100, 0, out int lx, out int lz); return other.From(x, z) <= 0 || other.From(lx, lz) <= 0; })) apart++;
        }
        Console.WriteLine($"houses {homes.Length > 50} {into} {paved} {apart * 4 < homes.Length}");
        int differs = 0, leaps = 0, off = 0;
        for (int z = -60 * M; z < 90 * M; z += 1730) for (int x = -80 * M; x < 80 * M; x += 1730) if (land.Height(x, z) != again.Height(x, z)) differs++;
        for (int i = 0; i < homes.Length; i++) if (homes[i].X != same.Houses.All[i].X || homes[i].Number != same.Houses.All[i].Number) differs++;
        foreach (Streets.Way way in town.Ways) if (!way.Square) for (int i = 1; i < way.Feet.Length; i++) { if (Math.Abs(way.Feet[i] - way.Feet[i - 1]) > 110) leaps++; if (way.Feet[i] < way.Level[i]) off++; }
        int steps = town.Ways.Sum(way => way.Steps.Count), tall = town.Ways.Max(way => way.Steps.Count == 0 ? 0 : way.Steps.Max(one => one.High - one.Low));
        Console.WriteLine($"steps {steps > 40} {tall < 170} {leaps} {off}");
        Console.WriteLine($"same {differs}");
        string Its(Spot one) { return $"{one.X} {one.Z} {one.Turn} {one.Wide} {one.Deep} {one.Number} {one.Floors}"; }
        Streets shops = Made(Streets.Shop("the smith", 30, 3), Streets.Home("Ole", 22, 50)), more = Made(Streets.Street(4, -13, 20, -50, 24)); On(shops); On(more);
        HashSet<string> then = homes.Select(Its).ToHashSet(), later = more.Houses.All.Select(Its).ToHashSet();
        int far = homes.Count(one => !later.Contains(Its(one)) && (one.X > 0 || Math.Abs(one.Z - 22 * M) > 14 * M));
        Console.WriteLine($"grows {shops.Houses.All.Count(one => !then.Contains(Its(one)))} {shops.Houses.All.Length == homes.Length} {far} {more.Houses.All.Length > homes.Length + 5}");

        string Goes(string door, int x, int z)
        {
            town.Houses.Before(door, out int toX, out int toZ); int through = 0, last = land.Height(x, z), jumps = 0;
            for (int t = 0; t < 6000; t++)
            {
                if (!land.Way(x, z, toX, toZ, 800, 75, out int dx, out int dz)) return "no way";
                if (dx == 0 && dz == 0) return $"{through} {jumps} {town.Houses.By(x, z)}";
                if (!land.Walk(ref x, ref z, dx, dz)) return "stands still";
                if (homes.Any(one => one.From(x, z) < 200)) through++;
                int high = land.Height(x, z); if (Math.Abs(high - last) > 150) jumps++; last = high;
            }
            return "never";
        }
        Console.WriteLine($"bakery {Goes("the bakery", 44 * M, -18 * M)}");
        Console.WriteLine($"tower {Goes("the clock tower", 20 * M, 66 * M)}");
        Rng chance = new Rng(3); int px = 0, pz = 2 * M, inside = 0, out_ = 0;
        for (int t = 0, dir = 0; t < 60000; t++) // wherever somebody runs: never into a house, a stall or over a wall
        {
            if (t % 40 == 0) dir = chance.NextInt(360);
            Land.Ahead(dir, 75, out int dx, out int dz); land.Walk(ref px, ref pz, dx, dz);
            if (homes.Any(one => one.From(px, pz) < 150) || town.Things.All.Any(one => one.From(px, pz) < 100)) inside++;
            if (!town.On(px, pz, out _)) { out_++; px = 0; pz = 2 * M; }
        }
        Console.WriteLine($"about {inside} {out_ < 60}");
        Console.WriteLine($"named {homes[town.Houses.All.ToList().FindIndex(one => one.Name == "the clock tower")].Floors} {town.Fronts[town.Houses.All.ToList().FindIndex(one => one.Name == "the bakery")]}");
        Spots wood = land.Strew(5, 200, 0, 0, 160);
        Console.WriteLine($"wood {wood.All.Length > 40} {wood.All.Count(one => homes.Any(home => home.From(one.X, one.Z) < 500) || town.On(one.X, one.Z, out _))}");
        Lives lives = new Lives(land).Has("Hanne", "6 the market", "9 in the bakery", "12 before the bakery: sweeps", "18 the quay").Has("Jory", "0 behind the clock tower").Has("Lise", "0 the market");
        int Off(Person one, int x, int z) { return (int)Math.Sqrt(Math.Pow(one.X - x, 2) + Math.Pow(one.Z - z, 2)); }
        Spot fountain = town.Things.All.First(one => one.Name == "the market, the fountain"), tower = homes.First(one => one.Name == "the clock tower");
        town.Houses.Before("the bakery", out int doorX, out int doorZ); string day = "";
        foreach (int hour in new[] { 7, 10, 13, 19 })
        {
            lives.Start(hour); Person who = lives["Hanne"]; int near = Off(who, fountain.X, fountain.Z);
            day += who.In ? "in, " : near < fountain.Wide / 2 ? "in the water, " : near < fountain.Wide / 2 + 1500 ? "around the fountain, " : Off(who, doorX, doorZ) < 1500 ? who.Does + " at the door, " : Off(who, 0, 66 * M) < 1500 ? "on the quay" : "nowhere, ";
        }
        Person jory = lives["Jory"]; tower.Beside(0, tower.Deep / 2, out int frontX, out int frontZ); tower.Beside(0, -tower.Deep / 2, out int backX, out int backZ);
        Console.WriteLine($"people {day}; {tower.From(jory.X, jory.Z) > 0 && Off(jory, backX, backZ) < Off(jory, frontX, frontZ)}");
        Console.WriteLine($"unknown {Wrong(() => new Lives(land).Has("Ole", "0 the baths").Start())}");
        Console.WriteLine($"early {Wrong(() => { Spots all = Made().Houses; })}");
        Console.WriteLine($"steep {Wrong(() => On(Made(Streets.Square("the top", -14, -14, 8, 8, 25), Streets.Street(3, -14, -14, -10, 0))))}");
        Console.WriteLine($"lost {Wrong(() => On(Made(Streets.Shop("the inn", 90, 90))))}");
        int none = 0, full = 0;
        for (int n = 0; n < 40; n++)
        {
            Streets small = new Streets(n, Streets.Market("the market", 0, 8, 24, 20, 9)); new Land(120, 7, Land.Isle(0, 0, 200, 4), Land.Town(small));
            int stalls = small.Things.All.Count(one => one.Is == Built.Stall); if (stalls == 0) none++; if (stalls == 4) full++;
        }
        Console.WriteLine($"stalls {none} {full > 4 && full < 36}");
        Streets high = new Streets(23, Streets.Market("the corn market", -20, 30, 22, 24), Streets.Street(4, -20, 30, 8, 14, 12, -10, 30, -34), Streets.Street(3, 12, -10, 40, 0, 60, -10), Streets.Terrace(4, 30, -34, 50, -42, 68, -40));
        Land hill = new Land(500, 11, Land.Isle(0, 0, 900, 6), Land.Hill(50, -70, 260, 30), Land.Town(high)); int most = 0;
        foreach (int[] end in new[] { new[] { 60, -10, 894, -447 }, new[] { 68, -40, 994, 110 } }) for (int side = -900; side <= 900; side += 300) // out over the end of a street, and in again
        {
            int x = end[0] * M - end[2] * 3 - end[3] * side / 1000, z = end[1] * M - end[3] * 3 + end[2] * side / 1000, was = hill.Height(x, z);
            for (int t = 0; t < 160; t++) { int on = t < 80 ? 75 : -75; hill.Walk(ref x, ref z, end[2] * on / 1000, end[3] * on / 1000); int now = hill.Height(x, z); most = Math.Max(most, Math.Abs(now - was)); was = now; }
        }
        Console.WriteLine($"end {most <= 200} {most}");
        Console.WriteLine($"bare {bare.Towns.Count} {bare.Height(0, 8 * M) != 9 * M}");
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class TownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in ("Land.cs", "Rng.cs", "Valley.cs", "Streets.cs", "Track.cs", "Lives.cs", "Rooms.cs", "Chamber.cs", "Crowd.cs", "Ways.cs", "Talk.cs", "Command.cs", "StateWriter.cs"):
            shutil.copy(SIM / name, folder)
        (folder / "town.csproj").write_text(PROJECT, encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        done = subprocess.run(["dotnet", "run", "--project", str(folder / "town.csproj")], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        cls.said = dict(line.split(" ", 1) for line in done.stdout.splitlines())

    def test_houses_stand_wall_to_wall_and_never_in_one_another_or_in_the_street(self):
        self.assertEqual(self.said["houses"], "True 0 0 True", "more than fifty, in another one, in a street, few that stand alone")

    def test_a_steep_street_has_steps_and_nobody_sinks_into_one(self):
        self.assertEqual(self.said["steps"], "True True 0 0", "many, none too high, leaps, and below the step")

    def test_the_same_number_is_always_the_same_town(self):
        self.assertEqual(self.said["same"], "0")

    def test_one_more_shop_or_street_leaves_the_rest_of_the_town_as_it_was(self):
        self.assertEqual(self.said["grows"], "0 True 0 True", "houses that became others by two names, as many as before, others far from the new street, and it has houses of its own")

    def test_a_way_is_found_through_the_streets_to_a_door_with_a_name(self):
        self.assertEqual(self.said["bakery"], "0 0 the bakery")
        self.assertEqual(self.said["tower"], "0 0 the clock tower")
        self.assertEqual(self.said["named"], "5 Shop")

    def test_nobody_runs_into_a_house_a_stall_or_over_a_wall(self):
        self.assertEqual(self.said["about"], "0 True")

    def test_no_tree_grows_in_a_street_or_a_house(self):
        self.assertEqual(self.said["wood"], "True 0")

    def test_whoever_lives_there_knows_its_squares_and_its_houses_by_name(self):
        self.assertEqual(self.said["people"], "around the fountain, in, sweeps at the door, on the quay; True", "a day from the market to the quay, and somebody behind the tower")
        self.assertRegex(self.said["unknown"], '^Ole goes to "the baths", and there is no such place, only .*the bakery.*the market.*the quay')

    def test_every_market_has_stalls_whatever_its_number_and_not_all_have_the_same(self):
        self.assertEqual(self.said["stalls"], "0 True", "markets without one, and whether some are full and some are not")

    def test_one_walks_out_of_the_end_of_a_steep_street_onto_the_land_without_a_drop(self):
        self.assertRegex(self.said["end"], "^True", "the highest step in thousandths of a metre, and 200 is one of the stairs")

    def test_what_cannot_be_says_why(self):
        self.assertRegex(self.said["early"], "^the houses of a town are there when its land is made")
        self.assertRegex(self.said["steep"], "^the street from -14, -14 climbs .* on only")
        self.assertRegex(self.said["lost"], "^there is no room for the inn at a street or a square near 90, 90")

    def test_a_land_without_a_town_has_none(self):
        self.assertEqual(self.said["bare"], "0 True")


if __name__ == "__main__":
    unittest.main()
