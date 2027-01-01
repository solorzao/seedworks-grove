"""Houses that one goes into: Assets/Sim/Chamber.cs in three dimensions, and a place that is Apart (Assets/Sim/Places.cs) in two.

Controls: C9 (determinism). .NET walks in them, without Godot. Left out where there is no .NET.
"""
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
using System.Collections.Generic;
using System.Linq;
using Game.Sim;

public abstract class Spot2 : Place
{
    public override int Wide { get { return 960; } }
    public override bool Done { get { return true; } }
    public override void Start(Rng rng) { }
    public override void Write(StateWriter w) { }
}
public sealed class Village : Spot2 { public override int Number { get { return 1; } } public override string Name { get { return "The village"; } } }
public sealed class Shed : Spot2 { public override int Number { get { return 2; } } public override string Name { get { return "The shed"; } } public override bool Apart { get { return true; } } }
public sealed class Loft : Spot2 { public override int Number { get { return 4; } } public override string Name { get { return "The loft"; } } public override bool Apart { get { return true; } } }
public sealed class Wood : Spot2 { public override int Number { get { return 5; } } public override string Name { get { return "The wood"; } } }

static class Program
{
    static void Say(string what, params object[] found) { Console.WriteLine(what + ": " + string.Join(" ", found.Select(one => one ?? "-"))); }
    static readonly Spots Houses = new Spots(0, Spot.House("Hanne", -12000, 8000, 30, 3), Spot.House("Bruno", 2000, 8000, 0, 5));
    static readonly Chamber Shop = new Chamber("Hanne", 6800, 4600, Trade.Clocks, Chamber.Door(-2500), Chamber.Window(0), Chamber.Stairs(1000, "the attic"),
        Chamber.Workbench(0, 90), Chamber.Stove(700, 270), Chamber.Table(300, 400, name: "the table"), Chamber.Carpet(300, 500), Chamber.Lamp(300, 400));
    static readonly Chamber Attic = new Chamber("the attic", 4800, 4000, Trade.Home, Chamber.Roof(), Chamber.Hatch(1000, 1000, "Hanne", 270), Chamber.Bed(-1200, name: "the bed"), Chamber.Window(0, 90));

    static string State(Indoors one) { StateWriter w = new StateWriter(); one.Write(w); return w.Canonical.Replace("\\n", " ").Trim(); }

    static void Main()
    {
        int x, z, turn = 0;
        Houses.Before("Hanne", out x, out z);
        int ax = x, az = z;
        Indoors g = new Indoors(Houses, Shop, Attic);
        Say("outside", g.Here, g.Step(x, z, false), g.Near);
        Say("the key goes in", g.Step(x, z, true), g.Going);
        int ticks = 0, arrived = 0;
        while (g.Goes(ref x, ref z, ref turn)) { ticks++; if (g.Arrived) arrived = ticks; }
        Say("on the way", ticks, arrived, g.Here.Name, turn);
        Say("she stands free", Shop.Solid.Gap(x, z) > 0, Math.Abs(x + 2500) < 100);
        Say("at the door it leads out", g.Step(x, z, false), "[" + g.Near + "]");

        int walls = 0;
        foreach (int turned in new[] { 0, 45, 90, 135, 180, 225, 270, 315, 0, 90, 200, 300 })
            for (int i = 0; i < 300; i++)
            {
                Land.Ahead(turned, 75, out int dx, out int dz);
                Shop.Walk(ref x, ref z, dx, dz);
                if (Shop.Solid.Gap(x, z) < -1 || Math.Abs(x) > 3400 || Math.Abs(z) > 2300) walls++;
            }
        Say("nothing and no wall lets her through", walls);

        Shop.Before("the attic", out int sx, out int sz);
        int steps = 0;
        for (; steps < 600 && Shop.Way(x, z, sx, sz, 500, 75, out int dx, out int dz) && (dx != 0 || dz != 0); steps++) Shop.Walk(ref x, ref z, dx, dz);
        Say("the way to the stair is found", steps < 600, g.Step(x, z, true), g.Near);
        while (g.Goes(ref x, ref z, ref turn)) { }
        Attic.Before("Hanne", out int hx, out int hz);
        Say("up there she stands at the hatch", g.Here.Name, x == hx && z == hz);
        g.Step(x, z, true); while (g.Goes(ref x, ref z, ref turn)) { }
        Say("and down again at the stair", g.Here.Name, x == sx && z == sz);
        Say("state", State(g));
        g.Go(""); while (g.Goes(ref x, ref z, ref turn)) { }
        Say("out before the same door", g.Here, x == ax && z == az, turn);
        g = new Indoors(Houses, Shop, Attic, new Chamber("Bruno", 4000, 4000, Trade.Home, Chamber.Door(0)));
        foreach (string to in new[] { "the attic", "", "Bruno", "", "the attic", "", "Bruno", "the attic", "" }) { g.Go(to); while (g.Goes(ref x, ref z, ref turn)) { } if (to == "") Say("taken into the attic and out", x == ax && z == az); }
        // A table, chairs, a stove: no metre between any two of them, and she gets through
        Chamber full = new Chamber("Bruno", 6000, 4200, Trade.Home, Chamber.Door(900, 90), Chamber.Stove(0, 0, 1300), Chamber.Stairs(900, "the attic", 270), Chamber.Table(-300, 700), Chamber.Chair(-300, 0), Chamber.Chair(700, 1500, 180));
        full.Before("", out x, out z); full.Before("the attic", out sx, out sz);
        for (steps = 0; steps < 600 && full.Way(x, z, sx, sz, 500, 75, out int dx, out int dz) && (dx != 0 || dz != 0); steps++) full.Walk(ref x, ref z, dx, dz);
        Say("between furniture", new Spot(sx, sz).Far(x, z) <= 500);
        Houses.Before("Bruno", out x, out z); g = new Indoors(Houses, Shop, Attic);
        Say("a house without a room is shut", g.Step(x, z, true), g.Near, g.Going);
        foreach (Func<object> wrong in new Func<object>[] { () => new Chamber("x", 4000, 4000, Trade.Home, Chamber.Window(0)), () => new Chamber("x", 4000, 4000, Trade.Home, Chamber.Door(0), Chamber.Table(0, -1200)),
            () => Chamber.Door(0, 180), () => new Indoors(Houses, Shop, Shop), () => { g.Go("the cellar"); return null; }, () => new Indoors(Houses, Attic),
            () => new Chamber("x", 6000, 4000, Trade.Home, Chamber.Door(-2000), Chamber.Stairs(1700, "y"), Chamber.Counter(0, 0, 90, 1, 4000)), () => Shop.Named("the bed") })
            try { wrong(); Say("refused", "nothing"); } catch (ArgumentException e) { Say("refused", e.Message); }

        Places p = new Places(); Rng rng = new Rng(1); List<Command> none = new List<Command>();
        string All() { StateWriter w = new StateWriter(); p.Write(w); return w.Canonical.Replace("\\n", " ").Trim(); }
        int at = 250;
        void Go() { while (p.Step(none, rng)) if (p.Arrived) at = p.Door ?? (p.Way > 0 ? 70 : p.Here.Wide - 70); }
        p.Start(rng);
        Say("the next place is no house", p.Beside(1).Name, p.Beside(-1)?.Name);
        string before = All();
        Say("into the shed", p.Into(2, at), p.Into(2, at)); Go(); Say("there", p.Here.Name, at);
        Say("nothing lies behind it", p.Go(1), p.Beside(-1).Name);
        p.Into(4, at); Go(); Say("from room to room", p.Here.Name, at);
        p.Out(); Go(); Say("back at the door", p.Here.Name, at);
        p.Go(1); Go(); Say("and on", p.Here.Name, at);
        p.Go(-1); Go(); Say("and back from there", p.Here.Name, at);
        Say("what is in the state", before.Contains("from"), All().Contains("place.from=1 place.door=250"));
        p.Start(rng); p.Step(new[] { new Command(1, "place", 4) }, rng); p.Out(); Go(); Say("begun in a room", p.Here.Name, at);
        try { p.Into(5, 0); } catch (ArgumentException e) { Say("refused", e.Message); }
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class RoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in ("Chamber.cs", "Land.cs", "Valley.cs", "Streets.cs", "Track.cs", "StateWriter.cs", "Rng.cs", "Places.cs", "Command.cs"):
            shutil.copyfile(SIM / name, folder / name)
        (folder / "Try.csproj").write_text(PROJECT, encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        for words in (["build", "Try.csproj", "-o", "out", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false"], ["out/Try.dll"]):
            ran = subprocess.run([shutil.which("dotnet"), *words], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=600)
            if ran.returncode:
                raise AssertionError(ran.stdout + ran.stderr)
        cls.lines = [line.partition(": ") for line in ran.stdout.splitlines()]
        cls.said = {name: found for name, _, found in cls.lines}

    def test_one_goes_in_at_the_door_in_half_a_second_and_comes_out_before_the_same(self):
        for name, found in (("outside", "- True Hanne"), ("the key goes in", "True 30"), ("on the way", "30 15 Hanne 180"), ("she stands free", "True True"), ("at the door it leads out", "True []"),
                            ("out before the same door", "- True 40"), ("a house without a room is shut", "False - 0")):
            self.assertEqual(self.said[name], found, name)

    def test_furniture_and_walls_stop_her_and_the_way_round_them_is_found(self):
        self.assertEqual(self.said["nothing and no wall lets her through"], "0")
        self.assertEqual(self.said["the way to the stair is found"], "True True the attic")

    def test_she_gets_through_where_furniture_stands_close_together(self):
        self.assertEqual(self.said["between furniture"], "True")

    def test_whoever_the_story_took_upstairs_comes_out_of_the_house_below(self):
        """She stood at the same numbers on the land as in the room, in the sea or in a wall, or before the house that she had been in last."""
        self.assertEqual([found for name, _, found in self.lines if name == "taken into the attic and out"], ["True", "False", "True", "True"])

    def test_a_stair_leads_into_another_room_and_back(self):
        self.assertEqual(self.said["up there she stands at the hatch"], "the attic True")
        self.assertEqual(self.said["and down again at the stair"], "Hanne True")
        self.assertEqual(self.said["state"], "in=Hanne in.house=Hanne in.going=0 in.to=Hanne in.near=-")

    def test_what_is_wrong_on_the_page_is_said(self):
        self.assertEqual([found for name, _, found in self.lines if name == "refused"], [
            "nobody gets out of the room of x: it needs a Chamber.Door, or a Chamber.Hatch with the room below", "in the room of x there is no room to stand 0.65 m before the door",
            "the walls are at 0 (the back one), 90 (the left one) and 270 (the right one), and not at 180", "two rooms are called Hanne", "there is no room called the cellar",
            "nobody gets out of the attic: no house is called so, and no stair leads from there to one that is",
            "in the room of x nobody gets from the door to the stairs: what stands there leaves less than a metre between",
            "nothing in the room of Hanne is called the bed", "no place with the number 5 is Apart: one goes into a house, and to the others with Go"])

    def test_in_two_dimensions_a_house_is_no_station_on_the_way(self):
        for name, found in (("the next place is no house", "The wood -"), ("into the shed", "True False"), ("there", "The shed 70"), ("nothing lies behind it", "False The village"),
                            ("from room to room", "The loft 70"), ("back at the door", "The village 250"), ("and on", "The wood 70"), ("and back from there", "The village 890"),
                            ("what is in the state", "False True"), ("begun in a room", "The village 890")):
            self.assertEqual(self.said[name], found, name)


if __name__ == "__main__":
    unittest.main()
