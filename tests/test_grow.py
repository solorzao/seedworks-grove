"""Tests for the real game that grows out of its sketch (tools/grow.py; C12, C5), and for the switch at each place of the rules (tools/breaks.py)."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_a_worktree import Repos, write  # noqa: E402
import breaks  # noqa: E402
import experiment  # noqa: E402
import godot_run  # noqa: E402
import grow  # noqa: E402
import older  # noqa: E402
import records  # noqa: E402
import studio_view  # noqa: E402
import whats_next  # noqa: E402
import worktree  # noqa: E402

TICKET = "---\nid: %s\ntitle: A hop\nstage: %s\nkind: %s\n---\n# A hop\n\n## Acceptance criteria\n- [ ] it hops (sim-test)\n\n## Out of scope\n- the rest\n\n" \
    "## Evidence\n<!-- Filled at handoff. -->\n"

TALK = "## The owl wakes\n(not in the game yet)\nOwl: Who is there?\n"


class NameTests(unittest.TestCase):
    def test_a_type_within_another_one_or_in_a_text_is_no_type_of_the_file(self):
        self.assertEqual({"A", "B"}, grow.types('namespace X\n{\n  // class C\n  class A { class D { } string s = "}class E "; }\n  enum B { }\n}\n'))
        self.assertEqual({"A", "B"}, grow.types("namespace X;\nclass A { class D { } }\nrecord struct B(int Of);\n"))

    def test_what_a_type_of_the_studio_calls_so_keeps_its_name(self):
        self.assertEqual('Words.Talk(g.OwlTalk); x = OwlTalk.On ? "Talk" : $"{g.OwlTalk} Talk"; // Talk',
                         grow._named('Words.Talk(g.Talk); x = Talk.On ? "Talk" : $"{g.Talk} Talk"; // Talk', {"Talk": "OwlTalk"}, {"Words", "Talk"}))

    def test_the_game_is_called_by_a_good_word_out_of_its_short_name(self):
        for slug, name in (("owl-and-fireflies", "Owl"), ("lantern-fox", "LanternFox"), ("the-keepers-island", "KeepersIsland"), ("frog", "Frog"),
                           ("2048", "The2048"), ("the", "The"), ("a-walk-in-the-snow", "Walk")):
            self.assertEqual(name, grow.called(slug))


class Grown(Repos):
    """A studio with the real templates, the game `pong` that is still the template's own, and its sketch T-0003, which is done."""

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "templates", self.root / "templates", dirs_exist_ok=True, ignore=godot_run.LEFT_OUT)
        shutil.rmtree(self.game)
        shutil.copytree(REPO / "templates/godot-game", self.game, ignore=godot_run.LEFT_OUT)
        write(self.game, {"game.json": json.dumps({"slug": "pong", "title": "The Owl", "engine": "godot"}), "docs/spec.md": "# The rules\n",
                          **{"tickets/%s.md" % tid: TICKET % (tid, "ready", kind) for tid, kind in (("T-0001", "code"), ("T-0002", "code"), ("T-0003", "sketch"))}})
        self.keep()
        self.yes("create", "T-0003")
        self.sketch = self.copy_of("T-0003")
        rules = (self.sketch / grow.RULES).read_text(encoding="utf-8")
        self.assertIn('"reach", 46,', rules)
        write(self.sketch, {grow.RULES: rules.replace('"reach", 46,', '"reach", 97,'), "Assets/Art/owl.svg": "<svg/>\n", "Assets/ASSUMED.txt": "It is night.\n",
                            "Assets/Talk.txt": TALK, "Assets/Game/SketchTable.cs": "namespace Game.Runtime { public static class SketchTable { } }\n"})
        (self.sketch / "Assets/Art/dot.svg").unlink()
        self.stage("T-0003", "building")
        self.yes("save", "T-0003", "-m", "a sketch to play", role="builder")
        self.stage("T-0003", "done")
        tried = mock.patch.object(grow, "record", return_value=[])
        self.record = tried.start()
        self.addCleanup(tried.stop)

    def keep(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "As it is")

    def stage(self, tid, to):
        path = self.game / "tickets" / (tid + ".md")
        write(self.game, {"tickets/%s.md" % tid: re.sub(r"(?m)^stage: .*", "stage: " + to, path.read_text(encoding="utf-8"))})
        self.keep()

    def read(self, name, tid="T-0001"):
        return (self.copy_of(tid) / name).read_text(encoding="utf-8")


    def tried(self, **numbers):
        """The person keeps these numbers in the window of the sketch: speed=(5200, 7000)."""
        write(self.sketch, {".studio/tried.json": json.dumps({"utc": "2027-01-01T08:00:00Z", "numbers": [
            {"name": name, "was": was, "now": now, "words": "How it feels"} for name, (was, now) in numbers.items()]})})


class LaidTests(Grown):
    def test_the_first_ticket_begins_with_the_game_as_its_sketch_was_under_its_own_names(self):
        said = self.yes("create", "T-0001")
        self.assertIn("The game as its sketch T-0003 was is laid into it", said)
        copy = self.copy_of("T-0001")
        self.assertIn('"reach", 97,', self.read("Assets/Sim/PongGame.cs"))
        self.assertIn("class PongTable", self.read("Assets/Game/PongTable.cs"))
        self.assertIn("new PongView()", self.read("Assets/Game/Boot.cs"))
        self.assertIn("return new PongGame(tuning);", self.read(grow.FACTORY))
        self.assertIn("return PongGame.Numbers;", self.read(grow.FACTORY))
        for name in ("Assets/Art/owl.svg", "Assets/Talk.txt", "SimTests/StandIn.cs", "SimTests/Measure.cs"):
            self.assertTrue((copy / name).is_file(), name)
        for name in ("Assets/Sim/Pong", "Assets/Art/ball.svg", "Assets/Art/dot.svg", "Assets/ASSUMED.txt", grow.RULES, grow.STAND_IN):
            self.assertFalse((copy / name).exists(), name)
        code = {path.name: re.sub(r"//.*", "", path.read_text(encoding="utf-8")) for path in copy.rglob("*.cs")
                if path.name not in ("EveryGame.cs", "Best.cs")}  # Best.cs asks whether it is in a sketch
        self.assertEqual([], [name for name, text in code.items() if re.search(r"\bSketch\w*\b|Game\.Sim\.Pong|when Pong goes", text)])
        self.assertNotIn('"move"', code["InputSource.cs"])

    def test_it_is_saved_by_the_studio_and_the_ticket_says_what_is_there_and_what_is_not_as_it_should_be(self):
        self.record.return_value = ["red: a round has no end"]
        self.assertIn("what was not as it should be", self.yes("create", "T-0001"))
        copy = self.copy_of("T-0001")
        self.assertEqual("", self.git("status", "--porcelain", at=copy))
        self.assertIn("in the `Numbers` of its rules.\n", self.read("tickets/T-0001.md"))
        self.assertIn("The game as its sketch was\n\nStudio-Ticket: T-0001\nStudio-Role: system", self.git("log", "-1", "--format=%B", at=copy))
        evidence = records.section_text(self.read("tickets/T-0001.md"), "Evidence")
        for words in ("grows out of the sketch T-0003", "`Assets/Sim/PongGame.cs`", "At the beginning red: a round has no end"):
            self.assertIn(words, evidence)
        self.stage("T-0001", "building")
        write(copy, {"Assets/Sim/PongGame.cs": self.read("Assets/Sim/PongGame.cs") + "// faster\n"})
        self.assertIn("1 file:", self.yes("save", "T-0001", "-m", "faster", role="builder"))

    def test_it_begins_with_the_numbers_that_the_person_has_found_while_they_played_the_sketch(self):
        self.tried(speed=(5200, 7000), lives=(3, 5))
        self.yes("create", "T-0001")
        rules = self.read("Assets/Sim/PongGame.cs")
        self.assertIn('new Number("speed", 7000, 1500, 12000,', rules)
        self.assertIn('"reach", 97,', rules)
        evidence = records.section_text(self.read("tickets/T-0001.md"), "Evidence")
        self.assertIn("found while they played the sketch: speed 7000 (it was 5200)", evidence)
        self.assertIn("the rules do not have them yet: lives 5 (it was 3)", evidence, "a number that stands otherwise in the rules is not lost")

    def test_a_number_that_a_comment_names_too_is_the_one_in_the_rules(self):
        rules = b'// new Number("speed", 5200, 1, 2, "x")\nnew Number("speed", 5200, 1500, 12000, "How fast"), new Number("half", 60 * 5, 1, 900, "How long")'
        one = [{"name": "speed", "was": 5200, "now": 7000}, {"name": "half", "was": 60, "now": 70}]
        self.assertEqual((rules.replace(b"5200, 1500", b"7000, 1500"), ["half"]), grow.begun_with(rules, one))

    def test_a_place_that_is_called_as_the_game_keeps_its_rules_and_its_view(self):
        self.stage("T-0003", "building")
        write(self.sketch, {"Assets/Sim/PongGame.cs": "namespace Game.Sim { public sealed class PongGame { } }\n",
                            "Assets/Game/PongView.cs": "namespace Game.Runtime { public sealed class PongView { PongGame Of; } }\n"})
        self.yes("save", "T-0003", "-m", "a place", role="builder")
        self.stage("T-0003", "done")
        self.yes("create", "T-0001")
        self.assertIn('"reach", 97,', self.read("Assets/Sim/PongGame.cs"))
        self.assertIn("class PongView : Stage", self.read("Assets/Game/PongView.cs"))
        self.assertIn("class PongPongView { PongPongGame Of; }", self.read("Assets/Game/PongPongView.cs"))
        self.assertIn("class PongPongGame", self.read("Assets/Sim/PongPongGame.cs"))

    def test_two_files_of_the_sketch_never_get_the_same_name(self):
        """The studio has a Meadow.cs by now. That of the sketch and its SketchMeadow.cs were both called PongMeadow.cs, and the first was gone."""
        write(self.game, {"Assets/Sim/Meadow.cs": "namespace Game.Sim { public sealed class Meadow { } }\n"})
        self.stage("T-0003", "building")
        write(self.sketch, {"Assets/Sim/Meadow.cs": "namespace Game.Sim { public enum Meadow { Green } }\n",
                            "Assets/Sim/SketchMeadow.cs": "namespace Game.Sim { public sealed class SketchMeadow { Meadow Of; } }\n"})
        self.yes("save", "T-0003", "-m", "two meadows", role="builder")
        self.stage("T-0003", "done")
        self.yes("create", "T-0001")
        self.assertIn("class PongMeadow { PongOwnMeadow Of; }", self.read("Assets/Sim/PongMeadow.cs"))
        self.assertIn("enum PongOwnMeadow { Green }", self.read("Assets/Sim/PongPongMeadow.cs"))
        self.assertIn("class Meadow ", self.read("Assets/Sim/Meadow.cs"))

    def test_a_copy_that_was_cut_off_between_two_steps_still_gets_the_sketch(self):
        """The other step is what a game that began earlier gets. Its save alone looked like work to go on from, and the game stayed Pong."""
        place = worktree.find_place(self.game)
        copy = worktree.copy_for(place, "T-0001")
        with mock.patch.object(worktree, "_drop"), self.assertRaises(KeyboardInterrupt):
            worktree._make(place, copy, worktree.commit_of(place.top, "HEAD"), "its branch stays", False, [(mock.Mock(side_effect=KeyboardInterrupt), "the next step")])
        write(self.copy_of("T-0001"), {"Assets/Given.txt": "every new game has it\n"})
        self.git("add", "-A", at=copy.folder)
        self.git("commit", "-q", "-m", "What every new game has\n\nStudio-Ticket: T-0001\nStudio-Role: system", at=copy.folder)
        self.assertTrue(worktree.being_made(place, copy).exists())
        self.assertIn("is laid into it", self.yes("create", "T-0001"))
        self.assertTrue((self.copy_of("T-0001") / "Assets/Sim/PongGame.cs").is_file())

    def test_the_sketch_of_an_older_studio_has_no_numbers_and_the_game_says_so(self):
        factory = (self.sketch / grow.FACTORY).read_text(encoding="utf-8")
        for new, old in (("return new Sketch(tuning);", "return new Sketch();"), ("return Sketch.Numbers;", "return new KeyValuePair<string, int>[0];")):
            self.assertIn(new, factory)
            factory = factory.replace(new, old)
        self.stage("T-0003", "building")
        write(self.sketch, {grow.FACTORY: factory, grow.RULES: "namespace Game.Sim { public sealed class Sketch { } }\n"})
        self.yes("save", "T-0003", "-m", "as it was", role="builder")
        self.stage("T-0003", "done")
        self.yes("create", "T-0001")
        self.assertIn("unknown value", self.read(grow.FACTORY))
        self.assertIn("return new PongGame();", self.read(grow.FACTORY))
        self.assertIn("first its numbers, a list as in", records.section_text(self.read("tickets/T-0001.md"), "Evidence"))

    def test_only_the_first_piece_of_a_game_that_is_still_the_templates_gets_it(self):
        self.yes("create", "T-0001")
        self.stage("T-0001", "building")
        self.assertNotIn("sketch", self.yes("create", "T-0002"))
        self.assertTrue((self.copy_of("T-0002") / "Assets/Sim/Pong/PongGame.cs").is_file())

    def test_without_a_sketch_that_can_be_played_all_is_as_ever(self):
        self.stage("T-0003", "blocked")
        self.assertNotIn("sketch", self.yes("create", "T-0001"))
        self.assertTrue((self.copy_of("T-0001") / "Assets/Sim/Pong/PongGame.cs").is_file())

    def test_a_sketch_of_an_older_studio_begins_as_the_newest_programs_do(self):
        """The owl's had begun before there was a pause, and the game would have opened without one."""
        name = "Assets/Game/Boot.cs"
        mine = (self.sketch / name).read_text(encoding="utf-8")
        write(self.game, {name: (self.game / name).read_text(encoding="utf-8") + "// of a newer studio\n"})
        self.keep()
        self.yes("create", "T-0001")
        self.assertEqual(mine.replace("SketchView", "PongView") + "// of a newer studio\n", self.read(name))

    def test_a_game_with_one_older_file_of_the_kit_gets_the_newest_on_which_its_sketch_was_made(self):
        name = "Assets/Game/Kit/Words.cs"
        newest = (self.game / name).read_bytes()
        old = self.git("log", "--format=%H", "-2", "--", "templates/godot-game/" + name, at=REPO).split()[1:]
        if not old:
            self.skipTest("this copy of the studio does not know how the file was before")
        write(self.game, {name: self.git("show", old[0] + ":templates/godot-game/" + name, at=REPO) + "\n"})
        self.assertNotEqual(newest, (self.game / name).read_bytes())
        self.keep()
        with mock.patch.object(older, "_versions", lambda root, known=older._versions(REPO): known):
            self.yes("create", "T-0001")
        self.assertEqual(newest.decode(), self.read(name))
        self.assertTrue((self.copy_of("T-0001") / "Assets/Sim/PongGame.cs").is_file())

    def test_what_the_sketch_changed_of_the_kit_comes_and_what_is_newer_here_stays(self):
        name, other = "Assets/Game/Kit/Ease.cs", "Assets/Game/Kit/Dots.cs"
        was = {one: (self.game / one).read_text(encoding="utf-8") for one in (name, other)}
        self.stage("T-0003", "building")
        write(self.sketch, {name: was[name] + "// of the sketch\n", other: was[other] + "// of the sketch\n"})
        self.yes("save", "T-0003", "-m", "the kit", role="builder")
        self.stage("T-0003", "done")
        write(self.game, {other: was[other] + "// of a newer studio\n"})
        self.keep()
        self.yes("create", "T-0001")
        self.assertTrue(self.read(name).endswith("// of the sketch\n"))
        self.assertTrue(self.read(other).endswith("// of a newer studio\n"))
        self.assertIn("`%s` of the sketch was not taken" % other, self.read("tickets/T-0001.md"))

    def test_letters_and_pictures_that_both_have_are_never_put_together_like_words(self):
        """The mountain line stood still: the chosen picture had letters of its own, the studio had become newer, and no copy could be made for its first piece."""
        same, other = "Assets/Art/words.ttf", "Assets/Art/sign.png"
        self.stage("T-0003", "building")
        for name, data in ((same, b"\0\1letters\0"), (other, b"\0of the sketch\0")):
            (self.sketch / name).write_bytes(data)
        self.yes("save", "T-0003", "-m", "its letters", role="builder")
        self.stage("T-0003", "done")
        for name, data in ((same, b"\0\1letters\0"), (other, b"\0of the studio\0")):
            (self.game / name).write_bytes(data)
        self.keep()
        self.yes("create", "T-0001")
        self.assertEqual([(self.copy_of("T-0001") / name).read_bytes() for name in (same, other)], [b"\0\1letters\0", b"\0of the sketch\0"])
        self.assertNotIn("was not taken", self.read("tickets/T-0001.md"))


LAND = """namespace Game.Sim
{
    public enum Carry { None, Jar }
    public sealed class Number { public int Talk = 1; }
    /* Talk of it */
    public sealed class Land
    {
        public sealed class Places { }
        public readonly Number Numbers = new Number();
        public Carry Carry;
        public int High(Land other) { return $"Land {(int)other.Carry}: {Numbers.Talk}".Length + "Land ahoy".Length; } // Land
    }
}
"""


class TwinTests(Grown):
    """Between the sketch and the first ticket the studio was brought up to date: it has a Land, a Carry and a Number for every game now, and so has the sketch."""
    BROUGHT = ("Land", "Valley", "Track", "Doings", "Numbers", "Places", "Touch")

    def setUp(self):
        with mock.patch.object(godot_run, "LEFT_OUT", shutil.ignore_patterns(*(name + ".cs*" for name in self.BROUGHT))):
            super().setUp()
        for name in self.BROUGHT:
            for its in (self.root / "templates/godot-game", self.game):
                for more in (".cs", ".cs.uid"):
                    shutil.copy2(REPO / "templates/godot-game/Assets/Sim" / (name + more), its / "Assets/Sim")
        self.stage("T-0003", "building")
        rules = re.sub(r"(?s) +// HERE: the numbers.*?N = Numbers.With\(tuning\); }\n", "        public readonly Land Land = new Land();\n",
                       (self.sketch / grow.RULES).read_text(encoding="utf-8"))
        rules = re.sub(r'N\["(\w+)"\]', lambda m: {"speed": "5200", "glide": "8", "reach": "97", "seconds": "9"}[m[1]], rules)
        rules = rules.replace('w.Int("found", Found);', 'w.Int("found", Found); w.Int("Land", Land.High(Land));')
        factory = (self.sketch / grow.FACTORY).read_text(encoding="utf-8")
        write(self.sketch, {"Assets/Sim/Land.cs": LAND, grow.RULES: rules, grow.FACTORY: factory.replace("new Sketch(tuning)", "new Sketch()").replace(
            "return Sketch.Numbers;", "return new KeyValuePair<string, int>[0];")})
        self.yes("save", "T-0003", "-m", "a land of its own", role="builder")
        self.stage("T-0003", "done")
        self.yes("create", "T-0001")

    def test_what_the_studio_has_for_every_game_by_now_gets_another_name_in_the_sketch(self):
        self.assertIn("public static Part Isle(", self.read("Assets/Sim/Land.cs"), "the studio's own")
        self.assertEqual(LAND.replace("sealed class Number ", "sealed class PongNumber ").replace("Number Numbers = new Number()", "PongNumber Numbers = new PongNumber()")
                         .replace("class Land", "class PongLand").replace("(Land other)", "(PongLand other)").replace("enum Carry", "enum PongCarry")
                         .replace("public Carry Carry", "public PongCarry PongCarry").replace("other.Carry", "other.PongCarry"), self.read("Assets/Sim/PongLand.cs"))
        self.assertIn('w.Int("Land", PongLand.High(PongLand));', self.read("Assets/Sim/PongGame.cs"), "what is said and what is written down stays")
        evidence = records.section_text(self.read("tickets/T-0001.md"), "Evidence")
        self.assertIn("`Land` of the sketch is called `PongLand` here", evidence)
        self.assertIn("first its numbers, a list as in", evidence)

    @unittest.skipUnless(shutil.which("dotnet"), "needs .NET")
    def test_it_builds(self):
        mock.patch.stopall()
        red = grow.record(self.copy_of("T-0001"), 500)
        self.assertFalse([line for line in red if not line.startswith("red: ")], red)


class RecordTests(Repos):
    def test_a_build_that_had_no_time_leaves_nothing_half_done_and_the_ticket_says_how_it_is_done_later(self):
        write(self.game, {"SimTests/obj/half.json": ""})
        with mock.patch.object(shutil, "which", lambda name: name), \
                mock.patch.object(godot_run, "completed", side_effect=subprocess.TimeoutExpired("dotnet", 1)):
            said = grow.record(self.game)
        self.assertEqual((1, True), (len(said), "python tools/grow.py try" in said[0]))
        self.assertFalse((self.game / "SimTests/obj").exists(), "the next build would take what is empty for whole")


class AheadTests(Grown):
    """While the person reads the plan, the tests of its first ticket are written already."""

    def ticket(self, tid="T-0001", stage="ready", kind="code"):
        return {"id": tid, "stage": stage, "kind": kind, "request_ref": "", "experiment_ref": ""}

    def test_they_are_those_of_the_first_ticket_of_a_game_that_grows_out_of_its_sketch(self):
        first = lambda *tickets, shown=(): (whats_next._first_of_plan(self.game, tickets, shown) or {}).get("id")  # noqa: E731
        self.assertEqual("T-0001", first(self.ticket("T-0002"), self.ticket(), self.ticket("T-0003", "done", "sketch")))
        self.assertEqual("T-0002", first(self.ticket("T-0002"), self.ticket(stage="backlog")), "the tech lead has said which one is ready")
        self.assertEqual("T-0001", first(self.ticket(stage="backlog")))
        self.assertIsNone(first(self.ticket(stage="backlog"), shown=["T-0001"]), "a text that the question shows stays as it is")
        self.assertIsNone(first(self.ticket(kind="playtest")))
        self.stage("T-0003", "blocked")
        self.assertIsNone(first(self.ticket()))

    def test_qa_saves_them_while_the_ticket_is_ready_and_a_plan_that_has_changed_is_seen(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"SimTests/Tests.cs": self.read("SimTests/Tests.cs") + "// one more\n"})
        self.assertIn("1 file:", self.yes("save", "T-0001", "-m", "T-0001: tests", role="qa"))
        self.assertFalse(whats_next._other_by_now(self.game, "T-0001"), "what the studio wrote into the Evidence is no change of the plan")
        write(self.game, {"docs/spec.md": "# The rules\nFour lives.\n"})
        self.keep()
        self.assertTrue(whats_next._other_by_now(self.game, "T-0001"))
        self.yes("update", "T-0001")
        self.assertFalse(whats_next._other_by_now(self.game, "T-0001"))


    def with_tests(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"SimTests/Tests.cs": self.read("SimTests/Tests.cs") + "// one more\n"})
        self.yes("save", "T-0001", "-m", "T-0001: tests", role="qa")

    def test_numbers_that_the_person_finds_while_the_tests_are_written_come_too(self):
        self.tried(speed=(5200, 7000))
        self.with_tests()
        for now in (8000, 6000):  # they try once more, and the second time it is another one than the copy began with
            self.tried(speed=(5200, now))
            self.assertTrue(whats_next._other_by_now(self.game, "T-0001"))
            self.assertIn("they stand in the rules now: speed %d" % now, self.yes("update", "T-0001"))
            self.assertIn('new Number("speed", %d, 1500, 12000,' % now, self.read("Assets/Sim/PongGame.cs"))
            self.assertIn("speed %d (it was" % now, records.section_text(self.read("tickets/T-0001.md"), "Evidence"))
            self.assertFalse(whats_next._other_by_now(self.game, "T-0001"))
        self.assertEqual("", self.git("status", "--porcelain", at=self.copy_of("T-0001")))
        self.assertIn("// one more", self.read("SimTests/Tests.cs"))
        self.stage("T-0001", "building")
        self.tried(speed=(5200, 9000))
        self.yes("update", "T-0001")
        self.assertIn('"speed", 6000,', self.read("Assets/Sim/PongGame.cs"), "the rules are the builder's from here on")

    def test_numbers_that_they_find_while_the_game_is_being_built_are_asked_about_when_it_is_there(self):
        self.tried(speed=(5200, 7000))
        self.with_tests()
        self.stage("T-0001", "building")
        self.assertEqual(([], False), grow.since(self.game))
        self.tried(speed=(5200, 7000), glide=(8, 12))
        found, there = grow.since(self.game)
        self.assertEqual(([("glide", 8, 12)], False), ([(one["name"], one["was"], one["now"]) for one in found], there))
        self.assertIsNone(experiment.numbers_for(self.game)[0], "the game on the page is still that of the template")
        shutil.rmtree(self.game / "Assets")
        for name in ("Assets", "tickets"):
            shutil.copytree(self.copy_of("T-0001") / name, self.game / name, dirs_exist_ok=True)
        file = self.sketch / experiment.TRIED
        grow.landed(self.game, "T-0001")
        self.assertTrue(file.exists(), "nobody has asked them yet")
        found, path = experiment.numbers_for(self.game)
        self.assertEqual(([("glide", 8, 12)], file.resolve()), ([(one["name"], one["was"], one["now"]) for one in found["numbers"]], path.resolve()))
        self.assertEqual(studio_view._found(self.game, True)["seen"], found["seen"])
        self.tried(speed=(5200, 9000))
        self.assertEqual(1, experiment.main(["tried", "--project-dir", str(self.game), "no", "--expect", found["seen"]]), "they have read another number")
        self.assertEqual(7000, experiment.numbers_for(self.game)[0]["numbers"][0]["was"], "what the game has, and not what the sketch began with")
        self.assertEqual(0, experiment.main(["tried", "--project-dir", str(self.game), "no"]))
        self.assertEqual((False, None), (file.exists(), experiment.numbers_for(self.game)[0]))
        self.tried(speed=(5200, 7000))
        grow.landed(self.game, "T-0001")
        self.assertFalse(file.exists(), "the game has it, and another number that they choose later is no question")

    def test_a_second_sketch_is_another_game_so_the_copy_is_made_anew(self):
        self.with_tests()
        self.assertFalse(whats_next._of_an_older_sketch(self.game, "T-0001"))
        write(self.game, {"tickets/T-0004.md": TICKET % ("T-0004", "ready", "sketch")})
        self.keep()
        self.yes("create", "T-0004")
        second = self.copy_of("T-0004")
        write(second, {grow.RULES: (second / grow.RULES).read_text(encoding="utf-8").replace('"reach", 46,', '"reach", 55,')})
        self.stage("T-0004", "building")
        self.yes("save", "T-0004", "-m", "a second sketch", role="builder")
        self.assertFalse(whats_next._of_an_older_sketch(self.game, "T-0001"), "it cannot be played yet")
        self.stage("T-0004", "done")
        self.assertTrue(whats_next._of_an_older_sketch(self.game, "T-0001"))
        said = self.yes("create", "T-0001")
        self.assertIn("T-0004 is newer, so it is made anew", said)
        self.assertIn("is kept for some weeks", said)
        self.assertIn('"reach", 55,', self.read("Assets/Sim/PongGame.cs"))
        self.assertNotIn("// one more", self.read("SimTests/Tests.cs"))
        self.assertFalse(whats_next._of_an_older_sketch(self.game, "T-0001"))
        self.no("create", "T-0001", says=["has its copy already"])


class BreakTests(unittest.TestCase):
    def switched(self, text, leave=()):
        texts, places = breaks.broken({"Hop.cs": text}, leave)
        return texts["Hop.cs"], [one[1:] for one in places]

    def test_each_number_and_each_if_of_the_rules_has_a_switch_and_nothing_that_cannot_be_called_there(self):
        self.assertEqual(('const int U = 1000;\ncase 1:\nif (Break.Turn(1, Near(a, Break.Number(3, 3)))) { if (Break.Goes(2)) Found++; } // 9\nw.Int("x", 4);\nx = 0;\n', [
            (3, "the `if` turned round", None), (3, "`Found++;` left out", None), (3, "3 larger", None)]),
            self.switched('const int U = 1000;\ncase 1:\nif (Near(a, 3)) Found++; // 9\nw.Int("x", 4);\nx = 0;\n'))

    def test_what_a_rule_remembers_and_a_line_with_words_in_it_are_broken_too(self):
        for line, switched, what in (
                ("Y += Vy;", "{ if (Break.Goes(1)) Y += Vy; }", ["`Y += Vy;` left out"]),
                ("Best = Math.Max(Best, Found);", "{ if (Break.Goes(1)) Best = Math.Max(Best, Found); }", ["`Best = Math.Max(Best, Found);` left out"]),
                ("bool won = a && b;", "bool won = Break.Turn(1, a && b);", ["`won` turned round"]),
                ('if (action == "x 7") x = 3;', 'if (Break.Turn(1, action == "x 7")) x = Break.Number(2, 3);', ["the `if` turned round", "3 larger"]),
                ("if (a) Taken[i] = true; else if (b) Left--;", "if (Break.Turn(1, a)) { if (Break.Goes(3)) Taken[i] = true; } else if (Break.Turn(2, b)) { if (Break.Goes(4)) Left--; }",
                 ["the `if` turned round"] * 2 + ["`Taken[i] = true;` left out", "`Left--;` left out"]),
                ("for (int i = 0; i < Most; N += Step) Go(i);", None, []), ('Say("if (a) X = 3;");', None, []), ("// if (a) X = 3;", None, [])):
            self.assertEqual((switched or line, what), (lambda text, places: (text, [one[1] for one in places]))(*self.switched(line)), line)
        self.assertEqual(("Y += Vy;", []), self.switched("Y += Vy;", leave={("Hop.cs", 1)}), "where a switch does not build, the line stays")

    def test_the_numbers_that_decide_how_it_feels_come_first_and_by_their_names(self):
        text = 'if (a) X = 1;\n    new Number("speed", 5200, 1500, 12000, "How fast"),\n// new Number("old", 1, 1, 1, "")\nint far = tuning.Get("far", Far);\n'
        said, places = self.switched(text)
        self.assertEqual([(2, "speed larger", "speed"), (4, "far larger", "far"), (1, "the `if` turned round", None), (1, "`X = 1;` left out", None), (1, "1 larger", None)], places)
        self.assertEqual(text.split("\n")[1:], said.split("\n")[1:], "it is set through Tuning, for the list is filled once when the program begins")
        self.assertIn(breaks.READS, (REPO / "templates/godot-game/Assets/Sim/Tuning.cs").read_text(encoding="utf-8"))

    def test_what_is_filled_once_when_the_program_begins_is_not_broken_in_its_later_lines_either(self):
        """No switch turns there, and each of these numbers was named as one that no test sees."""
        text = ("static readonly Land Isle = new Land(200, 7,\n    Land.Isle(0, 0, 170, 4),\n    Land.Hill(40, 50, 90, 18));\n"
                "static readonly int[] At = {\n    3,\n};\nstatic int Of(int a = 3)\n{\n    Found++;\n}\n")
        self.assertEqual([(9, "`Found++;` left out", None)], self.switched(text)[1])

    def test_it_builds_with_a_c_sharp_in_which_a_struct_may_leave_a_field_empty(self):
        """`X = x;` with a switch before it, in a line of its own in `Spot(int x)`: C# 9 says CS0171 in the line of the head, and nothing was known of the whole game."""
        asked = []
        with mock.patch.object(godot_run, "run", lambda cmd, folder, limit: asked.append(cmd) or godot_run.Ran(None, "", "", 1)):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(breaks.shutil, "which", return_value="dotnet"), mock.patch("sys.stderr"):
                write(Path(folder), {"SimTests/Tests.cs": "", "Assets/Sim/Hop.cs": "if (a) X = 1;\n"})
                breaks.main([folder])
        self.assertIn("-p:LangVersion=11.0", asked[0])

    def played(self, *runs, words=()):
        """What it says when the program that plays the tests answers so, one after the other: (its exit code, what it prints). With what it was begun each time."""
        game, asked, runs = Path(tempfile.mkdtemp()) / "pong", [], list(runs)
        self.addCleanup(shutil.rmtree, game.parent, True)
        write(game, {"SimTests/Tests.cs": "", "Assets/Sim/Hop.cs": "if (a) X = 1;\n"})

        def run(cmd, folder, limit):
            if "build" in cmd:
                write(Path(folder).parent, {"out/bin/SimTests/debug/SimTests.dll": ""})
                return godot_run.Ran(0, "", "", 1)
            asked.append(cmd[2:])
            return godot_run.Ran(*runs.pop(0), "", 1)
        with mock.patch.object(breaks.shutil, "which", return_value="dotnet"), mock.patch.object(godot_run, "run", run), mock.patch("builtins.print") as said, \
                mock.patch("sys.stderr") as stopped:
            code = breaks.main([str(game), *words])
        return code, "\n".join(str(one.args[0]) for one in said.call_args_list) + "".join(one.args[0] for one in stopped.write.call_args_list), asked

    def test_it_ends_before_the_command_of_an_agent_does_and_says_how_to_go_on(self):
        self.assertLess(breaks.LIMIT + 30, 600)
        code, said, asked = self.played((0, "0 2.5 \n1 seen\n"))
        self.assertEqual((0, 1), (code, len(asked)))
        self.assertIn("1 of 3 places of the rules were broken, one at a time. The tests of this game saw 1 of them.", said)
        self.assertRegex(said, r"To go on, .*python tools/breaks.py .*pong --from 2$")
        code, said, asked = self.played((0, "0 2.5 \n2 passed\n3 seen\n"), words=("--from", "2"))
        self.assertEqual([2, 3], asked[0][2:])
        self.assertIn("Hop.cs line 1: `X = 1;` left out", said)
        self.assertNotIn("To go on", said)

    def test_when_the_time_was_over_before_anything_was_broken_it_says_that_nothing_is_known(self):
        code, said, _ = self.played((0, "0 2.5 \n"))
        self.assertEqual(1, code)
        self.assertIn("nothing is known yet", said)

    def test_a_place_with_which_the_tests_do_not_end_or_the_program_dies_holds_up_no_other(self):
        code, said, asked = self.played((2, "0 2.5 \n1 endless\n"), (134, ""), (0, "3 seen\n"))
        self.assertEqual([["0", 1, 2, 3], ["2.5", 2, 3], ["2.5", 3]], [[one[0], *one[2:]] for one in asked])
        self.assertIn("nobody knows more: Hop.cs line 1, Hop.cs line 1", said)

    def test_a_test_finds_every_file_of_the_game_that_it_reads_and_nothing_that_was_made(self):
        """QA took three tests out of the real file because they were red in the tool's own copy alone."""
        game, seen = Path(tempfile.mkdtemp()) / "pong", []
        self.addCleanup(shutil.rmtree, game.parent, True)
        write(game, {name: "x\n" for name in ("SimTests/Tests.cs", "SimTests/obj/a.cs", "Assets/Sim/Hop.cs", "Assets/Game/View.cs", "Assets/ABOUT.txt", "docs/spec.md",
                                              "game.json", ".studio/look.png", ".godot/a", "bin/a.dll")})

        def run(cmd, folder, limit):
            if "build" in cmd:
                seen.extend(path.relative_to(folder).as_posix() for path in Path(folder).rglob("*") if path.is_file())
                write(Path(folder).parent, {"out/bin/SimTests/debug/SimTests.dll": ""})
            return godot_run.Ran(0, "0 60 \n1 seen\n", "", 1)
        with mock.patch.object(breaks.shutil, "which", return_value="dotnet"), mock.patch.object(godot_run, "run", run), mock.patch("builtins.print"):
            self.assertEqual(0, breaks.main([str(game)]))
        self.assertEqual(["Assets/ABOUT.txt", "Assets/Game/View.cs", "Assets/Sim/Hop.cs", "SimTests/Break.cs", "SimTests/Tests.cs", "docs/spec.md", "game.json"], sorted(seen))


class SameRulesTests(unittest.TestCase):
    def test_what_builds_as_a_sketch_builds_as_the_real_game(self):
        """A name that nobody uses, or a word of a newer C#, went through in the sketch and stopped the game that grew out of it."""
        for word in ("LangVersion", "TreatWarningsAsErrors", "TargetFramework"):
            sketch, game = (re.findall("<%s>.*?</" % word, (REPO / name).read_text(encoding="utf-8")) for name in (
                "tools/sketch_runner/Runner.csproj", "templates/godot-game/SimTests/SimTests.csproj"))
            self.assertEqual((game, 1), (sketch, len(sketch)))


@unittest.skipUnless(shutil.which("dotnet"), "needs .NET")
class BuiltTests(Grown):
    def test_the_small_game_of_the_template_builds_as_a_real_one_and_only_its_counters_are_missing(self):
        self.yes("create", "T-0001")
        mock.patch.stopall()
        red = grow.record(self.copy_of("T-0001"), 500)
        self.assertEqual((1, True), (len(red), red[0].startswith("red: Measure: same input, same output")), red)


if __name__ == "__main__":
    unittest.main()
