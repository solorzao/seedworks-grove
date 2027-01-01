"""A town that lives by the clock: people with an hour of their own (Assets/Sim/Lives.cs).

Controls: C9 (determinism). .NET lets a small town live, without Godot. Left out where there is no .NET.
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
BEGIN = """using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;

static class Program
{
    const int M = 1000, Away = 90 * M;
    static void Say(string what, params object[] found) { Console.WriteLine(what + ": " + string.Join(" ", found.Select(one => one ?? "-"))); }
    static void Refused(Action wrong) { try { wrong(); Say("refused", "no"); } catch (ArgumentException e) { Say("refused", e.Message); } }
"""
TALK = """## Greta, the first time
Greta: Good morning.

## Greta, before her clock is right
Greta: So early, and already on your feet?

## Greta, after her clock is right
Greta: It is noon! And not one loaf is baked.

## Greta, the day after her clock is right
Greta: I was up before the sun.

## Nils, after Greta's clock is right
Nils: There is bread again.

## Nils, before he found the net
Nils: My net is gone.

## Greta, in the morning, before her clock is right
Greta: In the morning I sleep.

## Greta, in the evening, before her clock is right
Greta: The loaves are in.

## Ida, after her clock is right
Ida: I have no clock.
"""
HOURS = BEGIN + """
    static readonly Land Hill = new Land(200, 3, Land.Isle(0, 0, 160, 4), Land.Flat(0, 10, 80, 3), Land.Path(3, 0, 10, -4, 30, 0, 48), Land.Path(3, -30, 12, 30, 12));
    static readonly Spots Houses = new Spots(0, Spot.House("Greta", -30 * M, 4 * M, 0, 3), Spot.House("the bakery", -18 * M, 5 * M, 0, 4), Spot.House("Nils", -24 * M, 20 * M, 180, 8), Spot.House("the inn", 14 * M, 4 * M, 0, 6));

    static Lives Town()
    {
        return new Lives(Hill, Houses).Place("the market", 2 * M, 12 * M).Place("the quay", 0, 46 * M, 180)
            .Has("Greta", "6 in the bakery", "10 the bakery: sweeps", "12 the market: sits", "20 home").Late("Greta", 360)
            .Has("Nils", "5 the quay: fishes", "12 the market", "19 in the inn", "22 home").Early("Nils", 60)
            .Has("Ida", "8 the market: sings", "20 in the inn")
            .Knows("Nils found the net").Then("Nils", "he found the net", "5 the quay: mends the net", "12 in the inn").Then("Nils", "his clock is right", "0 home");
    }

    static string State(Lives one) { StateWriter w = new StateWriter(); one.Write(w); return w.Canonical; }
    static string Is(Person one) { return (one.In ? "in" : "out") + "," + (one.Goes ? "goes" : one.Does); }

    static void Main()
    {
        foreach (string fault in Town().Faults()) Say("fault", fault);
        Lives town = Town(), same = Town();
        town.Start(11); same.Start(11);
        Person greta = town["Greta"], nils = town["Nils"], ida = town["Ida"];
        Say("their clocks at eleven", town.Hour, greta.Hour, nils.Hour, ida.Hour, greta.Late, nils.Late);
        Say("at eleven", Is(greta), Is(nils), Is(ida));
        string wrong = null; int when = 0, longest = 0;
        void Goes(Func<bool> until, int most = 40000) { for (when = 0; when < most && !until(); when++) { town.Step(Away, Away); wrong ??= town.Validate(); foreach (Person one in town.All) longest = Math.Max(longest, one.Waiting); } }
        town.Sleep(15); // for her it is nine, and she bakes
        Goes(() => greta.Does == "sweeps");
        Say("she sweeps at", town.Hour / 100, greta.Hour / 100);
        town.Sleep(17);
        Talk talk = new Talk();
        string Hears(Person who) { talk.End(); town.Step(Away, Away, false, talk); return town.Speak(who.Name) ? talk.Now : "nothing"; }
        Say("heard", Hears(greta)); Say("heard", Hears(greta)); Say("heard", Hears(greta)); talk.End();

        town.Sets("Greta"); // it is five in the afternoon for her, too: she belongs on the market
        Say("her clock", greta.Late, greta.Hour == town.Hour, town.Did("Greta's clock is right"), State(town).Contains("greta.late=0"));
        Goes(() => greta.Does == "sits");
        Say("she sits", when < 3600, greta.High);
        Say("heard", Hears(greta)); Say("heard", Hears(greta)); talk.End();
        town.Sleep(12); Goes(() => greta.Does == "sits");
        Say("heard", Hears(greta)); Say("heard", Hears(nils)); talk.End();
        town.Sets("Greta", -120);
        Say("wrong again", greta.Late, greta.Hour - town.Hour, town.Did("Greta's clock is right"));

        town.Happened("Nils found the net"); town.Sleep(6);
        Say("another day", Is(nils));
        town.Sets("Nils"); Goes(() => nils.In);
        Say("the last that is so", Is(nils), when < 5400);

        // All are called together in the middle of the night, and go home again.
        town.Start(23);
        Say("at night", string.Join(" ", town.All.Select(Is)), town.Gathered, State(town).Contains("called"));
        town.Calls("the market");
        Goes(() => town.Gathered);
        Say("called", string.Join(" ", town.All.Select(Is)), when < 3600, State(town).Contains("called"));
        int far = town.All.Max(one => Math.Max(Math.Abs(one.X - 2 * M), Math.Abs(one.Z - 12 * M)));
        Goes(() => false, 3000);
        Say("they stay", town.All.All(one => !one.In && !one.Goes), far < 3 * M);
        town.Calls(null, "Ida");
        Goes(() => ida.In);
        Say("one goes home", string.Join(" ", town.All.Select(Is)), ida.In && !greta.In);
        town.Calls(null);
        Goes(() => greta.In || nils.In); int first = when;
        Say("and the others", first < 6000, town.Gathered);
        // called back from the very door, at every moment of the way in and out
        for (int t = 0; t < 120; t++) { Lives other = Town(); other.Start(23); other.Calls("the market"); for (int i = 0; i < t; i++) other.Step(Away, Away); other.Calls(null); for (int i = 0; i < 40; i++) other.Step(Away, Away); other.Calls("the market");
            for (int i = 0; i < 200; i++) { other.Step(Away, Away); wrong ??= other.Validate(); } }
        Say("nobody in a wall or stuck", wrong, longest < 900);
        town.Start(11);
        Say("begun again", State(town) == State(same), greta.Late);

        // With a clock that is set again and again they still come to where they belong.
        Lives wild = Town(); wild.Start(8); Rng rng = new Rng(7); string bad = null;
        for (int t = 0; t < 40000; t++) { if (t % 700 == 0) wild.Sets(t % 1400 == 0 ? "Greta" : "Nils", rng.NextInt(1440) - 720); wild.Step(Away, Away); bad ??= wild.Validate(); }
        wild.Sets("Greta", 0); for (int t = 0; t < 7200; t++) wild.Step(Away, Away);
        Say("set again and again", bad, wild["Greta"].Hour == wild.Hour, wild.Hour / 1000, Is(wild["Greta"]));

        Lives plain = new Lives(Hill, Houses).Place("the market", 2 * M, 12 * M).Has("Bo", "0 the market");
        plain.Start();
        Say("without a clock of their own", State(plain).Contains("late"), State(plain).Contains("called"));
        Refused(() => plain.Sets("Bo"));
        Refused(() => plain.Sets("Bea"));
        Refused(() => plain.Calls("the moon"));
        Refused(() => new Lives(Hill, Houses).Place("the market", 2 * M, 12 * M).Has("Bo", "0 the market").Then("Bo", "his clock is right", "0 the market").Start());
        Refused(() => new Lives(Hill, Houses).Late("Bo", 20));
    }
}
"""


TURNS = BEGIN + """
    static readonly Spots Houses = new Spots(0, Spot.House("Greta", -12000, 8000, 30, 3));
    static readonly Chamber Shop = new Chamber("Greta", 6800, 4600, Trade.Clocks, Chamber.Door(-2500), Chamber.Window(0), Chamber.TallClock(1800, name: "the clock"));
    static Lives Town() { return new Lives(600, Houses).Place("the market", 0, 0).Has("Greta", "6 the market", "20 home").Late("Greta", 150); }
    static string State(Turn one) { StateWriter w = new StateWriter(); one.Write(w, "clock"); return w.Canonical; }
    static List<Command> Keys(params (string Action, int Value)[] all) { return all.Select(one => new Command(1, one.Action, one.Value)).ToList(); }
    static readonly List<Command> None = new List<Command>();

    static void Main()
    {
        // With the keys: a tap takes hold, right turns it, and one more press lets go.
        Lives lives = Town(); lives.Start(9);
        Turn clock = new Turn(lives, "Greta", 5000, 5000, 1500);
        Say("it shows her hour", clock.At, clock.To, clock.Off, clock.Even);
        Say("from afar", clock.Step(0, 0, true, true, None), clock.Held);
        bool Tick(bool again, int way, bool act = false, int x = 5000) { lives.Step(0, 0); return clock.Step(x, 5000, again, act, way == 0 ? None : Keys(("x", way))); }
        Say("near", Tick(true, 0, true), clock.Held);
        for (int i = 0; i < 10; i++) Tick(false, 0, i < 8);
        Say("a tap holds on", clock.Held);
        int at = clock.At; Tick(false, 1); Say("the first step at once", clock.At - at);
        for (int i = 0; i < 5; i++) Tick(false, 1);
        Say("and then slowly", clock.At - at);
        int ticks = 0; while (clock.Off > 60) { Tick(false, 1); ticks++; }
        Tick(true, 0); int off = clock.Off;
        Say("let go too early", clock.Held, clock.Done, ticks < 200, lives["Greta"].Late == off, off > 50);
        for (int i = 0; i < 100; i++) Tick(false, 1);
        Say("nobody turns it from beside", lives["Greta"].Late == off, clock.Off == off);

        // With the key held, and let go where it belongs.
        Tick(true, 0, true);
        while (clock.Off > 0) Tick(false, 1, true);
        for (int i = 0; i < 20; i++) Tick(false, 0, true);
        Say("still held", clock.Held, clock.Even);
        Tick(false, 0);
        Say("let go and right", clock.Held, clock.Done, clock.Good, lives["Greta"].Late, lives.Did("Greta's clock is right"), clock.Near);
        for (int i = 0; i < 300; i++) Tick(false, 0);
        Say("and it goes on with the town", clock.At == lives.Minute % 720, Tick(true, 0));

        // The mouse: the long hand at its end, the short one near the middle.
        lives.Start(9); clock = new Turn(lives, "Greta", 5000, 5000, 1500);
        void Point(int x, int y, int click = -1) { List<Command> all = Keys(("point_x", 480 + x), ("point_y", 270 + y)); if (click >= 0) all.Add(new Command(1, "click", click)); clock.Step(5000, 5000, false, false, all); }
        clock.Step(5000, 5000, false, false, Keys(("take", 1)));
        Say("a click on it takes hold", clock.Held);
        at = clock.At; Point(0, -150, 1); Point(100, -100); Point(150, 0); Say("the long hand a quarter round", clock.At - at);
        Point(100, 100); Point(0, 150); Point(-100, 100); Point(-150, 0); Point(-100, -100); Point(0, -150); Say("once round", clock.At - at);
        Point(0, -150, 0); Say("the mouse is let go, and it stands", clock.Held, clock.At - at);
        Point(0, -60, 1); Point(-60, 0); Point(-60, 0, 0); Say("the short hand a quarter back", clock.At - at);
        Point(0, -300, 1); Say("a click beside it", clock.Held, clock.Done, lives["Greta"].Late == clock.Off);

        // Somebody who knows how, with a good hand and with a slow one.
        foreach (int late in new[] { 0, 8, 16 }) foreach (int wrongs in new[] { 360, -360, 7, -90 })
        {
            Lives other = new Lives(600, Houses).Place("the market", 0, 0).Has("Greta", "6 the market", "20 home").Late("Greta", wrongs); other.Start(9);
            Turn one = new Turn(other, "Greta", 0, 0, 1500); int t = 0;
            for (; t < 3600 && !one.Done; t++) { var next = one.Next(0, 0, late); other.Step(0, 0); one.Step(0, 0, next.Again, next.Act, one.Way(late) == 0 ? None : Keys(("x", one.Way(late)))); }
            Say("the stand-in", one.Done, t < 700, one.Good >= 50, other["Greta"].Late);
        }

        // One of nobody's, and one that has two ends.
        Turn tower = new Turn(0, 0, 1000, 174, 0, 720);
        Say("the shorter way", tower.Off);
        Turn valve = new Turn(0, 0, 1000, 20, 75, 100, round: false); int most = 0, least = 100;
        valve.Step(0, 0, true, false, None);
        for (int i = 0; i < 900; i++) { valve.Step(0, 0, false, false, Keys(("x", i < 600 ? 1 : -1))); most = Math.Max(most, valve.At); if (i == 599) Say("it ends there", valve.At, valve.Off, valve.Done); }
        for (int i = 0; i < 900; i++) { valve.Step(0, 0, false, false, Keys(("x", -1))); least = Math.Min(least, valve.At); }
        Say("and there", most, least, valve.Done);

        // In a room it is there only for who is in it.
        lives.Start(9); clock = new Turn(lives, "Greta", Shop, "the clock");
        Shop.Before("the clock", out int cx, out int cz);
        Say("in her room", clock.Step(cx, cz, true, false, None), clock.Step(cx, cz, true, false, None, Shop), clock.Held);

        string First() { Lives l = Town(); l.Start(9); Turn c = new Turn(l, "Greta", 0, 0, 1500); for (int i = 0; i < 400; i++) { l.Step(0, 0); c.Step(0, 0, i == 5, false, Keys(("x", 1))); } return State(c); }
        Say("the same again", First() == First(), First().Contains("clock.held=1"));
        Refused(() => new Turn(0, 0, 1000, 0, 5, 10));
        Refused(() => new Turn(new Lives(600, Houses).Has("Greta", "6 home"), "Greta", 0, 0, 1000));
        Refused(() => new Turn(new Lives(600, Houses).Has("Greta", "6 home").Late("Greta", 480), "Greta", 0, 0, 1000));
    }
}
"""


class Tried(unittest.TestCase):
    """What a small program says that stands on some files of Assets/Sim: a name, a colon, what was found."""
    FILES, PROGRAM, WORDS = (), "", ""

    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in cls.FILES:
            shutil.copyfile(SIM / name, folder / name)
        for name, text in (("Try.csproj", PROJECT), ("Talk.txt", cls.WORDS), ("Program.cs", cls.PROGRAM)):
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
        for words in (["build", "Try.csproj", "-o", "out", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false"], ["out/Try.dll"]):
            ran = subprocess.run([shutil.which("dotnet"), *words], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=600)
            if ran.returncode:
                raise AssertionError(ran.stdout + ran.stderr)
        cls.lines = [line.partition(": ")[::2] for line in ran.stdout.splitlines()]
        cls.said = dict(cls.lines)

    def all(self, name):
        return [found for each, found in self.lines if each == name]


LIVES = ("Lives.cs", "Crowd.cs", "Ways.cs", "Land.cs", "Valley.cs", "Streets.cs", "Track.cs", "Talk.cs", "Command.cs", "StateWriter.cs", "Rng.cs")


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class HourTests(Tried):
    FILES, PROGRAM, WORDS = LIVES, HOURS, TALK

    def test_each_goes_by_their_own_clock_until_it_is_set(self):
        self.assertEqual(self.said["their clocks at eleven"], "11000 5000 12000 11000 360 -60")
        self.assertEqual(self.said["at eleven"], "in, out, out,sings")
        town, own = map(int, self.said["she sweeps at"].split())
        self.assertTrue(155 <= town <= 161 and town - own == 60, "what stands at ten she does at four in the afternoon")
        self.assertEqual(self.said["her clock"], "0 True True True")
        self.assertEqual(self.said["she sits"], "True 90")
        self.assertEqual(self.said["wrong again"], "120 2000 False".replace("120", "-120"))

    def test_what_they_say_knows_of_the_clock(self):
        self.assertEqual(self.all("heard"), ["Greta, the first time", "Greta, before her clock is right", "nothing", "Greta, after her clock is right", "nothing",
                                             "Greta, the day after her clock is right", "Nils, after Greta's clock is right"])

    def test_from_when_something_has_happened_somebody_has_another_day(self):
        self.assertEqual(self.said["another day"], "out,mends the net")
        self.assertEqual(self.said["the last that is so"], "in, True")

    def test_everybody_is_called_together_and_goes_home_again(self):
        self.assertEqual(self.said["at night"], "out,sits in, in, False False")
        self.assertEqual(self.said["called"], "out, out, out, True True")
        self.assertEqual(self.said["they stay"], "True True")
        self.assertEqual(self.said["one goes home"], "out, out, in, True")
        self.assertEqual(self.said["and the others"], "True False")

    def test_nobody_is_in_a_wall_or_stuck_however_often_it_is_changed(self):
        self.assertEqual(self.said["nobody in a wall or stuck"], "- True")
        self.assertEqual(self.said["set again and again"][:7], "- True ")

    def test_who_begins_anew_begins_with_the_clocks_of_the_page_and_others_pay_nothing(self):
        self.assertEqual(self.said["begun again"], "True 360")
        self.assertEqual(self.said["without a clock of their own"], "False False")

    def test_what_cannot_be_is_said(self):
        faults = self.all("fault")
        for words in ('"## Greta, in the morning, before her clock is right": Greta is in a house the whole time then', 'nothing in the game ever says that "Ida\'s clock is right"'):
            self.assertEqual(sum(words in fault for fault in faults), 1, (words, faults))
        self.assertEqual(len(faults), 2, faults)
        refused = self.all("refused")
        for words, found in zip(("Bo has no hour of their own", "nobody is called Bea, only Bo", 'there is no such place, only', 'another day from when "Bo\'s clock is right", and nothing ever says so', "nobody is called Bo"), refused, strict=True):
            self.assertIn(words, found)


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class TurnTests(Tried):
    FILES, PROGRAM, WORDS = LIVES + ("Turn.cs", "Doings.cs", "Chamber.cs"), TURNS, TALK

    def test_with_the_keys_one_takes_hold_turns_and_lets_go(self):
        for name, found in (("it shows her hour", "390 540 150 59"), ("from afar", "False False"), ("near", "True True"), ("a tap holds on", "True"), ("the first step at once", "1"), ("and then slowly", "1"),
                            ("let go too early", "False False True True True"), ("nobody turns it from beside", "True True"), ("still held", "True 100")):
            self.assertEqual(self.said[name], found, name)

    def test_set_right_it_sets_her_right_and_goes_on_with_the_town(self):
        self.assertEqual(self.said["let go and right"], "False True 100 0 True False")
        self.assertEqual(self.said["and it goes on with the town"], "True False")

    def test_with_the_mouse_one_leads_the_long_hand_or_the_short_one(self):
        for name, found in (("a click on it takes hold", "True"), ("the long hand a quarter round", "15"), ("once round", "60"), ("the mouse is let go, and it stands", "True 60"),
                            ("the short hand a quarter back", "-120"), ("a click beside it", "False False True")):
            self.assertEqual(self.said[name], found, name)

    def test_somebody_who_knows_how_sets_it_within_twelve_seconds(self):
        self.assertEqual(self.all("the stand-in"), ["True True True 0"] * 12)

    def test_others_than_clocks(self):
        for name, found in (("the shorter way", "-174"), ("it ends there", "100 -25 False"), ("and there", "100 0 False"), ("in her room", "False True True"), ("the same again", "True True")):
            self.assertEqual(self.said[name], found, name)
        for words, found in zip(("cannot all be right", "has no hour of their own", "nobody can tell eight hours late from four hours early"), self.all("refused"), strict=True):
            self.assertIn(words, found)


if __name__ == "__main__":
    unittest.main()
