"""A walk through a game in words: tools/godot_run.py picture --walk, and SimTests/Walk.cs of the template.

Controls: C21 (a tape is what happened), C9 (determinism), C12 (the copy of a ticket).
Principles: P5 (evidence).

The walks are walked for real by the rules of the template, without Godot. Python stdlib only.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import godot_run  # noqa: E402

TEMPLATE = godot_run.TEMPLATE


class WalkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.game = cls.tmp / "my game"
        shutil.copytree(TEMPLATE, cls.game, ignore=godot_run.LEFT_OUT)

    def setUp(self):
        self.said = []
        self.addCleanup((self.game / "Assets/tuning.json").unlink, True)

    def walked(self, *lines):
        work = Path(tempfile.mkdtemp(dir=self.tmp))
        (work / "a.txt").write_text("\n".join(lines), encoding="utf-8")
        self.tape = work / "out/a.json"
        return godot_run._walked(self.game, work, work / "a.txt", self.tape, self.said.append)


@unittest.skipUnless(shutil.which("dotnet"), "no dotnet")
class RealWalks(WalkCase):
    def at(self, name):
        """What the last walk said that the paddle was at this mark."""
        line = next(line for line in self.said if f" {name}: tick " in line)
        return int(line.split("pong.p1y=")[1].split()[0])

    def test_somebody_comes_to_a_place_from_both_sides_and_does_so_at_another_speed(self):
        its = ("# the paddle", "wait 5", "mark begun", "move to pong.p1y 70000", "mark below", "move to pong.p1y 20000", "mark above")
        for speed in (None, 960, 1440):
            if speed:
                (self.game / "Assets/tuning.json").write_text(json.dumps({"paddle_speed": speed}), encoding="utf-8")
            self.said.clear()
            marks, problem = self.walked(*its)
            self.assertIsNone(problem)
            self.assertEqual([name for _, name in marks], ["begun", "below", "above"])
            self.assertLessEqual(abs(self.at("below") - 70000), 720, speed)
            self.assertLessEqual(abs(self.at("above") - 20000), 720, speed)
            tape = json.loads(self.tape.read_text(encoding="utf-8"))
            self.assertEqual((tape["ticks"], tape.get("tuning")), (marks[-1][0], {"paddle_speed": speed} if speed else None))

    def test_a_mark_before_each_press_and_two_ways_for_a_line_to_end(self):
        marks, problem = self.walked("seed 4", "move 1 each 10 until pong.p1y grows mark press", "move -1 for 7", "mark end", "wait until pong.bx changes and pong.hits >= 0 within 30", "mark end")
        self.assertIsNone(problem)
        self.assertEqual([name for _, name in marks], ["press", "end", "end 2"])
        self.assertEqual(json.loads(self.tape.read_text(encoding="utf-8"))["seed"], 4)
        self.assertEqual(marks[0][0], 9)

    def test_a_line_that_cannot_be_done_says_why_and_its_moment_is_kept(self):
        for line, why in (("wait until pong.s9 = 1", "the state has no `pong.s9`. It has: pong.p1y, pong.p2y"),
                          ("wait until pong.s1 >= 40 within 50", "not so within 50 ticks. pong.s1 is 0 and was never anything else"),
                          ("move to pong.p1y 99000", ": it has not moved for 120 ticks"), ("hop to pong.p1y 9000", "`hop` does not move pong.p1y, and `move` does: `move to pong.p1y 9000`"),
                          ("go to the bridge now please", "this is no line of a walk"), ("wait until pong.s1 > high", "the state has no `high`")):
            marks, problem = self.walked("wait 20", "", line, "mark never")
            self.assertRegex(problem, rf"^the walk stopped in line 3 `{line}`, tick \d+: ")
            self.assertIn(why, problem)
            self.assertIn("The state then: pong.p1y=", problem)
            self.assertEqual([name for _, name in marks], ["it stopped here"])
            self.assertEqual(json.loads(self.tape.read_text(encoding="utf-8"))["ticks"], marks[0][0])

    def test_an_action_that_the_rules_do_not_know_is_named(self):
        _, problem = self.walked("move 1, jump 1 for 20")
        self.assertIsNone(problem)
        self.assertEqual([line.split(" in all")[0] for line in self.said], ["`jump` changed nothing"])

    def test_a_walk_has_an_end_however_long_it_asks_to_be_and_does_not_fill_the_page(self):
        for line, why in (("wait 2000000000", "2000000000 ticks are too many: a walk is at most 36000 ticks long"),
                          ("wait until pong.s1 > 40 within 2000000000", "2000000000 ticks are too many"),
                          ("move 1 so that pong.s1 > 40 after 2000000000", "2000000000 ticks are too many"),
                          ("wait 36000", "a walk is at most 36000 ticks long, ten minutes. Begin another one"),
                          ("move 1 each 2 until pong.s1 > 40 mark press", "a walk has at most 40 marks, and this would be one more")):
            self.said.clear()
            _, problem = self.walked("wait 5", line)
            self.assertRegex(problem, r"^the walk stopped in line 2 `")
            self.assertIn(why, problem)
            self.assertLessEqual(len(self.said), 41)

    def test_to_a_place_without_saying_what_moves_shows_the_line_that_does(self):
        _, problem = self.walked("wait 5", "move to pong.by")
        self.assertIn("So say what it moves: `move to <name> pong.by`, with one of pong.p1y, ", problem)

    def test_what_has_gone_from_the_state_is_waited_for_and_what_never_was_there_is_named(self):
        """A ship that has sailed away leaves the list, and the next one takes its place."""
        rules, line = next((path, line) for path in (self.game / "Assets/Sim").rglob("*.cs") for line in path.read_text(encoding="utf-8").splitlines(True)
                           if 'w.Int("pong.p1y"' in line)
        was = rules.read_text(encoding="utf-8")
        self.addCleanup(rules.write_text, was, encoding="utf-8")
        rules.write_text(was.replace(line, line + '            if (_seen++ / 20 % 2 == 0) w.Int("ship", _seen);\n').replace(
            "public void Write(StateWriter w)", "private int _seen;\n        public void Write(StateWriter w)"), encoding="utf-8")
        marks, problem = self.walked("wait until ship > 50", "mark back", "wait until ship > 9000 within 30")
        self.assertEqual(marks[0][1], "back")
        self.assertRegex(problem, r"line 3 .* not so within 30 ticks. ship is ")
        _, problem = self.walked("wait 5", "wait until boat > 50")
        self.assertIn("the state has no `boat`. It has: ", problem)

    def test_a_walk_of_which_nothing_is_left_is_no_picture(self):
        with self.assertRaisesRegex(godot_run.Problem, "nobody does anything in it"):
            self.walked("# nothing")
        with self.assertRaisesRegex(godot_run.Problem, "is not there. A walk is a text with lines such as"):
            godot_run._walked(self.game, self.tmp, self.tmp / "none.txt", self.tmp / "a.json", self.said.append)


RULES = """
using System.Collections.Generic;

namespace Game.Sim
{
    /// <summary>A field with a wall across it, somebody to talk to, and three stars behind the wall, one after the other.</summary>
    public sealed class Yard : ISimulation
    {
        public static readonly Spots Wall = new Spots(900, new Spot(0, 0), new Spot(1000, 0), new Spot(2000, 0), new Spot(3000, 0), new Spot(-1000, 0), new Spot(-2000, 0), new Spot(-3000, 0), new Spot(8000, 8000));
        private static readonly int[] StarX = { 0, 4000, -4000 };
        public bool Begun;
        public int X, Z, Vx, Vz, Caught, Px, Py, Hits, Floor;
        public readonly Talk Talk = new Talk();
        public void Start(Rng rng) { X = 0; Z = 5000; Caught = Px = Py = Hits = Floor = 0; Begun = false; Talk.End(); }
        public void Step(IReadOnlyList<Command> commands, Rng rng)
        {
            int x = 0, z = 0; bool again = false;
            foreach (Command command in commands)
            {
                if (command.Action == "x") x = command.Value;
                if (command.Action == "y") z = command.Value;
                if (command.Action == "again") again = true;
                if (command.Action == "lift") Floor += command.Value;
                if (command.Action == "point_x") Px = command.Value;
                if (command.Action == "point_y") Py = command.Value;
                if (command.Action == "click" && Px == 480 && Py == 270) Hits++;
            }
            if (Talk.Step(again)) return;
            if (!Begun && Floor == 90 && (x != 0 || z != 0)) { Begun = true; Talk.Begin("Hello"); return; }
            if (!Begun && Floor == -800 && Z < 4000) { Begun = true; Talk.Begin("Hello"); return; }
            Vx = x * 75; Vz = z * 75;
            X += x * 75;
            if (Wall.Gap(X, Z) < 0) X -= x * 75;
            Z += z * 75;
            if (Wall.Gap(X, Z) < 0) Z -= z * 75;
            if (again && Z > 4000) Talk.Begin("Hello");
            if (Caught < 3 && System.Math.Abs(X - StarX[Caught]) < 1000 && System.Math.Abs(Z + 5000) < 1000) Caught++;
        }
        public string Validate() { return null; }
        public void Write(StateWriter w)
        {
            w.Bool("begun", Begun); w.Int("speed_x", Vx); w.Int("speed_z", Vz); w.Int("x", X); w.Int("z", Z); w.Int("caught", Caught); w.Int("hits", Hits); w.Int("floor", Floor); w.Int("bell_x", 480000); w.Int("bell_y", 270000);
            if (Caught < 3) { w.Int("star.x", StarX[Caught]); w.Int("star.z", -5000); }
            Talk.Write(w);
        }
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "no dotnet")
class WalksInAYard(WalkCase):
    """A small game on the kit's own Talk, in which something stands in the way."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sim = cls.game / "Assets/Sim"
        (sim / "Yard.cs").write_text(RULES, encoding="utf-8")
        (cls.game / "Assets/Talk.txt").write_text("## Hello\nBruno: Good evening.\nFox: Good evening.\n", encoding="utf-8")
        factory = (sim / "GameFactory.cs").read_text(encoding="utf-8")
        (sim / "GameFactory.cs").write_text(re.sub(r"new (?:Pong\.)?PongGame\([^)]*\)", "new Yard()", factory), encoding="utf-8")

    def number(self, name, mark):
        return int(re.search(rf" {name}=(-?\d+)", next(line for line in self.said if f" {mark}: tick " in line)).group(1))

    def test_the_example_that_the_pages_give_works_with_the_talk_of_the_kit(self):
        marks, problem = self.walked("wait 5", "again", "wait until talk != 0", "mark they talk", "again each 50 until talk = 0", "mark silence")
        self.assertIsNone(problem)
        self.assertIn("talk=1", self.said[0])
        self.assertIn("talk=0", self.said[1])
        self.assertGreater(marks[1][0], marks[0][0] + 50)

    def test_every_line_that_the_file_begins_with_is_understood(self):
        head = godot_run.TEMPLATE.joinpath(godot_run.WALK).read_text(encoding="utf-8").split("\nusing ")[0]
        lines = [re.split(r"  +", line[5:].rstrip())[0] for line in head.splitlines() if re.match(r"//   \S", line)]
        lines = [line for line in lines if not line.startswith(("python", "dotnet", "seed"))]
        self.assertGreater(len(lines), 12)
        self.assertIn("again each 50 until talk = 0", lines)
        for line in lines:
            _, problem = self.walked("wait 1", line, "  wait 1")
            self.assertNotRegex(problem or "", "is no line of a walk|is no comparison|is no number|is no whole number|with `:` at its end", line)

    def test_the_key_for_a_place_is_found_and_who_cannot_move_is_told_why(self):
        _, problem = self.walked("z to 2000", "mark down", "x to 3000 within 90", "mark right")
        self.assertIsNone(problem)
        self.assertLess(abs(self.number("z", "down") - 2000), 76)
        self.assertLess(abs(self.number("x", "right") - 3000), 76)
        self.assertIn("`y` is the key that moves z", self.said)
        for lines, why in ((("wait 1", "x to z 2000"), "`x` does not move z, and `y` does: `y to z 2000`"), (("wait 1", "x to 90000 within 50"), "and not to 90000 within 50 ticks"),
                           (("again", "x to 3000"), "Somebody talks now, so this comes first: `again each 50 until talk = 0`"),
                           (("lift 90", "z to 2000"), "The first key begins a talk, so these come first: `x 1` and then `again each 50 until talk = 0`"),
                           (("wait 1", "x to floor 9"), "neither `x 1` nor `x -1` moves floor, which is 0")):
            self.assertIn(why, self.walked(*lines)[1])

    def test_somebody_goes_round_what_stands_in_the_way_to_a_place_and_to_a_thing(self):
        marks, problem = self.walked("go to star", "mark the first star", "go to -6 4", "mark back")
        self.assertIsNone(problem)
        self.assertEqual(self.number("caught", "the first star"), 1)
        self.assertLess(marks[0][0], 260, "10 m, and round a wall of 8: not along it and back again")
        self.assertLess(max(abs(self.number("x", "back") + 6000), abs(self.number("z", "back") - 4000)), 700)
        self.assertLess(self.walked("go to 8 8", "mark as near as one comes")[0][0][0], 200)
        for line, why in (("go to moon", "the state has no moon.x with a moon.z. It has a place for: speed, bell, star. Or say it in numbers, as in `-17 -23`"),
                          ("go to -6 90 within 30", "is not reached: x is "), ("go to 1.5 2", "`1.5` is no whole number")):
            self.assertIn(why, self.walked("wait 1", line)[1])

    def test_who_is_stopped_by_a_talk_on_the_way_is_told_lines_that_get_there(self):
        _, problem = self.walked("lift -800", "go to 5 2")
        self.assertIn("On the way a talk begins. So write `until talk != 0:` with this line below it, set in, then `again each 50 until talk = 0`, and then this line once more", problem)
        _, problem = self.walked("lift -800", "until talk != 0:", "  go to 5 2", "again each 50 until talk = 0", "go to 5 2", "mark there")
        self.assertIsNone(problem)
        self.assertLess(max(abs(self.number("x", "there") - 5000), abs(self.number("z", "there") - 2000)), 700)

    def test_a_wrong_line_is_told_also_when_the_lines_are_done_by_then(self):
        for line, why in (("mrk a star", "this is no line of a walk"), ("go to satr", "the state has no satr.x"), ("wait until cought = 1", "the state has no `cought`"), ("wait 0", "`0` is no whole number from 1 on")):
            self.assertRegex(self.walked("until caught = 1:", "  go to star", "  " + line, "mark done")[1], f"line 3 `{line}`, tick .*{why}")
        self.assertIn("with `:` at its end a line is `3 times:`", self.walked("wait 1", ":")[1])

    def test_a_few_lines_are_done_again_and_again(self):
        marks, problem = self.walked("until caught = 3:", "  go to star", "", "  mark a star  # each", "3 times:", "\tlift 2", "\twait 4", "mark done")
        self.assertIsNone(problem)
        self.assertEqual([name for _, name in marks], ["a star", "a star 2", "a star 3", "done"])
        self.assertEqual((self.number("floor", "done"), marks[3][0] - marks[2][0]), (6, 15))
        for lines, why in ((("3 times:", "  wait 1", "  2 times:", "    wait 1"), "^the walk stopped in line 3 `2 times:`, tick 1: it cannot stand in another one"),
                           (("wait 1", "3 times:", "wait 1"), "line 2 `3 times:`, tick 1: what is done again stands below it"),
                           (("wait 1", "until caught = 3:", "  mark here"), "line 2 `until caught = 3:`, tick 1: no time goes by"),
                           (("wait 1", "until caught = 3:", "  wait 2"), "line 2 `until caught = 3:`, time 300, tick 601: it is still not so after 300 times"),
                           (("wait 1", "lift 2:", "  wait 1"), "with `:` at its end a line is `3 times:` or `until caught = 20:`"),
                           (("3 times:", "  lift 1", "  lift 1 until floor = 2 within 1"), "line 3 .*, time 2, tick 4: not so within 1 ticks")):
            self.assertRegex(self.walked(*lines)[1], why)

    def test_the_mouse_goes_to_a_thing_of_the_picture(self):
        _, problem = self.walked("point at 20 20", "click", "point at bell", "click", "mark rung")
        self.assertIsNone(problem)
        self.assertEqual(self.number("hits", "rung"), 1)
        self.assertIn("and no place in the picture, which is 960 by 540", self.walked("wait 1", "point at 2000 5")[1])


class WhatIsShown(WalkCase):
    def test_the_reason_stands_there_however_much_the_state_has(self):
        ran = godot_run.Ran(1, "MARK 20 it stopped here | \n", "ERROR: line 3 `x to 5`, tick 20: the bridge is shut. The state then: " + "ship=1 " * 900, 1)

        def run(cmd, *_):
            Path(cmd[3]).write_text("{}", encoding="utf-8")
            return ran
        (self.tmp / "a.txt").write_text("x to 5", encoding="utf-8")
        work = Path(tempfile.mkdtemp(dir=self.tmp))
        with mock.patch.object(godot_run, "_walker", return_value="a.dll"), mock.patch.object(godot_run, "run", run):
            _, problem = godot_run._walked(self.game, work, self.tmp / "a.txt", work / "out/a.json", self.said.append)
        self.assertTrue(problem.startswith("the walk stopped in line 3 `x to 5`, tick 20: the bridge is shut"), problem[:90])

    def test_each_mark_gets_a_file_of_its_own_in_place_of_the_last_ones(self):
        drawn, folder = self.tmp / "drawn", self.tmp / "walk"
        for place in (drawn, folder):
            place.mkdir()
        for name in ("20.png", "55.png"):
            (drawn / name).write_bytes(name.encode())
        (folder / "07-old.png").write_bytes(b"")
        (folder / "mine.png").write_bytes(b"")
        names = list(godot_run._each_mark(drawn, [(20, "at Bruno"), (20, "\u00fc"), (55, "the lamp: 90%"), (80, "not drawn")], folder))
        self.assertEqual(names, [str(folder / "01-at-bruno.png"), "02-mark.png", "03-the-lamp-90.png"])
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["01-at-bruno.png", "02-mark.png", "03-the-lamp-90.png", "mine.png"])

    def test_the_marks_are_the_moments_and_what_stopped_the_walk_comes_last_with_its_picture(self):
        engine, file = self.tmp / "godot", self.tmp / "pictures/a.png"
        engine.write_text("", encoding="utf-8")

        def walked(game, work, walk, to, report):
            to.parent.mkdir(exist_ok=True)
            to.write_text('{"seed": 1, "ticks": 90, "commands": [[40, 1, "move", 1]]}', encoding="utf-8")
            return [(20, "begun"), (20, "the same"), (90, "it stopped here")], "the walk stopped in line 3"

        def godot(cmd, cwd, timeout, watch, also=None):
            self.given = dict(word[2:].split("=", 1) for word in cmd[cmd.index("--") + 1:])
            watch("tape: seed 1, 90 ticks")
            for path in (self.given["picture"], *(Path(self.given["each"]) / f"{tick}.png" for tick in self.given["ticks"].split(","))):
                Path(path).write_bytes(b"picture")
            return godot_run.Ran(0, "Godot Engine v4.8.stable.mono.official.ab\n", "", 1)
        with mock.patch.object(godot_run, "binary", return_value=engine), mock.patch.object(godot_run, "_walked", walked), \
                mock.patch.object(godot_run, "prepare", lambda godot, game, to, keep, tape: (to / "Assets").mkdir(parents=True)), \
                mock.patch.object(godot_run, "_screen", return_value=[]), mock.patch.object(godot_run, "run", godot):
            problem = godot_run.picture(self.game, file, walk="a.txt", report=self.said.append)
        self.assertEqual((self.given["ticks"], "film" in self.given, "fullest" in self.given), ("20,90", False, False), "the person's page keeps its pictures")
        self.assertEqual(sorted(path.name for path in file.with_suffix("").iterdir()), ["01-begun.png", "02-the-same.png", "03-it-stopped-here.png"])
        self.assertIn("after tick 20, 90", self.said[0])
        self.assertTrue(self.said[1].endswith(f". The recording: {file.resolve().with_suffix('.json')}"), self.said[1])
        self.assertTrue(str(problem).startswith("the walk stopped in line 3"), problem)

    def test_the_mark_film_begins_the_film_of_the_page_and_the_fullest_mark_in_it_is_its_picture(self):
        engine, png = self.tmp / "godot", b"\x89PNG\r\n\x1a\n" + b"x" * 60 + b"IEND\xaeB`\x82"
        engine.write_text("", encoding="utf-8")
        look, film = (self.game / name for name in (godot_run.LOOK, godot_run.FILM))
        self.addCleanup(shutil.rmtree, look.parent, True)
        for marks, stopped, first, ended in (([(20, "at Bruno"), (800, "film"), (1000, "the lamp burns"), (1900, "the end")], None, 800, "20,800,1900"),
                                             ([(20, "at Bruno"), (1700, "Film")], None, 1406, "20"),
                                             ([(20, "at Bruno"), (800, "film"), (900, "it stopped here")], "the walk stopped", None, None),
                                             ([(20, "at Bruno"), (800, "a film")], None, None, None),
                                             ([(20, "at Bruno"), (1000, "film")], None, None, "20")):  # and there was no time left for the film
            def walked(game, work, walk, to, report):
                to.parent.mkdir(exist_ok=True)
                to.write_text('{"seed": 1, "ticks": 2000, "commands": [[40, 1, "move", 1]]}', encoding="utf-8")
                return marks, stopped

            def godot(cmd, cwd, timeout, watch, also=None):
                self.given = dict(word[2:].split("=", 1) for word in cmd[cmd.index("--") + 1:])
                watch("tape: seed 1, 2000 ticks")
                for name in ("picture", "fullest", "film"):
                    if name in self.given and not (name == "film" and self.given["film-ticks"].startswith("1000,")):
                        Path(self.given[name]).write_bytes(png)
                return godot_run.Ran(0, "Godot Engine v4.8.stable.mono.official.ab\n@ fullest 1000\n", "", 1)
            shutil.rmtree(look.parent, True)
            with mock.patch.object(godot_run, "binary", return_value=engine), mock.patch.object(godot_run, "_walked", walked), \
                    mock.patch.object(godot_run, "prepare", lambda godot, game, to, keep, tape: (to / "Assets").mkdir(parents=True)), \
                    mock.patch.object(godot_run, "_screen", return_value=[]), mock.patch.object(godot_run, "run", godot):
                godot_run.picture(self.game, None, walk="a.txt", report=self.said.append)
            with self.subTest(marks):
                self.assertEqual((film.exists(), look.exists(), godot_run.shows_play(look)), (bool(first),) * 3)
                if first:
                    ticks = self.given["film-ticks"].split(",")
                    self.assertEqual((ticks[0], ticks[-1], len(ticks), self.given.get("ended")), (str(first), str(first + 594), 100, ended))

    def test_a_walk_that_came_to_no_mark_says_why_at_once_and_draws_nothing(self):
        why = "the walk stopped in line 2 `z to 5`, tick 1: nobody knows z. The state then: x=1"
        with mock.patch.object(godot_run, "binary", return_value=self.tmp), mock.patch.object(godot_run, "prepare", side_effect=AssertionError("it draws")), \
                mock.patch.object(godot_run, "_walked", return_value=([(1, "it stopped here")], why)):
            with self.assertRaisesRegex(godot_run.Problem, "nobody knows z. No picture was made, for it came to no mark. The state then: x=1$"):
                godot_run.picture(self.game, None, walk="a.txt")

    def test_it_goes_without_what_makes_another_recording(self):
        with mock.patch.object(godot_run, "binary", return_value=self.tmp):
            for more in ({"tape": "a.json"}, {"played": True}, {"ticks": [5]}, {"tuning": "a.json", "variant": "E-0001/a"}):
                with self.assertRaisesRegex(godot_run.Problem, "^--walk makes a recording of its own"):
                    godot_run.picture(self.game, None, walk="a.txt", **more)

    def test_the_recording_lies_in_studio_or_beside_a_picture_outside_and_a_builder_walks_only_in_its_copy(self):
        studio = self.tmp / "studio"
        main, mine = studio / "games/pong", studio / "games/.worktrees/pong-T-0001/games/pong"
        for folder in (main, mine):
            shutil.copytree(self.game, folder, ignore=godot_run.LEFT_OUT)
        (studio / "studio.json").write_text('{"projects": [{"slug": "pong", "path": "games/pong"}]}', encoding="utf-8")
        stop = mock.Mock(side_effect=godot_run.Problem("walked"))
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(studio), "STUDIO_ROLE": "builder", "STUDIO_TICKET": "T-0001"}), \
                mock.patch.object(godot_run, "binary", return_value=self.tmp), mock.patch.object(godot_run, "_walked", stop):
            for game, file, said in ((main, None, "^C12 worktree isolation"), (mine, None, "^walked"), (mine, self.tmp / "b/a.png", "^walked"),
                                     (mine, mine / "tickets/a.png", "^walked")):
                with self.assertRaisesRegex(godot_run.Problem, said):
                    godot_run.picture(game, file, walk="a.txt")
        its = mine.resolve() / ".studio/walk.json"
        self.assertEqual([call.args[3] for call in stop.call_args_list], [its, (self.tmp / "b/a.json").resolve(), its])

    def test_the_recording_of_a_walk_never_takes_the_place_of_one_that_the_tests_hold(self):
        """The builder may write in the copy of its ticket, and not into its tests: also when it walks in a copy that lies elsewhere."""
        studio = self.tmp / "studio 2"
        mine, away = studio / "games/.worktrees/pong-T-0001/games/pong", self.tmp / "away"
        for folder in (mine, away):
            shutil.copytree(self.game, folder, ignore=godot_run.LEFT_OUT)
        (studio / "studio.json").write_text('{"projects": [{"slug": "pong", "path": "games/pong"}]}', encoding="utf-8")
        stop = mock.Mock(side_effect=godot_run.Problem("walked"))
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(studio), "STUDIO_ROLE": "builder", "STUDIO_TICKET": "T-0001"}), \
                mock.patch.object(godot_run, "binary", return_value=self.tmp), mock.patch.object(godot_run, "_walked", stop):
            for file, said in ((mine / "tests/tapes/sample.png", "^walked"), (mine / "game.png", "^walked"), (studio / "a.png", "^walked"),
                               (self.tmp / "c/a.json", "does not end in .png")):
                with self.assertRaisesRegex(godot_run.Problem, said):
                    godot_run.picture(away, file, walk="a.txt")
        self.assertEqual({call.args[3] for call in stop.call_args_list}, {away.resolve() / ".studio/walk.json"})

    def test_the_command_takes_the_word(self):
        with mock.patch.object(godot_run, "picture", return_value=None) as picture:
            self.assertEqual(godot_run.main(["picture", "g", "--walk", "a.txt"]), 0)
        self.assertEqual(picture.call_args.kwargs, {"walk": "a.txt"})


if __name__ == "__main__":
    unittest.main()
