"""A town on the land of the rules: templates/godot-game/Assets/Sim/Streets.cs, without Godot. Left out where there is no .NET."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_jj_land import PROJECT, SIM

PROGRAM = """using System;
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
        for name in ("Land.cs", "Rng.cs", "Valley.cs", "Streets.cs", "Track.cs", "Lives.cs", "Crowd.cs", "Ways.cs", "Talk.cs", "Command.cs", "StateWriter.cs"):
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

    def test_what_cannot_be_says_why(self):
        self.assertRegex(self.said["early"], "^the houses of a town are there when its land is made")
        self.assertRegex(self.said["steep"], "^the street from -14, -14 climbs .* on only")
        self.assertRegex(self.said["lost"], "^there is no room for the inn at a street or a square near 90, 90")

    def test_a_land_without_a_town_has_none(self):
        self.assertEqual(self.said["bare"], "0 True")


if __name__ == "__main__":
    unittest.main()
