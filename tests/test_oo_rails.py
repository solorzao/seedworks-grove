"""The way along which something runs by itself: templates/godot-game/Assets/Sim/Track.cs. .NET runs a train over a small valley, without Godot. Left out where there is no .NET."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO
from test_jj_land import PROJECT

SIM = REPO / "templates/godot-game/Assets/Sim"
PROGRAM = """using System;
using System.Linq;
using Game.Sim;

static class Program
{
    const int M = Land.M;
    static Track Way() { return new Track(4, 40, Track.Stop("the harbour", -210, 0, 40), Track.Via(-130, 20), Track.Via(-40, 0), Track.Stop("the vineyard", 60, 10, 40), Track.Via(140, -10), Track.Stop("the end", 215, 0, 40)); }
    static Land Made(Track way)
    {
        return new Land(500, 7, Land.Isle(0, 0, 900, 5), Land.Flat(0, 0, 480, 6), Land.Hill(-130, 20, 60, -16), Land.Hill(135, 0, 90, 40), Land.Rail(way));
    }
    static string Said(Action what) { try { what(); return "nothing"; } catch (Exception e) { return e.Message; } }

    static void Main()
    {
        Track way = Way(), again = Way();
        Console.WriteLine($"early {Said(() => way.At(0))}");
        Land land = Made(way); Made(again);
        long sum = 0; int steepest = 0, turns = 0, leap = 0, above = -99999, same = 0;
        for (int s = 0; s <= way.Long; s += 250)
        {
            Track.Place a = way.At(s), b = way.At(s + 1000), c = again.At(s);
            unchecked { sum = sum * 31 + a.X + a.Z * 7L + a.High * 3L + a.Turn; }
            if (a.X == c.X && a.High == c.High) same++;
            steepest = Math.Max(steepest, Math.Abs(a.Steep)); leap = Math.Max(leap, Math.Abs(way.At(s + 250).High - a.High));
            int turned = Math.Abs(a.Turn - b.Turn); turns = Math.Max(turns, Math.Min(turned, 360 - turned));
            if (way.Is(s) == Runs.Ground && way.Is(s - 6000) != Runs.Tunnel && way.Is(s + 6000) != Runs.Tunnel)
                for (int right = -1900; right <= 1900; right += 950) { a.Beside(right, 0, out int x, out int z); above = Math.Max(above, land.Height(x, z) - a.High); }
        }
        Console.WriteLine($"sum {sum} {same == way.Long / 250 + 1}");
        Console.WriteLine($"smooth {steepest <= 41} {leap <= 12} {turns <= 3} {above < 0}");
        Console.WriteLine("under " + string.Join(" ", Enumerable.Range(0, way.Long / M).Select(i => way.Is(i * M)).Aggregate(new System.Collections.Generic.List<Runs>(), (all, one) => { if (all.Count == 0 || all[^1] != one) all.Add(one); return all; })));
        Track over = new Track(4, 40, Track.Via(-200, 0), Track.Via(0, 0), Track.Via(200, 0));
        Land valley = new Land(500, 7, Land.Isle(0, 0, 900, 5), Land.Flat(0, 0, 480, 9), Land.Rail(over), Land.River(4, 20, -200, 30, 0, 20, 300));
        int mid = Enumerable.Range(0, over.Long / 250).Select(i => i * 250).OrderBy(s => { Track.Place p = over.At(s); return valley.FromWater(p.X, p.Z); }).First();
        Track.Place wet = over.At(mid);
        Console.WriteLine($"river {over.Is(mid)} {valley.Water(wet.X, wet.Z) - valley.Bed(wet.X, wet.Z) > 500} {wet.High > valley.Water(wet.X, wet.Z) + 300} {over.Is(40 * M)}");
        int halt = way.Where("the vineyard");
        Track.Place there = way.At(halt), before = way.At(halt - 20 * M), after = way.At(halt + 20 * M);
        Console.WriteLine($"halt {Math.Abs(there.X - 60 * M) < 600 && Math.Abs(there.Z - 10 * M) < 600} {before.High == there.High && after.High == there.High} {way.Long}");
        Console.WriteLine($"called {Said(() => way.Where("the sea"))}");

        there.Beside(3000, 5000, out int px, out int pz);
        int near = way.Near(px, pz, out int off);
        Console.WriteLine($"near {Math.Abs(near - halt - 5000) < 300} {Math.Abs(off - 3000) < 200} {there.Turn}");
        Spots posts = way.Beside(20, 3, 0, way.Long);
        Console.WriteLine($"posts {posts.All.Length > 10} {posts.All.All(p => { int s = way.Near(p.X, p.Z, out int o); return Math.Abs(o - 3000) < 100 && way.Is(s) == Runs.Ground; })}");

        // It brakes so that the door, six metres behind the front, stands at the middle of the platform.
        Train train = new Train(way, 16 * M); int goal = halt + 6 * M, fastest = 0, ticks = 0;
        for (; ticks < 20000 && (train.At < goal - 300 || train.Speed != 0); ticks++)
        {
            bool brakes = goal - train.At <= train.Needs(700);
            train.Step(brakes ? 0 : train.Speed < 9000 ? 600 : 0, brakes ? 700 : 0);
            fastest = Math.Max(fastest, train.Speed);
        }
        Console.WriteLine($"stops {Math.Abs(train.At - goal) < 300} {fastest > 8000} {ticks < 4000}");
        for (int i = 0; i < 100; i++) train.Step(0, 0);
        Console.WriteLine($"rests {train.Speed}");
        while (train.Bump == 0 && ticks++ < 20000) train.Step(800, 0);
        Console.WriteLine($"end {train.At == way.Long} {train.Speed} {train.Bump > 0}");

        // On a slope it rolls back by itself, and a brake holds it. Its bed is out of the land alone: 40 up on a thousand.
        Track hill = new Track(4, 40, Track.Via(0, 0, 0), Track.Via(0, -500, 20));
        Train rolls = new Train(hill, 10 * M, 300 * M), held = new Train(hill, 10 * M, 300 * M);
        for (int i = 0; i < 300; i++) { rolls.Step(0, 0); held.Step(0, 500); }
        Console.WriteLine($"rolls {rolls.Speed < -1500 && rolls.At < 297 * M} {held.At == 300 * M} {hill.At(250 * M).Steep} {hill.At(0).Turn} {hill.At(-5 * M).Z}");
        Track.Place car = train.Car(3000, 2000); car.Beside(500, 1000, out int cx, out int cz);
        Console.WriteLine($"inside {Math.Abs(way.Near(cx, cz, out int beside) - (way.Long - 2000)) < 60} {Math.Abs(beside - 500) < 30}");

        // On a land as wide as a railway needs it the way on foot to a place is reckoned only around that place.
        Land wide = new Land(1100, 7, Land.Isle(0, 0, 1800, 5), Land.Path(3, 380, 400, 420, 380, 440, 400)); Spots rocks = wide.Strew(3, 60, 400, 400, 60);
        int wx = 385 * M, wz = 415 * M, tries = 0; bool way1 = true;
        while (Math.Max(Math.Abs(440 * M - wx), Math.Abs(400 * M - wz)) > 1000 && way1 && tries++ < 2000) { way1 = wide.Way(wx, wz, 440 * M, 400 * M, 900, 75, out int dx, out int dz, rocks); wide.Walk(ref wx, ref wz, dx, dz, rocks); }
        bool far = wide.Way(-300 * M, 0, 440 * M, 400 * M, 900, 75, out _, out _, rocks);
        Console.WriteLine($"foot {way1} {tries < 1200} {far}");
        Console.WriteLine($"mixed {Said(() => new Track(4, 40, Track.Via(0, 0, 3), Track.Via(0, 50)))}");
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class TrackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in [*(path.name for path in SIM.glob("Land*.cs")), "Valley.cs", "Streets.cs", "Track.cs", "Rng.cs", "StateWriter.cs"]:
            shutil.copy(SIM / name, folder)
        (folder / "track.csproj").write_text(PROJECT, encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        done = subprocess.run(["dotnet", "run", "--project", str(folder / "track.csproj")], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        cls.said = dict(line.split(" ", 1) for line in done.stdout.splitlines())

    def test_it_is_the_same_on_every_computer(self):
        self.assertEqual(self.said["sum"], "5223752098179439983 True", "the way of every game that there is has changed: only on purpose")

    def test_it_bends_and_climbs_softly_and_no_land_lies_on_the_rails(self):
        self.assertEqual(self.said["smooth"], "True True True True", "steepest, no step, no kink, the ground below the rail")

    def test_it_crosses_what_is_low_on_a_bridge_and_what_is_high_in_a_tunnel(self):
        self.assertEqual(self.said["under"], "Ground Bridge Ground Tunnel Ground")

    def test_it_crosses_a_river_on_a_bridge_and_the_water_goes_on_below(self):
        self.assertEqual(self.said["river"], "Bridge True True Ground")

    def test_at_a_stop_it_lies_level_where_the_point_is(self):
        self.assertTrue(self.said["halt"].startswith("True True"), self.said["halt"])
        self.assertEqual(self.said["called"], "nothing on the way is called the sea, only the harbour, the vineyard, the end")

    def test_the_nearest_place_and_what_stands_beside_it(self):
        self.assertTrue(self.said["near"].startswith("True True"), self.said["near"])
        self.assertEqual(self.said["posts"], "True True")

    def test_a_train_stops_with_its_door_at_the_platform_and_at_the_end_of_the_line(self):
        self.assertEqual((self.said["stops"], self.said["rests"], self.said["end"]), ("True True True", "0", "True 0 True"))

    def test_it_rolls_down_by_itself_and_the_brake_holds_it(self):
        self.assertEqual(self.said["rolls"], "True True 39 0 5000")

    def test_who_is_in_a_carriage_is_where_the_carriage_is(self):
        self.assertEqual(self.said["inside"], "True True")

    def test_on_a_wide_land_one_finds_the_way_near_and_far(self):
        self.assertEqual(self.said["foot"], "True True True")

    def test_what_is_missing_is_said_in_plain_words(self):
        self.assertIn("put Land.Rail(it) into a new Land", self.said["early"])
        self.assertIn("either every point of a way has a height or none has", self.said["mixed"])


if __name__ == "__main__":
    unittest.main()
