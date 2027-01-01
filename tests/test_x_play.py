"""A program plays the real game: tools/godot_run.py picture --played, and SimTests -- --play of every game.

Controls: C21 (a tape is what happened), C9 (determinism).
Principles: P5 (evidence).

Two games are built and played for real, without Godot. What the picture does with such a round is in test_godot.py: to it that is a tape.
Python stdlib only.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import godot_run  # noqa: E402

TEMPLATE = godot_run.TEMPLATE
OVER = """        /// <summary>One point is a round, and the next one begins it again. Before the first hit it is the same as at an end.</summary>
        public static bool Over(ISimulation game) { PongGame pong = (PongGame)game; int points = pong.Score1 + pong.Score2; return points + pong.Hits == 0 || points % 2 == 1; }

"""
OLDER = """using System;
using System.Collections.Generic;
using Game.Sim;
using Game.Sim.Pong;

namespace SimTests
{
    public static class Measure
    {
        public static SortedDictionary<string, long> Run(int seed, int ticks, Tuning tuning)
        {
            World world = GameFactory.CreateWorld(seed, tuning);
            PongGame game = (PongGame)world.Sim;
            List<Command> batch = new List<Command>();
            for (int t = 0; t < ticks; t++)
            {
                batch.Clear();
                batch.Add(new Command(1, "move", Math.Sign(game.BallY - game.Paddle1Y)));
                world.Step(batch);
            }
            SortedDictionary<string, long> result = new SortedDictionary<string, long>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, long> kv in game.Counters()) result[kv.Key] = kv.Value;
            result["ticks"] = ticks;
            return result;
        }
    }
}
"""


def ran(code=0, out="", err=""):
    return godot_run.Ran(code, out, err, 1)


class RoundCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game, self.work, self.said = self.tmp / "my game", self.tmp / "work", []
        self.work.mkdir()
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)

    def round(self, seed=None, last=1):
        tape, self.ends, self.begins = godot_run._round(self.game, self.work, seed, last, self.said.append)
        return tape


@unittest.skipUnless(shutil.which("dotnet"), "no dotnet")
class RealRounds(RoundCase):
    def replayed(self, tape):
        """What the game itself says of that recording."""
        ended = subprocess.run(["dotnet", str(self.work / "play/made/bin/SimTests/debug/SimTests.dll"), f"--replay={tape}"], capture_output=True, text=True)
        return dict(line.split("=") for line in ended.stdout.split())

    def test_a_whole_round_and_the_beginning_of_the_next_are_played_and_the_same_seed_is_the_same_round(self):
        measure = self.game / "SimTests/Measure.cs"
        text = measure.read_text(encoding="utf-8")
        self.assertEqual(text.count("        /// <summary>\n        /// Fill the tape"), 1)
        measure.write_text(text.replace("        /// <summary>\n        /// Fill the tape", OVER + "        /// <summary>\n        /// Fill the tape"), encoding="utf-8")
        (self.game / "Assets/tuning.json").write_text('{"ball_start_speed": 1500}', encoding="utf-8")
        tape = self.round()
        self.assertEqual(tape, self.game / ".studio/round.json")
        its = json.loads(tape.read_text(encoding="utf-8"))
        self.assertRegex(self.said[0], rf"^The game's stand-in played, seed {its['seed']}, {its['ticks']} ticks\. At the end: points=[1-9].* The recording: ")
        self.assertNotIn("does not say when a round is over", self.said[0])
        self.assertEqual(its["tuning"], {"ball_start_speed": 1500}, "the values that the game plays with")
        self.assertTrue(600 <= its["ticks"] < 7200, its["ticks"])
        since, until = self.ends[0][0], self.ends[0][-1]
        self.assertTrue(0 < since < until <= its["ticks"], "the page does not show the end of a round as the picture of the game")
        self.assertTrue(1 <= self.begins <= its["ticks"] - 600, "ten seconds of it are the film")
        self.assertEqual(self.replayed(tape)["TICKS"], str(its["ticks"]))
        shutil.rmtree(self.work / "play")
        with mock.patch.object(godot_run, "build_errors", side_effect=AssertionError("it was built again")), \
                mock.patch.object(godot_run, "run", side_effect=self.no_build(godot_run.run)):
            self.round(last=its["ticks"] + 500)
        longer = json.loads(tape.read_text(encoding="utf-8"))
        self.assertEqual(longer["ticks"], its["ticks"] + 500, "a later moment of it can be asked for")
        self.assertEqual([row for row in longer["commands"] if row[0] < its["ticks"]], its["commands"])

    def no_build(self, real):
        def run(cmd, *more, **others):
            self.assertNotIn("build", cmd, "nothing has changed, so nothing is built")
            return real(cmd, *more, **others)
        return run

    def told(self, text, *more):
        """How long the stand-in plays a game whose rounds are over when this says so."""
        measure = self.game / "SimTests/Measure.cs"
        measure.write_text((TEMPLATE / "SimTests/Measure.cs").read_text(encoding="utf-8").replace(
            "return ((PongGame)game).Counters();", "int at = ((PongGame)game).StudioTicks; return new[] { new KeyValuePair<string, long>(\"stars\", at >= 14000 && at < 14500 ? 4 : 0) };").replace("        /// <summary>\n        /// Fill the tape", f"        public static bool Over(ISimulation game) {{ {text} }}\n\n        /// <summary>\n        /// Fill the tape"), encoding="utf-8")
        tape = self.round(1)
        return json.loads(tape.read_text(encoding="utf-8"))["ticks"]

    def test_a_story_of_four_minutes_is_played_to_its_end_also_in_a_game_without_places(self):
        """A round of the Lantern Fox took 3:09, and three minutes were the most: its film ended before the lamp burned."""
        for place in ("Places.cs", "Places.cs.uid", "Journal.cs", "Journal.cs.uid"):  # no game has the second without the first
            (self.game / "Assets/Sim" / place).unlink()
        rules = next(path for path in (self.game / "Assets/Sim").rglob("*.cs") if 'w.Int("pong.p1y"' in path.read_text(encoding="utf-8"))
        text = rules.read_text(encoding="utf-8")
        line = next(line for line in text.splitlines(True) if 'w.Int("pong.p1y"' in line)
        rules.write_text(text.replace(line, '            w.Int("story", StudioTicks < 13800 ? 0 : StudioTicks < 14000 ? 1 : 2);\n            w.Int("stars", System.Math.Min(StudioTicks, 18000) / 900);\n'
                                      '            if (StudioTicks >= 0) return;\n' + line).replace(
            "public void Step(IReadOnlyList<Command> commands, Rng rng)\n        {\n",
            "public int StudioTicks;\n        public void Step(IReadOnlyList<Command> commands, Rng rng)\n        {\n            StudioTicks++;\n"), encoding="utf-8")
        ticks = self.told("return ((PongGame)game).StudioTicks >= 14400;")
        self.assertEqual((ticks, self.ends, self.begins), (14850, [range(14400, 14851)], 13740), "the lamp burns at 13800, the thanks for it come at 14000, and both are in the film")
        self.assertIn("At the end: stars=4. ", self.said[0], "what was counted when it was over: on the island a new round began with nothing, and the sample was shown")
        shutil.rmtree(self.work / "play")
        ticks = self.told("return false;")
        self.assertEqual((ticks, self.ends), (21600, []), "it ends a minute after the last thing that came of it, and that is the twentieth star")
        self.assertIn("No round came to its end. ", self.said[-2])

    def test_the_stand_in_of_an_older_game_plays_too_and_every_command_of_it_is_written_down(self):
        (self.game / "SimTests/Measure.cs").write_text(OLDER, encoding="utf-8")
        for name in ("Program.cs", "EveryGame.cs", "Tests.cs", "ForestTests.cs"):
            (self.game / "SimTests" / name).write_text("this is never built", encoding="utf-8")
        its = json.loads(self.round().read_text(encoding="utf-8"))
        self.assertEqual((its["ticks"], len(its["commands"])), (7200, 7200))
        self.assertIn("The game does not say when a round is over", self.said[0])

    def test_a_game_from_before_people_could_be_answered_or_could_talk_is_played_too(self):
        """Its own Talk stays as it is, and the studio's newest player is built beside it: the fox and the island had no walk and no film for an hour."""
        rules = self.game / "Assets/Sim"
        for path in [path for path in rules.glob("*.cs") if re.search(r"\bTalk\b", re.sub(r"//.*", "", path.read_text(encoding="utf-8"))) or path.name == "Places.cs"]:
            path.unlink()
        for talk in ("namespace Game.Sim { public sealed class Talk { } }", ""):
            with self.subTest(talk=talk):
                (rules / "Talk.cs").write_text(talk, encoding="utf-8")
                self.assertTrue(self.round(900).is_file())
                shutil.rmtree(self.work / "play")


class WhatIsShown(RoundCase):
    """With the program of the game played by a function."""

    def setUp(self):
        super().setUp()
        self.asked, self.counted = [], {}
        self.program = mock.Mock(return_value=Path("SimTests.dll"))
        for name, value in (("_player", self.program), ("run", self.run_it)):
            patch = mock.patch.object(godot_run, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        which = mock.patch.object(shutil, "which", return_value="dotnet")
        which.start()
        self.addCleanup(which.stop)

    def run_it(self, cmd, cwd, timeout):
        given = dict(word[2:].split("=", 1) for word in cmd[2:])
        self.asked.append((int(given["seed"]), given.get("ticks")))
        if given["seed"] in ("6", "7"):
            return ran(None if given["seed"] == "7" else 0)
        if given["seed"] == "9":
            return ran(1, err="ERROR: InvalidOperationException: tick 7: the ball is gone")
        Path(given["play"]).write_text(json.dumps({"seed": int(given["seed"]), "ticks": 900, "commands": [[1, 1, "move", 1]] * (given["seed"] != "8")}), encoding="utf-8")
        return ran(out=f"PLAYED seed={given['seed']} ticks={given.get('ticks', 900)} rounds=1 over=300-451,800- hash=ab"
                       + ("" if self.counted is None else f" stars={self.counted.get(int(given['seed']), 0)} falls=0") + "\n")

    def test_the_first_round_in_which_something_is_counted_is_shown_and_an_old_one_is_not_taken_for_it(self):
        old = self.game / godot_run.ROUND
        old.parent.mkdir(exist_ok=True)
        old.write_text("old", encoding="utf-8")
        self.counted = {2: 4}
        self.assertEqual(json.loads(self.round().read_text(encoding="utf-8"))["seed"], 2)
        self.assertEqual(self.asked, [(1, None), (2, None)])
        self.assertEqual(self.ends, [range(300, 452), range(800, 901)])
        self.assertIn("seed 2, 900 ticks. At the end: stars=4, falls=0. The recording", self.said[0])
        self.asked.clear()
        self.round(last=2000)
        self.assertEqual(self.asked, [(1, None), (2, None), (2, "2000")], "the same round as without --ticks")

    def test_a_game_that_has_just_grown_out_of_its_sketch_counts_nothing_yet_and_its_round_is_shown(self):
        self.counted = None
        self.assertEqual(self.round(), self.game / godot_run.ROUND)
        self.assertIn("seed 1, 900 ticks. At the end: nothing is counted. The recording", self.said[0])

    def test_when_nothing_comes_of_it_the_sample_is_shown_and_it_is_said(self):
        sample = self.game / godot_run.SAMPLE
        for seed, why in ((None, "nothing came of it in three rounds: stars=0 falls=0"), (9, "its stand-in stopped: ERROR: InvalidOperationException: tick 7: the ball is gone"),
                          (8, "its stand-in did nothing"), (7, "its stand-in stopped: it was not done within 60 seconds"),
                          (6, "its stand-in stopped: it ended the program without a word")):
            (self.game / godot_run.ROUND).parent.mkdir(exist_ok=True)
            (self.game / godot_run.ROUND).write_text("old", encoding="utf-8")
            self.assertEqual(self.round(seed), sample)
            self.assertEqual(self.said[-1], f"No round was played, so this is tests/tapes/sample.json: {why}")
            self.assertFalse((self.game / godot_run.ROUND).exists(), "nobody takes the old one for this")
        self.assertEqual(self.round(3), self.game / godot_run.ROUND, "a round that was asked for by its seed is shown as it is")
        sample.unlink()
        with self.assertRaisesRegex(godot_run.Problem, "^no round was played: nothing came of it .* There is no tests/tapes/sample.json either$"):
            self.round()

    def test_a_game_without_a_stand_in_shows_the_sample(self):
        mock.patch.stopall()
        (self.game / "SimTests/Measure.cs").write_text("class Measure { }", encoding="utf-8")
        self.assertEqual(self.round(), self.game / godot_run.SAMPLE)
        self.assertIn("SimTests/Measure.cs holds no stand-in that could play", self.said[0])


class TheCommand(RoundCase):
    def picture(self, **more):
        with mock.patch.object(godot_run, "binary", return_value=self.tmp), mock.patch.object(godot_run, "_Recorded", side_effect=lambda path, report: self.fail(str(path))), \
                mock.patch.object(godot_run, "_round", side_effect=lambda game, work, seed, last, report: (_ for _ in ()).throw(godot_run.Problem(f"seed {seed}, last {last}"))):
            godot_run.picture(self.game, None, **more)

    def test_the_latest_moment_and_the_seed_reach_the_stand_in(self):
        for more, said in (({}, "seed None, last 1"), ({"seed": 4, "ticks": [90, 2000, 30]}, "seed 4, last 2000")):
            with self.assertRaisesRegex(godot_run.Problem, f"^{said}$"):
                self.picture(played=True, **more)

    def test_what_does_not_go_together_is_refused(self):
        for more in ({"played": True, "tape": "a.json"}, {"played": True, "tuning": "a.json", "variant": "E-0001/a"}, {"seed": 3}):
            with self.assertRaisesRegex(godot_run.Problem, "^--played makes a recording of its own"):
                self.picture(**more)
        (self.game / "Assets/Sim/Sketch.cs").write_text("", encoding="utf-8")
        with self.assertRaisesRegex(godot_run.Problem, "^this is a quick sketch. `python tools/sketch.py try`"):
            self.picture(played=True)

    def test_a_builder_lets_only_the_copy_of_its_ticket_be_played(self):
        studio = self.tmp / "studio"
        main, mine = studio / "games/pong", studio / "games/.worktrees/pong-T-0001/games/pong"
        for folder in (main, mine):
            shutil.copytree(self.game, folder)
        (studio / "studio.json").write_text('{"projects": [{"slug": "pong", "path": "games/pong"}]}', encoding="utf-8")
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(studio), "STUDIO_ROLE": "builder", "STUDIO_TICKET": "T-0001"}):
            for self.game, said in ((main, "^C12 worktree isolation"), (mine, "^seed None")):
                with self.assertRaisesRegex(godot_run.Problem, said):
                    self.picture(played=True)

    def test_the_command_takes_both_words(self):
        with mock.patch.object(godot_run, "picture", return_value=None) as picture:
            self.assertEqual(godot_run.main(["picture", "g", "--played", "--seed", "2"]), 0)
        self.assertEqual(picture.call_args.args, ("g", None, None, None, None, None, godot_run._say, True, 2))


if __name__ == "__main__":
    unittest.main()
