"""People with a day of their own, who remember, and others without a name: Assets/Sim/Lives.cs, Crowd.cs and Ways.cs of the template.

Controls: C9 (determinism). .NET lets a small town live through whole days, without Godot. Left out where there is no .NET.
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO

SIM = REPO / "templates/godot-game/Assets/Sim"
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><LangVersion>9.0</LangVersion><TreatWarningsAsErrors>true</TreatWarningsAsErrors></PropertyGroup>
  <ItemGroup><EmbeddedResource Include="Talk.txt" LogicalName="Text/Talk" /></ItemGroup>
</Project>
"""
TALK = """## Hanne, the first time
Hanne: I am Hanne.

## Hanne, at the fountain
Hanne: The water sings.

## Hanne, after she got the letter
Hanne: You brought it!

## Hanne, the day after she got the letter
Hanne: I have read it ten times.

## Hanne, in the rain
Hanne: Wet.

## Hanne, again
Hanne: Off with you.

## Hanne, again, 2
Hanne: Well.

## Jory, before Hanne got the letter
Jory: Hanne waits for a letter.

## The bell rings, and nobody comes
Jory: Hm.

## Hane, in the evening
Hane: Who?

## Jory, at noon, after she lost the ring
Jory: The ring.

## Jory, when it snows
Jory: Snow.

## Jory, at the fountain
Jory: Never.

## Hnane, in the rain
Hanne: Two letters changed places.

## hanne, when it snows
Hanne: Two mistakes in one heading.

## Hanne, at night
Hanne: I sleep.

## Hanne, at the fountain, in the evening
Hanne: I was here at noon.

## Jory, at night
Jory: I go from the tavern to my bed now.

## Jory, before Hanne got the letter, after Hanne got the letter
Jory: Both.

## Jory, in the afternoon
Jroy: Who am I?
"""
PROGRAM = """using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;

static class Program
{
    const int M = 1000, Away = 90 * M;
    static readonly Land Hill = new Land(240, 3, Land.Isle(0, 0, 190, 4), Land.Hill(30, -45, 60, 8), Land.Flat(0, 10, 90, 3), Land.Path(4, -45, 10, -15, 12, 0, 10, 20, 12, 45, 6),
        Land.Path(3, 0, 10, 3, -12, 10, -28, 30, -40), Land.Path(3, 0, 10, -4, 30, 0, 52));
    static readonly Spots Houses = new Spots(0, Spot.House("Hanne", -30 * M, 4 * M, 0, 3), Spot.House("the bakery", -18 * M, 5 * M, 0, 4), Spot.House("Jory", -24 * M, 4 * M, 0, 5),
        Spot.House("the tavern", 14 * M, 4 * M, 0, 6), Spot.House("Otto", -24 * M, 20 * M, 180, 8), Spot.House("Berta", -14 * M, 20 * M, 180, 9), Spot.House("Piet", 16 * M, 20 * M, 180, 10),
        Spot.House("Willem", 10 * M, -14 * M, 270, 12), Spot.Bench("the bench", 5 * M, 16 * M, 180), Spot.Post("the lamp", -6 * M, 6 * M));
    static readonly Spots Fountain = new Spots(1500, new Spot(2 * M, 11 * M)), Wood = Hill.Strew(5, 90, 0, -10, 150, 3, 400, 1, Houses, Fountain);

    static Lives Town()
    {
        return new Lives(Hill, Houses, Fountain, Wood).Place("the fountain", 2 * M, 11 * M).Place("the steps", 0, 48 * M, 180).Place("the hill", 29 * M, -38 * M, 0).Place("the market", -8 * M, 13 * M)
            .Has("Hanne", "6 in the bakery", "10 the bakery: sweeps", "12 the fountain: sits", "15 the steps: looks at the sea", "21 home")
            .Has("Jory", "7 behind the tavern: works", "14 the hill: paints", "18 in the tavern", "23 home")
            .Has("Otto", "5 the steps: fishes", "11 the market", "12 the bench: sits", "15 the steps: fishes", "19 in the tavern", "23 home")
            .Has("Berta", "7 Berta: sweeps", "9 the market", "12 the fountain", "16 the bench: sits", "20 home")
            .Has("Piet", "8 the hill: plays", "12 the fountain: plays", "17 the market", "19 home")
            .Has("Nele", "8 the hill: plays", "12 the fountain: plays", "17 the market", "19 in Piet")
            .Has("Willem", "0 the lamp", "5 home", "17 the lamp: lights it", "18 the market", "19 the steps", "21 the hill", "23 the tavern")
            .Has("Ida", "0 in Otto", "7 the bakery", "12 the fountain", "13 the tavern: sweeps", "20 in Otto")
            .Knows("Hanne got the letter", "you rang the bell");
    }

    static void Say(string what, params object[] found) { Console.WriteLine(what + ": " + string.Join(" ", found.Select(one => one ?? "-"))); }
    static string State(Lives one) { StateWriter w = new StateWriter(); one.Write(w); return w.Canonical; }
    static int Far(Person a, Person b) { double x = a.X - b.X, z = a.Z - b.Z; return (int)Math.Sqrt(x * x + z * z); }

    static void Main()
    {
        foreach (string fault in Town().Faults()) Say("fault", fault);
        foreach (int pace in new[] { 5, 12, 30 })
        {
            Lives one = Town(), other = Town();
            one.Pace = other.Pace = pace;
            one.Start(6); other.Start(6);
            int least = 99999, longest = 0, jumps = 0; bool same = true; string wrong = null;
            HashSet<string> been = new HashSet<string>();
            Dictionary<Person, (int, int, bool)> last = new Dictionary<Person, (int, int, bool)>();
            for (int t = 0; t < 24 * 60 * pace; t++)
            {
                one.Step(Away, Away); other.Step(Away, Away);
                wrong ??= one.Validate();
                foreach (Person who in one.All)
                {
                    longest = Math.Max(longest, who.Waiting);
                    if (last.TryGetValue(who, out (int X, int Z, bool In) was) && Math.Abs(who.X - was.X) + Math.Abs(who.Z - was.Z) > 60) jumps++;
                    last[who] = (who.X, who.Z, who.In);
                    if (who.Waiting == 0 && !who.Goes && who.Does != "") been.Add(who.Name + " " + who.Does);
                    foreach (Person near in one.All) if (near.Number < who.Number && !near.In && !who.In) least = Math.Min(least, Far(near, who));
                }
                if (t % 300 == 0) same &= State(one) == State(other);
            }
            Say("day at " + pace, wrong, least, longest, jumps, same, been.Count, one.Day, one.Hour / 1000);
        }

        // Who begins anew begins as the first time, and more people sit down at a fountain than have room on its edge.
        Lives first = Town(), anew = Town();
        first.Start(8); anew.Start(8);
        for (int t = 0; t < 3000; t++) anew.Step(Away, Away);
        anew.Start(8);
        Say("begun again", State(first) == State(anew));
        Lives full = new Lives(Hill, Houses, Fountain, Wood).Place("the fountain", 2 * M, 11 * M);
        for (int i = 0; i < 14; i++) full.Has("Guest " + i, "0 the lamp", "12 the fountain: sits");
        full.Start(12);
        int close = 99999;
        foreach (Person who in full.All) foreach (Person near in full.All) if (near.Number < who.Number) close = Math.Min(close, Far(near, who));
        Say("fourteen sit", full.Validate(), close, full.All.Count(who => who.High == 450) >= 4);

        // What is late comes late, and whoever sleeps finds everybody where they belong.
        Lives town = Town();
        town.Start(6);
        int when = 0;
        while (town["Hanne"].Does != "sits") { town.Step(Away, Away); when = town.Hour; }
        Say("she sits at", when, town["Hanne"].High);
        town.Sleep(16);
        Say("at four", town["Hanne"].Does, town["Berta"].Does, town["Willem"].In, town.Day);
        town.Sleep(8);
        Say("next morning", town["Hanne"].In, town["Otto"].Does, town.Day);

        // Somebody comes: they greet once, answer, stand still while they talk, and go on to where they wanted to go.
        Talk talk = new Talk();
        town.Start(9);
        while (!town["Ida"].Goes) town.Step(Away, Away, false, talk);
        town.Start(8);
        Person otto = town["Otto"];
        int greeted = 0;
        for (int t = 0; t < 600; t++) { town.Step(otto.X, otto.Z + 2 * M, false, talk); if (otto.Greets == 79) greeted++; }
        Say("greets", greeted);
        town.Start(11);
        Person hanne = town["Hanne"];
        while (!hanne.Goes) town.Step(Away, Away, false, talk);
        for (int t = 0; t < 200; t++) town.Step(Away, Away, false, talk);
        bool mine = town.Step(hanne.X + M, hanne.Z, true, talk);
        int hx = hanne.X, hz = hanne.Z, clock = town.Hour;
        for (int t = 0; t < 300; t++) town.Step(hx + M, hz, false, talk);
        Say("she stands still", mine, talk.Now, hanne.X == hx && hanne.Z == hz, hanne.Turn, town.Hour == clock);
        talk.End();
        while (hanne.Does != "sits") town.Step(Away, Away, false, talk);
        Say("and goes on", hanne.Does);

        string Next() { talk.End(); return town.Step(hanne.X, hanne.Z + M, true, talk) ? talk.Now : "nothing"; }
        Say("then", Next());
        Say("then", Next());
        Say("then", Next());
        Say("then", Next());
        town.Rain = true; Say("then", Next());
        for (int t = 0; t < 40; t++) { talk.End(); town.Step(Away, Away, false, talk); }
        bool news = hanne.News;
        town.Happened("Hanne got the letter");
        for (int t = 0; t < 40; t++) town.Step(Away, Away, false, talk);
        Say("news", news, hanne.News, town.Did("Hanne got the letter"), town.Did("you rang the bell"));
        Say("then", Next());
        Say("then", Next().StartsWith("Hanne, again"));
        town.Sleep(10);
        Say("then", Next());
        foreach (Action wrong in new Action[] { () => town.Happened("Hanne got a letter"), () => new Lives(40000).Has("Bo", "7 the mill").Start(), () => new Lives(40000).Has("Bo", "home"), () => new Lives(Hill, Houses).Has("Bo", "7 home").Start() })
            try { wrong(); Say("refused", "no"); } catch (ArgumentException e) { Say("refused", e.Message); }

        // The others, over a day, and the same ones again.
        Lives busy = Town(); busy.Pace = 10; busy.Start(5);
        Crowd crowd = new Crowd(busy, 30), again = new Crowd(busy, 30);
        int noon = 0, night = 0, inside = 0, touched = 0, all = 0, stuck = 0, talked = 0, stood = 0; bool alike = true; string before = State(busy);
        for (int t = 0; t < 24 * 60 * 10; t++)
        {
            busy.Step(Away, Away); crowd.Step(); again.Step();
            List<Person> there = crowd.All.Where(one => !one.In).ToList();
            if (busy.Hour / 1000 == 12) noon = Math.Max(noon, there.Count);
            if (busy.Hour / 1000 == 3) night = Math.Max(night, there.Count);
            all += there.Count; stood += there.Count(one => !one.Goes); talked += there.Count(one => one.Does == "talks");
            foreach (Person one in there)
            {
                if (one.Goes && !one.Leaves && (Houses.Gap(one.X, one.Z) < 0 || Fountain.Gap(one.X, one.Z) < 0 || Wood.Gap(one.X, one.Z) < 0)) inside++;
                stuck = Math.Max(stuck, one.Waiting);
                foreach (Person other in there) if (other.Number < one.Number && Far(one, other) < 300) touched++;
            }
            if (t % 500 == 0) alike &= crowd.All.Zip(again.All, (a, b) => a.X == b.X && a.Z == b.Z).All(one => one);
        }
        Say("crowd", noon, night, inside, touched * 1000 / all, stuck, alike, talked > all / 50, stood > all / 4);
        busy.Sleep(12); crowd.Step(); int dry = crowd.Wanted; busy.Rain = true; Say("in the rain", dry, crowd.Wanted);
        busy.Sleep(12); crowd.Step(); Say("at once", crowd.All.Count(one => !one.In) == crowd.Wanted);

        // A flat game seen from the side: who meets at a place stands side by side, and nobody needs a land.
        Lives row = new Lives(40 * M).Place("the gate", 100 * M).Place("the lake", 1500 * M).Place("the inn", 800 * M)
            .Has("Fox", "6 the gate", "9 the lake: fishes", "20 in the inn").Has("Owl", "6 the lake", "9 the gate", "12 the lake", "20 in the inn").Has("Hare", "6 the lake", "12 the lake: sits", "20 in the inn");
        row.Start(6);
        string flat = row.Faults().FirstOrDefault(one => !one.Contains("##")); int beside = 0;
        while (row.Hour < 13 * M) { row.Step(0, 0); flat ??= row.Validate(); }
        beside = Math.Min(Math.Abs(row["Fox"].X - row["Owl"].X), Math.Min(Math.Abs(row["Hare"].X - row["Owl"].X), Math.Abs(row["Fox"].X - row["Hare"].X)));
        Say("flat", flat, beside >= 40 * M, row["Fox"].Does);
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class LivesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in ("Lives.cs", "Rooms.cs", "Chamber.cs", "Crowd.cs", "Ways.cs", "Land.cs", "Valley.cs", "Streets.cs", "Track.cs", "Talk.cs", "Command.cs", "StateWriter.cs", "Rng.cs"):
            shutil.copyfile(SIM / name, folder / name)
        for name, text in (("Try.csproj", PROJECT), ("Talk.txt", TALK), ("Program.cs", PROGRAM)):
            (folder / name).write_text(text, encoding="utf-8")
        for words in (["build", "Try.csproj", "-o", "out", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false"], ["out/Try.dll"]):
            ran = subprocess.run([shutil.which("dotnet"), *words], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=300)
            if ran.returncode:
                raise AssertionError(ran.stdout + ran.stderr)
        cls.lines = [line.partition(": ")[::2] for line in ran.stdout.splitlines()]
        cls.said = dict(cls.lines)

    def all(self, name):
        return [found for each, found in self.lines if each == name]

    def test_a_day_goes_by_at_every_pace_and_nobody_is_in_a_wall_in_somebody_or_stuck(self):
        for pace in (5, 12, 30):
            with self.subTest(pace=pace):
                wrong, least, longest, jumps, same, been, day, hour = self.said[f"day at {pace}"].split()
                self.assertEqual((wrong, jumps, same, day, hour), ("-", "0", "True", "2", "6"))
                self.assertGreaterEqual(int(least), 350, "shoulder to shoulder, and never one in the other")
                self.assertLess(int(longest), 400, "ticks without coming nearer")
                self.assertGreater(int(been), 8 if pace > 5 else 4, "most of them came to where they have something to do")

    def test_they_are_there_at_the_hour_and_after_a_night_where_they_belong(self):
        at, high = map(int, self.said["she sits at"].split())
        self.assertTrue(11300 < at < 12300 and high == 450, (at, high))
        self.assertEqual(self.said["at four"], "looks at the sea sits True 1")
        self.assertEqual(self.said["next morning"], "True fishes 2")

    def test_who_begins_anew_begins_as_the_first_time(self):
        self.assertEqual(self.said["begun again"], "True")

    def test_who_finds_no_room_on_the_edge_sits_beside_it_and_not_in_somebodys_lap(self):
        wrong, close, edge = self.said["fourteen sit"].split()
        self.assertEqual((wrong, edge), ("-", "True"))
        self.assertGreater(int(close), 600)

    def test_who_is_near_is_greeted_once_and_who_is_asked_stands_still_and_goes_on_afterwards(self):
        self.assertEqual(self.said["greets"], "1")
        self.assertEqual(self.said["she stands still"], "True Hanne, the first time True 90 True")
        self.assertEqual(self.said["and goes on"], "sits")

    def test_what_fits_best_is_said_once_and_what_was_done_counts_later(self):
        then = self.all("then")
        self.assertEqual(then[0], "Hanne, at the fountain")
        self.assertEqual(then[1:5], ["Hanne, again", "Hanne, again, 2", "Hanne, again", "Hanne, in the rain"])
        self.assertEqual(then[5:], ["Hanne, after she got the letter", "True", "Hanne, the day after she got the letter"])
        self.assertEqual(self.said["news"], "False True True False")

    def test_every_mistake_in_the_headings_and_on_the_page_is_named(self):
        faults = self.all("fault")
        for words in ('nobody is called "Hane"', 'nothing in the game ever says that "Jory lost the ring"', 'nobody understands "when it snows"', 'Jory is never at "the fountain"',
                      'nobody is called "Hnane"', 'nobody is called "hanne"', '"## Hanne, at night": Hanne is in a house', 'in the evening": Hanne is not at "the fountain" at that time',
                      'it cannot be before and after "Hanne got the letter"', 'Jory says nothing in "## Jory, in the afternoon", only Jroy'):
            self.assertEqual(sum(words in fault for fault in faults), 1, (words, faults))
        self.assertEqual(len(faults), 10, faults)
        refused = self.all("refused")
        for words, found in zip(('nobody knows that "Hanne got a letter" can happen', 'there is no such place', "has to begin with an hour", "no house is called Bo"), refused, strict=True):
            self.assertIn(words, found)

    def test_the_others_walk_stand_and_talk_and_are_fewer_at_night_and_in_the_rain(self):
        noon, night, inside, touched, stuck, *rest = self.said["crowd"].split()
        self.assertEqual((noon, inside, rest), ("30", "0", ["True"] * 3))
        self.assertLess(int(night), 4)
        self.assertLess(int(touched), 3, "of a thousand")
        self.assertLess(int(stuck), 700)
        dry, rain = map(int, self.said["in the rain"].split())
        self.assertTrue(rain * 2 < dry, (dry, rain))
        self.assertEqual(self.said["at once"], "True")

    def test_a_flat_game_has_them_too(self):
        self.assertEqual(self.said["flat"], "- True fishes")

    def test_the_rules_know_no_float_and_the_page_shows_forms_that_are_understood(self):
        for name in ("Lives.cs", "Rooms.cs", "Crowd.cs", "Ways.cs", "Turn.cs"):
            code = re.sub(r'//.*|"(?:\\.|[^"\\])*"', "", (SIM / name).read_text(encoding="utf-8"))
            self.assertNotRegex(code, r"\b(float|double|decimal|Random|DateTime|Stopwatch|Godot)\b", name)


if __name__ == "__main__":
    unittest.main()
