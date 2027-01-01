"""What a game is made of (tools/models.py), and its pictures.

Everything but the last class runs without Godot: there a pretended Godot says what tools/godot_models.cs would say.
"""
import contextlib
import io
import json
import re
import shutil
import unittest
from pathlib import Path
from unittest import mock

from studio_case import GODOT, REPO, Base

import godot_run
import models
import records

TEMPLATE = REPO / "templates" / "godot-game"
HANNE = {"id": "hanne", "name": "Hanne", "kind": "people", "from": "Assets/Game/HarbourView.cs:321", "count": 1, "size": "",
         "turn": None, "poses": None, "sound": None, "print": ""}
HOP = {**HANNE, "id": "sound-hop", "name": "Hop", "kind": "sounds", "from": "Hop"}
TURN = {"steps": 24, "across": 6, "wide": 480, "high": 480}


class Case(Base):
    def setUp(self):
        super().setUp()
        self.game = self.root / "games" / "owl"
        for name in ("Assets/Game/Art.cs", "Assets/Game/Kit/Folk.cs", "Assets/Sim/World.cs", "Assets/Game/Boot.cs"):
            (self.game / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(TEMPLATE / name, self.game / name)
        (self.game / "Game.csproj").write_text("<Project />", encoding="utf-8")
        (self.game / "project.godot").write_text("", encoding="utf-8")
        self.folder = self.game / models.MODELS

    def made(self, *there, ids=None, missing=(), draw=True, at_once=99, ended_after=99):
        """Let a pretended Godot make these, and remember which prints it was told. In one go it has the time for `at_once` new ones, and somebody
        ends it after `ended_after`."""
        self.goes = 0

        def run(cmd, cwd, limit, listen, also=None):
            told = {word.split("=")[0]: word.partition("=")[2] for word in cmd if word.startswith("--")}
            self.had, self.only, self.goes, new = json.loads(Path(told["--had"]).read_text(encoding="utf-8")), told.get("--only"), self.goes + 1, 0
            self.assertLess(int(told["--seconds"]), limit)
            listen("@ list " + json.dumps([{**one, "turn": None, "sound": None, "print": ""} for one in there]))
            for one in there if "--list" not in cmd else ():
                if self.only and one["id"] not in self.only.split(","):
                    continue
                if new == ended_after:
                    raise KeyboardInterrupt
                if new == at_once:
                    break
                if one["id"] in missing:
                    listen("@ amiss %s nothing of it can be seen" % one["id"])
                    continue
                if self.had.get(one["id"]) == one["print"]:
                    listen("@ model " + json.dumps({**one, "turn": None, "sound": None}))
                    continue
                name = "turn.webp" if one["turn"] else "sound.wav"
                new += 1
                (Path(told["--out"]) / one["id"]).mkdir(parents=True)
                (Path(told["--out"]) / one["id"] / name).write_text(one["print"], encoding="utf-8")
                listen("@ model " + json.dumps(one))
            return godot_run.Ran(0, "", "")
        said = []
        with mock.patch.multiple(godot_run, run=run, _godot=lambda: "godot", _screen=lambda: [], prepare=lambda *a, **k: None, verdict=lambda *a: None), \
                mock.patch.object(models, "_recording", lambda *a: None):
            self.answer = models.make(self.game, ids, draw=draw, report=said.append)
        return said

    def one(self, key):
        return next(one for one in models.read(self.game)["models"] if one["id"] == key)


class ModelsTests(Case):
    def test_each_lies_there_with_its_pictures_and_the_line_that_makes_it(self):
        self.made({**HANNE, "turn": TURN, "print": "a", "size": "1.5 m tall"}, {**HOP, "sound": {"seconds": 1.2}, "print": "b"})
        self.assertEqual((self.folder / "hanne/turn.webp").read_text(encoding="utf-8"), "a")
        self.assertEqual((self.folder / "sound-hop/sound.wav").read_text(encoding="utf-8"), "b")
        self.assertEqual((self.one("hanne")["turn"], self.one("hanne")["from"], self.one("sound-hop")["sound"]), (TURN, HANNE["from"], {"seconds": 1.2}))
        self.assertTrue(models.up_to_date(self.game))
        self.assertRegex(models.read(self.game)["made"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_two_of_the_same_name_are_told_apart(self):
        bell = {**HANNE, "id": "bell", "name": "Bell", "kind": "drawings", "turn": TURN, "print": "a"}
        said = self.made(bell, {**bell, "id": "bell-2"}, {**bell, "id": "tune-bell", "kind": "music"}, {**bell, "id": "bell-3"})
        self.assertEqual([one["name"] for one in models.read(self.game)["models"]], ["Bell", "Bell 2", "Bell", "Bell 3"])
        self.assertIn("Bell 2 (bell-2)", said)

    def test_what_is_as_it_was_keeps_its_pictures(self):
        self.made({**HANNE, "turn": TURN, "print": "a", "size": "1.5 m tall"})
        (self.game / "Assets/Game/Boot.cs").write_text("// another game", encoding="utf-8")
        self.assertFalse(models.up_to_date(self.game))
        self.made({**HANNE, "turn": TURN, "print": "a", "size": "1.5 m tall"})
        self.assertEqual(self.had, {"hanne": "a"})
        self.assertEqual(self.one("hanne")["turn"], TURN)
        self.assertTrue(models.up_to_date(self.game))

    def test_a_picture_that_is_gone_is_made_again(self):
        self.made({**HANNE, "turn": TURN, "print": "a"})
        (self.folder / "hanne/turn.webp").unlink()
        self.made({**HANNE, "turn": TURN, "print": "a"})
        self.assertEqual(self.had, {})
        self.assertTrue((self.folder / "hanne/turn.webp").is_file())

    def test_what_could_not_be_made_is_said_and_has_no_picture(self):
        said = self.made({**HANNE, "turn": TURN, "print": "a"}, missing=("hanne",))
        self.assertIn("No picture of hanne: nothing of it can be seen", said)
        self.assertIsNone(self.one("hanne")["turn"])
        self.assertFalse(models.up_to_date(self.game))

    def test_what_the_game_no_longer_has_goes_and_a_version_of_it_stays(self):
        self.made({**HANNE, "turn": TURN, "print": "a"}, {**HANNE, "id": "jory", "turn": TURN, "print": "b"}, {**HANNE, "id": "cat", "turn": TURN, "print": "c"})
        (self.folder / "jory/1a").mkdir()
        self.made({**HANNE, "turn": TURN, "print": "a"})
        self.assertEqual(sorted(path.name for path in self.folder.iterdir() if path.is_dir()), ["hanne", "jory"])

    def test_the_tests_of_a_game_change_no_picture_and_its_view_does(self):
        before = models.print_of(self.game)
        (self.game / "Assets/Tests").mkdir()
        (self.game / "Assets/Tests/BootTest.cs").write_text("//", encoding="utf-8")
        self.assertEqual(models.print_of(self.game), before)
        (self.game / "Assets/Game/OwlView.cs").write_text("//", encoding="utf-8")
        self.assertNotEqual(models.print_of(self.game), before)

    def test_nothing_of_the_game_itself_is_changed(self):
        before = {path: path.read_bytes() for path in self.game.rglob("*") if path.is_file()}
        self.made({**HANNE, "turn": TURN, "print": "a"})
        after = {path: path.read_bytes() for path in self.game.rglob("*") if path.is_file() and ".studio" not in path.parts}
        self.assertEqual(after, before)

    def test_a_second_one_at_the_same_time_is_told_so(self):
        self.folder.mkdir(parents=True)
        self.assertFalse(models.being_made(self.game))
        with records.locked(self.folder / "models.json"):
            self.assertTrue(models.being_made(self.game))

    def test_what_a_go_had_no_time_for_follows_by_itself(self):
        three = [{**HANNE, "id": name, "turn": TURN, "print": name} for name in ("hanne", "jory", "cat")]
        said = self.made(*three, at_once=1)
        self.assertEqual((self.goes, self.had), (3, {"hanne": "hanne", "jory": "jory"}))
        self.assertTrue(said[1].startswith("1 of 3 are there, and the others follow."), said)
        self.assertFalse([line for line in said if "did not end" in line or "PROBLEM" in line])
        self.assertTrue(all((self.folder / one["id"] / "turn.webp").is_file() for one in three) and models.up_to_date(self.game))

    def test_only_what_was_asked_for_follows_too(self):
        three = [{**HANNE, "id": name, "turn": TURN, "print": name} for name in ("hanne", "jory", "cat")]
        self.made(*three, ids=["jory", "cat"], at_once=1)
        self.assertEqual((self.goes, self.only, self.one("hanne")["turn"], self.one("cat")["turn"]), (2, "cat", None, TURN))

    def test_a_go_that_makes_nothing_new_is_the_last_one(self):
        said = self.made({**HANNE, "turn": TURN, "print": "a"}, at_once=0)
        self.assertEqual(self.goes, 1)
        self.assertTrue([line for line in said if line.startswith("PROBLEM: 1 of 1 have no picture yet")], said)

    def test_whoever_ends_it_on_its_way_loses_nothing_and_nothing_old_passes_for_new(self):
        was = [{**HANNE, "id": name, "turn": TURN, "print": name} for name in ("hanne", "jory")]
        self.made(*was)
        (self.game / "Assets/Game/Boot.cs").write_text("// another game", encoding="utf-8")
        now = [{**one, "print": one["id"] + " now"} for one in was]
        with self.assertRaises(KeyboardInterrupt):
            self.made(*now, ended_after=1)
        self.assertEqual([(self.folder / one["id"] / "turn.webp").read_text(encoding="utf-8") for one in was], ["hanne now", "jory"])
        self.assertEqual(self.one("jory")["turn"], TURN)  # it can still be looked at
        self.assertFalse(models.up_to_date(self.game))
        self.made(*now)
        self.assertEqual(self.had, {"hanne": "hanne now", "jory": "jory"})
        self.assertTrue(models.up_to_date(self.game))

    def test_a_list_of_a_changed_game_does_not_make_its_old_pictures_new(self):
        self.made({**HANNE, "turn": TURN, "print": "a"})
        (self.game / "Assets/Game/Boot.cs").write_text("// another game", encoding="utf-8")
        self.made({**HANNE, "turn": TURN, "print": "b"}, draw=False)
        self.assertEqual(self.one("hanne")["turn"], TURN)
        self.assertFalse(models.up_to_date(self.game))

    def test_a_game_of_which_nothing_is_found_is_told_why_in_one_sentence(self):
        said = self.made()
        self.assertEqual((models.read(self.game)["models"], models.read(self.game)["why"]), ([], models.WHY[0]))
        self.assertIn("plain shapes", models.told(models.read(self.game))[0])
        self.assertIn(models.WHY[0], said)
        (self.game / "Assets/Art").mkdir()
        (self.game / "Assets/Art/owl.svg").write_text("<svg />", encoding="utf-8")
        self.made()  # of this one it would not be true that it has no drawings
        self.assertEqual(models.read(self.game)["why"], models.WHY[1])
        self.assertFalse([why for why in models.WHY if why.count(".") != 1 or len(why) > 150])

    def test_the_list_is_read_without_godot_while_it_is_true(self):
        self.made({**HANNE, "turn": TURN, "print": "a", "count": 3, "size": "1.5 m tall"})
        out = io.StringIO()
        with mock.patch.object(models, "make", side_effect=AssertionError), contextlib.redirect_stdout(out):
            self.assertEqual(models.main(["list", str(self.game)]), 0)
        self.assertRegex(out.getvalue(), r"People\n  hanne +Hanne x 3, 1\.5 m tall   Assets/Game/HarbourView\.cs:321")

    def test_a_name_that_is_not_there_is_refused(self):
        with mock.patch.object(models, "make", lambda game, ids: {"models": [HANNE]}), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(models.main(["show", str(self.game), "otto"]), 1)
        self.assertIn("there is no otto in this game", err.getvalue())


class TheCopyTests(Case):
    def test_art_says_what_it_draws_in_the_copy(self):
        models._laid(self.game)
        text = (self.game / "Assets/Game/Art.cs").read_text(encoding="utf-8")
        self.assertRegex(text, r"public void Draw\(string name, [^)]*\)\s*\{ StudioModels\.Drew\(name, at, turn, stretch, tint\);")
        self.assertEqual(text.count("StudioModels"), 1)
        self.assertEqual(len(text.splitlines()), len((TEMPLATE / "Assets/Game/Art.cs").read_text(encoding="utf-8").splitlines()))
        self.assertTrue((self.game / models.IN_COPY).is_file())

    def test_an_art_of_another_shape_stays_as_it_is(self):
        other = "class Art { public void Draw(string name) { } }"
        (self.game / "Assets/Game/Art.cs").write_text(other, encoding="utf-8")
        models._laid(self.game)
        self.assertEqual((self.game / "Assets/Game/Art.cs").read_text(encoding="utf-8"), other)

    def test_the_kit_is_asked_by_name_so_that_an_older_game_builds(self):
        """A word of the kit in the C# file would be an error in a game that has no such word."""
        text = re.sub(r'"(?:[^"\\]|\\.)*"|//[^\n]*', "", models.SCRIPT.read_text(encoding="utf-8"))
        for word in ("Figure", "Animal", "Walker", "Space", "Talk", "Waves", "Ear", "Tune", "Art"):
            self.assertNotRegex(text, r"(?<![\w.])%s(?:\.\w|<|\s+\w+\s*[;=,)])" % word)


VIEW = """// A yard with somebody in it.
using Game.Sim.Pong;
using Godot;
namespace Game.Runtime
{
    public sealed partial class PongView : Stage
    {
        private Space _space;
        private Figure _hanne;
        private Node3D _barrel;
        private static readonly float[] Point = Waves.Chime(659f);
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space);
            _hanne = _space.Figure(Build.Stout, 8, coat: new Color("d2dcd4"));
            for (int i = 0; i < 3; i++) _space.Tree(new Vector3(2f * i, 0f, -4f), Trees.Fir, 5);
            Tower();
        }
        private void Tower()
        {
            _space.Drum(1f, 1.2f, 2f, new Color("fff6e0"), new Vector3(5f, 1f, 0f));
            _space.Drum(0.8f, 1f, 2f, new Color("b8432f"), new Vector3(5f, 3f, 0f));
        }
        protected override void Live()
        {
            if (_barrel == null && Tick > 300) { _barrel = _space.Drum(0.3f, 0.3f, 0.8f, new Color("7a5638"), new Vector3(-2f, 0.4f, 0f)); }
            _hanne.Go(Vector3.Zero);
            if (Tick == 60) Sounds.Play(Point);
        }
        protected override void Paint() { Art.Draw("ball", new Vector2(480f, 270f), Tick * 0.1f, new Vector2(6f, 6f)); }
        protected override void Write() { }
    }
}
"""


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "there is no Godot here, or dotnet is not installed")
class GodotTests(Base):
    """The real one, with the template and a yard in the place of its view."""

    def test_what_stands_there_is_found_by_its_line_and_turned(self):
        game = self.root / "games" / "yard"
        godot_run.copy(TEMPLATE, game)
        (game / "Assets/Game/PongView.cs").write_text(VIEW, encoding="utf-8")
        said = models.make(game, report=lambda line: None)
        there = {one["id"]: one for one in said["models"]}
        self.assertEqual((there["hanne"]["name"], there["hanne"]["kind"], there["hanne"]["count"]), ("Hanne", "people", 1))
        self.assertEqual(there["hanne"]["from"], "Assets/Game/PongView.cs:15")
        self.assertEqual(said["models"][0]["id"], "hanne")  # whoever has a name comes first
        self.assertEqual((there["tree"]["count"], there["tower"]["kind"], there["tower"]["count"]), (3, "buildings", 1))
        self.assertIn("barrel", there)  # it came only after five seconds
        self.assertEqual(there["hanne"]["poses"]["names"][:4], ["stands", "walks", "sits", "glad"])
        for key in ("hanne", "tree", "tower", "barrel"):
            self.assertEqual(there[key]["turn"], TURN)
            self.assertEqual((game / models.MODELS / key / "turn.webp").read_bytes()[8:12], b"WEBP")
        self.assertGreater(there["sound-point"]["sound"]["seconds"], 0)
        self.assertEqual((game / models.MODELS / "sound-point/sound.wav").read_bytes()[:4], b"RIFF")
        self.assertEqual(there["ball"]["kind"], "drawings")
        before = (game / models.MODELS / "hanne/turn.webp").stat().st_mtime_ns
        (game / "Assets/Game/PongView.cs").write_text(VIEW.replace('"7a5638"', '"2d6a4f"'), encoding="utf-8")
        models.make(game, report=lambda line: None)
        self.assertEqual((game / models.MODELS / "hanne/turn.webp").stat().st_mtime_ns, before)  # only the barrel has another colour


if __name__ == "__main__":
    unittest.main()
