"""Tests for starting Godot (C8, C24): tools/godot_run.py, tools/project_facts.py, the Godot tier of tools/checks.py
and the Godot files of the template.

Everything but the last class runs without Godot. GodotRunTests breaks a copy of the template on purpose, one way at a
time, and starts it in the real engine; it is skipped when GODOT_BIN is not set or dotnet is not installed.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"

sys.path.insert(0, str(ROOT / "tools"))
import checks  # noqa: E402
import godot_run  # noqa: E402
import project_facts  # noqa: E402

HEADER = "Godot Engine v4.8.stable.mono.official.6b1d9928d - https://godotengine.org\n\n"


def ran(code=0, out=HEADER, err="", seconds=1.0):
    return godot_run.Ran(code, out, err, seconds)


class TempFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


class ErrorsTests(unittest.TestCase):
    """What counts as a complaint of Godot's. The texts are what Godot 4.8 printed."""

    def test_a_healthy_run_has_none(self):
        self.assertEqual(godot_run.errors(ran(out=HEADER + "  PASS  the game starts\nplain print\n")), [])

    def test_an_error_and_the_lines_under_it_are_one(self):
        said = ("ERROR: System.InvalidOperationException: boom\n   at Game.Runtime.SimRunner._Process(Double delta) in SimRunner.cs:line 45\n"
                "   C# backtrace (most recent call first):\n       [0] void Godot.NativeInterop.ExceptionUtils.LogException(System.Exception)\n")
        self.assertEqual(godot_run.errors(ran(err=said + said)), ["ERROR: System.InvalidOperationException: boom"] * 2)

    def test_what_is_printed_to_the_error_stream_without_the_word_counts_too(self):
        for said in ("printed to err\n", "Process terminated.\nfatal\n   at System.Environment.FailFast(System.String)\n", "SCRIPT ERROR: x\n"):
            self.assertTrue(godot_run.errors(ran(err=said)), said)

    def test_an_error_on_the_normal_stream_counts(self):
        self.assertEqual(godot_run.errors(ran(out=HEADER + "ERROR: no\n   at: x\n")), ["ERROR: no"])
        self.assertEqual(godot_run.errors(ran(out=HEADER + "SCRIPT ERROR: no\n")), ["SCRIPT ERROR: no"])

    def test_a_warning_does_not(self):
        self.assertEqual(godot_run.errors(ran(err="WARNING: pushed warning\n     at: void Game.Runtime.Boot._Ready()\n\n")), [])


class VerdictTests(unittest.TestCase):
    def test_a_sound_run(self):
        self.assertIsNone(godot_run.verdict(ran(), "the import"))

    def test_exit_code_0_does_not_make_up_for_an_error(self):
        self.assertEqual(godot_run.verdict(ran(err="ERROR: a\nERROR: b\n"), "the import"), "the import printed errors: ERROR: a (+1 more)")

    def test_an_exit_code_other_than_0(self):
        self.assertEqual(godot_run.verdict(ran(1), "the import"), "the import exited 1")

    def test_a_crash_is_called_a_crash(self):
        for code in (134, 139, -11, 0xC0000005):  # Linux through a shell, Linux, Windows
            self.assertEqual(godot_run.verdict(ran(code), "the import"), f"the import crashed (exit code {code})")
        self.assertEqual(godot_run.verdict(ran(-11, err="ERROR: a\n"), "the import"),
                         "the import crashed (exit code -11) and printed errors: ERROR: a")

    def test_the_time_limit(self):
        self.assertEqual(godot_run.verdict(ran(None, seconds=120.2), "the boot test"), "the boot test did not end by itself within 120 seconds")

    def test_silence_proves_nothing(self):
        # Godot always says its name first. When that did not come through, no error could have either.
        for out in ("", "something else\n"):
            self.assertIn("nothing is proven", godot_run.verdict(ran(out=out), "the import"))


class RunTests(TempFolder):
    """The time limit, with real programs."""

    def test_the_output_and_the_exit_code_are_read(self):
        r = godot_run.run([sys.executable, "-c", "import sys; print('a\\u00e9'); print('\\x1b[1;31mERROR:\\x1b[0m b', file=sys.stderr); sys.exit(3)"],
                          self.tmp, 60) if os.name != "nt" else godot_run.run(
            [sys.executable, "-X", "utf8", "-c", "import sys; print('a\\u00e9'); print('\\x1b[1;31mERROR:\\x1b[0m b', file=sys.stderr); sys.exit(3)"], self.tmp, 60)
        self.assertEqual((r.code, r.out, r.err), (3, "a\u00e9\n", "ERROR: b\n"))

    def test_at_the_limit_the_program_and_what_it_started_are_ended(self):
        # The one that was started by the one we started keeps the output open and writes to a file as long as it lives.
        alive = self.tmp / "alive"
        child = "import sys, time\nfor n in range(600):\n    open(sys.argv[1], 'w').write(str(n)); print(n, flush=True); time.sleep(0.05)\n"
        parent = "import subprocess, sys\nsubprocess.run([sys.executable, '-c', sys.argv[1], sys.argv[2]])\n"
        started = time.monotonic()
        r = godot_run.run([sys.executable, "-c", parent, child, str(alive)], self.tmp, 2)
        self.assertIsNone(r.code)
        self.assertLess(time.monotonic() - started, 15)
        self.assertTrue(alive.exists(), "the program it started never ran, so this proves nothing")
        time.sleep(0.3)
        last = alive.read_text()
        time.sleep(0.5)
        self.assertEqual(alive.read_text(), last, "what it started is still running")


class VersionTests(TempFolder):
    def version(self, said, code=0):
        with mock.patch.object(godot_run, "run", return_value=ran(code, said)):
            return godot_run.version("godot")

    def test_a_last_number_of_0_is_left_out_by_godot_and_put_back(self):
        self.assertEqual(self.version("4.8.stable.mono.official.6b1d9928d\n"), "4.8.0")
        self.assertEqual(self.version("4.8.1.stable.mono.official.0123abc\n"), "4.8.1")

    def test_a_version_that_is_not_finished_is_told_apart(self):
        self.assertEqual(self.version("4.9.dev1.mono.official.0123abc\n"), "4.9.0-dev1")

    def test_a_godot_without_csharp_is_refused(self):
        with self.assertRaisesRegex(godot_run.Problem, "without C#"):
            self.version("4.8.stable.official.6b1d9928d\n")

    def test_something_else_is_refused(self):
        for said, code in (("", 0), ("Python 3.14\n", 0), ("4.8.stable.mono.official.6b1d9928d\n", 1)):
            with self.assertRaisesRegex(godot_run.Problem, "does not answer like Godot"):
                self.version(said, code)
        with self.assertRaisesRegex(godot_run.Problem, "cannot be started"):
            godot_run.version(self.tmp / "nothing-here")


class ResultsTests(TempFolder):
    def read(self, value, raw=None):
        path = self.tmp / "results.json"
        path.write_text(json.dumps(value) if raw is None else raw, encoding="utf-8")
        return godot_run.read_results(path, "mine")

    def results(self, *passed, **more):
        tests = [{"name": f"t{n}", "passed": ok, "message": "" if ok else "why\n  not"} for n, ok in enumerate(passed)]
        return dict({"run": "mine", "total": len(tests), "passed": sum(passed), "tests": tests}, **more)

    def test_all_passed(self):
        self.assertEqual(self.read(self.results(True, True)), (True, "2/2"))

    def test_a_failed_test_is_named_with_its_reason(self):
        self.assertEqual(self.read(self.results(True, False)), (False, "1 of 2 failed: t1 (why not)"))

    def test_no_file_no_tests_and_another_run_are_fails(self):
        self.assertEqual(godot_run.read_results(self.tmp / "none.json", "mine"), (False, "it ended without writing its results"))
        self.assertEqual(self.read(self.results()), (False, "0 tests ran"))
        self.assertEqual(self.read(self.results(True, run="older")), (False, "the results file is of another run"))

    def test_counts_that_do_not_fit_are_a_fail(self):
        for more in ({"total": 3}, {"passed": 1}, {"passed": 3}):
            self.assertFalse(self.read(self.results(True, True, **more))[0], more)

    def test_a_file_that_cannot_be_read_is_a_fail(self):
        for raw in ("", "{", "[]", "null", "7", '{"run": "mine"}', '{"run": "mine", "total": 1, "passed": 1, "tests": [7]}',
                    '{"run": "mine", "total": 1, "passed": 1, "tests": {"a": 1}}', "[" * 100000):
            ok, text = self.read(None, raw)
            self.assertFalse(ok, raw[:40])
        for word in ("yes", 1, None, "true"):  # only true is true
            value = self.results(True)
            value["tests"][0]["passed"] = word
            self.assertFalse(self.read(value)[0], word)


class BootTestTests(TempFolder):
    """What godot_run.boot_test makes of a run: with Godot played by a function."""

    def boot(self, passed=(True,), code=0, err="", write=True, run_id=None):
        def windowless(godot, project_dir, *args, timeout, log=None):
            given = dict(a[2:].split("=", 1) for a in args if "=" in a)
            if write:
                tests = [{"name": "t", "passed": ok, "message": ""} for ok in passed]
                Path(given["results"]).write_text(json.dumps(
                    {"run": run_id or given["run"], "total": len(tests), "passed": sum(passed), "tests": tests}), encoding="utf-8")
            return ran(code, err=err)
        with mock.patch.object(godot_run, "windowless", windowless):
            return godot_run.boot_test("godot", self.tmp, self.tmp)

    def test_all_well(self):
        self.assertEqual(self.boot(), (True, "1/1"))

    def test_an_error_that_was_printed_while_every_test_passed_is_a_fail(self):
        self.assertEqual(self.boot(err="ERROR: x\n"), (False, "the boot test printed errors: ERROR: x, although its results say 1/1"))

    def test_an_exit_code_other_than_0_while_every_test_passed_is_a_fail(self):
        self.assertEqual(self.boot(code=139), (False, "the boot test crashed (exit code 139), although its results say 1/1"))

    def test_a_run_that_was_cut_off_is_a_fail_whatever_it_left(self):
        self.assertEqual(self.boot(code=None), (False, "the boot test did not end by itself within 1 seconds"))

    def test_exit_code_0_without_results_or_with_old_ones_is_a_fail(self):
        self.assertEqual(self.boot(write=False), (False, "the boot test: it ended without writing its results"))
        self.assertEqual(self.boot(run_id="older"), (False, "the boot test: the results file is of another run"))

    def test_a_failed_test_comes_with_what_godot_printed(self):
        self.assertEqual(self.boot(passed=(False,), code=1, err="ERROR: y\n"),
                         (False, "the boot test: 1 of 1 failed: t; the boot test printed errors: ERROR: y"))
        self.assertEqual(self.boot(passed=(False,), code=1), (False, "the boot test: 1 of 1 failed: t"))


class PrepareTests(TempFolder):
    def game(self):
        game = self.tmp / "game"
        shutil.copytree(TEMPLATE, game)
        for folder in (".godot", ".git", "SimTests/bin", "SimTests/obj"):
            (game / folder).mkdir(parents=True, exist_ok=True)
            (game / folder / "old").write_text("old", encoding="utf-8")
        return game

    def test_godot_imports_a_copy_without_the_csharp_project_which_is_built_after(self):
        # Its editor mode can crash on Windows when it finds a C# project (Godot 4.8.0, issue 126525).
        game, made, seen = self.game(), self.tmp / "made", []

        def windowless(godot, project_dir, *args, timeout, log=None):
            seen.append((args, sorted(p.name for p in Path(project_dir).iterdir())))
            return ran()

        def build(project_dir):
            seen.append(("build", (Path(project_dir) / "Game.csproj").is_file()))

        with mock.patch.object(godot_run, "windowless", windowless), mock.patch.object(godot_run, "build", build):
            self.assertIsNone(godot_run.prepare("godot", game, made))
        self.assertEqual([what for what, _ in seen], [("--import",), "build"])
        self.assertIn("project.godot", seen[0][1])
        self.assertNotIn("Game.csproj", seen[0][1])
        self.assertTrue(seen[1][1], "the project was not put back")
        for old in (".godot", ".git", "SimTests/bin", "SimTests/obj"):
            self.assertFalse((made / old).exists(), old)
            self.assertTrue((game / old / "old").exists(), old)

    def test_an_import_that_fails_puts_the_project_back_and_stops(self):
        with mock.patch.object(godot_run, "windowless", return_value=ran(139)), mock.patch.object(godot_run, "build") as build:
            self.assertEqual(godot_run.prepare("godot", self.game(), self.tmp / "made"), "the import crashed (exit code 139)")
        build.assert_not_called()
        self.assertTrue((self.tmp / "made" / "Game.csproj").is_file())

    def test_a_game_without_its_csharp_project(self):
        (self.game() / "Game.csproj").unlink()
        self.assertEqual(godot_run.prepare("godot", self.tmp / "game", self.tmp / "made"), "Game.csproj is missing")


class CrashesTests(TempFolder):
    """godot_run.crashes counts; with Godot played by a function."""

    def crashes(self, windowless, boot=(True, "4/4")):
        said = []
        with mock.patch.object(godot_run, "binary", return_value="godot"), mock.patch.object(godot_run, "version", return_value="4.8.0"), \
                mock.patch.object(godot_run, "build", return_value=None), mock.patch.object(godot_run, "windowless", windowless), \
                mock.patch.object(godot_run, "boot_test", return_value=boot), mock.patch.object(tempfile, "tempdir", str(self.tmp)):
            bad = godot_run.crashes(TEMPLATE, 2, said.append)
        self.assertEqual(list(self.tmp.iterdir()), [], "a temporary folder was left behind")
        return bad, [re.sub(r", slowest [0-9.]+ seconds", "", line) for line in said]

    def test_every_way_is_counted(self):
        bad, said = self.crashes(lambda *a, **k: ran())
        self.assertEqual(bad, 0)
        self.assertEqual(said, ["Godot 4.8.0, 2 starts of each kind", "2 of 2 sound: boot test",
                                "2 of 2 sound: long run while .NET keeps cleaning up its memory", "2 of 2 sound: import, as the checks do it",
                                "2 of 2 sound: import with the C# project there, as opening the editor does it"])

    def test_a_crash_is_named_and_counted_and_the_others_still_run(self):
        # As reported for Windows: the import crashes, but only while it finds the C# project.
        def windowless(godot, project_dir, *args, timeout, log=None):
            return ran(139 if "--import" in args and (Path(project_dir) / "Game.csproj").is_file() else 0)
        bad, said = self.crashes(windowless)
        self.assertEqual(bad, 2)
        self.assertEqual(said[-3:], ["  1: the import crashed (exit code 139)", "  2: the import crashed (exit code 139)",
                                     "0 of 2 sound: import with the C# project there, as opening the editor does it"])
        self.assertIn("2 of 2 sound: import, as the checks do it", said)

    def test_a_long_run_that_freezes_is_counted(self):
        bad, said = self.crashes(lambda godot, folder, *args, timeout, log=None: ran(None, seconds=60) if "--script" in args else ran())
        self.assertEqual(bad, 2)
        self.assertIn("  1: the long run did not end by itself within 60 seconds", said)


class GodotTierTests(TempFolder):
    """checks.godot_tier and check_c8 with Godot stubbed out."""

    def tier(self, found="4.8.0", prepared=None, boot=(True, "4/4")):
        with mock.patch.object(godot_run, "version", return_value=found), \
                mock.patch.object(godot_run, "prepare", return_value=prepared), \
                mock.patch.object(godot_run, "boot_test", return_value=boot) as self.boot, \
                mock.patch.object(tempfile, "tempdir", str(self.tmp)):
            result = checks.godot_tier(checks.Runner(TEMPLATE), "godot")
        self.assertEqual(list(self.tmp.iterdir()), [], "a temporary folder was left behind")
        return result

    def test_all_well_says_the_version_and_the_count(self):
        self.assertEqual(self.tier(), (True, "godot 4.8.0: 4/4 boot tests"))

    def test_another_version_of_godot_is_a_fail(self):
        for found in ("4.7.2", "4.8.1", "4.8.0-rc1"):
            self.assertEqual(self.tier(found), (False, f"GODOT_BIN is Godot {found}, the game is made with 4.8.0"))
            self.boot.assert_not_called()

    def test_what_went_wrong_is_passed_on(self):
        self.assertEqual(self.tier(prepared="the import crashed (exit code 139)"), (False, "godot: the import crashed (exit code 139)"))
        self.boot.assert_not_called()
        self.assertEqual(self.tier(boot=(False, "the boot test: 0 tests ran")), (False, "godot: the boot test: 0 tests ran"))

    def c8(self, godot_bin, tier=(True, "godot 4.8.0: 4/4 boot tests")):
        r = checks.Runner(self.tmp)
        r.dotnet, r.build = "dotnet", lambda: (True, "")
        r.simtests = lambda *a: subprocess.CompletedProcess(a, 0, "SMOKE OK ticks=600\n" if a else "ALL 34 TESTS PASSED\n", "")
        with mock.patch.dict(os.environ), mock.patch.object(checks, "godot_tier", return_value=tier) as self.called:
            os.environ.pop("GODOT_BIN", None)
            if godot_bin:
                os.environ["GODOT_BIN"] = str(godot_bin)
            return checks.check_c8(r, True)

    def test_without_godot_it_is_skipped_and_never_a_pass(self):
        status, detail = self.c8(None)
        self.assertEqual(status, "skipped")
        self.assertIn("GODOT_BIN is not set", detail)
        self.assertIn("all 34 tests passed", detail)
        self.called.assert_not_called()

    def test_a_path_that_leads_nowhere_is_a_fail(self):
        status, detail = self.c8(self.tmp / "nope")
        self.assertEqual(status, "fail")
        self.assertIn("GODOT_BIN does not exist", detail)
        self.called.assert_not_called()

    def test_the_tier_decides(self):
        self.assertEqual(self.c8(sys.executable), ("pass", "all 34 tests passed; smoke 600 ticks ok; godot 4.8.0: 4/4 boot tests"))
        self.assertEqual(self.c8(sys.executable, (False, "godot: no")), ("fail", "godot: no"))


class ProjectFactsTests(TempFolder):
    """game.json and the Godot project name the same version (C7)."""

    def drift(self, wanted="4.8.0", sdk="4.8.0", features='"4.8", "C#"'):
        (self.tmp / "game.json").write_text(json.dumps({"godot_version": wanted}), encoding="utf-8")
        (self.tmp / "Game.csproj").write_text(f'<Project Sdk="Godot.NET.Sdk/{sdk}">\n</Project>\n', encoding="utf-8")
        (self.tmp / "project.godot").write_text(f"[application]\n\nconfig/features=PackedStringArray({features})\n", encoding="utf-8")
        return project_facts.drift(self.tmp)

    def test_they_agree(self):
        self.assertEqual(self.drift(), [])
        self.assertEqual(self.drift("4.8.1", "4.8.1", '"4.8", "C#", "Forward Plus"'), [])

    def test_each_that_was_forgotten_is_named(self):
        self.assertEqual(self.drift(wanted="4.8.1"), ["Game.csproj is for Godot 4.8.0, game.json says 4.8.1"])
        self.assertEqual(self.drift(sdk="4.7.2"), ["Game.csproj is for Godot 4.7.2, game.json says 4.8.0"])
        self.assertEqual(self.drift(features='"4.7", "C#"'), ["project.godot is from Godot 4.7, game.json says 4.8.0"])
        self.assertEqual(self.drift(features='"C#"'), ["project.godot is from Godot of an unknown version, game.json says 4.8.0"])

    def test_files_that_are_missing_or_say_nothing(self):
        self.drift()
        (self.tmp / "Game.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n', encoding="utf-8")
        (self.tmp / "project.godot").unlink()
        self.assertEqual(project_facts.drift(self.tmp), ["Game.csproj does not name a version of Godot.NET.Sdk", "project.godot cannot be read"])
        (self.tmp / "Game.csproj").unlink()
        self.assertIn("Game.csproj cannot be read", project_facts.drift(self.tmp))

    def test_a_broken_game_json_is_left_to_its_own_check(self):
        for text in ("", "{", "[]", "{}", '{"godot_version": 4}', '{"godot_version": "4.8"}'):
            (self.tmp / "game.json").write_text(text, encoding="utf-8")
            self.assertEqual(project_facts.drift(self.tmp), [], text)

    def test_c7_runs_it(self):
        game = self.tmp / "game"
        shutil.copytree(TEMPLATE, game, ignore=godot_run.LEFT_OUT)
        text = (game / "Game.csproj").read_text(encoding="utf-8")
        (game / "Game.csproj").write_text(text.replace("Sdk/4.8.0", "Sdk/4.7.2"), encoding="utf-8")
        r = checks.Runner(game)
        r.dotnet = None
        self.assertEqual(checks.check_c7(r), ("fail", "Game.csproj is for Godot 4.7.2, game.json says 4.8.0"))


class CommandTests(TempFolder):
    """The command line says what is wrong in a sentence, never with a traceback."""

    def command(self, *args, godot_bin=None):
        env = {k: v for k, v in os.environ.items() if k != "GODOT_BIN"}
        if godot_bin:
            env["GODOT_BIN"] = str(godot_bin)
        return subprocess.run([sys.executable, str(ROOT / "tools" / "godot_run.py"), *map(str, args)], env=env,
                              capture_output=True, text=True, timeout=60)

    def test_problems(self):
        for args, godot_bin, said in ((("play", TEMPLATE), None, "GODOT_BIN is not set"),
                                      (("setup", TEMPLATE), self.tmp / "no", "GODOT_BIN does not exist"),
                                      (("setup", self.tmp), sys.executable, "is not a Godot game of this studio"),
                                      (("crashes", TEMPLATE, "--times", "0"), sys.executable, "--times must be at least 1")):
            p = self.command(*args, godot_bin=godot_bin)
            self.assertEqual((p.returncode, p.stdout), (1, ""), args)
            self.assertTrue(p.stderr.startswith("PROBLEM: ") and said in p.stderr and p.stderr.count("\n") == 1, p.stderr)


class TemplateTests(unittest.TestCase):
    """The Godot files of the template (C8, C24); needs neither Godot nor dotnet."""

    def read(self, name):
        return (TEMPLATE / name).read_text(encoding="utf-8")

    def test_the_project_starts_the_boot_scene_which_holds_one_node_with_boot_cs(self):
        self.assertIn('run/main_scene="res://Assets/Scenes/Boot.tscn"\n', self.read("project.godot"))
        self.assertIn('project/assembly_name="Game"\n', self.read("project.godot"))
        scene = self.read("Assets/Scenes/Boot.tscn")
        self.assertEqual(scene.count("[node "), 1)
        self.assertEqual(re.findall(r'\[ext_resource [^\]]*path="([^"]*)"', scene), ["res://Assets/Game/Boot.cs"])

    def test_every_script_has_the_uid_that_godot_gave_it(self):
        scripts = {p.relative_to(TEMPLATE).as_posix() for p in (TEMPLATE / "Assets").rglob("*.cs")}
        uids = {p.relative_to(TEMPLATE).as_posix()[:-4] for p in (TEMPLATE / "Assets").rglob("*.uid")}
        self.assertEqual(scripts - uids, set(), "run `python tools/godot_run.py setup templates/godot-game`")
        self.assertEqual(uids - scripts, set(), "left behind by a script that is gone")
        self.assertTrue(scripts)

    def test_godot_does_not_look_into_the_folders_that_are_not_the_game(self):
        for folder in ("SimTests", "tests"):
            self.assertTrue((TEMPLATE / folder / ".gdignore").is_file(), folder)

    def test_the_test_program_is_not_compiled_into_the_game(self):
        self.assertIn('<Compile Remove="SimTests/**" />', self.read("Game.csproj"))


REAL = os.environ.get("GODOT_BIN") and shutil.which("dotnet")


@unittest.skipUnless(REAL, "GODOT_BIN is not set or dotnet is not installed")
class GodotRunTests(TempFolder):
    """The template broken on purpose, one way at a time, in the real engine. Each break must be caught, and by the
    check that is meant to catch it. Run these again whenever the version of Godot changes."""

    def setUp(self):
        super().setUp()
        self.game = self.tmp / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)

    def change(self, name, old, new):
        path = self.game / name
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, f"{name} has changed; this break no longer fits: {old}")
        path.write_text(text.replace(old, new), encoding="utf-8")

    def tier(self):
        return checks.godot_tier(checks.Runner(self.game), os.environ["GODOT_BIN"])

    def caught(self, *said):
        ok, detail = self.tier()
        self.assertFalse(ok, detail)
        for words in said:
            self.assertIn(words, detail)

    def test_the_template_passes_every_check(self):
        env = dict(os.environ, STUDIO_ROOT=str(self.tmp), STUDIO_EVENTS=str(self.tmp / "events.jsonl"))
        before = {p.relative_to(self.game): p.read_bytes() for p in self.game.rglob("*") if p.is_file()}
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "checks.py"), str(self.game), "--godot"], env=env,
                           capture_output=True, text=True, timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C8\s+boot smoke\s+PASS .*; godot 4\.8\.0: 4/4 boot tests\n")
        self.assertIn("RESULT: PASS", p.stdout)
        after = {p.relative_to(self.game): p.read_bytes() for p in self.game.rglob("*") if p.is_file()}
        self.assertEqual(after.keys() - before.keys(), set(), "the check left files in the game")
        self.assertEqual(after, before)

    # ---- without Godot
    def test_a_godot_call_in_the_simulation(self):
        self.change("Assets/Sim/World.cs", "            Tick++;\n", "            Tick++;\n            Godot.GD.Print(Tick);\n")
        status, detail = checks.check_c7(checks.Runner(self.game))
        self.assertEqual(status, "fail")
        self.assertRegex(detail, r"forbidden API World\.cs:\d+: Godot")
        self.assertIn("CS0103", detail)  # and it does not compile there either

    def test_a_clock_in_the_simulation(self):
        self.change("Assets/Sim/World.cs", "            Tick++;\n", "            Tick += System.DateTime.Now.Year > 0 ? 1 : 2;\n")
        status, detail = checks.check_c7(checks.Runner(self.game))
        self.assertEqual(status, "fail")
        self.assertRegex(detail, r"forbidden API World\.cs:\d+: DateTime")

    def test_another_ball_speed(self):
        self.change("Assets/Sim/Pong/PongGame.cs", '"ball_start_speed", 1000)', '"ball_start_speed", 1001)')
        status, detail = checks.check_c9(checks.Runner(self.game))
        self.assertEqual(status, "fail")
        self.assertRegex(detail, r"sample\.json: hash [0-9a-f]{12} != expected 68d570a0a000")

    # ---- with Godot
    def test_a_compile_error_in_the_game_layer(self):
        self.change("Assets/Game/Boot.cs", 'runner.Name = "SimRunner";', 'runner.Name = "SimRunner"')
        self.caught("the game does not build", "Assets", "Boot.cs(", "error CS1002")

    def test_the_boot_scene_is_missing(self):
        (self.game / "Assets/Scenes/Boot.tscn").unlink()
        self.caught("Boot.tscn")

    def test_the_boot_scene_has_lost_its_script(self):
        # Godot itself exits 0 on this one: an empty node starts and does nothing.
        self.change("Assets/Scenes/Boot.tscn", 'script = ExtResource("1_fqlpf")\n', "")
        self.caught("4 of 4 failed", "the game has 0 SimRunner and not one")

    def test_the_project_names_no_scene_to_start_with(self):
        self.change("project.godot", 'run/main_scene="res://Assets/Scenes/Boot.tscn"\n', "")
        self.caught("project.godot names no scene to start with")

    def test_the_game_never_ticks(self):
        self.change("Assets/Game/SimRunner.cs", "_accumulator += delta;", "")
        self.caught("the simulation did not tick in one second")

    def test_the_frame_rate_leaks_into_the_simulation(self):
        self.change("Assets/Game/SimRunner.cs", "_accumulator += delta;", "_accumulator = StepSeconds;")
        self.caught("is faster than 60 a second")

    def test_the_game_hangs(self):
        self.change("Assets/Game/SimRunner.cs", "_accumulator += delta;", "while (World.Tick >= 5) { }\n            _accumulator += delta;")
        with mock.patch.object(godot_run, "BOOT_LIMIT", 12):
            self.caught("the boot test did not end by itself within 12 seconds")

    def test_an_exception_on_every_frame(self):
        # Godot prints it and goes on, and exits 0.
        self.change("Assets/Game/PongView.cs", "            QueueRedraw();\n",
                    '            QueueRedraw();\n            throw new System.InvalidOperationException("boom");\n')
        self.caught("printed errors: ERROR: System.InvalidOperationException: boom", "although its results say 4/4")

    def test_an_error_that_is_only_logged(self):
        self.change("Assets/Game/Boot.cs", "public override void _Ready()\n        {\n",
                    'public override void _Ready()\n        {\n            GD.PushError("something is wrong");\n')
        self.caught("printed errors: ERROR: something is wrong", "although its results say 4/4")

    def test_the_keys_do_nothing(self):
        self.change("Assets/Game/InputSource.cs", "return Input.IsPhysicalKeyPressed(key);", "return false;")
        self.caught("held keys move the paddle (W moved the paddle from 45000 to 45000)", "nothing was recorded although a key was held")

    def test_nothing_is_drawn(self):
        self.change("Assets/Game/PongView.cs", "QueueRedraw();", "")
        self.caught("the picture is drawn (the view was drawn")

    def test_the_game_ends_by_itself_with_exit_code_0(self):
        self.change("Assets/Game/Boot.cs", "public override void _Ready()\n        {\n",
                    "public override void _Ready()\n        {\n            GetTree().Quit(0);\n")
        self.caught("it ended without writing its results")

    def test_no_boot_tests(self):
        path = self.game / "Assets/Tests/BootTest.cs"
        text = path.read_text(encoding="utf-8")
        start = text.index("            Test(\"the game starts")
        path.write_text(text[:start] + text[text.index("        };\n", start):], encoding="utf-8")
        self.caught("0 tests ran")

    def test_the_boot_test_is_missing(self):
        (self.game / "Assets/Tests/BootTest.cs").unlink()
        self.caught("it ended without writing its results")

    def test_an_old_results_file_is_left_in_place(self):
        # The test ends at once with exit code 0, and the file of an earlier, passing run lies where the new one belongs.
        self.change("Assets/Tests/BootTest.cs", "            RunAll();\n", "            Quit(0);\n")
        work = self.tmp / "work"
        work.mkdir()
        (work / "results.json").write_text(
            '{"run": "0123456789abcdef0123456789abcdef", "total": 1, "passed": 1, "tests": [{"name": "a", "passed": true, "message": ""}]}', encoding="utf-8")
        with mock.patch.object(checks.tempfile, "mkdtemp", return_value=str(work)):
            self.caught("the results file is of another run")

    # ---- crashes
    def test_the_game_goes_on_while_dotnet_cleans_up_its_memory(self):
        said = []
        self.assertEqual(godot_run.crashes(self.game, 1, said.append), 0, said)
        self.assertEqual(len(said), 5, said)
        self.assertFalse((self.game / "Assets/Tests/LongRun.cs").exists())

    # ---- setup
    def test_setup_remakes_what_godot_writes_and_then_has_nothing_to_do(self):
        (self.game / "project.godot").unlink()
        shutil.rmtree(self.game / "Assets/Scenes")
        for uid in (self.game / "Assets").rglob("*.uid"):
            uid.unlink()
        game = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        (self.game / "game.json").write_text(json.dumps(dict(game, title='My "Game" \u00e9')), encoding="utf-8")
        written = godot_run.setup(self.game)
        self.assertEqual(written[:2], ["project.godot", "Assets/Scenes/Boot.tscn"])
        self.assertIn('config/name="My \\"Game\\" \u00e9"', (self.game / "project.godot").read_text(encoding="utf-8"))
        for uid in (TEMPLATE / "Assets").rglob("*.uid"):
            self.assertTrue((self.game / uid.relative_to(TEMPLATE)).is_file(), uid.name)
        self.assertFalse((self.game / ".godot").exists())
        self.assertEqual(godot_run.setup(self.game), [])
        self.assertEqual(self.tier(), (True, "godot 4.8.0: 4/4 boot tests"))

    def test_setup_leaves_the_game_alone_when_something_is_wrong(self):
        self.change("Assets/Game/Boot.cs", 'runner.Name = "SimRunner";', 'runner.Name = "SimRunner"')
        (self.game / "project.godot").unlink()
        with self.assertRaisesRegex(godot_run.Problem, "does not build"):
            godot_run.setup(self.game)
        self.assertFalse((self.game / "project.godot").exists())

    def test_setup_does_not_overwrite_a_boot_scene_that_is_something_else(self):
        self.change("Assets/Scenes/Boot.tscn", 'script = ExtResource("1_fqlpf")\n', "")
        before = (self.game / "Assets/Scenes/Boot.tscn").read_bytes()
        with self.assertRaisesRegex(godot_run.Problem, "is there but does not start Boot.cs"):
            godot_run.setup(self.game)
        self.assertEqual((self.game / "Assets/Scenes/Boot.tscn").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
