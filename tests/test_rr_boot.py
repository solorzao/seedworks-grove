"""Tests of a game that do not cost hours: several names for `boot --only`, a long way that nobody cuts off, all that is red at once, and a
slip in one of QA's own tests that needs no new builder."""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import checks  # noqa: E402
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import grow  # noqa: E402
import older  # noqa: E402
import test_a_worktree as copies  # noqa: E402  (the module, so that its tests are not run here once more)
import test_grow  # noqa: E402
import test_older  # noqa: E402
import ticket  # noqa: E402
import worktree  # noqa: E402
from studio_case import GODOT  # noqa: E402

TEMPLATE = ROOT / "templates" / "godot-game"
NAMES = ["the lamp is lit", "the fox sings", "the long way home"]
LIST = ("        protected SimRunner _runner;\n"
        "        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =\n        {\n%s        };\n"
        "            foreach (KeyValuePair<string, Func<BootTest, Task>> test in All)\n")


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()

    def game(self, tests="".join(f'            Test("{name}", t => t.X()),\n' for name in NAMES)):
        file = self.tmp / "game/Assets/Tests/BootTest.cs"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(LIST % tests, encoding="utf-8")
        return self.tmp / "game"


class OnlyTests(Folder):
    """What `--only` takes, and what it says before anything is built."""

    def boot(self, *words, game=None):
        game, out, err = str(game or self.game()), io.StringIO(), io.StringIO()
        with mock.patch.object(godot_run, "_game", return_value=Path(game)), mock.patch.object(godot_run, "_godot", return_value="godot"), \
                mock.patch.object(godot_run, "prepare", return_value=None) as self.built, \
                mock.patch.object(godot_run, "boot_test", return_value=(True, "1/1")) as self.played, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = godot_run.main(["boot", *(game if word == "GAME" else word for word in words)])
        return code, out.getvalue() + err.getvalue()

    def only(self):
        return self.played.call_args.args[4].split("\n")

    def test_several_names_are_taken_in_one_go(self):
        for line in (("GAME", "--only", "lamp", "the FOX"), ("GAME", "--only", "lamp", "--only", "the FOX"), ("--only", "lamp", "the FOX", "GAME")):
            with self.subTest(line):
                self.assertEqual(self.boot(*line)[0], 0)
                self.assertEqual(self.only(), ["lamp", "the FOX"])

    def test_a_name_that_no_test_has_is_said_before_anything_is_built(self):
        code, said = self.boot("GAME", "--only", "bird", "melody")
        self.assertEqual(code, 1)
        self.assertIn("no test of the boot test has 'bird' or 'melody' in its name. These are there: " + " | ".join(NAMES), said)
        self.built.assert_not_called()

    def test_one_wrong_name_among_others_is_said_and_the_others_are_played(self):
        code, said = self.boot("GAME", "--only", "bird", "lamp")
        self.assertEqual(code, 0)
        self.assertIn("No test of the boot test has 'bird' in its name", said)
        self.assertEqual(self.only(), ["bird", "lamp"])

    def test_a_name_that_is_put_together_in_the_code_is_looked_up_by_the_game_itself(self):
        self.assertEqual(self.boot("GAME", "--only", "bird", game=self.game('            Test(Name(1), t => t.X()),\n'))[0], 0)
        self.played.assert_called_once()

    def test_without_a_game_it_says_so(self):
        for line in (("--only", "lamp", "the fox"), ("--only", "GAME"), ()):
            with self.subTest(line), self.assertRaises(SystemExit):
                self.boot(*line)


PLAYS = r"""
import json, os, sys, time
from pathlib import Path
at, of, listed, only = os.environ["STUDIO_BOOT_PART"].split("\n", 3)
names = json.loads(os.environ["NAMES"])
Path(listed).write_bytes("\0".join(names).encode())
tests = []
print("Godot Engine v4.8.stable.mono.official.x", flush=True)
for name in names[int(at)::int(of)]:
    began = time.monotonic()
    while time.monotonic() - began < 30:
        now = time.monotonic() - began
        if name in NAMED and now > NAMED[name][0]:
            break
        if name not in NAMED:
            break
        if NAMED[name][1]:
            Path(listed + ".tick").write_text(str(int(now * 60)))
        time.sleep(0.1)
    print("  PASS  " + name, flush=True)
    tests.append({"name": name, "passed": True, "message": ""})
Path(sys.argv[1]).write_text(json.dumps({"run": sys.argv[2], "total": len(tests), "passed": len(tests), "tests": tests}))
"""


class LongWayTests(Folder):
    """Programs stand for the Godots here. Each test has so many seconds, and a game that ticks meanwhile or does not."""

    def play(self, limit, longest=900, **named):
        named = {{"lamp": NAMES[0], "fox": NAMES[1], "way": NAMES[2]}[name]: how for name, how in named.items()}

        def windowless(godot, made, *args, timeout, log, watch, quiet, also, stop):
            given = dict(a[2:].split("=", 1) for a in args if "=" in a)
            program = [sys.executable, "-c", f"NAMED = {named!r}\n" + PLAYS, given["results"], given["run"]]
            return godot_run.run(program, self.tmp, timeout, watch, quiet, {**also, "NAMES": json.dumps(NAMES)}, stop)
        made, work = self.game(), self.tmp / "work"
        work.mkdir(exist_ok=True)
        godot_run._divisible(made)
        with mock.patch.object(godot_run, "windowless", windowless), mock.patch.object(godot_run, "BOOT_LIMIT", limit), \
                mock.patch.object(godot_run, "BOOT_SLOW", 0), mock.patch.object(godot_run, "BOOT_LONG", longest, create=True), \
                mock.patch.object(godot_run, "_at_once", return_value=1):
            return godot_run.boot_test("godot", made, work, only="t")

    def test_a_test_whose_game_goes_on_is_not_cut_off(self):
        self.assertEqual(self.play(2, way=(6, True)), (True, "3/3"))

    def test_a_test_that_was_asked_for_and_stands_in_no_list_that_is_played_is_not_called_passed(self):
        file = self.game() / "Assets/Tests/ForestTest.cs"
        file.write_text('            Test("deer", x => x.X()),\n', encoding="utf-8")
        self.assertEqual(self.play(20), (True, "3/3"))  # nobody has asked for that one
        file.write_text('            Test("the deer", x => x.X()),\n', encoding="utf-8")
        ok, text = self.play(20)
        self.assertFalse(ok)
        self.assertRegex(text, "^the boot test: 1 tests were never run, such as 'the deer' in ForestTest.cs: its list has to be a static field")

    def test_a_game_that_stands_still_is_still_stopped_and_the_line_says_where(self):
        ok, text = self.play(2, fox=(25, False))
        self.assertFalse(ok)
        self.assertIn("did not end by itself", text)
        self.assertIn("(it stood at: the fox sings)", text)

    def test_one_test_has_an_end_also_when_its_game_goes_on_for_ever(self):
        began = time.monotonic()
        ok, text = self.play(2, longest=3, fox=(25, True))
        self.assertFalse(ok)
        self.assertLess(time.monotonic() - began, 20)
        self.assertRegex(text, r"\(it stood at: the fox sings, and its game was at tick \d+ and went on: "
                               r"one test has \d+ minutes\. Skip in EveryGame\.cs")


class AllAtOnceTests(Folder):
    """What is red in one go of the checks."""

    def tier(self, amiss=None, names=None, boot=(True, "4/4")):
        with mock.patch.object(godot_run, "version", return_value="4.8.0"), mock.patch.object(godot_run, "prepare", return_value=None), \
                mock.patch.object(godot_run, "amiss", return_value=amiss), mock.patch.object(godot_run, "boot_test", return_value=boot), \
                mock.patch.object(checks, "godot_names", mock.Mock(**{"verdict.return_value": names})):
            return checks.godot_tier(checks.Runner(TEMPLATE), "godot")

    def test_a_name_made_each_time_does_not_hide_what_the_boot_test_says(self):
        """One line of QA's, and nobody learned whether the rest was right."""
        ok, said = self.tier(names="BootTest.cs:1825 makes a name", boot=(False, "the boot test: 1 of 4 failed: the lamp"))
        self.assertEqual((ok, said), (False, "godot: BootTest.cs:1825 makes a name; the boot test: 1 of 4 failed: the lamp"))

    def test_it_stays_red_when_the_boot_test_passes_and_says_that_nothing_else_is(self):
        self.assertEqual(self.tier(names="BootTest.cs:1825 makes a name"),
                         (False, "godot: BootTest.cs:1825 makes a name; and nothing else: all of the boot test passed, 4/4"))
        self.assertEqual(self.tier(amiss="a.cs.uid is missing", names="x", boot=(False, "no"))[1], "godot: a.cs.uid is missing; x; no")


class OnlyItsTestTests(copies.Repos):
    """A builder has stopped over a test that was wrong, and QA has mended it."""

    def setUp(self):
        super().setUp()
        self.yes("create", "T-0001")
        self.copy = self.copy_of("T-0001")
        self.move("building")
        copies.write(self.copy, {"Assets/Sim/Ball.cs": "class Ball { } // red\n"})
        self.yes("save", "T-0001", "-m", "the ball is red", role="builder")
        self.move("blocked", role="builder")

    def move(self, stage, role=None):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role} if role else {}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return ticket.move_ticket(self.game, "T-0001", stage), out.getvalue()

    def mend(self, name="SimTests/Tests.cs"):
        copies.write(self.copy, {name: "// mended\n"})
        self.yes("save", "T-0001", "-m", "the test is mended", role="qa")

    def checked(self, **other):
        for one in checks.DEFAULT:
            status, summary = other.get(one, ("pass", "godot 4.8.0: 4/4 boot tests"))
            fc.emit("check.run", "%s: %s" % (one, summary), project="pong", control=one, status=status,
                    data={"game_dir": str(self.copy), "run": str(other), "controls": []})

    def test_it_goes_to_review_at_once_when_the_checks_are_green_on_it(self):
        self.mend()
        self.checked()
        self.assertEqual(self.move("review"), (0, "T-0001: blocked -> review\n"))

    def test_the_way_over_building_asks_for_the_same(self):
        self.mend()
        self.move("building")
        code, said = self.move("review")
        self.assertEqual(code, 1)
        self.assertIn("not every check has passed there since:  python tools/checks.py ", said)
        self.checked()
        self.assertEqual(self.move("review")[0], 0)

    def test_it_stays_while_a_check_is_red_or_godot_was_not_started(self):
        self.mend()
        for other in ({"C8": ("fail", "4 boot tests")}, {"C8": ("pass", "all 3 tests passed; not started in Godot")}, {"C9": ("skipped", "no")}):
            self.checked(**other)
            self.assertIn("not every check has passed", self.move("review")[1], other)

    def test_it_stays_when_something_was_changed_after_the_checks(self):
        self.checked()
        self.mend()
        later = time.time() + 5
        os.utime(self.copy / "SimTests/Tests.cs", (later, later))
        self.assertIn("something was changed after the last checks", self.move("review")[1])

    def test_it_stays_when_the_code_is_not_what_the_builder_has_left(self):
        self.mend()
        copies.write(self.copy, {"Assets/Sim/Ball.cs": "class Ball { } // blue\n"})
        self.git("commit", "-qam", "blue", at=self.copy)
        self.checked()
        code, said = self.move("review")
        self.assertEqual(code, 1)
        self.assertIn("but also Assets/Sim/Ball.cs. A fresh builder goes on with it", said)

    def test_it_stays_while_something_is_not_saved(self):
        self.mend()
        self.checked()
        copies.write(self.copy, {"SimTests/Tests.cs": "// again\n"})
        self.assertIn("is saved", self.move("review")[1])

    def test_a_builder_hands_over_as_ever(self):
        self.move("building")
        self.assertEqual(self.move("review", role="builder")[0], 0)
        self.move("building")
        self.assertEqual(self.move("review")[0], 0, "a builder has handed it over, and nothing was wrong with a test")

    def test_a_fresh_builder_that_has_been_at_work_since_is_as_every_other(self):
        """It has saved, and then its steps were used up: the conversation runs the checks itself and hands over for it."""
        self.move("building")
        copies.write(self.copy, {"Assets/Sim/Ball.cs": "class Ball { } // blue\n"})
        self.yes("save", "T-0001", "-m", "blue", role="builder")
        self.assertEqual(self.move("review")[0], 0)

    def test_a_sketch_has_no_tests_and_is_not_asked_for_them(self):
        file = self.game / "tickets/T-0001.md"
        text = file.read_text(encoding="utf-8")
        text = re.sub(r"(?m)^kind: .*\n", "", text).replace("\nstage:", "\nkind: sketch\nstage:", 1)
        file.write_text(text, encoding="utf-8")
        self.assertEqual(self.move("review")[0], 0)

    def test_the_checks_that_count_are_all_that_there_are(self):
        self.assertEqual(ticket.ITS_CHECKS, checks.DEFAULT)


class FirstCopyTests(test_grow.Grown):
    """What a sketch has is a help, and no condition for the first piece of its game."""

    def test_a_sketch_that_cannot_be_laid_in_stops_no_copy_and_the_ticket_says_where_it_lies(self):
        with mock.patch.object(grow, "lay", side_effect=TypeError("expected str, got None")):
            said = self.yes("create", "T-0001")
        self.assertIn("WARNING: the copy is there, and the sketch T-0003 is not laid into it", said)
        evidence = self.read("tickets/T-0001.md")
        self.assertIn("The sketch T-0003 could not be laid in, and the copy is as if there were none. "
                      "Why: TypeError: expected str, got None", evidence)
        self.assertIn(worktree.seen_from_studio(self.sketch), evidence)
        self.assertIn(worktree.NOT_GROWN + "\n", self.git("log", "-1", "--format=%B", at=self.copy_of("T-0001")))
        self.assertEqual("", self.git("status", "--porcelain", at=self.copy_of("T-0001")))

    def test_half_of_a_sketch_never_stays(self):
        really = grow.lay

        def half(*args):
            really(*args)
            raise OSError("the disk")
        with mock.patch.object(grow, "lay", half):
            self.yes("create", "T-0001")
        self.assertFalse((self.copy_of("T-0001") / "Assets/Art/owl.svg").exists())
        self.assertTrue((self.copy_of("T-0001") / "Assets/Sim/Pong").is_dir())

    def test_what_was_laid_in_stays_when_only_trying_it_goes_wrong(self):
        self.record.side_effect = TypeError("a fault of the studio's")
        self.assertIn("what was not as it should be", self.yes("create", "T-0001"))
        self.assertTrue((self.copy_of("T-0001") / "Assets/Art/owl.svg").is_file())
        self.assertIn("- At the beginning it could not be tried: TypeError: a fault of the studio's", self.read("tickets/T-0001.md"))

    def test_what_is_no_text_is_never_given_to_git_to_put_together(self):
        self.assertEqual(older._merged(b"\0a", b"", b"\0a"), (b"\0a", False))
        self.assertEqual(older._merged(b"\0a", b"", b"\0b"), (b"\0a", True))
        self.assertEqual(older._merged(b"a\n", b"a\n", b"b\n"), (b"b\n", False))


class NoTextTests(test_older.Older):
    """An older game gets what every new one has."""

    def test_a_picture_comes_byte_for_byte_and_one_that_the_game_has_changed_stays_its_own(self):
        new, changed = "Assets/Game/Kit/sky.png", "Assets/Game/Kit/sea.png"
        for what, data in (("An older studio", b"\x89PNG\r\n\0a\n\n\n\nb"), ("A newer studio", b"\x89PNG\r\n\0a\n\n\n\nc")):
            for name in (new, changed):
                (self.root / older.TEMPLATE / name).parent.mkdir(parents=True, exist_ok=True)
                (self.root / older.TEMPLATE / name).write_bytes(data)
            self.keep(what)
        its = b"\x89PNG\r\n\0a\n\n\n\nb and a ship"
        (self.game / changed).parent.mkdir(parents=True, exist_ok=True)
        (self.game / changed).write_bytes(its)
        told = older.lay(self.game)
        self.assertEqual(((self.game / new).read_bytes(), (self.game / changed).read_bytes()), (data, its))
        self.assertIn(changed, told["own"])


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "no Godot here (GODOT_BIN), or dotnet is not installed")
class InGodotTests(Folder):
    """The same with the template, in Godot."""
    TESTS = """using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Game.Sim;

namespace Game.Tests
{
    public sealed partial class BootTest
    {
        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] WayTests =
        {
            Test("a long way is played", async t => await t.Ticks(900, "it stands still")),
            Test("a long way is skipped", t => t.Skipped()),
            Test("nobody asks for this one", t => throw new InvalidOperationException()),
        };

        private async Task Skipped()
        {
            Tape tape = Recorded("sample.json");
            int seen = 0, drawn = 0;
            await Replay(tape);
            Action its = _runner.Seen;
            _runner.Seen = () => { seen++; its(); };
            ProcessFrame += () => drawn++;
            await Skip(tape, 150);
            Check(seen == 150 && drawn < 20, "the view has seen " + seen + " ticks, and " + drawn + " frames were drawn");
            string there = _runner.World.StateHash();
            await Replay(tape);
            await Step(150);
            Check(_runner.World.StateHash() == there, "it is in another state than after each step");
            await Skip(tape, tape.Ticks);
            bool whole = _runner.World.Tick == tape.Ticks && _runner.Tape.Replay().StateHash() == _runner.World.StateHash();
            Check(whole, "its own recording has lost something");
        }
    }
}
"""

    def test_the_tick_of_the_game_keeps_a_long_test_alive_and_a_way_can_be_skipped(self):
        game, said = self.tmp / "game", []
        shutil.copytree(TEMPLATE, game, ignore=godot_run.LEFT_OUT)
        (game / "Assets/Tests/WayTest.cs").write_text(self.TESTS, encoding="utf-8")
        with mock.patch.object(godot_run, "BOOT_LIMIT", 8), mock.patch.object(godot_run, "BOOT_SLOW", 0), \
                mock.patch.dict(os.environ, {"GODOT_BIN": str(GODOT or "")}):
            self.assertEqual(godot_run.boot(game, said.append, ["way is played", "way is SKIPPED"]), "2/2")
        self.assertEqual(said, ["  PASS  a long way is played", "  PASS  a long way is skipped"])


if __name__ == "__main__":
    unittest.main()
