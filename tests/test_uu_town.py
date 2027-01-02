"""A town that lives by the clock: people with an hour of their own (Assets/Sim/Lives.cs).

Controls: C9 (determinism). .NET lets a small town live, without Godot. Left out where there is no .NET.
"""
import contextlib
import io
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO  # it also puts tools/ on the path
from test_u_sketch_kit import lay
import kit  # noqa: E402
import sketch  # noqa: E402

SIM = REPO / "templates/godot-game/Assets/Sim"
WHOLE = REPO / "templates/town/Assets"  # a small town that is there to be copied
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
        Lives bench = new Lives(Hill, new Spots(0, Spot.Bench("the bench", 6 * M, 14 * M))).Place("the market", 2 * M, 12 * M)
            .Has("Mo", "8 the market: talks", "10 the market: sits", "12 the bench: waits", "14 the bench: sits", "16 the bench: sits and reads", "18 the bench: waves", "20 the market");
        bench.Start(8); Person mo = bench["Mo"];
        for (int hour = 8; hour < 20; hour += 2)
        {
            while (bench.Hour < hour * 1000 + 700) bench.Step(Away, Away);
            Say("at " + hour, mo.Goes ? "goes" : mo.Does, mo.High, hour < 12 ? "" : Ways.Far(mo.X, mo.Z, 6 * M, 14 * M) < 600 ? "on the bench" : "beside it");
        }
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

ROOMS = BEGIN + """
    static readonly Land Hill = new Land(200, 3, Land.Isle(0, 0, 160, 4), Land.Flat(0, 10, 80, 3), Land.Path(3, 0, 10, -4, 30, 0, 48), Land.Path(3, -30, 12, 30, 12));
    static readonly Spots Houses = new Spots(0, Spot.House("Greta", -30 * M, 4 * M, 0, 3), Spot.House("the bakery", -18 * M, 5 * M, 0, 4), Spot.House("the inn", 14 * M, 4 * M, 0, 6));
    static readonly Chamber Bakery = new Chamber("the bakery", 6000, 4400, Trade.Bakery, Chamber.Door(-2100), Chamber.Stove(1700, 0, 1900), Chamber.Clock(-400, name: "the clock"), Chamber.Counter(-300, 700), Chamber.Shelf(300, 270), Chamber.Sacks(2300, 1500));
    static readonly Chamber Home = new Chamber("Greta", 6400, 4600, Trade.Home, Chamber.Door(-2400), Chamber.Stairs(1200, "the attic"), Chamber.Table(300, 300), Chamber.Chair(300, 1100, 180), Chamber.Chair(-900, 300, 90), Chamber.Stove(0, 90));
    static readonly Chamber Attic = new Chamber("the attic", 4800, 4000, Trade.Home, Chamber.Roof(), Chamber.Hatch(-900, 900, "Greta", 90), Chamber.Chair(900, 300, 0, 1, "the armchair"), Chamber.Bed(900, 0));

    static Lives Town(params Chamber[] rooms)
    {
        return new Lives(Hill, Houses).Place("the market", 2 * M, 12 * M).Place("the steps", 400, 1500, 180)
            .Has("Greta", "5 in the bakery, at the oven: bakes", "9 in the bakery, behind the counter: serves", "13 the market", "18 home, at the table: sits", "22 home")
            .Has("Nils", "7 the market", "10 in the bakery, at the counter", "12 the market: sings", "20 in the inn")
            .Has("Ida", "6 the steps", "14 in the attic, on the armchair: sits", "17 the steps", "21 in the inn").Rooms(rooms.Length > 0 ? rooms : new[] { Bakery, Home, Attic });
    }

    static string State(Lives one) { StateWriter w = new StateWriter(); one.Write(w); return w.Canonical; }
    static int From(Person one, int x, int z) { return (int)Math.Sqrt(Math.Pow(one.X - x, 2) + Math.Pow(one.Z - z, 2)); }
    static string Is(Person one) { return one.Inside is Person body ? "in " + one.Room.Name + (body.Goes ? ", goes" : ", " + body.Does) : one.In ? "not seen" : one.Goes ? "goes" : "out, " + one.Does; }

    static void Main()
    {
        foreach (string fault in Town().Faults()) Say("fault", fault);
        Lives town = Town(), same = Town();
        Indoors way = new Indoors(Houses, Bakery, Home, Attic), other = new Indoors(Houses, Bakery, Home, Attic);
        Talk talk = new Talk();
        int x = Away, z = Away, turn = 0;
        string wrong = null; int longest = 0;
        void Tick(bool again = false) { town.Step(way, x, z, again, talk); way.Goes(ref x, ref z, ref turn); wrong ??= town.Validate(); foreach (Person one in town.All) longest = Math.Max(longest, one.Waiting); }
        bool Until(Func<bool> so, int most = 40000) { for (int i = 0; i < most; i++) { if (so()) return true; Tick(); } return false; }
        void Comes(string to) { way.Go(to); for (int i = 0; i < 40; i++) Tick(); }
        town.Start(6);
        Person greta = town["Greta"], nils = town["Nils"], ida = town["Ida"];
        Bakery.Before("", out int doorX, out int doorZ);
        Say("at six", Is(greta), Is(nils), Is(ida), town.Where("Greta"));
        Say("at the oven", From(greta.Inside, 1700, -2200) < 1700, greta.Inside.Turn, From(greta, -18 * M, 5 * M) < 6 * M);

        Journal journal = new Journal { Finds = town.Finds };
        journal.Want("Bring her the flour", "Greta"); journal.Want("Look for the net", "Nobody"); journal.Want("Ask at the quay", "Nils", x: 5 * M, z: 6 * M); journal.Met("Ida", "She sings.");
        (int X, int Z)? flag = journal.Waits(journal.All[0]);
        Say("the journal knows", flag == (greta.X, greta.Z), journal.Waits(journal.All[1]) == null, journal.Waits(journal.All[2]) == (5 * M, 6 * M), journal.Waits(journal.All[3]) == null, town.Finds("Ida").Value.Where, town.Finds("Nobody") == null);
        Say("outside", way.Outside(7, 8) == (7, 8), way.At(null, 7, 8) == (7, 8), way.At(Bakery, 7, 8).X > 900 * M);

        // Who plays comes in: she is greeted there, and Greta answers; outside nobody takes her for somebody at 0, 0, where the steps are.
        bool greets = false; int seen = 0;
        Comes("the bakery");
        (int outX, int outZ) = way.Outside(100, 200);
        Say("she came in", way.Here.Name, town.Near, way.At(Bakery, 7, 8) == (7, 8), way.At(null, 7, 8).X > 900 * M, From(greta, outX, outZ) < 3 * M);
        for (int i = 0; i < 900; i++) { (x, z) = (1000, -300); Tick(); greets |= greta.Inside.Greets > 0; seen += ida.Greets; }
        Say("one sees her in there", greets, seen, town.Near);
        Tick(true); Tick();
        Say("she says", talk.Now, greta.Inside.Turn);
        talk.End();
        Say("her hour goes on", Until(() => town.Hour >= 9500), Is(greta), From(greta.Inside, -300, 700) < 900);
        Say("one comes to buy", Until(() => town.Hour >= 10800), Is(nils), nils.Inside.Z > greta.Inside.Z);
        Say("and goes", Until(() => town.Hour >= 12500), Is(nils), town.Where("Nils"));
        int ticks = 0;
        Until(() => greta.Inside == null || greta.Inside.Goes && town.Hour > 12600); Until(() => greta.Inside == null); ticks = town.Hour;
        Say("she leaves by the door", Is(greta) is "goes" or "not seen", ticks / 100, town.Where("Greta"));
        Say("at the market", Until(() => !greta.Goes && !greta.In), town.Where("Greta"), town.Near);
        Comes("");
        Say("under the roof", Until(() => town.Hour >= 15000), Is(ida), ida.Inside.High, town.Where("Ida"));
        Say("down again", Until(() => town.Hour >= 17800), Is(ida));
        Comes("Greta"); (x, z) = (-600, 1200);
        Say("at home", Until(() => town.Hour >= 19000), Is(greta), greta.Inside.High, town.Where("Greta"));
        string first = null; talk.End(); Until(() => town.Near == "Greta", 2000); Tick(true); first = talk.Now; talk.End();
        Say("she says", first);
        Say("asleep", Until(() => town.Hour >= 23000), Is(greta), town.Where("Greta"));
        Say("up again", Until(() => town.Hour >= 5600 && town.Hour < 7000), Is(greta));
        Comes(""); (x, z) = (Away, Away);

        // Called out of their rooms in the middle of the day, and back again
        town.Sleep(9); same = null;
        town.Calls("the market");
        Say("called", Until(() => town.Gathered, 5000), town.All.All(one => !one.In && one.Inside == null));
        town.Calls(null);
        Say("back", Until(() => greta.Inside != null, 5000), Is(greta));
        town.Start(6);
        for (int i = 0; i < 24 * 1800 * 2; i++) Tick();
        Say("two days", wrong, longest < 1200, town.Day);

        // The same once more is the same
        string Plays() { Lives one = Town(); Indoors by = new Indoors(Houses, Bakery, Home, Attic); int ax = Away, az = Away, at = 0; one.Start(6); for (int i = 0; i < 10000; i++) { if (i == 3000) by.Go("the bakery"); one.Step(by, ax, az, i % 500 == 0, null); by.Goes(ref ax, ref az, ref at); } return State(one); }
        string once = Plays();
        Say("the same", once == Plays(), once.Contains("greta.room=the bakery"), once.Contains("ida.room="));
        Lives shut = new Lives(Hill, Houses).Has("Greta", "6 in the bakery", "20 home"); shut.Start(8); shut.Step(Away, Away);
        Say("without rooms", Is(shut["Greta"]), State(shut).Contains("room"));

        foreach (string fault in new Lives(Hill, Houses).Has("Greta", "6 in the bakery, at the piano: plays", "20 home, on the chair: sits").Rooms(Bakery).Faults()) Say("fault of a room", fault);
        foreach (string fault in new Lives(Hill, Houses).Has("Greta", "6 in the inn", "20 home").Rooms(Bakery).Faults()) Say("fault of a heading", fault);
    }
}
"""
IN_ROOMS = """## Greta, in the bakery
Greta: Mind the oven.

## Greta, at home
Greta: Sit down with me.

## Nils
Nils: Two loaves, please.
"""

HOUSES = BEGIN + """
    static readonly Land Hill = new Land(200, 3, Land.Isle(0, 0, 160, 4), Land.Flat(0, 10, 80, 3), Land.Path(3, 0, 10, -4, 30, 0, 48), Land.Path(3, -30, 12, 30, 12));
    static readonly Spots Stand = new Spots(0, Spot.House("the bakery", -18 * M, 5 * M, 0, 4), Spot.House("the workshop", 14 * M, 4 * M, 0, 6), Spot.House("the inn", -30 * M, 4 * M, 0, 3));

    sealed class Town
    {
        public readonly Houses<TownHouse> Houses; public readonly Lives Lives; public Indoors In; public int X = Away, Z = Away, Turn;
        public Town(params TownHouse[] these)
        {
            Houses = new Houses<TownHouse>(these);
            Lives = Houses.Live(new Lives(Hill, Stand).Place("the quay", 0, 46 * M, 180).Has("Nils", "6 the quay: fishes", "20 in the inn"));
            Start();
        }
        public void Start() { In = Houses.Doors(Stand); Houses.Start(new Rng(1)); Lives.Start(8); X = Z = Away; }
        public void Step(bool again = false, params Command[] commands)
        {
            bool busy = Lives.Step(In, X, Z, again);
            if (In.Goes(ref X, ref Z, ref Turn)) return;
            foreach (TownHouse one in Houses.All) busy |= one.Step(this, again && !busy, commands);
            if (!Houses.Holds) In.Step(X, Z, again && !busy);
        }
        public void Goes(string to) { In.Go(to); for (int i = 0; i < 40; i++) Step(); }
        public string State { get { StateWriter w = new StateWriter(); In.Write(w); Lives.Write(w); Houses.Write(w); return w.Canonical; } }
    }
    abstract class TownHouse : House { public abstract bool Step(Town g, bool again, IReadOnlyList<Command> commands); }
    sealed class Workshop : TownHouse
    {
        static readonly Chamber Shop = new Chamber("the workshop", 6000, 4400, Trade.Clocks, Chamber.Door(-2100), Chamber.Workbench(600));
        public int Steps;
        public override Chamber[] Rooms { get { return new[] { Shop }; } }
        public override void Live(Lives lives) { lives.Has("Hanne", "7 in the workshop, at the workbench: mends", "20 home"); }
        public override void Start(Lives lives, Rng rng) { Steps = 0; }
        public override bool Step(Town g, bool again, IReadOnlyList<Command> commands) { Steps++; return false; }
        public override void Write(StateWriter w) { w.Int("workshop.steps", Steps); }
        public override string Validate() { return Steps < 0 ? "no step" : null; }
    }
    sealed class Bakery : TownHouse
    {
        public static readonly Chamber Shop = new Chamber("the bakery", 6000, 4400, Trade.Bakery, Chamber.Door(-2100), Chamber.Stove(1700, 0, 1900), Chamber.Clock(-400, name: "the clock"));
        public Turn Clock;
        public override Chamber[] Rooms { get { return new[] { Shop }; } }
        public override void Live(Lives lives) { lives.Has("Greta", "6 in the bakery, at the oven: bakes", "13 the quay", "20 home").Late("Greta", 60); }
        public override void Start(Lives lives, Rng rng) { Clock = new Turn(lives, "Greta", Shop, "the clock"); }
        public override bool Step(Town g, bool again, IReadOnlyList<Command> commands) { return Clock.Step(g.X, g.Z, again, false, commands, g.In.Here); }
        public override bool Holds { get { return Clock.Held; } }
        public override void Write(StateWriter w) { Clock.Write(w, "greta.clock"); }
    }

    static void Main()
    {
        Town town = new Town(), one = new Town(new Bakery());
        Say("found", string.Join(" ", town.Houses.All.Select(each => each.GetType().Name)), string.Join(", ", town.In.Rooms.Select(each => each.Name)), string.Join(" ", town.Lives.All.Select(each => each.Name)));
        Person greta = town.Lives["Greta"], same = one.Lives["Greta"];
        Say("by their names", greta.Number == same.Number, greta.Number != town.Lives["Hanne"].Number);
        Say("nobody was there", town.State.Contains("\\nhouse="), town.State.Contains("greta"), town.State.Contains("nils.x"));
        foreach (Town each in new[] { town, one }) each.Goes("the bakery");
        (int x, int z) = (town.X, town.Z);
        Say("she was there", town.State.Contains("\\nhouse=the bakery"), town.State.Contains("greta.x"), town.State.Contains("workshop"), town.State.Contains("hanne"));
        Say("another house changes nothing", town.State == one.State);
        Turn clock = town.Houses.Of<Bakery>().Clock;
        (town.X, town.Z) = (clock.X, clock.Y); town.Step(); town.Step(true);
        Say("she holds it", town.Houses.Holds, clock.Off, town.In.Going);
        for (int i = 0; i < 4000 && clock.Way() != 0; i++) town.Step(false, new Command(1, "x", clock.Way()));
        town.Step(true); town.Step();
        Say("it is right", town.Houses.Holds, clock.Done, greta.Late, town.Lives.Did("Greta's clock is right"));
        town.Goes("");
        Say("out again", town.In.Here == null, town.Houses.Validate() == null);
        town.Goes("the workshop");
        Say("the other one", town.State.Contains("workshop.steps="), town.State.Contains("hanne.room=the workshop"), town.Lives["Hanne"].Inside.Does);
        town.Start();
        Say("begun anew", town.State.Contains("\\nhouse="), town.State.Contains("greta.x"), greta.Late, town.Houses.Of<Bakery>().Clock.Done);
    }
}
"""

PLAYED = BEGIN + """
    static string State(ISimulation one) { StateWriter w = new StateWriter(); one.Write(w); return w.Canonical; }

    static void Main()
    {
        foreach (string fault in ((Sketch)GameFactory.CreateWorld(1).Sim).Lives.Faults()) Say("fault", fault);
        string[] ends = new string[3];
        for (int hand = 0; hand < 3; hand++)
        {
            World world = GameFactory.CreateWorld(1); Sketch g = (Sketch)world.Sim; Rng chance = new Rng(3);
            List<Command> doing = new List<Command>(); List<string> met = new List<string>();
            string wrong = null; int tick = 0;
            void Saw(string what) { if (met.Count == 0 || met[met.Count - 1] != what) met.Add(what); }
            for (; tick < 20000 && !StandIn.Over(g); tick++)
            {
                doing.Clear(); StandIn.Play(g, tick, hand, chance, doing); world.Step(doing.ToArray());
                wrong ??= g.Validate();
                if (g.Talk.On) Saw(g.Talk.Now); else if (g.Houses.Holds) Saw("holds the clock"); else if (g.In.Here != null) Saw("is in " + g.In.Here.Name);
            }
            ends[hand] = world.StateHash();
            Say("a round", hand, StandIn.Over(g), wrong == null, tick > 600 && tick < 60 * 150);
            Say("seconds", tick / 60);
            if (hand == 2) Say("what one meets", string.Join("; ", met));
            Say("the book", g.Journal.All.Count(one => one.Chapter == Chapter.Wants && one.Done), g.Journal.All.Count(one => one.Chapter == Chapter.Met));
            for (int i = 0; i < 50; i++) world.Step();
            world.Step(new[] { new Command(1, "again", 1) });
            string first = State(GameFactory.CreateWorld(1).Sim), second = State(g);
            Say("once more", first == second ? "as the first time" : string.Join("; ", second.Split('\\n').Except(first.Split('\\n')).Take(5)) + " in place of " + string.Join("; ", first.Split('\\n').Except(second.Split('\\n')).Take(5)));
        }
        Sketch day = (Sketch)GameFactory.CreateWorld(1).Sim;
        Dictionary<string, List<string>> where = new Dictionary<string, List<string>>();
        string amiss = null; int longest = 0;
        for (int i = 0; i < 24 * 60 * day.Lives.Pace; i++)
        {
            day.Lives.Step(1000000000, 1000000000); amiss ??= day.Lives.Validate();
            foreach (Person one in day.Lives.All)
            {
                longest = Math.Max(longest, one.Waiting);
                if (!where.TryGetValue(one.Name, out List<string> all)) where[one.Name] = all = new List<string>();
                string now = day.Lives.Where(one.Name);
                if (!now.StartsWith("on the way") && (all.Count == 0 || all[all.Count - 1] != now)) all.Add(now);
            }
        }
        Say("a day", amiss == null, longest < 1200);
        foreach (KeyValuePair<string, List<string>> one in where) Say(one.Key, string.Join(", ", one.Value));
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
            shutil.copyfile(SIM / name, folder / Path(name).name)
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


LIVES = ("Lives.cs", "Rooms.cs", "Chamber.cs", "Crowd.cs", "Ways.cs", "Land.cs", "Valley.cs", "Streets.cs", "Track.cs", "Talk.cs", "Command.cs", "StateWriter.cs", "Rng.cs")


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

    def test_at_one_place_somebody_sits_down_and_gets_up_again(self):
        self.assertEqual([self.said[f"at {hour}"].strip() for hour in range(8, 20, 2)],
                         ["talks 0", "sits 90", "waits 0 beside it", "sits 450 on the bench", "sits and reads 450 on the bench", "waves 0 beside it"])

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


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class RoomTests(Tried):
    FILES, PROGRAM, WORDS = LIVES + ("Journal.cs", "Places.cs", "ISimulation.cs"), ROOMS, IN_ROOMS

    def test_who_is_in_a_room_is_there_at_their_work(self):
        self.assertEqual(self.all("fault"), [])
        self.assertEqual(self.said["at six"], "in the bakery, bakes not seen out,  in the bakery")
        self.assertEqual(self.said["at the oven"], "True 0 True")
        self.assertEqual(self.said["her hour goes on"], "True in the bakery, serves True", "at nine she stands behind her counter")
        self.assertEqual(self.said["one comes to buy"], "True in the bakery,  True", "and somebody stands before it")

    def test_she_is_greeted_and_answered_in_there_and_nobody_outside_sees_her(self):
        self.assertEqual(self.said["she came in"], "the bakery - True True True")
        self.assertEqual(self.said["one sees her in there"], "True 0 Greta")
        self.assertEqual(self.all("she says"), ["Greta, in the bakery 240", "Greta, at home"])

    def test_the_day_leads_out_by_the_door_and_up_the_stairs(self):
        self.assertEqual(self.said["and goes"], "True out, sings at the market")
        self.assertEqual(self.said["she leaves by the door"], "True 125 on the way to the market")
        self.assertEqual(self.said["at the market"], "True at the market -")
        self.assertEqual(self.said["under the roof"], "True in the attic, sits 450 in the attic")
        self.assertEqual(self.said["down again"], "True out, ")

    def test_at_home_one_can_be_visited_until_they_sleep(self):
        self.assertEqual(self.said["at home"], "True in Greta, sits 450 at home")
        self.assertEqual(self.said["asleep"], "True not seen at home", "she got past who stood in her way, and went up")
        self.assertEqual(self.said["up again"], "True in the bakery, bakes")

    def test_who_is_called_comes_out_and_goes_back(self):
        self.assertEqual(self.said["called"], "True True")
        self.assertEqual(self.said["back"], "True in the bakery, ")

    def test_nobody_gets_stuck_and_it_is_the_same_each_time(self):
        self.assertEqual(self.said["two days"], "- True 3")
        self.assertEqual(self.said["the same"], "True True False")
        self.assertEqual(self.said["without rooms"], "not seen False")

    def test_the_journal_knows_where_somebody_is(self):
        self.assertEqual(self.said["the journal knows"], "True True True True at the steps True")
        self.assertEqual(self.said["outside"], "True True True")

    def test_a_page_that_is_wrong_says_what_there_is(self):
        faults = "\n".join(self.all("fault of a room"))
        self.assertIn('Greta is "at the piano" at 6, and there is no such thing in the bakery, only the clock, the oven, ', faults)
        self.assertIn('Greta is "on the chair" in Greta at 20, and that has no room: make a Chamber of this name, and .Rooms(...) has it', faults)
        self.assertIn("no room of this name is in .Rooms(...), in \"## Greta, at home\"", faults)
        self.assertEqual(len(self.all("fault of a heading")), 2)


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class HouseTests(Tried):
    FILES, PROGRAM = LIVES + ("House.cs", "Turn.cs", "Doings.cs"), HOUSES

    def test_the_town_finds_its_houses_by_itself_with_their_rooms_and_people(self):
        self.assertEqual(self.said["found"], "Bakery Workshop the bakery, the workshop Nils Greta Hanne")
        self.assertEqual(self.said["by their names"], "True True", "who comes with another house changes nobody")

    def test_a_new_house_changes_no_recorded_game(self):
        self.assertEqual(self.said["nobody was there"], "False False True")
        self.assertEqual(self.said["she was there"], "True True False False")
        self.assertEqual(self.said["another house changes nothing"], "True")

    def test_what_one_does_in_a_house_stands_in_its_own_file(self):
        self.assertEqual(self.said["she holds it"], "True 60 0", "and she walks nowhere meanwhile")
        self.assertEqual(self.said["it is right"], "False True 0 True")
        self.assertEqual(self.said["out again"], "True True")
        self.assertEqual(self.said["the other one"], "True True mends")
        self.assertEqual(self.said["begun anew"], "False False 60 False")


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class WorkedTests(Tried):
    """templates/town is laid over a sketch and is a game at once, so each of its parts is tried here as it is there."""
    FILES = [path.name for path in SIM.glob("*.cs") if path.name != "GameFactory.cs"] + [REPO / "templates/sketch/Assets/Sim/GameFactory.cs", *WHOLE.glob("Sim/*.cs")]
    PROGRAM, WORDS = PLAYED, (WHOLE / "Talk.txt").read_text(encoding="utf-8") if WHOLE.is_dir() else ""

    def test_all_that_is_said_can_be_heard_and_everybody_finds_their_way(self):
        self.assertEqual(self.all("fault"), [])
        self.assertEqual(self.said["a day"], "True True")
        self.assertEqual(self.said["Nils"], "at the quay, in the bakery, at the market, at home, at the quay")

    def test_three_hands_play_it_to_its_end(self):
        self.assertEqual(self.all("a round"), ["0 True True True", "1 True True True", "2 True True True"])
        self.assertEqual(self.all("the book"), ["2 2"] * 3, "both wishes are done, and it knows whom one has talked to")
        self.assertEqual(self.all("once more"), ["as the first time"] * 3)


class LaidTests(unittest.TestCase):
    """`sketch.py town` begins a sketch with it, and takes nothing that somebody has written."""
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        self.game = lay(folder / "game")

    def town(self, game=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return sketch.main(["town", str(game or self.game)]), out.getvalue(), err.getvalue()

    def test_a_sketch_begins_with_a_whole_town_and_may_be_given_it_twice(self):
        view = self.game / "Assets/Game/SketchView.cs"
        view.write_bytes(view.read_bytes().replace(b"\n", b"\r\n"))  # as git lays it down on Windows
        for _ in range(2):
            self.assertEqual(self.town()[0], 0)
            for path in (path for path in WHOLE.rglob("*") if path.is_file()):
                self.assertEqual((self.game / "Assets" / path.relative_to(WHOLE)).read_bytes(), path.read_bytes(), path.name)

    def test_what_somebody_has_written_stays(self):
        rules = self.game / "Assets/Sim/Sketch.cs"
        rules.write_text(rules.read_text(encoding="utf-8") + "// mine\n", encoding="utf-8")
        code, _, said = self.town()
        self.assertEqual(code, 1)
        self.assertIn("somebody has written in Assets/Sim/Sketch.cs already", said)
        self.assertIn("// mine", rules.read_text(encoding="utf-8"))
        self.assertFalse((self.game / "Assets/Sim/Bakery.cs").exists())
        self.assertEqual(self.town(self.game / "Assets")[0], 1)

    def test_the_kit_prints_it_whole(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(kit.main(["example"]), 0)
        for path in (path for path in WHOLE.rglob("*") if path.is_file()):
            self.assertIn(path.read_text(encoding="utf-8").rstrip(), out.getvalue(), path.name)
        self.assertLess(len(out.getvalue()), kit.ROOM)
