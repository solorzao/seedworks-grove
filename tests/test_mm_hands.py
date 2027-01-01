"""Things that answer a press and things to do with one's hands: Assets/Sim/Touch.cs and Doings.cs of the template.

Controls: C9 (determinism). .NET plays with both, without Godot. Left out where there is no .NET.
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
using System.Linq;
using Game.Sim;

static class Program
{
    const int U = 1000;
    static void Say(string what, params object[] found) { Console.WriteLine(what + ": " + string.Join(" ", found.Select(one => one is null ? "-" : one is Thing thing ? thing.Name : one))); }
    static string State(Doing one) { StateWriter w = new StateWriter(); one.Write(w, "it"); return w.Canonical; }

    static Touch Things()
    {
        return new Touch(new Thing("bench", Does.Sit, 100 * U, 0, 50 * U, "sit down"), new Thing("cat", Does.Stroke, 140 * U, 0, 50 * U, "stroke the cat"),
            new Thing("door", Does.Open, 300 * U, 0, 50 * U, "open"), new Thing("apple", Does.Take, 500 * U, 0, 50 * U, "take it"));
    }

    static void Main()
    {
        Touch t = Things();
        t.Step(0, 0, true, false); Say("nothing in reach", t.Near, t.Times, t.Last);
        t.Step(110 * U, 0, false, true); Say("the nearer one", t.Near);
        t.Step(110 * U, 0, true, false, true); Say("a talk goes first", t.Near, t.Times);
        t.Step(110 * U, 0, true, false); Say("she sits", t.Sits, t.Near, t.Times);
        for (int i = 0; i < 99; i++) t.Step(110 * U, 0, false, false);
        Say("and stays", t.Sits, t["bench"].Since, t["bench"].Answers);
        t.Step(111 * U, 0, false, true); Say("until the first step", t.Sits, t.Near);
        t.Step(111 * U, 0, true, false); t.Step(111 * U, 0, true, false); Say("or the key", t.Sits, t.Times);
        t.Step(300 * U, 0, true, false); bool open = t["door"].Open; t.Step(300 * U, 0, true, false); Say("a door", open, t["door"].Open, t["door"].Times);
        t.Step(500 * U, 0, true, false); t.Step(500 * U, 0, true, false); Say("what is taken is gone", t.Near, t["apple"].Times, t["apple"].Gone);
        foreach (string[] names in new[] { new[] { "the bench" }, new[] { "bench", "bench" } })
            try { new Touch(names.Select(name => new Thing(name, Does.Sit, 0, 0, 1, "")).ToArray()); Say("taken"); } catch (ArgumentException e) { Say("refused", e.Message); }

        // A stand-in that is never late, a little and very late plays each to its end, from either side, and a second world goes the same way.
        (int, int)[] bells = { (200 * U, 0), (300 * U, 0), (400 * U, 0) };
        foreach (int late in new[] { 0, 8, 60 })
            foreach (int from in new[] { -400, 900 })
            {
                Func<Doing>[] all = { () => new Carry(0, 0, 200 * U, 0, 45 * U), () => new Hold(0, 0, 45 * U, 90, 75), () => new Hold(0, 0, 45 * U, 30, 50, 10),
                    () => { InOrder heard = new InOrder(40 * U, bells, 1, 0, 0, 2); heard.Show(); return heard; }, () => new InOrder(40 * U, bells, 2, 2, 1), () => new Call(300 * U, 90 * U, 60 * U, 500 * U) };
                foreach (Func<Doing> made in all)
                {
                    Doing one = made(), other = made();
                    int x = from * U, y = 20 * U, ticks = 0;
                    for (; !one.Done && ticks < 3000; ticks++)
                    {
                        var next = one.Next(x, y, late);
                        if (Math.Abs(next.X - x) > 14 * U) x += 4 * U * Math.Sign(next.X - x);
                        if (Math.Abs(next.Y - y) > 14 * U) y += 4 * U * Math.Sign(next.Y - y);
                        one.Step(x, y, next.Again, next.Act); other.Step(x, y, next.Again, next.Act);
                    }
                    Say("played " + one.GetType().Name, late, one.Done, one.Good, State(one) == State(other), one.Step(x, y, true, true));
                }
            }

        Carry milk = new Carry(0, 0, 200 * U, 0, 45 * U);
        milk.Step(0, 0, true, false); milk.Step(90 * U, 0, false, false); Say("in her hands", milk.Held, milk.X / U, milk.There);
        milk.Step(90 * U, 0, true, false); milk.Step(120 * U, 0, false, false); Say("set down elsewhere", milk.Held, milk.X / U, milk.Done);
        milk.Step(100 * U, 0, true, false); milk.Step(165 * U, 0, false, false); bool there = milk.There; milk.Step(165 * U, 0, true, false); Say("at the edge of its place", there, milk.Done, milk.Good);

        foreach (int let in new[] { 20, 62, 68, 75, 95, 200 })
        {
            Hold pull = new Hold(0, 0, 45 * U, 100, 75);
            pull.Step(0, 0, true, true);
            for (int i = 1; i < let; i++) pull.Step(0, 0, false, true);
            int full = pull.Full;
            pull.Step(0, 0, false, false);
            Say("let go at " + let, full, pull.Done, pull.Good, pull.Missed);
        }

        InOrder rung = new InOrder(40 * U, bells, 1, 0, 2);
        rung.Show();
        string heardNow = "";
        for (int i = 0, was = -1; i < 200; i++) { if (rung.Sounds != was && rung.Sounds >= 0) heardNow += rung.Sounds; was = rung.Sounds; rung.Step(0, 0, false, false); }
        Say("one hears", heardNow, rung.Shows, rung.Near);
        void Press(int which) { rung.Step(bells[which].Item1, 0, true, false); for (int i = 0; i < 20; i++) rung.Step(0, 0, false, false); }
        Press(1); Press(0); int right = rung.Right; Press(1); Say("a mistake", right, rung.Right, rung.Wrong);
        for (int i = 0; i < 60; i++) rung.Step(0, 0, false, false);
        Say("it is heard again", rung.Shows, rung.Sounds);
        Press(1); Press(0); Press(2); Say("and done", rung.Done, rung.Good);
        rung.Show(); for (int i = 0; i < 70; i++) rung.Step(0, 0, false, false);
        Say("and stays done", rung.Shows, rung.Right, rung.Since);

        foreach (Does does in Enum.GetValues(typeof(Does))) // the first press is for the thing, and the second one only when it is still there
        {
            Touch one = new Touch(new Thing("it", does, 0, 0, 50 * U, ""));
            Call owl = new Call(900 * U, 0, 60 * U, 600 * U);
            bool free = one.Step(99 * U, 0, false, false), busy = one.Step(99 * U, 0, false, false, true);
            owl.Step(0, 0, !one.Step(0, 0, true, false), false); int first = owl.Calls;
            owl.Step(0, 0, !one.Step(0, 0, true, false), false); Say("one press is one thing, " + does, free, busy, first, owl.Calls);
        }

        int Answer(int x) { Call deer = new Call(1000 * U, 0, 60 * U, 600 * U); deer.Step(x * U, 0, true, false); int first = deer.Answer; for (int i = 0; i < 30; i++) deer.Step(0, 0, false, false); return first > 0 ? -1 : deer.Answer; }
        Say("nearer is stronger", Answer(300), Answer(500), Answer(700), Answer(900), Answer(950));
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class HandsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in ("Touch.cs", "Doings.cs", "Land.cs", "Valley.cs", "Streets.cs", "Track.cs", "StateWriter.cs", "Rng.cs"):
            shutil.copyfile(SIM / name, folder / name)
        (folder / "Try.csproj").write_text(PROJECT, encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        for words in (["build", "Try.csproj", "-o", "out", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false"], ["out/Try.dll"]):
            ran = subprocess.run([shutil.which("dotnet"), *words], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=300)
            if ran.returncode:
                raise AssertionError(ran.stdout + ran.stderr)
        cls.lines = [line.partition(": ") for line in ran.stdout.splitlines()]
        cls.said = {name: found for name, _, found in cls.lines}

    def test_what_is_nearest_answers_and_a_talk_goes_first(self):
        self.assertEqual(self.said["nothing in reach"], "- 0 -")
        self.assertEqual(self.said["the nearer one"], "bench")
        self.assertEqual(self.said["a talk goes first"], "- 0")
        self.assertEqual(self.said["a door"], "True False 2")
        self.assertEqual(self.said["what is taken is gone"], "- 1 True")

    def test_who_sits_stays_until_the_first_step_or_the_key(self):
        self.assertEqual(self.said["she sits"], "bench - 1")
        self.assertEqual(self.said["and stays"], "bench 99 False")
        self.assertEqual(self.said["until the first step"], "- bench")
        self.assertEqual(self.said["or the key"], "- 2")

    def test_a_name_that_the_state_cannot_tell_from_another_is_refused(self):
        self.assertEqual([found.split(",")[0] for name, _, found in self.lines if name in ("refused", "taken")],
                         ["the name of a thing is one word", 'two things are called "bench"'])

    def test_the_stand_in_plays_each_to_its_end_and_who_is_late_does_it_less_well(self):
        good = {}
        for name, _, found in self.lines:
            if name.startswith("played "):
                late, done, much, same, mine = found.split()
                self.assertEqual((done, same, mine), ("True", "True", "False"), (name, found))
                good.setdefault((name, int(late)), []).append(int(much))
        self.assertEqual(len(good), 4 * 3)
        self.assertEqual(min(good["played Hold", 0]), 100)
        self.assertLess(max(good["played Hold", 60]), 100)
        self.assertGreater(min(min(all_) for all_ in good.values()), 20)

    def test_what_one_carries_lies_where_it_was_set_down(self):
        self.assertEqual(self.said["in her hands"], "True 90 False")
        self.assertEqual(self.said["set down elsewhere"], "False 90 False")
        there, done, good = self.said["at the edge of its place"].split()
        self.assertEqual((there, done), ("True", "True"))
        self.assertTrue(1 <= int(good) < 60, good)

    def test_the_right_moment_counts_and_too_early_or_too_late_only_begins_again(self):
        good = {int(name.split()[-1]): found.split() for name, _, found in self.lines if name.startswith("let go at")}
        self.assertEqual(good[75][1:], ["True", "100", "0"])
        self.assertEqual((good[68][1], good[62][1]), ("True", "True"))
        self.assertLess(int(good[62][2]), int(good[68][2]))
        for late in (20, 95, 200):
            self.assertEqual(good[late][1:], ["False", "0", "1"], late)

    def test_the_order_is_heard_and_heard_again_after_a_mistake(self):
        self.assertEqual(self.said["one hears"], "102 False False")
        self.assertEqual(self.said["a mistake"], "2 0 1")
        self.assertEqual(self.said["it is heard again"], "True 1")
        self.assertEqual(self.said["and done"], "True 75")

    def test_an_order_that_is_done_does_not_sound_again(self):
        self.assertEqual(self.said["and stays done"], "False 3 90")

    def test_the_press_that_sits_down_or_takes_something_is_no_call_as_well(self):
        for does in ("Sit", "Stroke", "Knock", "Ring", "Open", "Look", "Take"):
            self.assertEqual(self.said["one press is one thing, " + does], "False True 0 " + ("1" if does == "Take" else "0"), does)

    def test_the_nearer_one_is_the_stronger_it_answers(self):
        strong = [int(one) for one in self.said["nearer is stronger"].split()]
        self.assertEqual((strong, strong[0], strong[-1]), (sorted(strong), 0, 100))
        self.assertEqual(len(set(strong)), 5)


if __name__ == "__main__":
    unittest.main()
