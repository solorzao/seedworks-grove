"""When one comes to each moment of a story, and its picture: tools/reached.py, `comes` and `stills` of tools/godot_run.py, and Walk.Comes of the template.

Controls: C9 (a recording goes the same way every time), C12 (the landing). Principles: P5 (what stands on the page was seen).
Python stdlib only.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio_case  # noqa: E402
import godot_run  # noqa: E402
import reached  # noqa: E402
import story  # noqa: E402
import test_ll_walk  # noqa: E402
from test_a_worktree import Repos  # noqa: E402
from test_b_server import TellBase  # noqa: E402

WEBP = b"RIFF\x0c\0\0\0WEBPVP8 pict"
STORY = """The ball

# The yard

## It begins
Reached: %s

## The paddle goes up
%s

## Nobody can do this
Reached: pong.s1 >= 90

## Not built yet
"""


def moment(name, **more):
    return {"id": story.id_of(name), "name": name, "state": "there", "great": False, "reached": "x = 1", **more}


class WhatStandsOnThePage(studio_case.Base):
    def put(self, text, ticks=None, shots=()):
        (self.game / story.FILE).write_text(text, encoding="utf-8")
        (self.game / reached.FOLDER).mkdir(parents=True, exist_ok=True)
        if ticks is not None:
            (self.game / reached.PLAYED).write_text(json.dumps(ticks), encoding="utf-8")
        for name in shots:
            (self.game / reached.FOLDER / (name + ".webp")).write_bytes(WEBP)

    def test_a_moment_has_its_minute_and_the_time_of_its_picture(self):
        self.put("A\n\n## One\nPiece: T-0001\n\n## Two\nPiece: T-0001\n", {"one": 12240, "two": None}, ["one"])
        one, two = story.seen(self.game)["moments"]
        self.assertEqual((one["minute"], two["minute"], two["shot"]), (3.4, None, ""))
        self.assertRegex(one["shot"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$")

    def test_a_story_that_nobody_has_played_or_whose_file_is_broken_is_there_all_the_same(self):
        for text in (None, "[1]", "{", '{"one": "soon", "two": -4, "three": true}'):
            self.put("A\n\n## One\nPiece: T-0001\n")
            if text:
                (self.game / reached.PLAYED).write_text(text, encoding="utf-8")
            found = story.seen(self.game, [{"id": "T-0001", "stage": "done"}])
            self.assertEqual((found["moments"][0]["minute"], [one for one in found["notices"] if "Nobody has come" in one["says"]]), (None, []), text)

    def test_what_is_in_the_game_and_nobody_came_to_is_noticed_and_what_is_planned_or_was_not_looked_for_is_not(self):
        self.put("A\n\n## One\nPiece: T-0001\n\n## The old poster\nPiece: T-0001\n\n## Later\nPiece: T-0002\n\n## Unclear\nPiece: T-0001\n", {"one": 5, "the-old-poster": None, "later": None})
        found = story.seen(self.game, [{"id": "T-0001", "stage": "done"}, {"id": "T-0002", "stage": "backlog"}])
        self.assertIn({"says": "Nobody has come to \"The old poster\" yet when the studio played it.", "about": ["the-old-poster"]}, found["notices"])
        self.assertEqual(len([one for one in found["notices"] if "Nobody has come" in one["says"]]), 1)

    def test_many_of_them_are_one_sentence(self):
        for count, says in ((2, '"M0" and "M1"'), (4, '"M0", "M1", "M2" and "M3"'), (6, '"M0", "M1", "M2" and 3 more')):
            them = [moment("M%d" % n) for n in range(count)]
            self.assertEqual(reached.notice(them, dict.fromkeys([one["id"] for one in them]))["says"], "Nobody has come to %s yet when the studio played it." % says)


class WhichPicture(studio_case.Base):
    def test_the_recording_that_comes_to_most_tells_of_all_that_it_comes_to(self):
        self.assertEqual(reached._first([{0: 90}, {0: 100, 1: 900, 2: 50}, {3: 7}]), {0: (1, 100), 1: (1, 900), 2: (1, 50), 3: (2, 7)})

    def test_it_is_taken_a_good_second_later_and_never_shows_the_next_moment_the_next_words_or_what_was_not_recorded(self):
        them = [moment(name) for name in "abcd"] + [moment("e", great=True), moment("f")]
        at = reached._when({0: (0, 0), 1: (0, 100), 2: (0, 130), 3: (0, 980), 4: (1, 200), 5: (1, 200)}, them, [1000, 5000], [{2: 175, 1: 900}, {}])
        self.assertEqual(at, {(0, 0): 90, (0, 1): 129, (0, 2): 174, (0, 3): 1000, (1, 4): 380, (1, 5): 290})

    def drawn(self, first, tape=b"one", fails=""):
        """The ids that were drawn anew."""
        asked = []

        def stills(_, wanted):
            for _, files in wanted:
                for file in files.values():
                    asked.append(file.stem)
                    if not fails:
                        file.write_bytes(WEBP)
            return [fails] if fails else []
        with mock.patch.object(godot_run, "stills", stills):
            self.wrong = reached._pictures(self.game, [moment("a"), moment("b")], first, [5000], [{}], ["tape.json"], [tape], lambda _: None)
        return asked

    def test_only_what_would_look_different_is_drawn_anew(self):
        folder = self.game / reached.FOLDER
        folder.mkdir(parents=True)
        (folder / "gone.webp").write_bytes(WEBP)
        both = {0: (0, 100), 1: (0, 900)}
        self.assertEqual(self.drawn(both), ["a", "b"])
        self.assertFalse((folder / "gone.webp").exists(), "no moment of the story is called so any more")
        (self.game / "docs/story.txt").write_text("other words", encoding="utf-8")
        (self.game / "tickets/T-0001.md").write_text("x", encoding="utf-8")
        self.assertEqual(self.drawn(both), [])
        self.assertEqual(self.drawn({0: (0, 100), 1: (0, 901)}), ["b"])
        (self.game / "Assets/Sim/New.cs").write_text("class New { }", encoding="utf-8")
        self.assertEqual(self.drawn(both), ["a", "b"])
        self.assertEqual(self.drawn(both, b"two"), ["a", "b"])

    def test_a_picture_that_cannot_be_made_anew_does_not_stay_as_if_it_showed_the_game_of_now(self):
        (self.game / reached.FOLDER).mkdir(parents=True)
        self.drawn({0: (0, 100)})
        self.assertEqual(self.drawn({0: (0, 100)}, b"two", fails="the recorded game stands still after tick 90"), ["a"])
        self.assertEqual(self.wrong, ["the pictures of the story: the recorded game stands still after tick 90"])
        self.assertEqual(reached.shot(self.game, "a"), "")
        self.assertEqual(self.drawn({0: (0, 100)}, b"two"), ["a"], "the next go tries it again")


class TheStudioDoesItByItself(Repos):
    def test_it_begins_when_the_story_says_when_one_is_there(self):
        (self.game / "docs").mkdir(exist_ok=True)
        for text, begins in (("", False), ("A\n\n## One\n", False), ("A\n\n## One\nReached: x = 1\n", True)):
            if text:
                (self.game / story.FILE).write_text(text, encoding="utf-8")
            with self.subTest(text), mock.patch.object(reached.subprocess, "Popen") as popen, mock.patch.object(reached.os, "setpriority", create=True), mock.patch.dict(reached.os.environ, CLAUDECODE="1"):
                self.assertEqual((reached.begin(self.game), popen.called), (begins, begins))
            if begins:
                self.assertEqual(popen.call_args[0][0][1:], [str(Path(reached.__file__).with_name("story.py")), "play", str(self.game.resolve())])
                self.assertNotIn("CLAUDECODE", popen.call_args[1]["env"], "nobody waits for it, so it needs no clock")

    def test_it_is_the_landing_that_begins_it(self):
        self.built("T-0001")
        with mock.patch.object(reached, "begin", side_effect=OSError) as begin:
            self.yes("land", "T-0001")
        self.assertEqual([call[0][0].resolve() for call in begin.call_args_list], [self.game.resolve()])


class ThePictureOnThePage(TellBase):
    def test_it_is_that_of_a_moment_and_no_other_file(self):
        folder = self.game / reached.FOLDER
        folder.mkdir(parents=True)
        (folder / "the-old-poster.webp").write_bytes(WEBP)
        (self.game / ".studio/look.webp").write_bytes(WEBP)
        status, headers, raw = self.ask("GET", "/api/picture?project=demo&moment=the-old-poster&at=1")
        self.assertEqual((status, headers["Content-Type"], raw), (200, "image/webp", WEBP))
        for name in ("", "other", "../look", "..%2Flook", "the-old-poster.webp", "The-old-poster", "the-old-poster%00"):
            self.assertEqual(self.ask("GET", "/api/picture?project=demo&moment=" + name)[0], 404, name)
        self.assertEqual(self.ask("GET", "/api/picture?project=other&moment=the-old-poster")[0], 404)


@unittest.skipUnless(shutil.which("dotnet"), "no dotnet")
class PlayedByItsRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp()).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.game = cls.tmp / "my game"
        shutil.copytree(godot_run.TEMPLATE, cls.game, ignore=godot_run.LEFT_OUT)

    def setUp(self):
        self.said = []
        shutil.rmtree(self.game / reached.FOLDER, True)
        shutil.rmtree(self.game / reached.WALKS, True)

    def play(self, begins="pong.p1y > 0", up="Reached: pong.p1y < 30000", walks=(), stills=lambda *_: []):
        (self.game / story.FILE).write_text(STORY % (begins, up), encoding="utf-8")
        for name, text in dict(walks).items():
            (self.game / reached.WALKS).mkdir(parents=True, exist_ok=True)
            (self.game / reached.WALKS / name).write_text(text, encoding="utf-8")
        with mock.patch.object(godot_run, "stills", stills):
            self.wrong = reached.play(self.game, self.said.append)
        return reached.played(self.game)

    def test_each_moment_gets_the_tick_at_which_its_words_became_true(self):
        drawn = []
        ticks = self.play(up="Reached: pong.s1 = 77", walks={"up.txt": "wait 5\nmove to pong.p1y 20000\nmark up\nmove 1 until pong.p1y > 30000\nwait 100\n"}, stills=lambda _, wanted: drawn.extend(wanted) or [])
        self.assertEqual(ticks, {"it-begins": 0, "the-paddle-goes-up": None, "nobody-can-do-this": None})
        ticks = self.play(up="Reached: pong.p1y < 30000 and pong.s1 = 0", stills=lambda _, wanted: drawn.extend(wanted) or [], walks={})
        self.assertEqual((ticks["it-begins"], ticks["nobody-can-do-this"], "not-built-yet" in ticks), (0, None, False))
        self.assertGreater(ticks["the-paddle-goes-up"], 5)
        self.assertEqual(self.wrong, [])
        self.assertTrue(any("no `Reached:` yet: Not built yet" in line for line in self.said), self.said)
        self.assertTrue(any(line.startswith("Nobody came to: Nobody can do this") for line in self.said), self.said)
        self.assertIn("the-paddle-goes-up", {file.stem for _, files in drawn for file in files.values()})

    def test_words_that_cannot_be_understood_are_named_with_what_the_state_has_and_count_as_nothing_seen(self):
        for words, why in (("pong.lamp = 1", "the state has no `pong.lamp`"), ("the paddle is up", "is no comparison"), ("pong.p1y = high", "the state has no `high`")):
            ticks = self.play(up="Reached: " + words)
            self.assertEqual((ticks["it-begins"], "the-paddle-goes-up" in ticks), (0, False), words)
            self.assertRegex(self.wrong[0], '^`Reached: %s` of "The paddle goes up" cannot be understood: .*%s' % (words, why))
        self.assertTrue(any(line.startswith("The state has: pong.p1y, ") for line in self.said), self.said)

    def test_a_walk_that_stops_counts_as_far_as_it_came_and_says_where(self):
        with mock.patch.object(godot_run, "_round", side_effect=godot_run.Problem("SimTests/Measure.cs holds no stand-in that could play")):
            ticks = self.play(walks={"up.txt": "wait 5\nmove to pong.p1y 20000\nwait until pong.s1 > 40 within 50\n"})
        self.assertGreater(ticks["the-paddle-goes-up"], 5)
        self.assertTrue(any(one.startswith("tests/walks/up.txt: the walk stopped in line 3") and "The state then" not in one for one in self.wrong), self.wrong)

    def test_a_game_that_nobody_can_play_or_that_does_not_build_says_so_and_what_was_known_stays(self):
        before = self.play()
        with mock.patch.object(godot_run, "_round", side_effect=godot_run.Problem("no")), self.assertRaisesRegex(godot_run.Problem, "nobody could play the game: no"):
            self.play()
        measure, kept = self.game / "SimTests/Measure.cs", (self.game / "SimTests/Measure.cs").read_bytes()
        sample = (self.game / godot_run.SAMPLE).read_bytes()
        try:
            measure.unlink()
            (self.game / godot_run.SAMPLE).unlink()
            with self.assertRaisesRegex(godot_run.Problem, "^nobody can play this game for the studio yet: it has no stand-in .* and no walk"):
                self.play()
        finally:
            measure.write_bytes(kept)
            (self.game / godot_run.SAMPLE).write_bytes(sample)
        self.assertEqual(reached.played(self.game), before)
        self.assertEqual(len(story.seen(self.game)["moments"]), 4)
        world = self.game / "Assets/Sim/World.cs"
        good = world.read_bytes()
        try:
            world.write_bytes(good + b"\nnonsense")
            with self.assertRaisesRegex(godot_run.Problem, "does not build"):
                with mock.patch.object(Path, "is_file", autospec=True, side_effect=lambda path, real=Path.is_file: path.name != "sample.json" and real(path)):
                    self.play()
        finally:
            world.write_bytes(good)

    def test_the_command_says_it_in_a_line_and_ends_with_1(self):
        empty = self.tmp / "empty"
        empty.mkdir(exist_ok=True)
        ran = subprocess.run([sys.executable, str(Path(story.__file__)), "play", str(empty)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((ran.returncode, ran.stderr), (1, "PROBLEM: this game has no story yet (docs/story.txt)\n"))


@unittest.skipUnless(shutil.which("dotnet"), "no dotnet")
class SomebodyTalks(unittest.TestCase):
    def test_it_is_said_when_the_next_words_come_so_that_a_picture_shows_none_half_written(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        game, sim = tmp / "game", tmp / "game/Assets/Sim"
        shutil.copytree(godot_run.TEMPLATE, game, ignore=godot_run.LEFT_OUT)
        (sim / "Yard.cs").write_text(test_ll_walk.RULES, encoding="utf-8")
        (game / "Assets/Talk.txt").write_text("## Hello\nBruno: Good evening.\nFox: Good evening.\n", encoding="utf-8")
        factory = (sim / "GameFactory.cs").read_text(encoding="utf-8")
        (sim / "GameFactory.cs").write_text(re.sub(r"new (?:Pong\.)?PongGame\([^)]*\)", "new Yard()", factory), encoding="utf-8")
        (tmp / "a.txt").write_text("wait 5\nagain\nwait until talk != 0\nmark they talk\nwait 60\nagain\nmark the next words\nwait 400\n", encoding="utf-8")
        marks, problem = godot_run._walked(game, tmp, tmp / "a.txt", tmp / "a.json", lambda _: None)
        self.assertIsNone(problem)
        (first, _), (then, _) = marks
        self.assertEqual(godot_run.comes(game, tmp, [tmp / "a.json"], ["talk != 0", "talk = 7"]), ([{0: first}], [{0: then}], {}))


@unittest.skipUnless(studio_case.GODOT and shutil.which("dotnet"), "no Godot")
class DrawnByGodot(unittest.TestCase):
    def test_a_moment_is_drawn_small_and_light_out_of_the_recording(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        game = tmp / "game"
        shutil.copytree(godot_run.TEMPLATE, game, ignore=godot_run.LEFT_OUT)
        godot_run.setup(game)
        (game / story.FILE).write_text(STORY % ("pong.p1y > 0", "Reached: pong.p1y < 30000"), encoding="utf-8")
        said = []
        self.assertEqual(reached.play(game, said.append), [])
        for name in ("it-begins", "the-paddle-goes-up"):
            raw = (game / reached.FOLDER / (name + ".webp")).read_bytes()
            self.assertLess(len(raw), 60000)
            self.assertTrue(godot_run.whole(game / reached.FOLDER / (name + ".webp")))
            self.assertEqual(int.from_bytes(raw[26:28], "little") & 0x3FFF, 640)
        self.assertRegex(said[-1], "^Pictures: 2 new, 0 as they were")
        self.assertEqual(reached.play(game, said.append), [])
        self.assertRegex(said[-1], "^Pictures: 0 new, 2 as they were")


if __name__ == "__main__":
    unittest.main()
