"""Tests for starting Godot (C8, C24): tools/godot_run.py, the Godot tier of tools/checks.py
and the Godot files of the template.

Everything but the last class runs without Godot. GodotRunTests breaks a copy of the template on purpose, one way at a
time, and starts it in the real engine; it is skipped when there is no Godot here or dotnet is not installed.
"""
import concurrent.futures
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"

sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "hooks")]
import checks  # noqa: E402
import godot_run  # noqa: E402
import protect_tests  # noqa: E402  (not a test: the hook that keeps everybody but Godot away from its files)
import running  # noqa: E402
from studio_case import GODOT  # noqa: E402

HEADER = "Godot Engine v4.8.stable.mono.official.6b1d9928d - https://godotengine.org\n\n"


# What Godot 4.8 prints when it crashes
TRACE = ("\n================================================================\nhandle_crash: Program crashed with signal 11\n"
         "Engine version: Godot Engine v4.8.stable.mono.official (6b1d9928daae3867beddb1110a99468b4b09cf34)\n"
         "Dumping the backtrace. Please include this when reporting the bug on: https://github.com/godotengine/godot/issues\n"
         "Load address: 7fbfdd800000\n\n[1] 7efbfec3384c (libcoreclr.so+63384c) - libcoreclr.so(+0x63384c) [0x7efbfec3384c]\n"
         "-- END OF C++ BACKTRACE --\n================================================================\n")


def ran(code=0, out=HEADER, err="", seconds=1.0):
    return godot_run.Ran(code, out, err, seconds)


class TempFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


def hear_who_stops_it(test):
    """A shell starts what it puts into the background deaf to Ctrl+C, and `nohup` what it starts to a terminal that is closed. These tests
    may be there."""
    for number in (signal.SIGINT, *godot_run.STOPS):
        test.addCleanup(signal.signal, number, signal.signal(number, signal.default_int_handler if number == signal.SIGINT else signal.SIG_DFL))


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
        self.assertEqual(godot_run.errors(ran(err="MESA-INTEL: warning: Haswell Vulkan support is incomplete\nMESA: error: no\n")), ["MESA: error: no"])

    def test_what_a_computer_lacks_is_no_error_when_godot_goes_on_without_it(self):
        """GitHub's Windows machine has no Vulkan. The game was drawn all the same, and `play` said that something was wrong."""
        vulkan = ("ERROR: Required Vulkan instance extension VK_KHR_surface not found.\n"
                  "   at: _initialize_instance_extensions (drivers/vulkan/rendering_context_driver_vulkan.cpp:494)\n"
                  "ERROR: Condition \"err != OK\" is true. Returning: err\n   at: initialize (drivers/vulkan/rendering_context_driver_vulkan.cpp:918)\n")
        drawn = "WARNING: Your video card drivers seem not to support Vulkan, switching to Direct3D 12.\n     at: x (platform/windows/x.cpp:1)\n"
        sound = ("ALSA lib confmisc.c:855:(parse_card) cannot find card '0'\n"
                 "ERROR: Condition \"status < 0\" is true. Returning: ERR_CANT_OPEN\n   at: init_output_device (drivers/alsa/audio_driver_alsa.cpp:97)\n")
        silent = "WARNING: All audio drivers failed, falling back to the dummy driver.\n     at: initialize (servers/audio/audio_driver.cpp:244)\n"
        x11 = "ERROR: X11 Display is not available\n   at: DisplayServerX11 (platform/linuxbsd/x11/display_server_x11.cpp:7005)\n"  # but Wayland is
        wayland = "WARNING: Display driver x11 failed, falling back to wayland.\n     at: create (servers/display/display_server.cpp:1)\n"
        for lacks, instead in ((vulkan, drawn), (sound, silent), (vulkan + drawn + sound, silent), (x11, wayland)):
            for stream in ("out", "err"):
                with self.subTest(instead, stream=stream):
                    self.assertEqual(godot_run.errors(ran(**{stream: lacks + instead})), [])
                    self.assertTrue(godot_run.errors(ran(**{stream: lacks})))  # and then nothing: the game did not go on
                    self.assertEqual(godot_run.errors(ran(**{stream: lacks + "ERROR: boom\n   at: x (Boot.cs:1)\n" + instead})), ["ERROR: boom"])
        said = []
        godot_run._another_way(ran(out=HEADER + vulkan + drawn, err=sound + silent), said.append)
        self.assertEqual([line.split("says: ")[1][:20] for line in said], ["Your video card driv", "All audio drivers fa"])

    def test_what_macos_says_of_every_window_is_no_error(self):
        """And nothing else is taken for it: a game that broke would pass for a sound one."""
        mac = "2026-12-26 03:00:00.123 Godot[812:9034] "
        its_own = "+[IMKClient subclass]: chose IMKClient_Modern"
        for line, counts in ((mac + its_own, False), (mac + "+[IMKInputSession subclass]: chose IMKInputSession_Modern", False),
                             (mac + "error messaging the mach port for IMKCFRunLoopWakeUpReliable", False),
                             ("ERROR: timeout waiting for fence\n   at: wait (drivers/metal/rendering_device_driver_metal3.cpp:58)", False),
                             ("ERROR: timeout waiting for fences of mine", True), ("SCRIPT ERROR: timeout waiting for fence", True),
                             ("ERROR: " + mac + its_own, True), (mac + its_own + ": it failed", True), (its_own, True),
                             (mac + "-[IMKClient subclass]: unrecognized selector", True), (mac + "Metal: out of memory", True)):
            with self.subTest(line):
                self.assertEqual(godot_run.errors(ran(err=line + "\nERROR: boom\n")), [line] * counts + ["ERROR: boom"])

    def test_of_an_endless_output_the_beginning_and_the_end_are_shown(self):
        self.assertEqual(godot_run._shortened("one\ntwo"), "one\ntwo")
        said = godot_run._shortened("\n".join(f"{n} " + "x" * 9000 for n in range(5000))).split("\n")
        self.assertEqual([line.split(" ")[0] for line in said], [*map(str, range(30)), "...", *map(str, range(4970, 5000))])
        self.assertEqual(said[30], "... 4940 more lines ...")
        self.assertLess(max(map(len, said)), 410)


class VerdictTests(unittest.TestCase):
    def test_a_sound_run(self):
        self.assertIsNone(godot_run.verdict(ran(), "the import"))

    def test_exit_code_0_does_not_make_up_for_an_error(self):
        self.assertEqual(godot_run.verdict(ran(err="ERROR: a\nERROR: b\n"), "the import"), "the import printed errors: ERROR: a (+1 more)")

    def test_what_the_crash_handler_prints_is_no_error_of_the_games(self):
        for out in (TRACE, "=" * 64 + "\n", TRACE.replace("handle_crash", "CrashHandlerException")):
            self.assertEqual(godot_run.verdict(ran(-6, err=out), "the import"), "the import crashed (exit code -6)")
            self.assertEqual(godot_run.errors(ran(-6, err="ERROR: a\n" + out)), ["ERROR: a"])
            self.assertNotEqual(godot_run.errors(ran(0, err=out)), [], "one that goes on after such words is not sound")

    def test_an_exit_code_other_than_0(self):
        self.assertEqual(godot_run.verdict(ran(1), "the import"), "the import exited 1")

    def test_a_crash_is_called_a_crash(self):
        for code in (132, 134, 139, -11, 0xC0000005):  # Linux through a shell, Linux, Windows
            self.assertEqual(godot_run.verdict(ran(code), "the import"), f"the import crashed (exit code {code})")
        self.assertEqual(godot_run.verdict(ran(-11, err="ERROR: a\n"), "the import"),
                         "the import crashed (exit code -11) and printed errors: ERROR: a")

    def test_the_time_limit(self):
        self.assertEqual(godot_run.verdict(ran(None, seconds=120.2), "the boot test"), "the boot test did not end by itself within 120 seconds")

    def test_silence_proves_nothing(self):
        # Godot always says its name first. When that did not come through, no error could have either.
        for out in ("", "something else\n"):
            self.assertIn("nothing is proven", godot_run.verdict(ran(out=out), "the import"))


class BuildTests(unittest.TestCase):
    """What is said of a build that failed. The texts are what .NET 10 printed."""

    def test_without_the_internet_it_says_what_the_first_build_needs(self):
        """It said that an SDK could not be resolved, and nobody took that for a missing connection. A mistake in the game is none."""
        for said, fetches in (('Game.csproj : error : Could not resolve SDK "Godot.NET.Sdk". Exactly one of the probing messages below', True),
                              ("Game.csproj : error NU1301: Unable to load the service index for source https://api.nuget.org/v3/index.json", True),
                              ("World.cs(7,5): error CS1002: ; expected", False)):
            printed = "%s [%s]\n" % (said, TEMPLATE / "Game.csproj")
            with self.subTest(said), mock.patch.object(shutil, "which", return_value="dotnet"), \
                    mock.patch.object(godot_run, "run", return_value=ran(1, out=printed * 2)):
                told = godot_run.build(TEMPLATE)
            self.assertTrue(told.startswith("the game does not build: " + said), told)
            self.assertEqual("from nuget.org. It needs the internet, and an agent's sandbox may keep it off" in told, fetches)


    def test_each_error_is_said_once_with_its_first_place_and_none_is_left_out(self):
        """Three were said, and they could be one name that is missing in three places."""
        folder = Path(TEMPLATE).resolve()
        lines = [f"{folder / 'Boot.cs'}({n},5): error CS1061: 'View' does not contain a definition for '{name}' and no accessible extension method "
                 f"'{name}' accepting a first argument (are you missing a using directive?) [{folder / 'Game.csproj'}]\n    12 Error(s)"
                 for name in ("Box", "Angle", "Words", "Sound") for n in (1, 2, 3)]
        self.assertEqual(godot_run.build_errors("\n".join(lines * 2), TEMPLATE), " | ".join(
            f"Boot.cs(1,5): error CS1061: 'View' does not contain a definition for '{name}' (and 2 more of these)" for name in ("Box", "Angle", "Words", "Sound")))
        self.assertTrue(godot_run.build_errors("\n".join(f"A.cs({n},1): error CS1: {n}" for n in range(15)), TEMPLATE).endswith("CS1: 11 | and 3 others"))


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
        for limit in (2, 20):  # once more on a computer that is too busy to start both within the first
            started = time.monotonic()
            r = godot_run.run([sys.executable, "-c", parent, child, str(alive)], self.tmp, limit)
            if alive.exists():
                break
        self.assertIsNone(r.code)
        self.assertLess(time.monotonic() - started, limit + 13)
        self.assertTrue(alive.exists(), "the program it started never ran, so this proves nothing")
        self.has_ended(alive)

    def has_ended(self, alive):
        """The program that writes a number into this file all the time does so no more. When its end came between the opening and the writing,
        the file is empty from then on, and Windows can take its time for that."""
        time.sleep(0.3)
        last = alive.read_text()
        time.sleep(0.5)
        self.assertIn(alive.read_text(), (last, ""), "what it started is still running")

    def test_the_lines_are_handed_on_while_the_program_still_runs(self):
        # The program goes on only when the line that it printed has come through.
        go = self.tmp / "go"
        program = ("import os, sys, time\nprint('first', flush=True)\nprint('WARNING: \\x1b[1mloud\\x1b[0m', file=sys.stderr, flush=True)\n"
                   "ends = time.time() + 20\nwhile not os.path.exists(sys.argv[1]) and time.time() < ends:\n    time.sleep(0.01)\n"
                   "print('went on' if time.time() < ends else 'nobody came')\nprint('without an end', end='')\n")
        seen = []

        def watch(line):
            seen.append(line)
            if len(seen) == 2:
                go.touch()
        r = godot_run.run([sys.executable, "-c", program, str(go)], self.tmp, 60, watch)
        self.assertEqual((r.code, r.out, r.err), (0, "first\nwent on\nwithout an end", "WARNING: loud\n"))
        self.assertEqual(sorted(seen), ["WARNING: loud", "first", "went on"])

    def test_who_watches_can_cut_the_time_short_but_not_make_it_longer(self):
        program = "import time\nprint('ERROR: x', flush=True)\ntime.sleep(30)\n"
        for limit, given in ((60, 0.3), (1, 60)):
            started = time.monotonic()
            r = godot_run.run([sys.executable, "-c", program], self.tmp, limit, lambda line: given)
            self.assertEqual((r.code, r.out), (None, "ERROR: x\n"))
            self.assertLess(time.monotonic() - started, 15)

    def test_a_program_that_only_repeats_itself_is_ended(self):
        # As Godot's import once did: it named the same picture every second, for ten minutes and more.
        r = godot_run.run([sys.executable, "-c", "import time\nwhile True:\n    print('volume.png', flush=True); time.sleep(0.1)\n"], self.tmp, 60, quiet=1)
        self.assertIsNone(r.code)
        self.assertLess(r.seconds, 40)
        # With a clock of our own: one that says something new goes on.
        for line, code, ended in (("volume.png", None, 11), ("picture %d", 0, 50)):
            clock, file = [0], self.tmp / "out"

            def wait(seconds):
                clock[0] += 1
                with open(file, "a", encoding="utf-8") as out:
                    out.write((line % clock[0] if "%" in line else line) + "\n")
                if clock[0] < 50:
                    raise subprocess.TimeoutExpired("godot", seconds)
                return 0
            file.write_text("", encoding="utf-8")
            with mock.patch.object(godot_run.time, "monotonic", lambda: clock[0]):
                watched = godot_run._Watched(file, None)
                self.addCleanup(watched.file.close)
                self.assertEqual((godot_run._wait(mock.Mock(wait=wait), 100, [watched], 10), clock[0]), (code, ended))

    @unittest.skipIf(os.name == "nt", "Windows ends such a program without a word to it")
    def test_what_was_started_is_ended_too_when_somebody_ends_this_program(self):
        # An agent's shell does that when its own time is over, and Godot went on for as long as it liked.
        alive = self.tmp / "alive"
        tool = "import sys\nsys.path.insert(0, sys.argv[1])\nimport godot_run\ngodot_run.run([sys.executable, '-c', *sys.argv[2:]], '.', 60)\n"
        child = "import sys, time\nfor n in range(1200):\n    open(sys.argv[1], 'w').write(str(n)); time.sleep(0.05)\n"
        process = subprocess.Popen([sys.executable, "-c", tool, str(ROOT / "tools"), child, str(alive)])
        self.addCleanup(process.kill)
        ends = time.monotonic() + 30
        while not alive.exists() and time.monotonic() < ends:
            time.sleep(0.05)
        process.terminate()
        self.assertEqual(process.wait(30), 128 + signal.SIGTERM)
        self.has_ended(alive)


    def test_what_was_started_ends_too_when_this_program_is_killed(self):
        """The window is closed, or a limit ends the command: it can do nothing any more, and its Godots went on until their tests ended."""
        alive = self.tmp / "alive"
        tool = ("import sys\nsys.path.insert(0, sys.argv[1])\nimport godot_run\n"
                "between = 'import subprocess, sys; subprocess.run([sys.executable, *sys.argv[1:]])'\n"
                "godot_run.run([sys.executable, '-c', between, '-c', *sys.argv[2:]], '.', 60)\n")
        child = "import sys, time\nfor n in range(1200):\n    open(sys.argv[1], 'w').write(str(n)); time.sleep(0.05)\n"
        process = subprocess.Popen([sys.executable, "-c", tool, str(ROOT / "tools"), child, str(alive)])
        self.addCleanup(process.kill)
        ends = time.monotonic() + 30
        while not alive.exists() and time.monotonic() < ends:
            time.sleep(0.05)
        process.kill()
        process.wait(30)
        self.has_ended(alive)

    def test_what_a_program_leaves_running_on_purpose_goes_on_after_it_as_before(self):
        alive = self.tmp / "alive"
        child = "import sys, time\nfor n in range(40):\n    open(sys.argv[1], 'w').write(str(n)); time.sleep(0.05)\n"
        starts = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', *sys.argv[1:]])"
        godot_run.run([sys.executable, "-c", starts, child, str(alive)], self.tmp, 60)
        ends = time.monotonic() + 30
        while (not alive.exists() or alive.read_text() != "39") and time.monotonic() < ends:
            time.sleep(0.05)
        self.assertEqual(alive.read_text(), "39")


class LeftBehindTests(TempFolder):
    """The temporary folders of commands that were killed."""

    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, tempfile, "tempdir", tempfile.tempdir)
        tempfile.tempdir = str(self.tmp)
        self.game = self.tmp / "a game"
        self.game.mkdir()
        (self.game / "game.json").write_text("{}", encoding="utf-8")

    def other(self):
        """Another program that has a copy of a game in such a folder, as tools/checks.py makes it. Returns (it, the folder)."""
        code = ("import sys, tempfile, time\nsys.path.insert(0, sys.argv[1])\nimport godot_run\nfrom pathlib import Path\n"
                "tempfile.tempdir = sys.argv[2]\nwork = Path(tempfile.mkdtemp(prefix='studio-godot-'))\ngodot_run.copy(sys.argv[3], work / 'game')\n"
                "print(work, flush=True)\nsys.stdin.readline()\n")
        process = subprocess.Popen([sys.executable, "-c", code, str(ROOT / "tools"), str(self.tmp), str(self.game)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        return process, Path(process.stdout.readline().decode().strip())

    def test_the_next_run_takes_away_what_a_killed_one_has_left_and_nothing_that_is_in_use(self):
        killed, left = self.other()
        killed.kill()
        killed.wait()
        nobody_knows = self.tmp / "studio-godot-of-somebody"
        nobody_knows.mkdir()
        at_work, used = self.other()
        self.assertFalse(left.exists(), "that one has taken it away")
        with godot_run._Work() as work:
            self.assertTrue((used / "game" / "game.json").is_file(), "its program is at work")
            self.assertTrue(nobody_knows.is_dir(), "nothing says that it was one of ours")
            self.assertTrue(work.is_dir())
        at_work.communicate(b"\n")
        self.assertTrue(used.is_dir(), "it has ended without taking its folder away")
        godot_run._clear()
        self.assertFalse(used.exists())
        self.assertEqual(sorted(path.name for path in self.tmp.iterdir()), ["a game", "studio-godot-of-somebody"])

    def test_what_cannot_be_deleted_yet_is_tried_again(self):
        killed, left = self.other()
        killed.kill()
        killed.wait()
        with mock.patch.object(godot_run.shutil, "rmtree"):  # as on Windows, where somebody has a file of it open
            godot_run._clear()
        self.assertTrue(left.is_dir())
        godot_run._clear()
        self.assertEqual([path.name for path in self.tmp.iterdir()], ["a game"])

    def test_an_ordinary_run_leaves_nothing(self):
        with godot_run._Work() as work:
            godot_run.copy(self.game, work / "game")
            self.assertTrue(work.with_name(work.name + ".lock").exists())
        self.assertEqual([path.name for path in self.tmp.iterdir()], ["a game"])
        godot_run.copy(self.game, self.tmp / "studio-else" / "game")
        self.assertEqual(sorted(path.name for path in self.tmp.iterdir()), ["a game", "studio-else"], "only folders with our name get a lock")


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
        def windowless(godot, project_dir, *args, timeout, log=None, watch=None, quiet=None, also=None, stop=None):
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
        self.assertEqual(self.boot(code=1), (False, "the boot test exited 1, although its results say 1/1"))
        self.assertEqual(self.boot(code=139), (False, "Godot itself crashed twice: after its last test (SIGSEGV, exit code 139), and when it was started "
                                                      "again, after its last test (SIGSEGV, exit code 139)"))

    def test_a_run_that_was_cut_off_is_a_fail_whatever_it_left(self):
        self.assertEqual(self.boot(code=None), (False, "the boot test did not end by itself within 1 seconds"))

    def test_exit_code_0_without_results_or_with_old_ones_is_a_fail(self):
        self.assertEqual(self.boot(write=False), (False, "the boot test: it ended without writing its results"))
        self.assertEqual(self.boot(run_id="older"), (False, "the boot test: the results file is of another run"))

    def test_a_failed_test_comes_with_what_godot_printed(self):
        self.assertEqual(self.boot(passed=(False,), code=1, err="ERROR: y\n"),
                         (False, "the boot test: 1 of 1 failed: t; the boot test printed errors: ERROR: y"))
        self.assertEqual(self.boot(passed=(False,), code=1), (False, "the boot test: 1 of 1 failed: t"))

    def test_the_command_names_each_test_and_shows_the_rest_only_when_one_failed(self):
        def boot_test(godot, made, work, watch, only, game):
            for line in (HEADER + "tuning:  (defaults)\n  PASS  the game starts\n  FAIL  the ball moves: it did not\nERROR: x\n").split("\n"):
                self.assertIsNone(watch(line))  # a number would end the run
            return result
        with mock.patch.object(godot_run, "binary", return_value="godot"), mock.patch.object(godot_run, "prepare", return_value=None), \
                mock.patch.object(godot_run, "boot_test", boot_test):
            result, said = (True, "2/2"), []
            self.assertEqual(godot_run.boot(TEMPLATE, said.append), "2/2")
            self.assertEqual(said, ["  PASS  the game starts", "  FAIL  the ball moves: it did not"])
            result = (False, "the boot test: 1 of 2 failed")
            with self.assertRaisesRegex(godot_run.Problem, "^the boot test: 1 of 2 failed$") as e:
                godot_run.boot(TEMPLATE, said.append)
            self.assertEqual(e.exception.said, "tuning:  (defaults)\nERROR: x")


HEADER_TOO = "print(%r, flush=True)\n" % HEADER
PLAYS = """
import json, os, sys, time
at, of, path, only = os.environ["STUDIO_BOOT_PART"].split("\\n", 3)
at, of, names = int(at), int(of), list("abcd")
open(path, "w").write("\\0".join(names))
tests = []
for n, name in enumerate(names[at::of]):
    %s
    print("  PASS  " + name, flush=True)
    tests.append({"name": name, "passed": True, "message": ""})
json.dump({"run": sys.argv[2], "total": len(tests), "passed": len(tests), "tests": tests}, open(sys.argv[1], "w"))
"""


class PartsTests(TempFolder):
    """Several Godots play the boot test side by side, each a part of its list: here each is a function that does what BootTest.cs does."""
    NAMES = ["a", "b", "c", "d", "e", "f", "g"]

    def setUp(self):
        super().setUp()
        self.made, self.work, self.told, self.dies = self.tmp / "game", self.tmp / "work", [], {}
        self.game = None
        self.work.mkdir()
        self.write("".join(f'            Test("{name}", t => t.X()),\n' for name in self.NAMES))

    def write(self, tests, text="        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =\n        {\n%s        };\n"
                                "            foreach (KeyValuePair<string, Func<BootTest, Task>> test in All)\n"):
        (self.made / "Assets/Tests").mkdir(parents=True, exist_ok=True)
        (self.made / "Assets/Tests/BootTest.cs").write_text(text % tests, encoding="utf-8")

    def godot(self, godot, made, *args, timeout, log, watch, quiet, also, stop):
        """`dies` says of a test what happens there: how the Godot ends, what it prints, and what it leaves of its results."""
        given = dict(a[2:].split("=", 1) for a in args if "=" in a)
        self.told.append((made, given["results"], given["run"], str(log), also["HOME"]))
        self.assertTrue((Path(made) / "Assets/Tests/BootTest.cs").is_file())
        self.assertEqual({also[name] for name in godot_run.PERSONS}, {also["HOME"]})
        self.assertTrue(Path(also["HOME"]).is_dir())
        part = self.part = also["STUDIO_BOOT_PART"]  # the others may be here at the same time
        self.limits = quiet.__self__.limit  # of _Signs.still
        self.at_work.append(1)
        self.together.append(len(self.at_work))
        time.sleep(0.01)
        self.at_work.pop()
        at, of, path, only = (part or f"0\n1\n{self.tmp / 'unasked'}\n").split("\n", 3)
        names = [name for name in self.NAMES if only.lower() in name.lower()]
        Path(path).write_bytes("\0".join(names).encode("utf-8"))
        tests, err, code = [], "", 0
        for name in names[int(at)::int(of)]:
            how = self.dies.get(name, {})
            if how.get("first") and not str(given["results"]).startswith(str(self.work / str(int(at) + 1) / "results")):
                how = {}  # only at the first go
            if "code" in how:
                return ran(how["code"], err=how.get("err", ""))
            err += how.get("err", "")
            code = how.get("at_the_end", code)
            if "left out" in how:
                continue
            ok = "why" not in how
            code = code if ok else 1
            watch(("  PASS  " if ok else "  FAIL  ") + name)
            tests.append({"name": name, "passed": ok, "message": how.get("why", "")})
        watch(f"the end of {at}")
        Path(given["results"]).write_text(json.dumps({"run": given["run"], "total": len(tests), "passed": sum(t["passed"] for t in tests), "tests": tests}),
                                          encoding="utf-8")
        return ran(code, err=err)

    def boot(self, processors=3, watch=None, only="", **dies):
        shutil.rmtree(self.work)
        self.work.mkdir()
        self.told, self.dies, self.at_work, self.together = [], dies, [], []
        godot_run._divisible(self.made)
        with mock.patch.object(godot_run, "windowless", self.godot), mock.patch.object(godot_run, "_at_once", self.at_once(processors)):
            return godot_run.boot_test("godot", self.made, self.work, watch, only, self.game)

    def at_once(self, processors):
        really = godot_run._at_once

        def at_once(made):
            with mock.patch.object(godot_run.os, "cpu_count", return_value=processors):
                return really(made)
        return at_once

    def test_each_test_is_played_once_and_the_whole_list_is_counted(self):
        said = []
        self.assertEqual(self.boot(watch=said.append), (True, "7/7"))
        self.assertGreater(len(self.told), 1)
        self.assertEqual(sorted(said[:7]), ["  PASS  " + name for name in self.NAMES])
        self.assertEqual(said[7:], [f"the end of {n}" for n in range(len(self.told))], "what else was printed comes at the end, in order")

    def test_no_godot_writes_where_another_one_or_the_person_does(self):
        self.boot()
        for of_each in zip(*self.told):
            self.assertEqual(len(set(map(str, of_each))), len(self.told), of_each)

    def test_a_name_may_hold_any_sign(self):
        self.write('            Test("...", t => t.X()),\n' * 3)
        with mock.patch.object(self, "NAMES", ["a\r\nb", "c\rd", "\u00e4 \U0001f438"]):
            self.assertEqual(self.boot(), (True, "3/3"))

    def test_no_path_in_a_copy_is_longer_than_in_the_game_that_was_built(self):
        self.boot()  # Windows takes 260 signs, and a build that just fitted has to run, too
        copies = [Path(made) for made, *_ in self.told if Path(made) != self.made]
        self.assertEqual(len(copies), len(self.told) - 1, "one of them, and no other one, plays the game itself, whichever comes first")
        for copy in copies:
            self.assertLessEqual(len(str(copy.relative_to(self.work))), len("game"))

    def test_there_are_no_more_of_them_than_tests(self):
        self.write('            Test("a", t => t.X()),\n            // Test("b", t => t.X()),\n')
        with mock.patch.object(self, "NAMES", ["a"]):
            self.assertEqual(self.boot(processors=64), (True, "1/1"))
        self.assertEqual(len(self.told), 1)

    def test_a_file_with_tests_that_nobody_has_played_is_red_and_is_named(self):
        place = self.made / "Assets/Tests/ForestTest.cs"
        place.write_text('            Test("c", t => t.X()),\n            Test("deer", t => t.X()),\n', encoding="utf-8")
        ok, text = self.boot()
        self.assertFalse(ok)
        self.assertRegex(text, "^the boot test: 1 tests were never run, such as 'deer' in ForestTest.cs: ")
        self.assertTrue(self.boot(only="c")[0], "with --only nobody has asked for it")
        with mock.patch.object(self, "NAMES", [*self.NAMES, "deer"]):
            self.assertEqual(self.boot(), (True, "8/8"))
            self.assertEqual(godot_run._named(self.made), self.NAMES[:-1] + ["c", "deer"])

    def test_a_part_that_fails_is_named_with_what_was_said_there(self):
        self.assertEqual(self.boot(b=dict(why="it did not"), e=dict(why="nor this")), (
            False, "the boot test: 2 of 7 failed: b (it did not) | e (nor this); 6 Godots share the list, so a test may not count on one before it"))
        self.assertEqual(self.boot(c=dict(code=139, err="ERROR: x\n")), (
            False, "the boot test: it ended without writing its results (it stood at: c); the boot test crashed (exit code 139) and printed errors: ERROR: x"))
        self.assertEqual(self.boot(b=dict(code=None), a=dict(why="no")), (
            False, "the boot test: 1 of 7 failed: a (no); the boot test did not end by itself within 1 seconds (it stood at: b) when it was played once more, "
                   "alone: it hangs, or this computer is very busy; 6 Godots share the list, "
                   "so a test may not count on one before it"))
        self.assertEqual(self.boot(c=dict(code=0)), (False, "the boot test: it ended without writing its results (it stood at: c)"))
        ok, text = self.boot(b=dict(err="ERROR: x\n"))
        self.assertFalse(ok)
        self.assertRegex(text, r"^the boot test printed errors: ERROR: x, although its results say \d/\d$")

    def test_a_godot_that_crashes_by_itself_is_started_once_more_and_the_line_says_so(self):
        """A frog game's boot test ended so once in nine, and an agent looked for ten minutes for a fault of the game's."""
        self.game, said = self.tmp / "its home", []
        for code, err, name in ((-6, TRACE, "SIGSEGV"), (139, "", "SIGSEGV"), (0xC0000005, "", "access violation")):
            ok, text = self.boot(watch=said.append, c=dict(code=code, err=err, first=True))
            self.assertTrue(ok, text)
            count, trace = re.fullmatch(r'(7/7); Godot itself crashed once, while it played "c" \(%s, exit code %d\), and was started again\. %s: (.*)'
                                        % (name, code, "Its trace" if err else "What it printed"), text).groups()
            file = next((self.game / godot_run.CRASHES).iterdir())
            self.assertEqual(trace, godot_run.factory_common.typed(file.resolve()))
            self.assertIn(err, file.read_text(encoding="utf-8"))
            file.unlink()
            self.assertEqual(len(self.told), 7, "only its own part is played again")
            for of_each in zip(*self.told):
                self.assertIn(len(set(map(str, of_each))), (6, 7), "a second go finds nothing that the first has left")
            self.assertEqual(len({home for *_, home in self.told}), 7)
            self.assertEqual(sorted(line for line in said if line.startswith("  PASS")), ["  PASS  " + name for name in self.NAMES], "no line comes twice")
            said.clear()

    def test_a_game_that_crashes_godot_each_time_stays_red(self):
        self.game = self.tmp / "its home"
        ok, text = self.boot(c=dict(code=-11, err=TRACE))
        self.assertFalse(ok)
        self.assertRegex(text, r'^Godot itself crashed twice: while it played "c" \(SIGSEGV, exit code -11\), and when it was started again, '
                               r'while it played "c" \(SIGSEGV, exit code -11\)\. Its trace: \S*')
        self.assertEqual(len(self.told), 7)
        self.assertEqual(next((self.game / godot_run.CRASHES).iterdir()).read_text(encoding="utf-8").count("handle_crash"), 2)
        ok, text = self.boot(**{name: dict(code=-11) for name in self.NAMES})
        self.assertFalse(ok)
        self.assertEqual(text.count("crashed twice"), 1)
        self.assertRegex(text, r"5 more of the 6 Godots did the same$")

    def test_two_godots_that_crash_in_one_boot_test_are_no_pass_unless_both_were_seen_to_the_end_the_second_time(self):
        once, twice = dict(code=-11, err=TRACE, first=True), dict(code=-11, err=TRACE)
        ok, text = self.boot(a=once, b=once)
        self.assertTrue(ok, text)
        self.assertEqual((text[:4], text.count("crashed once")), ("7/7;", 2))
        for dies, said in ((dict(a=twice, b=once), ["crashed twice", "crashed once"]), (dict(a=twice, b=twice), ["crashed twice", "1 more of the 6 Godots"]),
                           (dict(a=once, b=dict(code=-9)), ["crashed once", "it stood at: b"]),
                           (dict(a=once, b=dict(code=-11, err="ERROR: x\n" + TRACE)), ["crashed once", "ERROR: x"]),
                           (dict(a=dict(code=-11, err="ERROR: x\n"), b=dict(code=-11, err="ERROR: x\n")), ["it stood at: a", "it stood at: b"]),
                           (dict(a=dict(at_the_end=-11), b=dict(at_the_end=-11)), ["crashed twice", "1 more of the 6 Godots"])):
            with self.subTest(said):
                ok, text = self.boot(**dies)
                self.assertFalse(ok, text)
                for words in said:
                    self.assertIn(words, text)

    def test_windows_says_a_crash_with_an_exit_code_of_its_own(self):
        """Once Godot's crash handler has spoken there, the program ends with 1, or with 3 as abort() does, and not with a number from 0xC0000000."""
        handler = TRACE.replace("handle_crash", "CrashHandlerException")
        for code in (1, 3):
            for err in (handler, handler.replace(" with signal 11", "")):
                with self.subTest(code=code, err=err[:200]):
                    ok, text = self.boot(c=dict(code=code, err=err, first=True))
                    self.assertTrue(ok, text)
                    self.assertRegex(text, r'^7/7; Godot itself crashed once, while it played "c" \(.+, exit code %d\), and was started again' % code)
                    ok, text = self.boot(c=dict(code=code, err=err))
                    self.assertFalse(ok)
                    self.assertIn("Godot itself crashed twice", text)
                    ok, text = self.boot(a=dict(why="no"), g=dict(code=code, err=err))
                    self.assertNotIn("Godot itself", text, "a red test before it")
            self.assertEqual(godot_run.verdict(ran(code, err=handler), "the import"), "the import crashed (exit code %d)" % code)
            self.assertEqual(godot_run.verdict(ran(code), "the import"), "the import exited %d" % code)
            self.assertNotIn("Godot itself", self.boot(c=dict(code=code))[1])

    def test_nothing_else_is_tried_twice(self):
        for why, dies in {"a red test": dict(c=dict(why="no")), "a red test before the crash": dict(a=dict(why="no"), g=dict(code=-11, err=TRACE)),
                          "an error": dict(c=dict(err="ERROR: x\n")), "an error before the crash": dict(c=dict(code=-11, err="ERROR: x\n" + TRACE)),
                          "C# that ends the program": dict(c=dict(code=-6, err="Fatal error.\nSystem.AccessViolationException: x\n" + TRACE)),
                          "time that ran out": dict(c=dict(code=None, err=TRACE)), "another exit code": dict(c=dict(code=1)),
                          "no results": dict(c=dict(code=0)), "somebody has ended it": dict(c=dict(code=-9))}.items():
            with self.subTest(why):
                for how in dies.values():
                    how["first"] = True
                ok, text = self.boot(**dies)
                self.assertFalse(ok)
                self.assertEqual(len(self.told), 6, text)
                self.assertNotIn("Godot itself", text)

    def test_a_part_whose_time_ran_out_is_played_once_more_alone_and_the_line_says_that_the_computer_is_busy(self):
        """A mend of 44 seconds needed 25 minutes: five of eight Godots were only slow beside everything else."""
        slow = dict(code=None, first=True)
        self.assertEqual(self.boot(b=slow), (True, "7/7; this computer is very busy: the time of 1 of the 6 Godots ran out (at: b), and alone it came to its end"))
        self.assertEqual(self.boot(b=slow, c=slow, e=slow), (
            True, "7/7; this computer is very busy: the time of 3 of the 6 Godots ran out (at: b | c | e), and alone each came to its end"))
        self.assertEqual((len(self.told), self.together[6:]), (9, [1, 1, 1]), "each after all the others, and alone")
        self.assertEqual(len({home for *_, home in self.told}), 9, "a second go finds nothing that the first has left")

    def test_a_part_that_hangs_is_red_and_the_others_that_hang_are_not_waited_for_a_second_time(self):
        ok, text = self.boot(**{name: dict(code=None) for name in self.NAMES})
        self.assertFalse(ok)
        self.assertEqual(text.count("it stood at: "), 6)
        self.assertEqual(text.count("(it stood at: a) when it was played once more, alone: it hangs, or this computer is very busy"), 1)
        self.assertEqual((len(self.told), self.limits), (7, godot_run.BOOT_LIMIT / 2))
        self.NAMES = ["a"]
        self.write('            Test("a", t => t.X()),\n')
        self.assertFalse(self.boot(a=dict(code=None))[0])
        self.assertEqual(len(self.told), 1, "one that was alone from the beginning")

    def really(self, program, *limits):
        """The same with programs that really run, and limits of so many seconds."""
        def windowless(godot, made, *args, timeout, log, watch, quiet, also, stop):
            given = dict(a[2:].split("=", 1) for a in args if "=" in a)
            return godot_run.run([sys.executable, "-c", HEADER_TOO + program, given["results"], given["run"]], self.tmp, timeout, watch, quiet, also, stop)
        godot_run._divisible(self.made)
        with mock.patch.object(godot_run, "windowless", windowless), mock.patch.object(godot_run, "BOOT_LIMIT", limits[0]), \
                mock.patch.object(godot_run, "BOOT_SLOW", limits[1]), mock.patch.object(godot_run, "_at_once", self.at_once(1)):
            started = time.monotonic()
            return (*godot_run.boot_test("godot", self.made, self.work), time.monotonic() - started)

    def test_a_godot_that_is_slow_goes_on_as_long_as_a_test_ends_anywhere(self):
        """The fox waited 24 minutes: five of eight Godots were ended in the middle of tests that passed."""
        self.write("".join(f'            Test("{name}", t => t.X()),\n' for name in "abcd"))
        ok, text, _ = self.really(PLAYS % "time.sleep(0.5 if at == 0 else 0.25 * n + 1.6 if name == 'd' else 0.5)", 2, 0)
        self.assertEqual((ok, text), (True, "4/4"), "nothing came of the second one for two seconds, and it was not called red")

    def test_what_stands_still_is_stopped_soon_after_the_others_have_ended_and_is_named(self):
        self.write("".join(f'            Test("{name}", t => t.X()),\n' for name in "abcd"))
        ok, text, took = self.really(PLAYS % "time.sleep(60 if name == 'b' else 0)", 1.5, 0)
        self.assertFalse(ok)
        self.assertRegex(text, r"^the boot test did not end by itself within \d seconds \(it stood at: b\) when it was played once more, alone")
        self.assertLess(took, 15)

    def test_a_godot_that_never_ends_behind_its_last_test_is_not_said_to_have_come_to_its_end(self):
        def hangs(*args, **more):
            ended = self.godot(*args, **more)
            return ran(None) if more["also"]["STUDIO_BOOT_PART"].startswith("1\n") else ended
        shutil.rmtree(self.work)
        self.work.mkdir()
        self.told, self.dies, self.at_work, self.together = [], {}, [], []
        godot_run._divisible(self.made)
        with mock.patch.object(godot_run, "windowless", hangs), mock.patch.object(godot_run, "_at_once", self.at_once(3)):
            self.assertEqual(godot_run.boot_test("godot", self.made, self.work), (
                False, "the boot test did not end by itself within 1 seconds when it was played once more, alone: it hangs, or this computer is very busy"))

    def test_what_goes_wrong_at_the_second_go_is_told_and_that_there_was_a_first(self):
        second = dict(c=dict(code=-11, first=True), d=dict(why="no"))
        ok, text = self.boot(**second)
        self.assertFalse(ok)
        self.assertRegex(text, '^the boot test: 1 of 7 failed: d .no.; .*Godot itself crashed once, while it played "c"')

    def test_the_trace_lies_in_the_game_and_not_in_a_copy_that_goes_and_only_the_newest_stay(self):
        home = self.tmp / "games/frog"
        self.game = self.tmp / "games/.worktrees/frog-T-0001/.studio/landing/games/frog"
        for folder in (home, self.game):
            folder.mkdir(parents=True)
            (folder / "Game.csproj").write_text("", encoding="utf-8")
        (home / godot_run.CRASHES).mkdir(parents=True)
        for n in range(12):
            (home / godot_run.CRASHES / f"2026010{n // 10}T00000{n % 10}Z-1-1.txt").write_text("", encoding="utf-8")
        self.assertTrue(self.boot(c=dict(code=-11, err=TRACE, first=True))[0])
        kept = sorted((home / godot_run.CRASHES).iterdir())
        self.assertEqual(len(kept), godot_run.CRASHES_KEPT)
        self.assertIn("handle_crash", kept[-1].read_text(encoding="utf-8"))
        self.assertFalse((self.game / ".studio").exists())

    def test_a_crash_after_an_error_names_what_was_printed_also_when_the_results_are_there(self):
        """Godot crashed at its end, when every test was done."""
        self.game = self.tmp / "its home"
        for how in (dict(code=-11, err="ERROR: x\n" + TRACE), dict(at_the_end=-11, err="ERROR: x\n" + TRACE)):
            ok, text = self.boot(c=how)
            self.assertFalse(ok)
            self.assertEqual(len(self.told), 6)
            self.assertRegex(text, r"crashed \(exit code -11\) and printed errors: ERROR: x.*\. Its trace: ")
            self.assertIn("handle_crash", next((self.game / godot_run.CRASHES).iterdir()).read_text(encoding="utf-8"))
            shutil.rmtree(self.game)

    def test_a_trace_that_could_not_be_written_is_not_named_as_if_it_lay_there(self):
        write = Path.write_text

        def full(path, *given, **how):
            if path.parent.name != "crashes":
                return write(path, *given, **how)
            path.touch()
            raise OSError(28, "No space left on device")
        self.game = self.tmp / "its home"
        with mock.patch.object(Path, "write_text", full):
            ok, text = self.boot(c=dict(code=-11, err=TRACE, first=True))
        self.assertEqual((ok, text), (True, '7/7; Godot itself crashed once, while it played "c" (SIGSEGV, exit code -11), and was started again'))

    def test_a_game_in_which_it_happens_again_is_not_said_to_be_without_fault(self):
        """A fault of the game's that ends Godot only now and then passes at the second go. So the line says when it was not the first time."""
        self.game, again = self.tmp / "its home", r"\. That was crash (\d) in this game within a day, so look for a fault of the game's$"
        once = dict(code=-11, err=TRACE, first=True)
        ok, text = self.boot(c=once)
        self.assertTrue(ok)
        self.assertNotRegex(text, again)
        (first,) = (self.game / godot_run.CRASHES).iterdir()
        first.rename(first.with_name("20260101T000000Z-3-77.txt"))
        self.assertNotRegex(self.boot(c=once)[1], again, "one of long ago does not count")
        an_hour_ago = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() - 3600))
        for file in first.parent.iterdir():
            file.unlink()
        self.boot(c=once)
        (first,) = first.parent.iterdir()  # in a sandbox each run has the same number of a process
        first.rename(first.with_name(an_hour_ago + "-" + first.name.partition("-")[2]))
        ok, text = self.boot(c=once)
        self.assertTrue(ok)
        self.assertEqual(re.search(again, text)[1], "2")
        for file in (self.game / godot_run.CRASHES).iterdir():
            file.unlink()
        ok, text = self.boot(c=once, d=once)  # two Godots of one boot test
        self.assertTrue(ok)
        self.assertEqual(text.count("crashed once"), 2)
        self.assertEqual(re.search(again, text)[1], "2")

    def test_everything_that_a_red_test_says_comes_at_the_first_go(self):
        """Three tests were named, and 200 signs of each: so agents started it all once more to read the rest, two minutes each time."""
        text = self.boot(**{name: dict(why=name * 450) for name in self.NAMES})[1]
        for name in self.NAMES:
            self.assertIn(name * 450, text)

    def test_only_some_of_it_can_be_played_and_no_check_asks_for_that(self):
        names = ["the frog hops", "a log floats", "the frog drowns"]
        self.write("".join(f'            Test("{name}", t => t.X()),\n' for name in names))
        with mock.patch.object(self, "NAMES", names):
            self.assertEqual(self.boot(only="Frog"), (True, "2/2"))
            self.assertEqual(len(self.told), 1)
            self.assertEqual(self.boot(only="bird"), (
                False, "no test of the boot test has 'bird' in its name. These are there: the frog hops | a log floats | the frog drowns"))
            self.assertEqual(self.boot(), (True, "3/3"))
        self.assertNotIn("only", (ROOT / "tools/checks.py").read_text(encoding="utf-8").partition("def godot_tier")[2].partition("\ndef ")[0])
        self.write("")
        with self.assertRaisesRegex(godot_run.Problem, "Leave --only out$"):
            self.boot(only="frog")

    def test_a_busy_computer_gets_more_time_as_long_as_tests_end(self):
        self.boot()
        self.assertEqual(self.limits, 120)
        signs = godot_run._Signs()
        signs.last -= 200
        self.assertTrue(signs.still())
        signs.longest = 60
        self.assertFalse(signs.still(), "each of them has taken a minute here, so this one may take four")

    def test_an_error_that_each_of_them_prints_is_said_once(self):
        ok, text = self.boot(a=dict(err="ERROR: x\n"), b=dict(err="ERROR: x\n"))
        self.assertFalse(ok)
        self.assertEqual(text.count("ERROR: x"), 1)

    def test_a_test_that_nobody_played_is_a_fail(self):
        ok, text = self.boot(c={"left out": True})
        self.assertFalse(ok)
        self.assertRegex(text, r"^the boot test: it played \d tests that are not the \d which it was told to play")

    def test_a_test_file_that_is_written_in_another_way_is_played_in_one_go(self):
        path = self.made / "Assets/Tests/BootTest.cs"
        whole = path.read_text(encoding="utf-8")
        for text in (whole.replace("[] All =", "[] Tests =").replace("in All)", "in Tests)"), whole + whole, whole.replace("in All)", "in Others)"),
                     whole.replace("BootTest, Task>>[] All =", "BootTest, Task>>[] All = new[]"),
                     whole + 'x = All.Length; y = All.Length; Check(All.Length == 7, "a test was lost");\n',  # a test that looks at the whole list
                     whole.replace('            Test("a"', '/*\n            Test("old", t => t.X()),\n*/\n            Test("a"')):
            path.write_text(text, encoding="utf-8")
            self.assertEqual(self.boot(), (True, "7/7"))
            self.assertEqual((len(self.told), path.read_text(encoding="utf-8")), (1, text))
        self.assertEqual(self.part, "", "what somebody else has set does not make it a part")
        path.write_text(whole + "x = All.Length; y = All.Length; (int First, int All) z; z.All = 1; ok = tests.All(t => t.All);\n", encoding="utf-8")
        self.boot()
        self.assertGreater(len(self.told), 1, "another thing of that name")

    def test_a_game_with_what_holds_for_every_game_in_a_file_of_its_own_is_shared_too(self):
        own = '        public static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =\n        {\n            Test("a", t => t.X()),\n        };\n'
        every = ("        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] General =\n        {\n%s        };\n"
                 "        private static KeyValuePair<string, Func<BootTest, Task>>[] All => BootTest.All.Concat(General).ToArray();\n"
                 "            if (BootTest.All.Length == 0) return;\n            foreach (KeyValuePair<string, Func<BootTest, Task>> test in All)\n"
                 "            x = All.Length; y = All.Length;\n") % "".join(f'            Test("{name}", t => t.X()),\n' for name in self.NAMES[1:])
        (self.made / "Assets/Tests/BootTest.cs").write_text(own, encoding="utf-8")
        (self.made / "Assets/Tests/EveryGame.cs").write_text(every, encoding="utf-8")
        self.assertEqual(self.boot(), (True, "7/7"))
        self.assertEqual(len(self.told), 6)
        self.assertEqual((self.made / "Assets/Tests/BootTest.cs").read_text(encoding="utf-8"), own)
        made = (self.made / "Assets/Tests/EveryGame.cs").read_text(encoding="utf-8")
        self.assertIn("StudioListOfTests => BootTest.All.Concat(General).ToArray();\n", made, "the game's own are played too")
        self.assertEqual(made.count("\n"), every.count("\n"))

    def test_the_games_own_test_file_is_not_touched_and_the_lines_of_the_copy_stay_where_they_are(self):
        path = "Assets/Tests/EveryGame.cs"
        before = (TEMPLATE / path).read_bytes()
        with mock.patch.object(godot_run, "import_assets", return_value=None), mock.patch.object(godot_run, "build", return_value=None):
            self.assertIsNone(godot_run.prepare("godot", TEMPLATE, self.tmp / "made"))
        self.assertEqual((TEMPLATE / path).read_bytes(), before)
        old, new = before.decode("utf-8").splitlines(), (self.tmp / "made" / path).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(old), len(new))
        self.assertEqual(len([1 for one, other in zip(old, new) if one != other]), 1, "the template's own list has to be one that can be shared")

    def test_none_of_them_goes_on_when_somebody_stops_it(self):
        # Each Godot is a program that writes as long as it lives. Ctrl+C and the end of an agent's shell reach only the tool.
        for number in (signal.SIGINT, signal.SIGTERM) if os.name != "nt" else ():
            with self.subTest(number):
                alive = self.tmp / f"alive{number}"
                alive.mkdir()
                tool = ("import signal, sys\nsys.path.insert(0, sys.argv[1])\nimport godot_run\nsignal.signal(signal.SIGINT, signal.default_int_handler)\n"
                        "def windowless(godot, made, *args, timeout, log, watch, quiet, also, stop):\n"
                        "    n = also['STUDIO_BOOT_PART'][0]\n"
                        "    return godot_run.run([sys.executable, '-c', sys.argv[2], sys.argv[3] + '/' + n], made, 60, watch, None, also, stop)\n"
                        "godot_run.windowless, godot_run.os.cpu_count = windowless, lambda: 3\n"
                        "godot_run.boot_test('godot', sys.argv[4], sys.argv[5])\n")
                child = "import sys, time\nfor n in range(1200):\n    open(sys.argv[1], 'w').write(str(n)); time.sleep(0.05)\n"
                godot_run._divisible(self.made)
                shutil.rmtree(self.work)
                self.work.mkdir()
                process = subprocess.Popen([sys.executable, "-c", tool, str(ROOT / "tools"), child, str(alive), str(self.made), str(self.work)],
                                           stderr=subprocess.DEVNULL)
                self.addCleanup(process.kill)
                ends = time.monotonic() + 30
                while len(list(alive.iterdir())) < 2 and time.monotonic() < ends:
                    time.sleep(0.05)
                process.send_signal(number)
                self.assertNotEqual(process.wait(30), 0)
                self.assertGreater(len(list(alive.iterdir())), 1)
                before = [path.read_text() for path in sorted(alive.iterdir())]
                time.sleep(0.3)
                self.assertEqual([path.read_text() for path in sorted(alive.iterdir())], before, "a Godot goes on")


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

        def windowless(godot, project_dir, *args, timeout, quiet=None):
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
        with mock.patch.object(godot_run, "windowless", return_value=ran(139)) as windowless, mock.patch.object(godot_run, "build") as build:
            self.assertEqual(godot_run.prepare("godot", self.game(), self.tmp / "made"), "the import crashed (exit code 139)")
        self.assertEqual(windowless.call_count, 1)
        build.assert_not_called()
        self.assertTrue((self.tmp / "made" / "Game.csproj").is_file())

    def test_a_game_without_its_csharp_project(self):
        (self.game() / "Game.csproj").unlink()
        self.assertEqual(godot_run.prepare("godot", self.tmp / "game", self.tmp / "made"), "Game.csproj is missing")

    def test_a_game_that_was_never_set_up(self):
        (self.game() / "project.godot").unlink()
        self.assertEqual(godot_run.prepare("godot", self.tmp / "game", self.tmp / "made"), "the game has no project.godot yet. Run `setup` first")

    def test_what_an_import_complains_of_only_the_first_time_does_not_count(self):
        # Godot begins with what project.godot names, such as a theme with a font or the translations, and makes what that needs only afterwards.
        made, seen = self.tmp / "made", []
        results = [".godot/imported/main.ttf-1.fontdata", "words.csv.import", "words.de.translation"]

        def windowless(godot, project_dir, *args, timeout, quiet=None):
            there = godot_run._names(made, leave_out=lambda path, names: set())
            seen.append([name for name in there if name.startswith((".godot", "words"))])
            for name in (*results, ".godot/imported/main.ttf-1.md5", ".godot/editor/filesystem_cache10"):
                (made / name).parent.mkdir(parents=True, exist_ok=True)
                (made / name).write_text("x", encoding="utf-8")
            return ran(err="" if len(seen) > 1 else "ERROR: Cannot open file 'res://.godot/imported/main.ttf-1.fontdata'.\n")

        with mock.patch.object(godot_run, "windowless", windowless), mock.patch.object(godot_run, "build", return_value=None):
            self.assertIsNone(godot_run.prepare("godot", self.game(), made))
        self.assertEqual(seen, [[], results])  # without the two files that tell Godot what it has done already, or it keeps quiet about it
        self.assertTrue((made / "Game.csproj").is_file())

    def test_godot_is_asked_again_about_a_file_that_it_could_not_import(self):
        # It writes that into the .import file, and from then on neither tries again nor says anything.
        game, made, broken = self.game(), self.tmp / "made", "[remap]\n\nvalid=false\n"
        (game / "notes").mkdir()
        for name, text in (("bad.png.import", broken.replace("\n", "\r\n")), ("good.png.import", '[remap]\n\nimporter="texture"\n'),
                           ("notes/.gdignore", ""), ("notes/old.png.import", broken)):
            (game / name).write_text(text, encoding="utf-8", newline="")

        def windowless(godot, project_dir, *args, timeout, quiet=None):
            self.assertEqual([name for name in godot_run._names(made) if name.endswith(".import")], ["good.png.import", "notes/old.png.import"])
            (made / "bad.png.import").write_text(broken, encoding="utf-8")
            return ran(err="ERROR: a broken picture\n")
        with mock.patch.object(godot_run, "windowless", side_effect=windowless) as windowless:
            self.assertEqual(godot_run.prepare("godot", game, made), "the import printed errors: ERROR: a broken picture")
        self.assertEqual(windowless.call_count, 2)

    def test_an_import_that_stands_still_begins_anew(self):
        made, seen = self.tmp / "made", []

        def windowless(godot, project_dir, *args, timeout, quiet=None):
            seen.append((timeout, quiet, (made / ".godot").exists()))
            (made / ".godot").mkdir(exist_ok=True)
            return ran(None, seconds=61) if len(seen) == 1 else ran()
        with mock.patch.object(godot_run, "windowless", windowless), mock.patch.object(godot_run, "build", return_value=None):
            self.assertIsNone(godot_run.prepare("godot", self.game(), made))
        self.assertEqual(seen, [(3600, 60, False), (3600, 600, False)])  # it may only have been slow, and as long as it names files it goes on
        with mock.patch.object(godot_run, "windowless", return_value=ran(None, seconds=3600)) as windowless:
            self.assertEqual(godot_run.import_assets("godot", made), "the import did not end by itself within 3600 seconds")
        self.assertEqual(windowless.call_count, 1)

    def test_a_folder_that_no_copy_takes_along(self):
        # Git leaves out every bin and obj, and so does the copy. A picture that lies there would be missed in silence.
        game = self.game()
        for name in ("tools/Level.csproj", "tools/obj/Debug/x.cs", "tools/bin/Debug/x.dll", "SimTests/bin/ball.png", "Assets/.old/obj/ball.png"):
            (game / name).parent.mkdir(parents=True, exist_ok=True)
            (game / name).write_text("x", encoding="utf-8")
        with mock.patch.object(godot_run, "import_assets", return_value=None), mock.patch.object(godot_run, "build", return_value=None):
            self.assertIsNone(godot_run.prepare("godot", game, self.tmp / "made"))  # a build has left all that, or Godot does not look there
        (game / "Assets/Models/OBJ/deep").mkdir(parents=True)
        (game / "Assets/Models/OBJ/deep/ship.png").write_text("x", encoding="utf-8")
        with mock.patch.object(godot_run, "windowless", self.fail):
            self.assertRegex(godot_run.prepare("godot", game, self.tmp / "other"),
                             "^Assets/Models/OBJ/deep/ship.png: what lies in a folder called bin or obj is not part of the game.* Give the folder another name$")


class KeptTests(TempFolder):
    """What was made for the last run is taken again only as long as it would come out the same. Godot and .NET are played by functions
    whose work shows all that they were given."""

    def setUp(self):
        super().setUp()
        self.game, self.count = self.tmp / "my game", iter(range(999))
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)
        self.write("Assets/Pictures/a.png", "a picture")
        self.write("godot", "", self.tmp)
        self.net, self.red = "10.0.1", None

    def write(self, name, text, folder=None):
        path = (folder or self.game) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def made(self, **more):
        """What a run makes: (how often something was imported, how often something was built, {name: print} of all that lies there then)."""
        to, done = self.tmp / f"to {next(self.count)}", {"import": 0, "build": 0}

        def of(names):
            return json.dumps(godot_run._prints(to, names))

        def import_assets(godot, folder):
            done["import"] += 1
            names = [name for name in godot_run._names(to, seen=True) if not name.endswith(godot_run.WRITTEN)]
            self.write(".godot/uid_cache.bin", json.dumps(names), to)
            for name in names:
                if name.endswith(".png"):
                    self.write(name + ".import", of([name]), to)
                    self.write(".godot/imported/" + Path(name).name, of([name, "project.godot"]), to)

        def build(folder):
            done["build"] += 1
            self.write(".godot/mono/temp/obj/Debug/Game.cache", "x", to)
            self.write(".godot/mono/temp/bin/Debug/Game.dll", of([name for name in godot_run._names(to) if name.endswith((".cs", ".csproj"))]) + self.net, to)
            return self.red
        with mock.patch.object(godot_run, "import_assets", import_assets), mock.patch.object(godot_run, "build", build), \
                mock.patch.object(godot_run, "dotnet_here", lambda folder: self.net):
            self.assertEqual(godot_run.prepare(self.tmp / "godot", self.game, to, **{"keep": True, **more}), self.red)
        there = godot_run._prints(to, [name for name in godot_run.everything(to) if "/obj/" not in name])
        shutil.rmtree(to)
        return done["import"], done["build"], there

    def again(self, imports, builds, why, **more):
        """One run: what it does, and that the game is then the same as one that was made from nothing."""
        found = self.made(**more)
        self.assertEqual(found[:2], (imports, builds), why)
        self.assertEqual(found[2], self.made(**{**more, "keep": False})[2], why)

    def test_only_the_half_is_made_again_that_something_changed_for(self):
        self.again(1, 1, "the first run")
        self.again(0, 0, "nothing has changed")
        code = self.game / "Assets/Game/Art.cs"
        for name, imports, builds in (("Assets/Game/Art.cs", 0, 1), ("Assets/Sim/World.cs", 0, 1), (godot_run.EVERY_GAME, 0, 1), ("Assets/Pictures/a.png", 1, 0),
                                      (godot_run.SCENE, 1, 0), ("tests/expected.json", 0, 0), ("tickets/T-0001.md", 0, 0), ("tickets/a.cs", 0, 1), ("docs/a.md", 0, 0),
                                      ("Assets/Art/a.svg", 0, 1), ("Assets/Art/b.png", 1, 0), ("Assets/Raw/.gdignore", 1, 1), ("Assets/Raw/a.bin", 1, 1), ("project.godot", 1, 1), ("Game.csproj", 1, 1), ("global.json", 1, 1),
                                      ("Directory.Build.props", 1, 1)):
            self.write(name, "other")
            self.again(imports, builds, name)
            self.again(0, 0, name + ", again")
        code.rename(code.with_name("Other.cs"))
        self.again(1, 1, "a script has another name")
        code.with_name("Other.cs").unlink()
        self.again(1, 1, "a script is gone")
        (self.game / "Assets/Pictures/a.png").unlink()
        self.assertFalse([name for name in self.made()[2] if "a.png" in name], "nothing stays of a picture that is gone")
        self.again(0, 0, "and then nothing has changed")

    def test_when_the_project_file_is_not_the_templates_every_file_may_be_in_the_build(self):
        self.write("Game.csproj", '<Project><ItemGroup><EmbeddedResource Include="Assets/**/*.png" /></ItemGroup></Project>')
        self.again(1, 1, "the first run")
        self.write("Assets/Pictures/a.png", "other")
        self.again(1, 1, "the picture may be in the program")

    def test_another_godot_another_dotnet_and_a_changed_tool_count_too(self):
        self.again(1, 1, "the first run")
        os.utime(self.tmp / "godot", (1, 1))
        self.again(1, 0, "another Godot")
        self.net = "10.0.2"
        self.again(0, 1, "another .NET")
        self.write("godot_run.py", "other", self.tmp)
        with mock.patch.object(godot_run, "__file__", str(self.tmp / "godot_run.py")):
            self.again(1, 1, "the studio prepares a game in another way")

    def test_a_picture_and_a_check_do_not_take_each_others_build(self):
        self.again(1, 1, "a check")
        self.again(0, 1, "a picture: the game in it can play a recorded one", tape=True)
        self.again(0, 0, "a check", tape=False)
        self.again(0, 0, "a picture", tape=True)
        self.write("tape.cs", "other", self.tmp)
        with mock.patch.object(godot_run, "TAPE", self.tmp / "tape.cs"):
            self.again(0, 1, "what plays the recording has changed", tape=True)

    def test_what_did_not_build_is_built_again(self):
        self.red = "the game does not build: error CS1002"
        self.assertEqual(self.made()[:2], (1, 1))
        self.assertEqual(self.made()[:2], (0, 1))
        self.red = None
        self.again(0, 1, "it builds now")

    def test_what_is_not_whole_is_not_taken(self):
        """A run that was cut off, a disk that was full, a virus scanner that took a file away."""
        shelf, harm = self.game / godot_run.SHELF, {
            "no end": lambda: (shelf / "game/made.json").unlink(), "half an end": lambda: self.write("game/made.json", "{", shelf),
            "a file less": lambda: (shelf / "game/made/.godot/mono/temp/bin/Debug/Game.dll").unlink(),
            "half a file": lambda: self.write("game/made/.godot/mono/temp/bin/Debug/Game.dll", "x", shelf),
            "a file more": lambda: self.write("game/made/Assets/Game/Old.cs", "x", shelf)}
        self.again(1, 1, "the first run")
        for why, do in harm.items():
            do()
            self.again(0, 1, why)
            self.again(0, 0, why + ", mended")

    def test_a_program_that_holds_a_file_costs_time_and_nothing_else(self):
        self.again(1, 1, "the first run")
        self.write("Assets/Game/Art.cs", "other")
        with mock.patch.object(godot_run.shutil, "copy2", side_effect=PermissionError(13, "in use")):
            self.again(0, 1, "the new build cannot be kept")
        self.again(0, 1, "so it is built once more")
        with mock.patch.object(godot_run, "take", side_effect=PermissionError(13, "in use")):
            self.again(1, 1, "what was kept cannot be read")
        with mock.patch.object(godot_run.records, "locked", side_effect=godot_run.records.Busy("held")):
            self.again(1, 1, "another run has the turn for too long")

    def test_two_runs_at_once_both_get_the_whole_game(self):
        self.again(1, 1, "the first run")
        whole = self.made(keep=False)[2]
        shelf, seen = self.game / godot_run.SHELF, []

        def take(n):
            to = self.tmp / f"side {n}"
            if godot_run.take(shelf, "game", of, to):
                seen.append(godot_run.everything(to))
            godot_run.put(shelf, "game", of, self.tmp / "one", [name])
        name = ".godot/mono/temp/bin/Debug/Game.dll"
        of = json.loads((shelf / "game/made.json").read_text(encoding="utf-8"))["of"]
        self.write(name, (shelf / "game/made" / name).read_text(encoding="utf-8"), self.tmp / "one")
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(take, range(12)))
        self.assertEqual(seen, [[name]] * 12)
        self.assertEqual(self.made()[2], whole)

    def test_nothing_grows(self):
        shelf = self.game / godot_run.SHELF
        self.write("0123456789abcdef/game.json", "what an older studio kept", shelf)
        for n in range(4):
            self.write("Assets/Game/Art.cs", str(n))
            self.write("Assets/Pictures/a.png", str(n))
            self.made()
            self.made(tape=True)
        self.assertEqual(sorted(path.name for path in shelf.iterdir()), ["game", "import", "taped"])
        self.assertEqual([path.name for path in (self.game / ".studio").iterdir() if path.name != "prepared.lock"], ["prepared"])


class NamesTests(TempFolder):
    """Which files are Godot's own, which it looks at, and which .uid and .import files belong to nothing."""

    def files(self, folder, *names):
        for name in names:
            (self.tmp / folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / folder / name).write_text("x", encoding="utf-8")
        return self.tmp / folder

    def test_an_edit_may_change_what_the_hook_keeps_from_everybody_else(self):
        self.assertEqual(set(godot_run.GODOT_ENDINGS), {*protect_tests.GODOT_SUFFIXES, ".lmbake"})  # the hook gets that one, too
        # The hook may also guard project.binary. No edit may make one: Godot would take it and not project.godot.
        self.assertEqual(set(godot_run.GODOT_NAMES), set(protect_tests.GODOT_FILES) - {"project.binary"})
        for name in ("project.godot", "override.cfg", "Assets/Scenes/Boot.tscn", "Assets/a b.PNG.import", "Assets/Game/Boot.cs.uid", "A/B.TRES",
                     "Assets/Scenes/Level.lmbake"):
            self.assertTrue(godot_run.of_godot(name), name)
        for name in ("Assets/Game/Boot.cs", "game.json", "project.godot.txt", "project.binary", "Assets/Editor/add_menu.gd", "tscn", "Level.exr"):
            self.assertFalse(godot_run.of_godot(name), name)

    def test_godot_does_not_look_at_everything(self):
        game = self.files("game", "project.godot", ".hidden.cs", "Assets/a.cs", "Assets/.vs/b.cs", "tests/.gdignore", "tests/c.cs", "tests/deep/d.cs",
                          ".godot/e", "SimTests/bin/f", ".studio/g", "Assets/obj", "Game.csproj.user")  # the last one could take the tests out of the build
        self.assertEqual(godot_run._names(game), [".hidden.cs", "Assets/.vs/b.cs", "Assets/a.cs", "project.godot", "tests/.gdignore", "tests/c.cs", "tests/deep/d.cs"])
        self.assertEqual(godot_run._names(game, seen=True), ["Assets/a.cs", "project.godot"])
        godot_run.copy(game, self.tmp / "copy")
        self.assertEqual(godot_run._names(self.tmp / "copy", leave_out=lambda path, names: set()), godot_run._names(game))

    def test_a_linked_folder_is_part_of_the_game_as_it_is_for_the_copy(self):
        game, shared = self.files("game", "a.cs"), self.files("shared", "b.png")
        try:
            (game / "Shared").symlink_to(shared, target_is_directory=True)
        except OSError as e:
            self.skipTest(f"no links here: {e}")
        godot_run.copy(game, self.tmp / "made")
        self.assertEqual(godot_run._names(game), ["Shared/b.png", "a.cs"])
        self.assertEqual(godot_run._names(self.tmp / "made"), ["Shared/b.png", "a.cs"])

    def test_what_is_missing_and_what_is_left_over(self):
        here = ("Assets/old.cs", "Assets/old.cs.uid", "Assets/new.cs", "Assets/new.png", "Assets/model.glb", "Assets/gone.cs.uid", "Assets/gone.png.import")
        # Godot unpacks the pictures of a 3D model beside it, each time. They are not in the game.
        made = here + ("Assets/new.cs.uid", "Assets/new.png.import", "Assets/model.glb.import", "Assets/model_skin.png", "Assets/model_skin.png.import")
        self.assertEqual(godot_run.unsynced(self.files("game", *here), self.files("made", *made)),
                         (["Assets/model.glb.import", "Assets/new.cs.uid", "Assets/new.png.import"], ["Assets/gone.cs.uid", "Assets/gone.png.import"]))

    def test_what_puts_another_file_in_the_place_of_a_script_or_a_scene_is_left_over(self):
        # Godot 4.8.0 obeys each of the first three without a word, and with the second or third the boot test is another one.
        swap = ("Assets/Scenes/Boot.tscn.remap", "Assets/Tests/BootTest.cs.import", "Assets/Tests/BootTest.cs.remap", "Assets/a.tres.import")
        here = swap + ("Assets/Scenes/Boot.tscn", "Assets/Tests/BootTest.cs", "Assets/Tests/BootTest.cs.uid", "Assets/a.tres", "Assets/a.png", "Assets/a.png.import",
                       "addons/x/tool.gdc", "addons/x/tool.gd.remap", "remap", "Assets/remap.png", "Assets/remap.png.import")
        self.assertEqual(godot_run.unsynced(self.files("game", *here), self.files("made", *here)), ([], list(swap)))

    def test_a_file_that_was_broken_once_and_one_where_godot_never_looks(self):
        broken = "[remap]\n\nvalid=false\n"
        for folder in ("game", "made"):
            self.files(folder, "Assets/now_sound.png", "Assets/now_sound.png.import", "notes/.gdignore", "notes/old.png", "notes/old.png.import")
            (self.tmp / folder / "notes/old.png.import").write_text(broken, encoding="utf-8")
        (self.tmp / "game/Assets/now_sound.png.import").write_text(broken, encoding="utf-8")
        self.assertEqual(godot_run.unsynced(self.tmp / "game", self.tmp / "made"), (["Assets/now_sound.png.import"], []))

    def test_what_the_import_has_written_anew(self):
        # A picture that was moved with its .import file, a table with one language more, a script whose .uid file is broken.
        # Where the import puts its result, and in which form, depends on the computer.
        result = ('uid="uid://a"\npath="res://.godot/imported/dot.png-76c4.ctex"\nmetadata={\n"vram_texture": false\n}\n\n[deps]\n\n'
                  'source_file="res://Assets/dot.png"\ndest_files=["res://.godot/imported/dot.png-76c4.ctex"]\n\n[params]\n\ncompress/mode=%s\n')
        other = result.replace("path=", "path.s3tc=").replace("76c4.ctex", "76c4.s3tc.ctex").replace('"vram_texture": false', '"imported_formats": ["s3tc_bptc"],\n"vram_texture": true')
        names = {"Assets/New/ball.png": ('source_file="res://Assets/Old/ball.png"\n', 'source_file="res://Assets/New/ball.png"\n'),
                 "Assets/words.csv": ('files=["res://Assets/words.en.translation"]\n', 'files=["res://Assets/words.en.translation", "res://Assets/words.de.translation"]\n'),
                 "Assets/same.png": ("[remap]\r\n", "[remap]\n"), "addons/x/icon.png": ("another Godot's", "ours"),
                 "Assets/dot.png": (result % 2, other % 2), "Assets/dots.png": (result % 7, other % 2)}
        for folder, which in (("game", 0), ("made", 1)):
            self.files(folder, "Assets/a.cs", "Assets/a.cs.uid", *names, *(name + ".import" for name in names))
            for name, texts in names.items():
                (self.tmp / folder / (name + ".import")).write_bytes(texts[which].encode("utf-8"))
            (self.tmp / folder / "Assets/a.cs.uid").write_text(("", "uid://b1\n")[which], encoding="utf-8")
        self.assertEqual(godot_run.unsynced(self.tmp / "game", self.tmp / "made"),
                         (["Assets/New/ball.png.import", "Assets/a.cs.uid", "Assets/dots.png.import", "Assets/words.csv.import"], []))

    def test_files_with_the_same_uid(self):
        def file(name, text):
            (self.files("game", name) / name).write_text(text, encoding="utf-8")
        for name in ("Assets/a.png", "Assets/ball.png"):
            file(name + ".import", '[remap]\n\nimporter="texture"\nuid="uid://ball"\n\n[deps]\n\nsource_file="res://Assets/ball.png"\n')
        for name in ("Assets/A/Tool.cs", "addons/x/Tool.cs", "addons/x/Other.cs"):
            file(name + ".uid", "uid://tool\r\n")
        for name in ("addons/x/one.gd", "addons/x/two.gd", "tests/a.cs", "Assets/b.cs"):
            file(name + ".uid", "uid://" + ("addon" if "addons" in name else "script") + "\n")
        file("tests/.gdignore", "")
        # Not the one whose .import file was made for it, or that lies in an addon. What an addon does with its own is its own.
        self.assertEqual(godot_run._twins(self.tmp / "game"), ["Assets/A/Tool.cs.uid", "Assets/a.png.import"])


class GodotWritesTests(TempFolder):
    """setup, edit and sync, with Godot played by functions: what comes into the game, and when nothing does."""

    def setUp(self):
        super().setUp()
        self.game = self.tmp / "my game"
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)
        for name, text in (("Assets/Scenes/Old.tscn", "[gd_scene format=3]\n"), ("Assets/Editor/change.gd", "func _initialize():\n\tquit()\n")):
            self.write(name, text)
        self.write("Assets/Editor/change.gd.uid", self.uid("Assets/Editor/change.gd") + "\n")
        self.script = self.import_does = lambda made: None
        self.start, self.import_says, self.before_the_first, self.did = ran(), "", "", []
        for name, value in (("binary", lambda: "godot"), ("version", lambda godot: "4.8.0"), ("build", lambda made: self.did.append("build")),
                            ("windowless", self.godot)):
            patch = mock.patch.object(godot_run, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name, text, folder=None):
        path = (folder or self.game) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    @staticmethod
    def uid(name):
        return "uid://" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:12]

    def settings(self, name, uid=None, more="mipmaps/generate=false\n"):
        """The .import file that the import writes for a picture."""
        return f'[remap]\n\nimporter="texture"\nuid="{uid or self.uid(name)}"\n\n[deps]\n\nsource_file="res://{name}"\n\n[params]\n\n{more}'

    def godot(self, godot, made, *args, timeout, log=None, watch=None, quiet=None, also=None):
        self.assertFalse(made.is_relative_to(self.game), "Godot works in the game itself")
        self.watch = watch
        what = Path(args[1]).name if args[0] == "--script" else args[0].strip("-")
        self.did.append(what + (" " + args[3] if what in ("godot_setup.gd", "godot_files.gd") else ""))
        if what == "import":
            if self.did.count("import") > 1 and not (made / ".godot").exists():
                self.did[-1] += " from scratch"
            (made / ".godot").mkdir(exist_ok=True)
            self.import_does(made)
            for name in godot_run._names(made, seen=True):  # as Godot does it: what is there stays, but for the place of the picture
                if name.endswith((".cs", ".gd")) and not (made / (name + ".uid")).exists():
                    self.write(name + ".uid", self.uid(name) + "\n", made)
                elif name.endswith(".png"):
                    there = (made / (name + ".import")).read_text(encoding="utf-8") if (made / (name + ".import")).exists() else ""
                    uid = re.search('^uid="(.*)"$', there, re.M)
                    more = there.partition("[params]\n\n")[2]
                    self.write(name + ".import", self.settings(name, uid and uid[1], *[more] * bool(more)), made)
            return ran(err=self.import_says)
        if what == "godot_files.gd" and args[3] == "uids":
            for name, uid in json.loads(Path(args[4]).read_text(encoding="utf-8")):
                self.write(name, (made / name).read_text(encoding="utf-8").replace("]", f' uid="{uid}"]', 1), made)
            return ran(out=HEADER + "@ done\n")
        if what == "godot_files.gd":  # a scene is broken when a file that it names is gone
            said = ""
            for name in json.loads(Path(args[4]).read_text(encoding="utf-8")):
                gone = [other for other in re.findall(r'path="res://([^"]*)"', (made / name).read_text(encoding="utf-8")) if not (made / other).exists()]
                said += f"@ {name}\n" + "".join(f"@! it needs {other}, which is gone\nERROR: Cannot open file 'res://{other}'.\n   at: x\n" for other in gone)
            return ran(out=HEADER + "@ done\n", err=self.before_the_first + said + "@ \n")
        if what == "godot_setup.gd":
            text = (made / "project.godot").read_text(encoding="utf-8")
            self.assertEqual((made / "override.cfg").exists(), args[3] == "scene" and (self.game / "override.cfg").exists())
            if args[3] == "scene":
                (made / "Assets/Scenes/Boot.tscn").write_text("made by Godot", encoding="utf-8")
            elif "main_scene" not in text:
                (made / "project.godot").write_text(text + 'run/main_scene="res://Assets/Scenes/Boot.tscn"\n', encoding="utf-8")
            return ran()
        return self.start if what == "quit-after" else self.script(made) or ran()

    def files(self):
        return {name: (self.game / name).read_bytes() for name in godot_run._names(self.game)}

    def edit(self, script, *arguments):
        self.script, self.said = script, []
        return godot_run.edit(self.game, "Assets/Editor/change.gd", arguments, self.said.append)

    def refused(self, script, *words):
        before = self.files()
        with self.assertRaises(godot_run.Problem) as caught:
            self.edit(script)
        for word in words:
            self.assertIn(word, str(caught.exception))
        self.assertEqual(self.files(), before, "the game was changed")
        self.assertEqual(self.said, [])
        return caught.exception

    # ---- edit
    def test_what_an_edit_wrote_comes_into_the_game_and_is_named(self):
        def script(made):
            for name in ("Assets/Scenes/New/Menü.tscn", "project.godot"):
                (made / name).parent.mkdir(exist_ok=True)
                with open(made / name, "a", encoding="utf-8", newline="\n") as file:
                    file.write("[gd_scene format=3]\n")
            (made / "Assets/Scenes/Old.tscn").unlink()
            return ran(out=HEADER + "two files", err="WARNING: old\n")
        (self.game / "Assets/Editor/change.gd.uid").unlink()
        before = self.files()
        self.assertEqual(self.edit(script), {"Assets/Editor/change.gd.uid": "new", "Assets/Scenes/New/Menü.tscn": "new", "Assets/Scenes/Old.tscn": "gone",
                                             "project.godot": "changed"})
        self.assertEqual(self.said, ["two files\nWARNING: old"])
        after = self.files()
        self.assertEqual(after.pop("Assets/Scenes/New/Menü.tscn"), b"[gd_scene format=3]\n")
        self.assertEqual(after.pop("project.godot"), before.pop("project.godot") + b"[gd_scene format=3]\n")
        self.assertEqual(before.pop("Assets/Scenes/Old.tscn"), b"[gd_scene format=3]\n")
        self.assertEqual(after.pop("Assets/Editor/change.gd.uid").decode("utf-8"), self.uid("Assets/Editor/change.gd") + "\n")
        self.assertEqual(after, before)
        # Another project.godot can come out otherwise at an import from the beginning, and that is how C8 does it.
        self.assertEqual(self.did, ["import", "build", "godot_files.gd load", "change.gd", "import from scratch", "build", "godot_files.gd load", "quit-after"])
        self.did.clear()
        self.edit(lambda made: self.write("Assets/more.tres", "[resource]\n", made))
        self.assertEqual(self.did, ["import", "build", "godot_files.gd load", "change.gd", "import", "godot_files.gd load", "quit-after"])

    def test_a_script_that_changes_other_files_too_changes_nothing(self):
        def script(made):
            (made / "project.godot").write_text("x", encoding="utf-8")
            (made / "Assets/Game/Boot.cs").unlink()
            (made / "bugs").mkdir(exist_ok=True)
            (made / "bugs/note.txt").write_text("x", encoding="utf-8")
        self.refused(script, "Assets/Editor/change.gd also changed Assets/Game/Boot.cs, bugs/note.txt. ", "The game is as it was")

    def test_a_script_that_fails_or_does_nothing(self):
        def said(**more):
            return lambda made: (made / "project.godot").write_text("x", encoding="utf-8") and ran(**more)
        problem = self.refused(said(code=None, err="SCRIPT ERROR: Invalid call.\n   at: _initialize (res://Assets/Editor/change.gd:7)\n", seconds=5.2),
                               "change.gd printed errors: SCRIPT ERROR: Invalid call. It did not come to its end", "The game is as it was")
        self.assertIn("change.gd:7", problem.said)
        self.assertEqual([self.watch(line) for line in ("ERROR: x", "SCRIPT ERROR: x", "WARNING: x", "a word")], [godot_run.ERROR_LIMIT] * 2 + [None] * 2)
        self.refused(said(code=None, seconds=60.1), "did not end by itself within 60 seconds. It has to call quit() in every case")
        self.refused(said(code=3), "change.gd exited 3")
        self.refused(said(err="Error: Can't open display:\nERROR: Can't load the script\n"), "printed errors: ERROR: Can't load the script")
        self.refused(lambda made: None, "came to its end and changed nothing")

    def test_a_scene_that_needs_what_the_edit_has_deleted(self):
        # Godot loads the scene all the same, without that part, and the game starts.
        def script(made):
            (made / "Assets/Scenes/Old.tscn").unlink()
        user = '[gd_scene format=3]\n\n[ext_resource type="PackedScene" path="res://Assets/Scenes/%s.tscn" id="1"]\n'
        self.write("Assets/Scenes/User.tscn", user % "Old")
        self.refused(script, "after Assets/Editor/change.gd Assets/Scenes/User.tscn is not sound (it needs Assets/Scenes/Old.tscn, which is gone). The game is as it was")
        self.write("Assets/Scenes/User.tscn", user % "Gone")  # it was broken before
        self.assertEqual(self.edit(script), {"Assets/Scenes/Old.tscn": "gone"})

    def test_a_script_that_writes_to_the_game_itself(self):
        # Such as OS.get_cmdline_user_args()[0], when somebody gives it the whole path. Nothing can undo that, but it has to be said.
        def script(made):
            self.write("Assets/Scenes/Old.tscn", "mine")
            (made / "Assets/Scenes/Old.tscn").unlink()
        for ended, words in ((None, "the game was changed while Godot was working (Assets/Scenes/Old.tscn), so nothing was written. Run this again"),
                             (ran(3), "Assets/Editor/change.gd exited 3. But Assets/Scenes/Old.tscn changed in the game itself meanwhile. When the script did that, take it back")):
            with self.assertRaises(godot_run.Problem) as caught:
                self.edit(lambda made: script(made) or ended)
            self.assertTrue(str(caught.exception).startswith(words), str(caught.exception))
            self.assertNotIn("The game is as it was", str(caught.exception))
            self.write("Assets/Scenes/Old.tscn", "as before")

    def test_a_folder_that_is_no_part_of_the_game(self):
        # Git leaves out every bin and obj, so what a script saves there would be gone without a word.
        for name in ("Assets/Models/obj/big.tres", "Assets/Bin/small.tres"):
            self.refused(lambda made: self.write(name, "[resource]\n", made) or self.write("Assets/more.tres", "x", made),
                         f"{name}: what lies in a folder called bin or obj is not part of the game", "The game is as it was")
        self.write("Assets/Models/obj/ship.png", "x")
        self.did.clear()
        before = self.files()
        for command in (lambda: self.edit(lambda made: None), lambda: godot_run.sync(self.game), lambda: godot_run.setup(self.game)):
            with self.assertRaisesRegex(godot_run.Problem, "^Assets/Models/obj/ship.png: what lies in a folder called bin or obj"):
                command()
        self.assertEqual((self.did, self.files()), ([], before))

    def test_a_scene_keeps_the_uid_that_only_the_editor_writes(self):
        # project.godot may name the first scene by it, and other scenes any of them. Without the editor Godot leaves it out.
        old, new = "Assets/Scenes/Old.tscn", "Assets/Scenes/New.tscn"
        self.write(old, '[gd_scene format=3 uid="uid://old"]\n')
        self.assertEqual(self.edit(lambda made: self.write(old, "[gd_scene format=3]\n; saved\n", made) or self.write(new, "[gd_scene format=3]\n", made)),
                         {new: "new", old: "changed"})
        self.assertEqual(self.beside(old), '[gd_scene format=3 uid="uid://old"]\n; saved\n')
        self.assertEqual(self.beside(new), "[gd_scene format=3]\n")

    def test_a_game_that_does_not_start_after_it(self):
        def script(made):
            (made / "Assets/Scenes/Old.tscn").unlink()
        self.start = ran(err="ERROR: System.InvalidOperationException: boom\n")
        self.refused(script, "after Assets/Editor/change.gd the game printed errors: ERROR: System.InvalidOperationException: boom")
        self.start = ran()
        self.refused(lambda made: (made / "project.godot").write_text("[application]\n", encoding="utf-8") and None, "project.godot names no scene to start with")

    def test_an_edit_can_mend_a_game_that_is_not_sound_but_must_leave_a_sound_one(self):
        gone = "ERROR: Failed to instantiate an autoload, path is not pointing to a scene or a script: res://Assets/Game/Sound.cs.\n"
        self.import_says = self.before_the_first = gone

        def script(made):
            self.assertTrue((made / ".godot").exists())
            (made / "Assets/Scenes/Old.tscn").unlink()
            self.import_says = ""
            return ran(err=gone + "   at: x\n")
        (self.game / "Assets/Scenes/Broken.tscn").write_text('[ext_resource path="res://gone.png" id="1"]\n', encoding="utf-8")
        self.assertEqual(self.edit(script), {"Assets/Scenes/Old.tscn": "gone"})
        self.assertEqual(self.said, [])
        # Two imports at the beginning, because the first one is not believed when it complains.
        self.assertEqual(self.did, ["import", "import", "build", "godot_files.gd load", "change.gd", "import from scratch", "build", "godot_files.gd load", "quit-after"])

        def other(made):
            (made / "Assets/Scenes/Broken.tscn").unlink()
            return ran(err=gone + "ERROR: one more\n")
        self.import_says = gone
        self.refused(other, "Assets/Editor/change.gd printed errors: ERROR: one more. The game is as it was")
        self.assertEqual([self.watch(line) for line in (gone.strip(), "ERROR: one more")], [None, godot_run.ERROR_LIMIT])
        self.refused(lambda made: other(made) and ran(err=gone), "after Assets/Editor/change.gd the import printed errors: ERROR: Failed to", "It did so before, too")

        def one_for_another(made):
            self.import_says = "ERROR: something new\n"
            return other(made) and ran(err=gone)
        self.refused(one_for_another, "after Assets/Editor/change.gd the import printed errors: ERROR: something new. The game is as it was")
        with mock.patch.object(godot_run, "build", return_value="the game does not build: Boot.cs(3,1): error CS1002"):
            self.refused(lambda made: self.fail("the script ran"), "the game does not build: Boot.cs(3,1): error CS1002. The game is as it was")

    def test_override_cfg_is_put_aside_while_the_script_runs(self):
        # Godot would write its values into project.godot.
        def script(made):
            self.assertFalse((made / "override.cfg").exists())
            (made / "Assets/Scenes/Old.tscn").unlink()
        (self.game / "override.cfg").write_text("mine", encoding="utf-8")
        self.assertEqual(self.edit(script), {"Assets/Scenes/Old.tscn": "gone"})
        self.assertEqual((self.game / "override.cfg").read_text(encoding="utf-8"), "mine")
        self.assertEqual(self.edit(lambda made: (made / "override.cfg").write_text("new", encoding="utf-8") and None), {"override.cfg": "changed"})
        self.assertEqual((self.game / "override.cfg").read_text(encoding="utf-8"), "new")
        godot_run.setup(self.game)

    def test_what_the_import_makes_of_it_counts(self):
        def unpack(made):  # the picture inside a 3D model
            (made / "Assets/model_skin.png").write_text("x", encoding="utf-8")

        def script(made):
            (made / "project.godot").write_text('run/main_scene="res://Assets/Scenes/Boot.tscn"\n', encoding="utf-8")
        (self.game / "Assets/model.glb").write_text("x", encoding="utf-8")
        self.import_does = unpack
        self.assertEqual(self.edit(script), {"project.godot": "changed"})
        now = (self.game / "project.godot").read_bytes()
        self.import_does = lambda made: (made / "project.godot").write_bytes(now) and None
        self.refused(lambda made: (made / "project.godot").write_text("x", encoding="utf-8") and None, "was gone again after Godot had imported the game")

    def test_what_is_no_edit_script(self):
        self.write("Assets/Editor/endless.gd", "extends SceneTree\nfunc _initialize():\n\tprint(1)\n")
        self.write("Assets/Editor/grass.gd", "extends SceneTree\nfunc _initialize():\n\tMultiMesh.new().set_instance_transform_2d (0, Transform2D())\n\tquit()\n")
        self.write("Assets/Game/change.gd", "quit()")
        for script, said in (("Assets/Editor/none.gd", "none.gd is not there"), ("Assets/Editor", "is not there"), ("Assets/Game/change.gd", "is not a GDScript file"),
                             ("Assets/Editor/../Game/change.gd", "is not a GDScript file"), (ROOT / "tools/godot_setup.gd", "is not a GDScript file"),
                             ("Assets/Editor/change.gd.uid", "is not a GDScript file"), ("Assets/Editor/endless.gd", "endless.gd has no quit(), so Godot would run it and not end"),
                             ("Assets/Editor/grass.gd", "grass.gd calls set_instance_transform_2d(), which does nothing without a window")):
            with self.assertRaisesRegex(godot_run.Problem, re.escape(said)):
                godot_run.edit(self.game, script)
        self.assertEqual(self.did, [])
        for function in ("_process(_delta: float)", "_physics_process(_delta)"):  # Godot ends when one of these returns true
            self.write("Assets/Editor/endless.gd", f"extends SceneTree\nfunc {function} -> bool:\n\treturn true\n")
            self.assertEqual(godot_run._edit_script(self.game.resolve(), "Assets/Editor/endless.gd"), "Assets/Editor/endless.gd")

    def test_another_godot_than_that_of_the_game(self):
        # It would write every file in its own way, and C8 refuses them all.
        before = self.files()
        for command in (lambda: self.edit(lambda made: None), lambda: godot_run.sync(self.game), lambda: godot_run.setup(self.game)):
            with mock.patch.object(godot_run, "version", return_value="4.9.0-dev1"), self.assertRaisesRegex(
                    godot_run.Problem, "^Godot 4.9.0-dev1 is here, and the game is made with 4.8.0.*`python tools/setup_computer.py`"):
                command()
        self.assertEqual((self.did, self.files()), ([], before))
        self.write("game.json", "{")
        with self.assertRaisesRegex(godot_run.Problem, "^game.json does not say which Godot the game is made with"):
            godot_run.sync(self.game)

    def test_the_builder_changes_the_copy_of_its_ticket_only(self):
        studio = self.tmp / "studio"
        self.write("studio.json", json.dumps({"projects": [{"slug": "pong", "path": "games/pong"}, {"slug": "far", "path": str(self.tmp / "far")}]}), studio)
        folders = {name: studio / name for name in ("games/pong", "games/new", "games/.worktrees/pong-T-0001/games/pong", "games/.worktrees/pong-T-0002/games/pong")}
        for folder in (*folders.values(), self.tmp / "far"):
            shutil.copytree(self.game, folder)
        folders.update({"somewhere else": self.game, "a listed one": self.tmp / "far"})
        refused, everywhere = set(), set(folders)
        copies = {"games/.worktrees/pong-T-0001/games/pong", "games/.worktrees/pong-T-0002/games/pong"}
        for role, ticket, may in (("builder", "T-0001", {"somewhere else", "games/.worktrees/pong-T-0001/games/pong"}), ("builder", None, {"somewhere else", *copies}),
                                  ("builder", "nonsense", {"somewhere else", *copies}), ("qa", "T-0001", everywhere), ("", None, everywhere)):
            with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(studio), "STUDIO_ROLE": role, "STUDIO_TICKET": ticket or ""}):
                for name, folder in folders.items():
                    for command in (godot_run.setup, godot_run.sync, lambda folder: godot_run.edit(folder, "Assets/Editor/change.gd")):
                        self.did.clear()
                        self.script = lambda made: self.write("Assets/more.tres", str(time.monotonic_ns()), made)
                        if name in may:
                            command(folder)
                            self.assertTrue(self.did)
                            continue
                        with self.assertRaisesRegex(godot_run.Blocked, r"^C12 worktree isolation \(P4\): the builder writes in the copy of its ticket") as caught:
                            command(folder)
                        self.assertIn(f"and {folder.resolve()} is not there.", str(caught.exception))
                        self.assertEqual(self.did, [], (role, ticket, name))
                        refused.add((ticket if ticket == "T-0001" else None, str(folder.resolve())))
        events = [json.loads(line) for file in studio.rglob("*.jsonl") for line in file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual({(e["type"], e["control"], e["status"], e["actor"]) for e in events}, {("control.blocked", "C12", "blocked", "builder")})
        self.assertEqual({(e["ticket"], e["data"]["path"]) for e in events}, refused)

    def test_the_script_is_meant_from_the_game_or_from_the_working_folder(self):
        # A ticket's copy of a game holds a script of the same name as the game itself, where the command may be given.
        other = self.tmp / "other"
        shutil.copytree(self.game, other)
        self.addCleanup(os.chdir, os.getcwd())
        for folder in (other, self.tmp, self.game):
            os.chdir(folder)
            for script in ("Assets/Editor/change.gd", self.game / "Assets/Editor/change.gd", os.path.relpath(self.game / "Assets/Editor/change.gd")):
                self.assertEqual(godot_run._edit_script(self.game.resolve(), script), "Assets/Editor/change.gd")

    def test_a_game_that_was_never_set_up(self):
        (self.game / "project.godot").unlink()
        for command in (lambda: self.edit(lambda made: None), lambda: godot_run.sync(self.game)):
            with self.assertRaisesRegex(godot_run.Problem, "the game has no project.godot yet. Run `setup` first"):
                command()
        self.assertEqual(self.did, [])

    # ---- writing into the game
    def test_a_game_that_changed_meanwhile_is_left_alone(self):
        for name, change in (("Assets/Game/Boot.cs", lambda path: path.write_text("other", encoding="utf-8")), ("Assets/new.png", lambda path: path.touch()),
                             ("Assets/Scenes/Old.tscn", lambda path: path.unlink(missing_ok=True))):
            def script(made):
                (made / "project.godot").write_text('run/main_scene="res://Assets/Scenes/Boot.tscn"\n', encoding="utf-8")
            self.import_does = lambda made: change(self.game / name)
            project = (self.game / "project.godot").read_bytes()
            with self.assertRaisesRegex(godot_run.Problem, re.escape(f"the game was changed while Godot was working ({name}), so nothing was written")):
                self.edit(script)
            self.assertEqual((self.game / "project.godot").read_bytes(), project)

    def test_a_folder_that_godot_does_not_look_at_may_change_meanwhile(self):
        def script(made):
            (made / "Assets/Scenes/Old.tscn").unlink()
        self.import_does = lambda made: (self.game / "tests/note.md").write_text("x", encoding="utf-8")
        self.assertEqual(self.edit(script), {"Assets/Scenes/Old.tscn": "gone"})

    def test_who_stops_it_while_the_files_are_put_back_gets_the_game_as_it_was(self):
        # Else a game would be left that is half the old one and half the new one.
        hear_who_stops_it(self)

        def script(made):
            (made / "Assets/Scenes/Old.tscn").unlink()
            for name in ("Assets/Scenes/Boot.tscn", "Assets/Scenes/New.tscn", "project.godot"):
                self.write(name, 'run/main_scene="res://Assets/Scenes/Boot.tscn"\n', made)
        write, before = godot_run.records.write_atomic, self.files()
        for number, stopped in ((signal.SIGINT, KeyboardInterrupt), *((number, SystemExit) for number in godot_run.STOPS)):
            def stop_in_the_middle(path, data, own_temp=False):
                write(path, data, own_temp)
                if path.name == "New.tscn":
                    signal.raise_signal(number)
            with godot_run._stoppable(), mock.patch.object(godot_run.records, "write_atomic", stop_in_the_middle), self.assertRaises(stopped):
                self.assertNotEqual(signal.getsignal(number), signal.SIG_DFL, "this would end the tests")
                self.edit(script)
            self.assertEqual(self.files(), before)

    def test_a_file_that_cannot_be_written_undoes_the_others(self):
        def script(made):
            (made / "Assets/Scenes/Old.tscn").unlink()
            for name in ("Assets/Scenes/Boot.tscn", "Assets/Scenes/New.tscn", "project.godot"):
                (made / name).write_text('run/main_scene="res://Assets/Scenes/Boot.tscn"\n', encoding="utf-8")
        write, broken = godot_run.records.write_atomic, []

        def held_open(path, data, own_temp=False):
            if path.name == "project.godot" or path.name in broken:
                raise PermissionError(13, "Permission denied")
            write(path, data, own_temp)
        with mock.patch.object(godot_run.records, "write_atomic", held_open):
            self.refused(script, "project.godot cannot be written (Permission denied). Is it open in another program? The game is as it was")

            def once(path, data, own_temp=False):  # and now the old ones cannot be put back either
                held_open(path, data, own_temp)
                broken.append(path.name)
            with mock.patch.object(godot_run.records, "write_atomic", once), self.assertRaisesRegex(godot_run.Problem, "Could not be put back: Assets/Scenes/Boot.tscn$"):
                self.edit(script)

    def test_a_name_that_only_changes_its_case(self):
        # On Windows both names are one file: the old one has to go before the new one comes.
        def script(made):
            (made / "Assets/Scenes/Old.tscn").rename(made / "Assets/Scenes/x").rename(made / "Assets/Scenes/old.tscn")  # as Godot does it there
            (made / "Assets/A.tscn").write_text("x", encoding="utf-8")
        with mock.patch.object(godot_run, "_write", wraps=godot_run._write) as write:
            self.assertEqual(self.edit(script), {"Assets/A.tscn": "new", "Assets/Scenes/Old.tscn": "gone", "Assets/Scenes/old.tscn": "new"})
        self.assertEqual([call.args[0].name for call in write.call_args_list], ["Old.tscn", "A.tscn", "old.tscn"])
        self.assertIn("old.tscn", os.listdir(self.game / "Assets/Scenes"))

    def test_one_at_a_time(self):
        (self.game / ".studio").mkdir()
        with mock.patch.object(godot_run, "TURN_LIMIT", 0.1), godot_run.records.locked(self.game / ".studio" / "godot-files"):
            for command in (lambda: self.edit(lambda made: None), lambda: godot_run.sync(self.game), lambda: godot_run.setup(self.game)):
                with self.assertRaisesRegex(godot_run.Problem, "another command is changing Godot's files of this game; nothing was written, so run this one again"):
                    command()
        self.assertEqual(self.did, [])

    # ---- sync
    def sync(self):
        return godot_run.sync(self.game)

    def beside(self, name):
        return (self.game / name).read_text(encoding="utf-8")

    def test_sync_adds_what_is_missing_and_takes_away_what_is_left_over(self):
        for name in ("Assets/Game/New.cs", "Assets/new.png", "Assets/gone.png.import"):
            self.write(name, "x")
        (self.game / "Assets/Editor/change.gd").unlink()
        before = self.files()
        self.assertEqual(self.sync(), (["Assets/Game/New.cs.uid", "Assets/new.png.import"], ["Assets/Editor/change.gd.uid", "Assets/gone.png.import"]))
        made = {"Assets/Game/New.cs.uid": self.uid("Assets/Game/New.cs") + "\n", "Assets/new.png.import": self.settings("Assets/new.png")}
        self.assertEqual({name: data for name, data in self.files().items() if data != before.get(name)}, {name: text.encode("utf-8") for name, text in made.items()})
        self.assertEqual(before.keys() - self.files().keys(), {"Assets/Editor/change.gd.uid", "Assets/gone.png.import"})
        self.assertEqual(self.did, ["import"])
        self.assertEqual(self.sync(), ([], []))

    def test_sync_brings_nothing_else(self):
        self.import_does = lambda made: self.write("project.godot", "other", made) or self.write("Assets/Scenes/Boot.tscn", "other", made)
        before = self.files()
        self.assertEqual(self.sync(), ([], []))
        self.assertEqual(self.files(), before)

    def test_sync_of_a_picture_that_is_broken(self):
        self.write("Assets/bad.png", "x")
        self.import_says = "ERROR: Error importing 'Assets/bad.png'.\n"
        with self.assertRaisesRegex(godot_run.Problem, r"bad\.png'\.$"):
            self.sync()
        self.assertFalse((self.game / "Assets/bad.png.import").exists())
        # The editor brings such a file into the game, and then somebody puts a sound picture there.
        self.write("Assets/bad.png.import", "[remap]\n\nvalid=false\n")
        self.import_says = ""
        self.assertEqual(self.sync(), (["Assets/bad.png.import"], []))
        self.assertEqual(self.beside("Assets/bad.png.import"), self.settings("Assets/bad.png"))

    def test_sync_of_a_game_in_which_something_names_a_file_that_was_renamed(self):
        self.import_says = "ERROR: Cannot open file 'res://Assets/Game/Boot.cs'.\n"
        with self.assertRaisesRegex(godot_run.Problem, r"Boot\.cs'\.\. When a scene or a setting names a file that is gone or has another name now, mend that first, with an edit$"):
            self.sync()

    def test_a_picture_that_was_moved_with_its_import_file_or_copied_with_it(self):
        more = "mipmaps/generate=true\n"
        self.write("Assets/Look/ball.png", "picture")
        self.write("Assets/Look/ball.png.import", self.settings("Assets/Old/ball.png", more=more))
        self.write("Assets/copy.png", "picture")
        self.write("Assets/copy.png.import", self.settings("Assets/Old/ball.png", more=more))
        for name in ("Assets/Game/Copy.cs", "Assets/Game/Boot.cs"):
            self.write(name + ".uid", "uid://boot\n")
        self.write("Assets/Game/Copy.cs", "x")
        self.assertEqual(self.sync(), (["Assets/Game/Copy.cs.uid", "Assets/Look/ball.png.import", "Assets/copy.png.import"], []))
        # The settings stay in both, and the uid with one of them.
        self.assertEqual(self.beside("Assets/Look/ball.png.import"), self.settings("Assets/Look/ball.png", self.uid("Assets/Old/ball.png"), more))
        self.assertEqual(self.beside("Assets/copy.png.import"), self.settings("Assets/copy.png", None, more))
        self.assertEqual((self.beside("Assets/Game/Boot.cs.uid"), self.beside("Assets/Game/Copy.cs.uid")), ("uid://boot\n", self.uid("Assets/Game/Copy.cs") + "\n"))
        self.assertEqual(self.sync(), ([], []))

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_a_file_that_was_renamed_keeps_its_uid_and_its_settings(self):
        # The builder is told to copy a file and to delete the old one, because nobody may touch what Godot writes.
        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args], cwd=self.game, check=True, capture_output=True)
        more = "mipmaps/generate=true\n"
        was = {"Assets/ball.png": "a picture", "Assets/Art/one.png": "the same", "Assets/Art/two.png": "the same", "Assets/changed.png": "before",
               "Assets/Game/Old name.cs": "class A;\n"}
        for name, text in was.items():
            self.write(name, text)
            self.write(name + (".uid" if name.endswith(".cs") else ".import"),
                       self.uid(name) + "\n" if name.endswith(".cs") else self.settings(name, more=more if name != "Assets/Art/two.png" else "mipmaps/generate=false\n"))
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "x")
        now = {"Assets/hero.png": "a picture", "Assets/Pictures/two.png": "the same", "Assets/Pictures/one.png": "the same", "Assets/new.png": "after",
               "Assets/Game/New name.cs": "class A;\r\n"}  # git keeps it with the other line ends
        for (old, _), (new, text) in zip(was.items(), now.items()):
            (self.game / old).unlink()
            self.write(new, text)
        for committed in (False, True):  # what git held last counts, also when somebody has committed the new names already
            if committed:
                git("add", "-A")
                git("commit", "-q", "-m", "x")
            before = self.files()
            written, gone = self.sync()
            self.assertEqual((written, gone), (sorted(name + (".uid" if name.endswith(".cs") else ".import") for name in now),
                                               sorted(name + (".uid" if name.endswith(".cs") else ".import") for name in was)))
            self.assertEqual(self.beside("Assets/hero.png.import"), self.settings("Assets/hero.png", self.uid("Assets/ball.png"), more))
            self.assertEqual(self.beside("Assets/Game/New name.cs.uid"), self.uid("Assets/Game/Old name.cs") + "\n")
            for name, settings in (("one", more), ("two", "mipmaps/generate=false\n")):  # two that are the same: those with the same name belong together
                self.assertEqual(self.beside(f"Assets/Pictures/{name}.png.import"), self.settings(f"Assets/Pictures/{name}.png", self.uid(f"Assets/Art/{name}.png"), settings))
            self.assertEqual(self.beside("Assets/new.png.import"), self.settings("Assets/new.png"))  # nobody knows whether this is the same picture
            for name in self.files().keys() - before.keys():
                (self.game / name).unlink()
            for name, data in before.items():
                (self.game / name).write_bytes(data)
        self.assertEqual(self.edit(lambda made: self.write("Assets/more.tres", "x", made))["Assets/hero.png.import"], "new")  # an edit does the same
        self.assertEqual(self.beside("Assets/hero.png.import"), self.settings("Assets/hero.png", self.uid("Assets/ball.png"), more))

    # ---- setup
    def test_setup_of_a_new_game(self):
        (self.game / "project.godot").unlink()
        (self.game / "Assets/Scenes/Boot.tscn").unlink()
        (self.game / "Assets/Game/Boot.cs.uid").unlink()
        self.assertEqual(godot_run.setup(self.game), ["Assets/Scenes/Boot.tscn", "project.godot", "Assets/Game/Boot.cs.uid"])
        self.assertEqual(self.did, ["godot_setup.gd settings", "build", "godot_setup.gd scene", "import"])
        self.assertEqual(godot_run.setup(self.game), [])

    def test_a_godot_that_does_nothing_is_not_taken_for_a_success(self):
        (self.game / "project.godot").unlink()
        (self.game / "Assets/Game/Boot.cs.uid").unlink()
        with mock.patch.object(godot_run, "windowless", return_value=ran()), \
                self.assertRaisesRegex(godot_run.Problem, "no error but did not write project.godot, Assets/Game/Boot.cs.uid"):
            godot_run.setup(self.game)
        self.assertFalse((self.game / "project.godot").exists())

    def test_setup_leaves_the_scenes_of_a_game_alone_once_it_has_one_to_start_with(self):
        scenes, project = self.game / "Assets/Scenes", self.game / "project.godot"
        (scenes / "Boot.tscn").write_text("[gd_scene format=3]\n; my own\n", encoding="utf-8")
        self.assertEqual(godot_run.setup(self.game), [])
        (scenes / "Boot.tscn").rename(scenes / "Menu.tscn")
        with self.assertRaisesRegex(godot_run.Problem, "project.godot starts the game with Assets/Scenes/Boot.tscn, which is not there"):
            godot_run.setup(self.game)
        for named in ("res://Assets/Scenes/Menu.tscn", "uid://c8vu1wj4d5iai"):
            project.write_text(f'[application]\n\nrun/main_scene="{named}"\n', encoding="utf-8")
            self.assertEqual(godot_run.setup(self.game), [])
        self.assertEqual(sorted(os.listdir(scenes)), ["Menu.tscn", "Old.tscn"])
        self.assertNotIn("godot_setup.gd scene", self.did)


class AmissTests(TempFolder):
    """godot_run._load and amiss, with a function that says what Godot would."""

    def setUp(self):
        super().setUp()
        self.game, self.made = self.tmp / "my game", self.tmp / "work" / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)
        for name in ("Assets/a.tres", "Assets/B.TRES", "Assets/c.res", "addons/d.tres", "tests/e.tscn", "export_presets.cfg"):
            (self.game / name).parent.mkdir(exist_ok=True)
            (self.game / name).write_text("[resource]\n", encoding="utf-8")

    def ask(self, function, err="@ \n", out="@ done\n", imported=()):
        """`imported` are the files that the import has changed, {name: text}."""
        def windowless(godot, made, *args, timeout, log=None):
            self.assertEqual((args[1], args[3]), (str(godot_run.FILES), "load"))
            self.asked = json.loads(Path(args[4]).read_text(encoding="utf-8"))
            return ran(out=HEADER + out, err=err)
        shutil.copytree(self.game, self.made)
        for name, text in dict(imported).items():
            (self.made / name).write_text(text, encoding="utf-8")
        try:
            with mock.patch.object(godot_run, "windowless", windowless):
                return function()
        finally:
            shutil.rmtree(self.made.parent)

    def load(self, **said):
        return self.ask(lambda: godot_run._load("godot", self.made), **said)

    def amiss(self, **said):
        return self.ask(lambda: godot_run.amiss("godot", self.game, self.made), **said)

    def test_what_is_looked_at(self):
        self.assertEqual(self.load(), ({}, []))
        self.assertEqual(self.asked, ["Assets/B.TRES", "Assets/Scenes/Boot.tscn", "Assets/a.tres", "Assets/c.res"])

    def test_each_broken_file_is_named_with_the_reason(self):
        broken, known = self.load(
            err="ERROR: before the first\n@ Assets/B.TRES\nERROR: res://Assets/B.TRES:3 - Parse Error: no.\n   at: x\n"
                f"{godot_run.LOST}\n   at: y\n@ Assets/a.tres\nERROR: loaded all the same\n"
                "@ Assets/Scenes/Boot.tscn\n@! it needs Assets/a.png, which is gone\nERROR: res://Assets/Scenes/Boot.tscn:3 - Parse Error: gone.\n"
                "@! its node Ball is a Bal, and Godot has no such kind\n@ \nERROR: 1 resources still in use at exit\n")
        self.assertEqual(broken, {"Assets/B.TRES": ["Godot cannot load it: res://Assets/B.TRES:3 - Parse Error: no."],
                                  "Assets/Scenes/Boot.tscn": ["it needs Assets/a.png, which is gone", "its node Ball is a Bal, and Godot has no such kind"]})
        self.assertTrue({"ERROR: before the first", "ERROR: loaded all the same"} <= set(known), known)

    def test_a_godot_that_did_not_get_to_the_end_proves_nothing(self):
        for err, out, said in (("@ Assets/a.tres\n", "", r"the scenes of the game \(Assets/a.tres\): it did not say that it was done"),
                               ("@ Assets/a.tres\n", "@ done\n", r"the scenes of the game \(Assets/a.tres\)"),
                               ("@ Assets/a.tres\nERROR: x\n@ \n", "", "the scenes of the game: loading them printed errors: ERROR: x"),
                               ("", "@ done\n", "it did not say that it was done")):
            with self.assertRaisesRegex(godot_run.Problem, said):
                self.load(err=err, out=out)
            self.assertRegex(self.amiss(err=err, out=out), said)

    def test_what_to_do_about_it(self):
        with contextlib.chdir(self.tmp):
            self.assertIsNone(self.amiss())
            broken = {"err": "@ Assets/a.tres\n@! it needs Assets/b.png, which is gone\n@ \n"}
            self.assertEqual(self.amiss(**broken),
                             "not sound: Assets/a.tres (it needs Assets/b.png, which is gone). Put back what is gone, or mend the scene with a script and "
                             '`python tools/godot_run.py edit "my game" <script.gd>`')
            (self.game / "Assets/words.csv").write_text("x", encoding="utf-8")
            (self.game / "Assets/words.csv.import").write_text("[remap]\n\nfiles=1\n", encoding="utf-8")
            (self.game / "Assets/Game/Boot.cs").rename(self.game / "Assets/Game/New.cs")
            self.assertEqual(self.amiss(imported={"Assets/Game/New.cs.uid": "x", "Assets/words.csv.import": "[remap]\n\nfiles=2\n"}, **broken),
                             "Assets/Game/New.cs.uid is missing and Assets/words.csv.import is not what Godot makes of the file beside it now and "
                             "Assets/Game/Boot.cs.uid is left over from a file that is gone, or not made by Godot: "
                             'run `python tools/godot_run.py sync "my game"`')
            for name in ("Assets/Game/Boot.cs.uid", "Assets/words.csv.import", "Assets/words.csv"):
                (self.game / name).unlink()
            shutil.copy(self.game / "Assets/Game/PongView.cs.uid", self.game / "Assets/Game/New.cs.uid")  # copied along with its script
            self.assertEqual(self.amiss(), 'Assets/Game/PongView.cs.uid is not what Godot makes of the file beside it now: run `python tools/godot_run.py sync "my game"`')


class InFrontTests(unittest.TestCase):
    """Windows opens the window of a program from the background behind the browser."""

    def test_without_a_window_nothing_happens(self):
        threads = threading.active_count()
        with godot_run._in_front():
            time.sleep(0.3)
        ends = time.monotonic() + 10
        while threading.active_count() > threads and time.monotonic() < ends:
            time.sleep(0.02)
        self.assertLessEqual(threading.active_count(), threads)

    @unittest.skipUnless(os.name == "nt", "only on Windows")
    def test_the_window_lies_above_all_others_until_the_person_clicks_into_it(self):
        import ctypes
        from ctypes import wintypes
        user32, handle = ctypes.WinDLL("user32"), ctypes.c_void_p
        user32.CreateWindowExW.restype, user32.DefWindowProcW.argtypes = handle, (handle, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4, *[handle] * 4)
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        for name in ("DestroyWindow", "SetForegroundWindow"):
            getattr(user32, name).argtypes = (handle,)
        user32.GetWindowLongW.argtypes = (handle, ctypes.c_int)
        answers = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, handle, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)(user32.DefWindowProcW)

        class Class(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("answers", type(answers)), ("more", ctypes.c_int * 2), ("handles", handle * 4),
                        ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]
        kind = Class(answers=answers, name="Engine")
        self.assertTrue(user32.RegisterClassW(ctypes.byref(kind)))

        def window():
            made = user32.CreateWindowExW(0, "Engine", "A game", 0x10CF0000, 50, 50, 300, 200, None, None, None, None)  # a usual one that can be seen
            self.assertTrue(made)
            self.addCleanup(lambda: (user32.DestroyWindow(made), answers))  # Windows still asks `answers` then, so it has to be there
            return made

        def on_top(which, want):
            ends, message = time.monotonic() + 5, wintypes.MSG()
            while bool(user32.GetWindowLongW(which, -20) & 8) != want and time.monotonic() < ends:  # its extended style has WS_EX_TOPMOST
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user32.DispatchMessageW(ctypes.byref(message))
                time.sleep(0.01)
            return bool(user32.GetWindowLongW(which, -20) & 8)
        user32.GetForegroundWindow.restype = handle
        with mock.patch.object(ctypes, "WinDLL") as given:
            given.return_value = its = mock.Mock(wraps=user32)
            for name in ("FindWindowExW", "SetWindowPos", "IsWindowVisible"):
                setattr(its, name, getattr(user32, name))
            its.GetForegroundWindow = mock.Mock(return_value=0)  # a machine without a person may let nobody have the front
            older = window()
            with godot_run._in_front():
                newer = window()
                self.assertTrue(on_top(newer, True))
                time.sleep(0.3)
                self.assertTrue(on_top(newer, True))
                its.GetForegroundWindow.return_value = newer
                self.assertFalse(on_top(newer, False))
            self.assertFalse(on_top(older, False))


class PlayTests(TempFolder):
    """godot_run.play, with the window played by a function."""

    def setUp(self):
        super().setUp()
        self.game = self.tmp / "my game"
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)
        (self.game / "bugs" / "20261225T101500Z").mkdir(parents=True)
        self.values = self.tmp / "E-0001-a.json"
        self.values.write_text("{}", encoding="utf-8")
        apart = mock.patch.dict(os.environ, STUDIO_TRACE=str(self.tmp / "trace.jsonl"))  # beside it lies the lock that says that somebody plays
        apart.start()
        self.addCleanup(apart.stop)

    def play(self, window=lambda say: None, ended=ran(seconds=65.4), **more):
        """`window` gets the function to which each line goes that the game prints. Returns what was wrong, as text."""
        def run(cmd, cwd, timeout, watch, also):
            self.assertIsNone(timeout)
            cut = cmd.index("--")
            self.assertNotIn("--headless", cmd)
            self.told = cmd[cut + 1:]
            window(watch)
            return ended
        self.said = []
        with mock.patch.object(godot_run, "binary", return_value="godot"), mock.patch.object(godot_run, "prepare", return_value=None), \
                mock.patch.object(godot_run, "_commit", return_value="0a1b2c3+changes"), mock.patch.object(godot_run, "run", run):
            self.problem = godot_run.play(self.game, report=self.said.append, **more)
            return self.problem and str(self.problem)

    def test_what_the_game_is_told(self):
        always = [f"--bugs={(self.game / 'bugs').resolve()}", "--commit=0a1b2c3+changes"]
        tried = f"--tried={(self.game / '.studio/tried.json').resolve()}"  # where the numbers go that the person finds while they play
        self.assertIsNone(self.play())
        self.assertEqual(self.told, [*always, tried])
        with contextlib.chdir(self.tmp):  # there is no relative path from one drive of Windows to another
            self.play(tuning=os.path.relpath(self.values), variant="E-0001/a")
        self.assertEqual(self.told, always + [f"--tuning={self.values.resolve()}", "--variant=E-0001/a"])

    def test_the_person_learns_of_f9_for_nothing_in_the_window_tells_of_it(self):
        self.play()
        self.assertRegex(self.said[1], r"^Opening the window\. .*\bF9\b")

    def test_what_the_game_says_about_its_values_is_shown_while_the_window_is_open(self):
        def window(say):
            for line, shown in (("Vulkan 1.3", 2), ("tuning: E-0001/a {\"paddle_speed\": 900}", 3), ("ERROR: tuning: twice", 4), ("no tuning: here", 4)):
                say(line)
                self.assertEqual(len(self.said), shown, line)
        self.assertIsNone(self.play(window, tuning=self.values, variant="E-0001/a"))
        self.assertEqual(self.said[2:], ["tuning: E-0001/a {\"paddle_speed\": 900}", "tuning: twice", "The game was open for 65 seconds."])

    def test_a_variant_that_was_not_played_is_a_problem(self):
        for line in (None, "tuning:  (defaults)", "tuning: NOT E-0001/a (not playing): file not found", "tuning: E-0001/ab {}"):
            self.assertEqual(self.play(lambda say: line and say(line), tuning=self.values, variant="E-0001/a"),
                             "the game never said that it plays E-0001/a, so nobody has seen that variant", line)
        self.assertEqual(self.play(ended=ran(1), tuning=self.values, variant="E-0001/a"),
                         "the game never said that it plays E-0001/a, so nobody has seen that variant; the game exited 1")

    def test_a_window_that_closed_at_once_was_not_played(self):
        # Such as a game that ends itself in its first second: it exits 0 and prints no error.
        self.assertEqual(self.play(ended=ran(seconds=0.93)), "the window closed after 0.9 seconds, so nobody can have played it. Does the game end by itself?")
        now = [100.0]

        @contextlib.contextmanager
        def plays():  # somebody has another window open, and its lock is waited for
            now[0] += 1
            yield

        def shows(say):  # Godot has started, and 7.5 seconds later the game shows something: only then somebody can play
            now[0] += 7.5
            say("tuning: E-0001/a {}")
        for seconds, said in ((10, "the window closed after 2.5 seconds, so nobody can have played it. Does the game end by itself?"), (11, None)):
            with mock.patch.object(godot_run.time, "monotonic", lambda: now[0]), mock.patch.object(running, "plays", plays):
                self.assertEqual(self.play(shows, ran(seconds=seconds), tuning=self.values, variant="E-0001/a"), said)
        self.assertEqual(self.play(ended=ran(3, seconds=0.2)), "the game exited 3")

    def test_what_the_game_printed_comes_with_the_problem(self):
        # The error alone does not say where in the code it was.
        error = "ERROR: System.InvalidOperationException: boom\n   at Game.Runtime.PongView._Process(Double delta) in PongView.cs:line 91\n"
        self.assertEqual(self.play(ended=ran(out=HEADER + "Vulkan 1.3\n", err=error, seconds=20)), "the game printed errors: ERROR: System.InvalidOperationException: boom")
        self.assertEqual(self.problem.said, "Vulkan 1.3\n" + error.strip())
        self.assertEqual(self.said[2:], ["The game was open for 20 seconds."])

    def test_new_bug_reports_are_named_also_when_the_game_ended_badly(self):
        self.assertEqual(self.play(lambda say: (self.game / "bugs" / "20261225T101501Z").mkdir(), ran(-11)), "the game crashed (exit code -11)")
        self.assertEqual(self.said[2:], ["The game was open for 1.0 seconds.", f"New bug report: {(self.game / 'bugs').resolve() / '20261225T101501Z'}"])

    def test_a_file_without_a_name_or_a_name_without_a_file(self):
        for more, said in (({"tuning": self.values}, "belong together"), ({"variant": "E-0001/a"}, "belong together"),
                           ({"tuning": self.values, "variant": "E-1/a"}, "such as E-0001/a, and not E-1/a"), ({"tuning": self.values, "variant": "E-0001/a\n"}, "such as"),
                           ({"tuning": self.tmp / "none.json", "variant": "E-0001/a"}, "none.json is not there")):
            with self.assertRaisesRegex(godot_run.Problem, said):
                self.play(**more)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_the_commit_that_is_played(self):
        def git(*args):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args],
                                  cwd=self.tmp, check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(godot_run._commit(self.game), "unknown")  # no repository
        git("init", "-q")
        self.assertEqual(godot_run._commit(self.game), "unknown")  # no commit
        git("commit", "-q", "--allow-empty", "-m", "x")
        self.assertEqual(godot_run._commit(self.game), "unknown")  # this game is not in it
        git("add", ".")
        git("commit", "-q", "-m", "x")
        head = git("rev-parse", "HEAD")
        (self.tmp / "elsewhere").write_text("x", encoding="utf-8")
        (self.game / "bugs" / "20261225T101500Z" / "note.md").write_text("x", encoding="utf-8")
        self.assertEqual(godot_run._commit(self.game), head)
        (self.game / "Assets" / "new.cs").write_text("x", encoding="utf-8")
        self.assertEqual(godot_run._commit(self.game), head + "+changes")
        (self.game / "Assets" / "new.cs").unlink()
        (self.game / "game.json").write_text("{}", encoding="utf-8")
        self.assertEqual(godot_run._commit(self.game), head + "+changes")
        with mock.patch.object(shutil, "which", return_value=None):
            self.assertEqual(godot_run._commit(self.game), "unknown")


def webp(held, wide=6400, high=3600):
    """What Godot writes for a picture without glass, as far as anything here reads it."""
    frame = b"\0\0\0\x9d\x01\x2a" + struct.pack("<2H", wide, high) + held
    chunk = b"VP8 " + struct.pack("<I", len(frame)) + frame + b"\0" * (len(frame) % 2)
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


class PictureTests(TempFolder):
    """godot_run.picture, with the window played by a function."""

    def setUp(self):
        super().setUp()
        self.game = self.tmp / "my game"
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)
        self.file = self.tmp / "new folder" / "a.png"
        self.engine = self.tmp / "godot"
        self.engine.write_text("", encoding="utf-8")
        self.prepare = lambda godot, game, to, keep, tape: to.mkdir()

    def picture(self, file=None, says=(), ended=ran(), takes=True, saved=False, **more):
        ends = list(ended) if isinstance(ended, list) else [ended]
        self.tries = []

        def run(cmd, cwd, timeout, watch, also=None):
            self.tries.append(also)
            self.shipped = [path.read_text(encoding="utf-8") for path in (cwd / "Assets/tuning.json",) if path.is_file()]
            self.cmd, given = cmd, dict(word[2:].split("=", 1) for word in cmd[cmd.index("--") + 1:])
            self.limit = timeout
            for line in says:
                watch(line)
            if takes and ends[0].code not in (5, 132, 134, 139, -4):
                Path(given["picture"]).write_bytes(b"picture at " + given["ticks"].encode())
                if "film" in given:
                    Path(given["film"]).write_bytes(webp(b"moments " + given["film-ticks"].encode() + b","))
                if "fullest" in given:
                    first = given["ticks"].split(",")[0]
                    Path(given["fullest"]).write_bytes(b"picture at " + first.encode())
                    ends[0].out += f"@ fullest {first}\n"
            for name in ("picture", "fullest") if saved else ():  # and then it ended, at the film
                Path(given[name]).write_bytes(b"picture at 9")
            return ends.pop(0)
        self.said = []
        with mock.patch.object(godot_run, "binary", return_value=self.engine), mock.patch.object(godot_run, "prepare", self.prepare), \
                mock.patch.object(godot_run, "_screen", return_value=["a", "screen"]), mock.patch.object(godot_run, "run", run):
            self.problem = godot_run.picture(self.game, file or self.file, report=self.said.append, **more)
            return self.problem and str(self.problem)

    def test_it_is_saved_where_it_was_asked_for(self):
        self.assertIsNone(self.picture(ticks=90))
        self.assertEqual(self.cmd[:3], ["a", "screen", self.engine])
        self.assertEqual((self.file.read_bytes(), self.said), (b"picture at 90", [f"Saved: {self.file.resolve()}"]))

    def test_each_godot_has_folders_of_its_own(self):
        """Two tickets of a game make their pictures at the same moment, and somebody plays it: in the same folders one read what the other wrote."""
        tape = self.tmp / "tape.json"
        tape.write_text('{"seed": 1, "ticks": 60, "commands": []}', encoding="utf-8")
        seen = set()
        for more in ({}, {}, {"tape": tape}):
            self.picture(**more)
            (also,) = self.tries
            (home,) = {also[name] for name in godot_run.PERSONS}
            self.assertFalse(Path(home).exists(), "it goes with the copy")
            seen.add(home)
        self.assertEqual(len(seen), 3)

    def test_without_a_file_it_becomes_the_picture_that_the_dashboard_shows(self):
        its = self.game / ".studio" / "look.png"
        with mock.patch.object(self, "file", None):
            self.assertIsNone(self.picture())
        self.assertEqual((its.read_bytes(), self.said), (b"picture at 60", [f"Saved: {its.resolve()}"]))

    def test_a_small_copy_for_the_album_lies_beside_the_picture_of_the_dashboard(self):
        """It counts while it is as old as the one beside it (tools/album.py)."""
        made, its = self.tmp / "fullest.png", self.game / ".studio"
        its.mkdir(exist_ok=True)
        made.write_bytes(b"large")
        godot_run._lay_both(made, its / "look.png", 1000)
        self.assertEqual([file.name for file in its.glob("look*")], ["look.png"])  # Godot could make none
        made.with_suffix(".webp").write_bytes(b"small")
        godot_run._lay_both(made, its / "other.png", 1000, small=False)  # somebody asked for a file of their own
        self.assertEqual([file.name for file in its.glob("other*")], ["other.png"])
        godot_run._lay_both(made, its / "look.png", 2000)
        self.assertEqual([(file.name, file.read_bytes(), file.stat().st_mtime) for file in sorted(its.glob("look*"))], [("look.png", b"large", 2000), ("look.webp", b"small", 2000)])

    def test_the_one_before_stays_whole_when_something_stops_it_while_it_is_written(self):
        its = self.game / ".studio" / "look.png"
        its.parent.mkdir(exist_ok=True)
        its.write_bytes(b"the one before")
        with mock.patch.object(self, "file", None), mock.patch.object(godot_run.os, "utime", side_effect=OSError("stopped")), self.assertRaises(OSError):
            self.picture()
        self.assertEqual(its.read_bytes(), b"the one before")

    def test_it_is_saved_also_when_the_game_printed_an_error(self):
        self.assertEqual(self.picture(ended=ran(err="ERROR: x\n   at: y\n")), "the game printed errors: ERROR: x")
        self.assertEqual(self.problem.said, "ERROR: x\n   at: y")
        self.assertTrue(self.file.is_file())

    def test_a_game_that_ends_early_leaves_none(self):
        self.assertEqual(self.picture(takes=False), "the game ended before the picture was taken")
        self.assertEqual((self.file.exists(), self.said), (False, []))

    def test_one_that_takes_too_long_says_how_far_it_came_and_what_would_fit(self):
        slow = ran(None, HEADER + "@ tick 0\n@ tick 1100\n@ tick 2150\n", seconds=480)
        self.assertEqual(self.picture(takes=False, ended=slow, ticks=5400), "the game did not end by itself within 480 seconds; "
                         "it had come to tick 2150 of 5400. Ask for fewer ticks: --ticks 600 should fit")
        self.assertEqual((self.limit, self.problem.said), (480, ""), "an agent's shell ends every command after ten minutes")
        self.picture(ticks=600)
        self.assertEqual(self.limit, 210, "more time for more ticks")
        self.assertLess(600 / 2150 * 480, 210 - godot_run.PICTURE_SAVING, "what is proposed has to fit into the shorter time that it gets")
        self.assertEqual(self.picture(takes=False, ended=ran(None, seconds=156)), "the game did not end by itself within 156 seconds; it had come "
                         "to tick 0 of 60. So fewer ticks would not help: it hangs, or this computer is very busy")
        self.assertEqual(self.limit, 156)

    def test_a_crash_while_drawing_without_a_graphics_card_gets_a_second_try_without_what_mesa_has_kept(self):
        """Mesa had kept machine code from a computer with another processor, and an instruction in it was unknown here."""
        without = HEADER + "Vulkan 1.4.318 - Forward+ - Using Device #0: Unknown - llvmpipe (LLVM 20.1.2, 256 bits)\n"
        tidy = "Illegal instruction\nxvfb-run: error: problem while cleaning up temporary directory\n"  # it hides the crash behind a code of its own
        for first in (ran(132, without), ran(134, without), ran(139, without), ran(-4, without), ran(5, without, tidy)):
            self.assertIsNone(self.picture(ended=[first, ran(out=without)]), first.code)
            self.assertEqual(self.tries, [self.tries[0], {**self.tries[0], "MESA_SHADER_CACHE_DISABLE": "true"}])
            self.assertEqual(self.said, ["This computer draws without a graphics card, and that crashed at first. A second try went well, "
                                         "and the game looks the same.", f"Saved: {self.file.resolve()}"])
            self.file.unlink()
        self.assertEqual(self.picture(ended=[ran(132, without), ran(132, without)]), "the game crashed (exit code 132)")
        self.assertEqual((len(self.tries), self.said, self.file.exists()), (2, [], False))

    def test_nothing_else_gets_a_second_try(self):
        card = HEADER + "Vulkan 1.4.312 - Forward+ - Using Device #0: NVIDIA - NVIDIA GeForce RTX 3060\n"
        without = HEADER + "llvmpipe\n"
        for ended in (ran(out=without), ran(139, card), ran(1, without), ran(None, without), ran(out=without, err="ERROR: x\n   at: y\n")):
            self.picture(ended=ended)
            self.assertEqual(len(self.tries), 1, (ended.code, ended.out))

    def test_with_the_values_of_a_variant(self):
        values = self.tmp / "E-0001-a.json"
        values.write_text("{}", encoding="utf-8")
        self.assertIsNone(self.picture(says=["tuning: E-0001/a {}"], tuning=values, variant="E-0001/a"))
        self.assertEqual(self.cmd[-2:], [f"--tuning={values.resolve()}", "--variant=E-0001/a"])
        self.assertEqual(self.said[0], "tuning: E-0001/a {}")
        self.assertEqual(self.picture(tuning=values, variant="E-0001/a"), "the game never said that it plays E-0001/a, so nobody has seen that variant")

    def test_it_never_becomes_a_part_of_the_game(self):
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "tickets" / ".gdignore").write_text("", encoding="utf-8")
        for name in (".studio/a.png", "tickets/T-0001/a.png"):
            self.assertIsNone(self.picture(self.game / name))
            self.assertTrue((self.game / name).is_file())
        for name in ("a.png", "Assets/Look/a.png"):
            with self.assertRaisesRegex(godot_run.Problem, f"^Godot would take {name} for a part of the game"):
                self.picture(self.game / name)
            self.assertFalse((self.game / name).exists())

    def test_it_becomes_no_part_of_another_game_and_the_builder_puts_it_into_the_copy_of_its_ticket(self):
        studio = self.tmp / "studio"
        (studio / "games").mkdir(parents=True)
        (studio / "studio.json").write_text('{"projects": [{"slug": "pong", "path": "games/pong"}]}', encoding="utf-8")
        main, mine, other = (studio / "games" / name for name in ("pong", ".worktrees/pong-T-0001/games/pong", ".worktrees/pong-T-0002/games/pong"))
        for folder in (main, mine, other):
            shutil.copytree(self.game, folder)
        for role, ticket in (("builder", "T-0001"), ("qa", ""), ("", "")):
            with self.assertRaisesRegex(godot_run.Problem, "^Godot would take Assets/Look/a.png for a part of the game"), \
                    mock.patch.dict(os.environ, {"STUDIO_ROOT": str(studio), "STUDIO_ROLE": role, "STUDIO_TICKET": ticket}):
                self.picture(mine / "Assets/Look/a.png")
        for role, ticket, refused in (("builder", "T-0001", (main, other)), ("builder", "", (main,)), ("qa", "", ()), ("", "", ())):
            with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(studio), "STUDIO_ROLE": role, "STUDIO_TICKET": ticket}):
                for folder in (main, mine, other, self.tmp):
                    file = folder / ".studio" / f"by {role} {ticket}.png"
                    if folder in refused:
                        with self.assertRaisesRegex(godot_run.Blocked, r"^C12 worktree isolation \(P4\): the builder writes in the copy of its ticket"):
                            self.picture(file)
                    else:
                        self.assertIsNone(self.picture(file))
                    self.assertEqual(file.is_file(), folder not in refused, (role, ticket, str(file)))

    def test_nothing_but_a_picture_is_written(self):
        for file, ticks, said in ((self.game / "game.json", 60, "game.json does not end in .png"), (self.file, 0, "--ticks must be at least 1")):
            with self.assertRaisesRegex(godot_run.Problem, said):
                self.picture(file, ticks=ticks)

    def test_several_moments_come_into_one_picture_and_the_fullest_alone_is_the_one_for_the_dashboard(self):
        look, looks = (self.game / ".studio" / name for name in ("look.png", "looks.png"))
        with mock.patch.object(self, "file", None):
            self.assertIsNone(self.picture(ticks=[120, 480, 300], ended=ran(out=HEADER + "@ across 2\n")))
        self.assertEqual((looks.read_bytes(), look.read_bytes()), (b"picture at 120,480,300", b"picture at 120"))
        self.assertEqual(self.said, [f"Saved: {looks.resolve()} (row by row, from the left, after tick 120, 480 / 300)",
                                     f"Saved: {look.resolve()} (after tick 120 alone)"])
        self.assertEqual(self.limit, 198, "as long as the latest of them takes")
        shutil.rmtree(look.parent)
        self.assertIsNone(self.picture(ticks=[120, 480]))
        self.assertEqual((self.file.read_bytes(), len(self.said), look.parent.is_dir() and look.exists()), (b"picture at 120,480", 1, False))
        with self.assertRaisesRegex(godot_run.Problem, "--ticks must be at least 1"):
            self.picture(ticks=[120, 0])

    def test_the_picture_of_a_newer_game_stays_on_the_page_when_that_of_an_older_one_is_done_later(self):
        """Two pieces land one right after the other: while a round of the game with the first is still drawn, the second brings its own picture along."""
        look, looks = (self.game / ".studio" / name for name in ("look.png", "looks.png"))

        def meanwhile(later):
            def prepare(godot, game, to, keep, tape):
                to.mkdir()
                look.parent.mkdir(exist_ok=True)
                look.write_bytes(b"newer")
                os.utime(look, (time.time() + later,) * 2)
            return prepare
        for later, shown in ((1, b"newer"), (-60, b"picture at 120"), (86400, b"picture at 120")):  # the last is of a clock that was wrong
            self.prepare = meanwhile(later)
            with mock.patch.object(self, "file", None):
                self.assertIsNone(self.picture(ticks=[120, 480]))
            self.assertEqual((look.read_bytes(), looks.read_bytes()), (shown, b"picture at 120,480"), later)
            self.assertEqual("The person's page keeps its picture: it shows a newer game than this one" in self.said, later == 1, self.said)

    def tape(self, **changed):
        path = self.tmp / "tape.json"
        path.write_text(json.dumps({"seed": 7, "ticks": 200, "commands": [[40, 1, "move", 1]], **changed}), encoding="utf-8")
        return path

    def test_a_recorded_game_counts_only_when_the_game_says_that_it_plays_it(self):
        tape = self.tape()
        self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=tape, ticks=200))
        self.assertEqual(self.tries[0]["STUDIO_TAPE"], str(tape.resolve()))
        self.assertNotIn(self.tries[0]["APPDATA"], (None, os.environ.get("APPDATA")), "a best score of the recording would become the person's")
        for says in ([], ["tape: seed 8, 200 ticks"]):
            self.assertEqual(self.picture(says=says, tape=tape, ended=ran(err="ERROR: x\n")),
                             "the game never said that it plays the recorded game, so this is no picture of it; the game printed errors: ERROR: x")
        crashed = ran(132, HEADER + "llvmpipe\n")
        self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=tape, ended=[crashed, ran()]))
        self.assertEqual(self.tries[1], {**self.tries[0], **godot_run.AFRESH})

    def test_a_recorded_game_is_seen_from_the_beginning_to_the_end_when_nobody_says_which_moments(self):
        says = ["tape: seed 7, 200 ticks"]
        self.assertIsNone(self.picture(says=says, tape=self.tape()))
        self.assertEqual(self.file.read_bytes(), b"picture at 22,44,66,88,111,133,155,177,200")
        self.assertIsNone(self.picture(says=["tape: seed 7, 3 ticks"], tape=self.tape(ticks=3)))
        self.assertEqual(self.file.read_bytes(), b"picture at 1,2,3")

    def test_a_recorded_game_becomes_a_film_for_the_dashboard_as_well(self):
        film, look = self.game / godot_run.FILM, self.game / godot_run.LOOK
        with mock.patch.object(self, "file", None):
            for ticks, first, moments in ((200, 2, 34), (3, 3, 1), (4000, 3406, 100)):
                self.assertIsNone(self.picture(says=[f"tape: seed 7, {ticks} ticks"], tape=self.tape(ticks=ticks)))
                self.assertEqual(godot_run.film_in(film), {"moments": moments, "across": 10, "rate": 10})
                taken = film.read_bytes().split(b"moments ")[1].split(b"FILM")[0].split(b",")  # what stands behind it may hold a comma of its own
                self.assertEqual((taken[0], taken[-2]), (b"%d" % first, b"%d" % ticks), "its last ten seconds")
        self.assertIn("(from tick 3406 on, for the dashboard)", self.said[-1])
        kept = film.read_bytes()
        self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape()))
        self.assertEqual(film.read_bytes(), kept, "somebody asked for another file")
        self.assertFalse([word for word in map(str, self.cmd) if word.startswith("--film")])
        for n, more in enumerate((dict(says=["tape: seed 7, 200 ticks"], tape=self.tape(), ticks=[5, 9]), dict(ticks=60), dict(file=look))):
            with mock.patch.object(self, "file", None):
                self.assertIsNone(self.picture(**more))
                self.assertEqual(film.read_bytes(), kept, "a picture of the very same game costs it no film")
                (self.game / "Assets/new.txt").write_text(str(n), encoding="utf-8")
                self.assertIsNone(self.picture(**more))
            self.assertFalse(film.exists(), "an old film does not belong to a new game")
            film.write_bytes(kept)
            (self.game / "Assets/new.txt").unlink()
        film.write_bytes(godot_run.as_film(webp(b"x"), 9))
        with mock.patch.object(self, "file", None):
            self.assertIsNone(self.picture(ticks=60))
        self.assertFalse(film.exists(), "nobody knows which game this one shows")

    def test_the_recording_of_the_tests_never_takes_the_place_of_somebody_who_plays(self):
        """The page of the Lantern Fox showed a few steps and five lines of talk, for the sample had been laid over the round."""
        pages = [self.game / name for name in (godot_run.LOOK, godot_run.FILM)]
        sample, says = self.game / godot_run.SAMPLE, ["tape: seed 7, 200 ticks"]
        sample.parent.mkdir(parents=True, exist_ok=True)
        sample.write_text(self.tape().read_text(encoding="utf-8"), encoding="utf-8")
        kept = "The person's page keeps its picture and its film: "

        with mock.patch.object(self, "file", None):
            self.assertIsNone(self.picture(says=says, tape=sample))
            self.assertEqual([path.exists() for path in pages], [True, True], "a game that has nothing else shows that")
            self.assertFalse(godot_run.shows_play(pages[0]))
            self.assertIsNone(self.picture(says=says, tape=self.tape()))
            self.assertNotIn(kept, " ".join(self.said))
            self.assertTrue(godot_run.shows_play(pages[0]))
            (self.game / "Assets/new.txt").write_text("the game goes on", encoding="utf-8")
            was = [path.read_bytes() for path in pages]
            for more in ({}, {"ticks": [5, 9]}, {"ticks": 60}, {"file": pages[0], "ticks": 60}):
                self.assertIsNone(self.picture(says=says, tape=sample, **more))
                self.assertEqual([path.read_bytes() for path in pages], was, more)
                self.assertEqual(len([line for line in self.said if line.startswith(kept)]), 1)
                self.assertIn(f"Saved: {(self.game / godot_run.LOOKS).resolve()}", self.said[1])
                self.assertFalse([word for word in map(str, self.cmd) if word.startswith("--film")], "nobody waits for a film that is not kept")

    def test_the_pictures_are_there_when_the_computer_has_no_room_left_for_the_film(self):
        """Saving the film takes more than half a gigabyte for a few seconds. So it is the last thing, and a second try would only need as much again."""
        film, look = self.game / godot_run.FILM, self.game / godot_run.LOOK
        crashed = ran(code=132, out=HEADER + "Using Device #0: Unknown - llvmpipe (LLVM 20.1.2)\n@ fullest 200\n@ film 34\n")

        with mock.patch.object(self, "file", None):
            said = self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape(), ended=[crashed], saved=True)
        self.assertEqual((len(self.tries), look.is_file(), film.exists()), (1, True, False))
        self.assertIn("while the film was saved, and the pictures are there", said)
        script = godot_run.PICTURE.read_text(encoding="utf-8")
        last = script[script.index("func _save() -> Error:"):script.index("func _save_pictures()")]
        self.assertLess(last.index("_save_pictures()"), last.index("_save_film()"))

    def test_a_film_says_itself_what_lies_in_it_and_stays_a_picture_that_others_can_read(self):
        """What is of the studio lies behind the picture, where a WebP has room for it: VP8X first, then the picture as Godot wrote it."""
        file, of = self.tmp / "film.webp", "0123456789abcdef"
        for held in (b"even", b"uneven."):
            plain = webp(held, 6400, 3600)
            film = godot_run.as_film(plain, 97, of=of)
            file.write_bytes(film)
            self.assertEqual((godot_run.film_in(file), godot_run.whole(file)), ({"moments": 97, "across": 10, "rate": 10}, True))
            self.assertEqual((film[:4], int.from_bytes(film[4:8], "little"), film[8:12], len(film) % 2), (b"RIFF", len(film) - 8, b"WEBP", 0))
            self.assertEqual(film[12:30], b"VP8X\x0a\0\0\0\0\0\0\0" + (6399).to_bytes(3, "little") + (3599).to_bytes(3, "little"))
            self.assertEqual(film[30:30 + len(plain) - 12], plain[12:])
            behind = film[30 + len(plain) - 12:]
            self.assertEqual((behind[:4], behind[8:].rstrip(b"\0")), (b"FILM", b"studio-film\x0097 10 10 " + of.encode()))
            file.write_bytes(film[:-4])
            self.assertFalse(godot_run.whole(file), "it was cut off")
            file.write_bytes(plain)
            self.assertEqual((godot_run.film_in(file), godot_run.whole(file)), (None, True))

    def test_the_film_of_an_older_studio_counts_until_there_is_a_newer_one(self):
        """Beside that PNG lay a small copy of it with the name that the film has now."""
        new, old = self.game / godot_run.FILM, self.game / godot_run.OLD_FILM
        new.parent.mkdir(exist_ok=True)
        self.assertEqual(godot_run.film_of(self.game), new)
        old.write_bytes(godot_run.as_film(b"\x89PNG\r\n\x1a\n" + b"x" * 60, 9))
        new.write_bytes(webp(b"small"))
        self.assertEqual((godot_run.film_of(self.game), godot_run.film_in(old)["moments"]), (old, 9))
        with mock.patch.object(self, "file", None):
            self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape()))
        self.assertEqual((godot_run.film_of(self.game), old.exists()), (new, False))

    def test_a_picture_is_older_than_what_was_changed_while_it_was_taken(self):
        """With a film it may take eight minutes. Rules that were changed meanwhile are not in it, and a sketch would be done with it."""
        before, meanwhile = self.game / "Assets/Sim/Before.cs", self.game / "Assets/Sim/Meanwhile.cs"
        before.write_text("//", encoding="utf-8")

        def says():
            yield "tape: seed 7, 200 ticks"
            meanwhile.write_text("//", encoding="utf-8")
        with mock.patch.object(self, "file", None):
            self.assertIsNone(self.picture(says=says(), tape=self.tape()))
        for seen in (self.game / file for file in (godot_run.LOOK, godot_run.LOOKS, godot_run.FILM)):
            with self.subTest(seen.name):
                self.assertLessEqual(before.stat().st_mtime, seen.stat().st_mtime)
                self.assertLess(seen.stat().st_mtime, meanwhile.stat().st_mtime)

    def test_when_the_time_is_nearly_up_the_moments_that_are_there_are_saved_and_the_others_named(self):
        """An agent's own limit had ended it, and nothing was left of eight minutes of drawing."""
        film, looks, said = self.game / godot_run.FILM, self.game / godot_run.LOOKS, ["tape: seed 7, 200 ticks"]
        out = HEADER + "@ tick 60\n@ tick 160\n@ missing 177,200\n@ film 25\n@ across 3\n"
        with mock.patch.object(self, "file", None):
            problem = self.picture(says=said, tape=self.tape(), ended=ran(out=out, seconds=95))
            self.assertEqual(problem, "this took too long, and the picture of tick 177 and 200 is missing, and the end of the film. What was there by "
                             "then is saved; it had come to tick 160 of 200. Ask for fewer ticks: --ticks 150 should fit")
            self.assertIn(f"--seconds={self.limit - godot_run.PICTURE_SAVING}", self.cmd)
            self.assertEqual(godot_run.film_in(film)["moments"], 25, "the page shows no empty moment")
            self.assertEqual(self.said[0], f"Saved: {looks.resolve()} (row by row, from the left, after tick 22, 44, 66 / 88, 111, 133 / 155)")
        problem = self.picture(takes=False, ticks=[500, 400], ended=ran(out=HEADER + "@ missing 500,400\n", seconds=95))
        self.assertEqual(problem, "this took too long, and the picture of tick 500 and 400 is missing; it had come to tick 0 of 500. "
                         "So fewer ticks would not help: it hangs, or this computer is very busy")
        self.assertFalse(self.file.exists())

    def test_the_next_go_takes_only_the_moments_that_are_missing(self):
        """A busy computer came to the fourth of nine, and the next go began again with the first."""
        whole_one, seen, real = b"\x89PNG\r\n\x1a\n...IEND\xaeB`\x82", [], self.picture

        def go(out, leaves=(), **more):
            def says():
                folder = Path(next(word for word in self.cmd if str(word).startswith("--kept="))[7:])
                seen.append((folder, sorted(path.name for path in folder.iterdir())))
                for name, raw in leaves:
                    (folder / name).write_bytes(raw)
                yield "tape: seed 7, 200 ticks"
            return real(says=says(), ticks=[60, 120, 200], ended=ran(out=HEADER + out, seconds=95), **more)
        slow = "@ tick 130\n@ missing 200\n"
        self.assertEqual(go(slow, [("60.png", whole_one), ("120.png", whole_one), ("200.png", whole_one[:9])], tape=self.tape()),
                         "this took too long, and the picture of tick 200 is missing. What was there by then is saved; it had come to tick 130 of 200. "
                         "The same command once more takes only what is missing: 3 moments are there")
        go(slow, tape=self.tape(seed=7, commands=[[40, 1, "move", -1]]))
        self.assertIsNone(go("", tape=self.tape()))
        go("", tape=self.tape())
        self.assertEqual([names for _, names in seen], [[], [], ["120.png", "60.png"], []], "half a picture is none, one of another game is none, and once all is well they go")
        self.assertEqual((seen[0][0] == seen[2][0], seen[0][0] == seen[1][0]), (True, False))

    def test_a_game_that_moves_something_by_godots_own_clock_gets_more_frames_before_each_moment(self):
        self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape(), ticks=200)
        self.assertIn("--settles=60", self.cmd, "all of the kit goes by the ticks of the rules")
        view = self.game / "Assets/Game/PongView.cs"
        view.write_text(view.read_text(encoding="utf-8") + "// CreateTween()\n", encoding="utf-8")
        self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape(), ticks=200)
        self.assertIn("--settles=300", self.cmd)
        view.write_text(view.read_text(encoding="utf-8").replace("CreateTween()", "PositionSmoothingEnabled = true"), encoding="utf-8")
        self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape(), ticks=200)
        self.assertIn("--settles=300", self.cmd, "Godot moves such a camera a little in each frame")

    def test_the_page_may_be_reading_the_old_film_and_never_gets_half_of_the_new_one(self):
        """Windows takes no file away that somebody reads, and a browser shows also the half of a picture."""
        film, refused, written = self.game / godot_run.FILM, [], []
        film.parent.mkdir(exist_ok=True)
        film.write_bytes(b"old")
        unlink, write_bytes = Path.unlink, Path.write_bytes

        def held(path, *more, **words):
            if path.name == film.name and not refused:
                refused.append(path)
                raise PermissionError(13, "it is being read")
            return unlink(path, *more, **words)
        with mock.patch.object(self, "file", None), mock.patch.object(Path, "unlink", held), \
                mock.patch.object(Path, "write_bytes", lambda path, raw: (written.append(path), write_bytes(path, raw))[1]):
            self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape()))
        self.assertEqual((len(refused), godot_run.film_in(film)["moments"]), (1, 34))
        self.assertNotIn(film.resolve(), [path.resolve() for path in written])
        self.assertEqual([path.name for path in film.parent.glob("film*")], ["film.webp"])

    def test_a_film_that_godot_wrote_only_in_part_is_none(self):
        """Its picture is there all the same. The tool itself fell over one of few bytes, and made a longer one look whole."""
        film = self.game / godot_run.FILM
        for raw in (webp(b"cut off in the middle")[:-9], webp(b"")[:20], b""):
            with mock.patch.object(self, "file", None), mock.patch.object(sys.modules[__name__], "webp", return_value=raw):
                self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=self.tape()))
            self.assertEqual(((self.game / godot_run.LOOK).is_file(), film.exists()), (True, False), raw)

    def test_a_round_of_the_stand_in_is_shown_and_the_end_of_it_is_not_the_picture_of_the_game(self):
        """The panel at the end of a round hid the game, and more was to be seen on it than anywhere else."""
        played = mock.Mock(return_value=(self.tape(), [range(40, 70), range(150, 201)], None))
        with mock.patch.object(self, "file", None), mock.patch.object(godot_run, "_round", played):
            self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], played=True, seed=3))
        self.assertEqual(played.call_args.args[2:4], (3, 1))
        self.assertIn("--ended=44,66,155,177,200", self.cmd)
        self.assertEqual(godot_run.film_in(self.game / godot_run.FILM)["moments"], 34)
        played.return_value = (self.tape(ticks=4000), [range(2000, 2150)], 1400)
        with mock.patch.object(self, "file", None), mock.patch.object(godot_run, "_round", played):
            self.assertIsNone(self.picture(says=["tape: seed 7, 4000 ticks"], played=True))
            self.assertIn("--film-ticks=" + ",".join(map(str, range(1400, 2000, 6))), self.cmd, "ten seconds from where the round says")
            self.assertIsNone(self.picture(says=["tape: seed 7, 4000 ticks"], played=True, ticks=[300]))
        self.assertFalse([word for word in map(str, self.cmd) if word.startswith("--film")], "one moment of it is no film")

    def test_the_round_and_the_picture_together_end_before_the_shell_of_the_agent_does(self):
        clock, tape = [1000.0], self.tape(ticks=7200)

        def played(*_):
            clock[0] += 100
            return tape, [], None
        with mock.patch.object(godot_run, "_round", played), mock.patch.object(godot_run.time, "monotonic", lambda: clock[0]):
            self.picture(says=["tape: seed 7, 7200 ticks"], played=True)
        self.assertEqual(self.limit, godot_run.PICTURE_MOST - 100)
        self.assertIn(f"--seconds={self.limit - godot_run.PICTURE_SAVING}", self.cmd)

    def test_a_recorded_game_is_played_with_its_own_values_and_not_with_those_of_the_game(self):
        (self.game / "Assets/tuning.json").write_text('{"paddle_speed": 5}', encoding="utf-8")

        self.prepare = lambda godot, game, to, keep, tape: shutil.copytree(game, to, ignore=godot_run.LEFT_OUT) and None
        for its, shipped in (({}, []), ({"tuning": {"paddle_speed": 900}}, ['{"paddle_speed": 900}'])):
            to_run = self.tape(**its)
            self.assertIsNone(self.picture(says=["tape: seed 7, 200 ticks"], tape=to_run))
            self.assertEqual(self.shipped, shipped)
        self.assertEqual((self.game / "Assets/tuning.json").read_text(encoding="utf-8"), '{"paddle_speed": 5}')

    def test_a_recorded_game_that_cannot_be_shown_is_refused(self):
        def refused(said, **more):
            with self.assertRaisesRegex(godot_run.Problem, said):
                self.picture(**more)
            self.assertFalse(self.file.exists())
        refused("^the recorded game ends with tick 200, and --ticks asks for 201$", tape=self.tape(), ticks=[100, 201])
        refused("^--tape and --variant do not go together", tape=self.tape(), tuning="a.json", variant="E-0001/a")
        refused("cannot be read: ", tape=self.tmp / "gone.json")
        for changed in ({"ticks": 0}, {"ticks": "9"}, {"seed": 1.5}, {"commands": [[1, 1, "move"]]}, {"commands": [[1, 1, 1, 1]]}, {"commands": 3},
                        {"tuning": {"a": True}}, {"tuning": 3}):
            refused(r'is no recorded game .*One looks like {"seed": 1, "ticks": 200', tape=self.tape(**changed))
        (self.tmp / "tape.json").write_text("[", encoding="utf-8")
        refused("is no recorded game", tape=self.tmp / "tape.json")
        for name, (line, _) in godot_run.TAPE_PLACES.items():
            path = self.game / name
            text = path.read_text(encoding="utf-8")
            for other in (text.replace(line, "x"), text + line):
                path.write_text(other, encoding="utf-8")
                refused(f"stand in {name} exactly once, as in templates/godot-game, and stands there [02] times. Without --tape", tape=self.tape())
                self.assertIsNone(self.picture(), "without a recording it does not matter")
                self.file.unlink()
            path.write_text(text, encoding="utf-8")

    def test_only_the_copy_learns_to_play_a_recorded_game(self):
        its = godot_run._names(self.game)
        before = godot_run._prints(self.game, its)

        def prepare(to, **more):
            with mock.patch.object(godot_run, "import_assets", return_value=None), mock.patch.object(godot_run, "build", return_value=None):
                self.assertIsNone(godot_run.prepare(self.engine, self.game, self.tmp / to, **more))
            return godot_run._prints(self.tmp / to, godot_run._names(self.tmp / to))
        self.assertEqual({name for name, there in prepare("to", tape=True).items() if there != before.get(name)},
                         {*godot_run.TAPE_PLACES, "Assets/Sim/StudioTape.cs", *godot_run.MARK_PLACES, godot_run.MARKS_SCRIPT, godot_run.EVERY_GAME})
        for name in (*godot_run.TAPE_PLACES, *godot_run.MARK_PLACES):
            was, now = ((folder / name).read_text(encoding="utf-8").count("\n") for folder in (self.game, self.tmp / "to"))
            self.assertEqual(was, now, "an error of the build names the line of the file that the builder has")
        self.assertEqual(godot_run._prints(self.game, godot_run._names(self.game)), before)
        self.assertNotIn("Assets/Sim/StudioTape.cs", prepare("checked"), "a check, a game to play and a finished program are made of this")
        (self.game / "Assets/Sim/World.cs").write_text("other", encoding="utf-8")
        self.assertNotIn("Assets/Sim/StudioTape.cs", prepare("other", tape=True))

    def test_whatever_the_kit_writes_and_every_board_and_bar_of_it_is_known(self):
        for name, places in godot_run.MARK_PLACES.items():
            text = (self.game / name).read_text(encoding="utf-8")
            for line in places:
                self.assertEqual(text.count(line), 1, f"{line} in {name}")
            self.assertEqual(text.count("DrawStyleBox("), sum("DrawStyleBox(" in line for line in places), name)
        shutil.rmtree(self.game / "Assets/Game/Kit")
        self.assertEqual(godot_run._with_marks(self.game), {}, "a game without the kit gets its picture all the same")

    def test_what_cannot_be_read_is_said_once_with_every_moment_and_what_to_do(self):
        said = godot_run.unread([("120", "dim|fire|1.6|right above"), ("300", "dim|fire|1.4|right above"), ("300", "bar|fire|1.1|right above"), ("120", "small|24 m|9.0|left"), ("300", "small|7 m|9.0|left"), ("300", "over|Lise\x01beside Lise|0.0|middle above")],
                                {120: "the station", 300: "film"})
        self.assertEqual(len(said), 4)
        self.assertRegex(said[0], r'^"fire" \(right above\) is hard to read: 1.4 to 1 .* need 4.5\. Put it on a board .*\(after tick the station \(120\), film \(300\)\)$')
        self.assertRegex(said[1], r'^the bar beside "fire" .* 1.1 to 1 against its trough, and it needs 3\. Words.Bar')
        self.assertRegex(said[2], r'^"24 m" \(left\) is 9.0 high, too small .*\(after tick the station \(120\), film \(300\)\)$')
        self.assertRegex(said[3], r'^"Lise" and "beside Lise" .* lie on top of each other')
        self.assertRegex(godot_run.unread([("9", "edge bar|Fire|70.0|right")])[0], r'^the bar or dial of "Fire" \(right\) is cut off at the edge of the window, by 70.0')
        self.assertRegex(godot_run.unread([("9", "under bar|Fire\x01Coal|0.0|middle")])[0], r'^the bar or dial of "Fire" \(middle\) lies behind the board of "Coal"')
        self.assertEqual(godot_run.unread([]), [])
        every = godot_run.MARKS.read_text(encoding="utf-8")
        for kind in re.findall(r'Say\((?:needs == Plain \? )?"([\w ]+)"', every) + ["dim large", "face", "free"]:
            self.assertEqual(len(godot_run.unread([("1", kind + "|a\x01b|1.0|left")])), 1, kind)

    def test_the_screen(self):
        def screen(platform, *programs, **env):
            with mock.patch.object(sys, "platform", platform), mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(shutil, "which", lambda name: name if name in programs else None):
                return godot_run._screen()
        self.assertEqual((screen("win32"), screen("darwin")), ([], []))
        self.assertEqual(screen("linux", "xvfb-run", DISPLAY=":0")[0], "xvfb-run")  # nobody has to see it
        self.assertEqual((screen("linux", DISPLAY=":0"), screen("linux", WAYLAND_DISPLAY="wayland-0")), ([], []))
        with self.assertRaisesRegex(godot_run.Problem, "there is no screen here.* xvfb-run makes one"):
            screen("linux")


class GodotTierTests(TempFolder):
    """checks.godot_tier and check_c8 with Godot stubbed out."""

    def tier(self, found="4.8.0", prepared=None, amiss=None, boot=(True, "4/4")):
        with mock.patch.object(godot_run, "version", return_value=found), \
                mock.patch.object(godot_run, "prepare", return_value=prepared), \
                mock.patch.object(godot_run, "amiss", return_value=amiss), \
                mock.patch.object(checks, "godot_names", mock.Mock(**{"verdict.return_value": None}), create=True), \
                mock.patch.object(godot_run, "boot_test", return_value=boot) as self.boot, \
                mock.patch.object(tempfile, "tempdir", str(self.tmp)):
            result = checks.godot_tier(checks.Runner(TEMPLATE), "godot")
        self.assertEqual(list(self.tmp.iterdir()), [], "a temporary folder was left behind")
        return result

    def test_all_well_says_the_version_and_the_count(self):
        self.assertEqual(self.tier(), (True, "godot 4.8.0: 4/4 boot tests"))
        self.assertEqual(self.boot.call_args.kwargs["game"], TEMPLATE, "a trace is kept in the game, not in the copy")
        self.assertEqual(self.tier(boot=(True, "4/4; Godot itself crashed once, x")), (True, "godot 4.8.0: 4/4 boot tests; Godot itself crashed once, x"))

    def test_another_version_of_godot_is_a_fail(self):
        for found in ("4.7.2", "4.8.1", "4.8.0-rc1"):
            ok, detail = self.tier(found)
            self.assertFalse(ok)
            self.assertRegex(detail, f"^Godot {found} is here, and the game is made with 4.8.0.*`python tools/setup_computer.py`")
            self.boot.assert_not_called()

    def test_what_went_wrong_is_passed_on(self):
        self.assertEqual(self.tier(prepared="the import crashed (exit code 139)"), (False, "godot: the import crashed (exit code 139)"))
        self.boot.assert_not_called()
        self.assertEqual(self.tier(amiss="a.cs.uid is missing: run it"),
                         (False, "godot: a.cs.uid is missing: run it; and nothing else: all of the boot test passed, 4/4"))
        self.assertEqual(self.tier(boot=(False, "the boot test: 0 tests ran")), (False, "godot: the boot test: 0 tests ran"))

    def c8(self, godot_bin, tier=(True, "godot 4.8.0: 4/4 boot tests")):
        r = checks.Runner(self.tmp)
        r.dotnet, r.build = "dotnet", lambda: (True, "")
        r.simtests = lambda *a: subprocess.CompletedProcess(a, 0, "SMOKE OK ticks=600\n" if a else "ALL 34 TESTS PASSED\n", "")
        with mock.patch.dict(os.environ, GODOT_BIN=str(godot_bin)), mock.patch.object(checks, "godot_tier", return_value=tier) as self.called:
            return checks.check_c8(r, True)

    def test_without_godot_it_is_skipped_and_never_a_pass(self):
        status, detail = self.c8("none")
        self.assertEqual(status, "skipped")
        self.assertRegex(detail, "there is no Godot on this computer yet.*`python tools/setup_computer.py`")
        self.assertIn("all 34 tests passed", detail)
        self.called.assert_not_called()

    def test_a_path_that_leads_nowhere_is_a_fail(self):
        status, detail = self.c8(self.tmp / "nope")
        self.assertEqual(status, "fail")
        self.assertRegex(detail, "^Godot is not where it should be: .*nope.*`python tools/setup_computer.py`")
        self.called.assert_not_called()

    def test_the_tier_decides(self):
        self.assertEqual(self.c8(sys.executable), ("pass", "all 34 tests passed; smoke 600 ticks ok; godot 4.8.0: 4/4 boot tests"))
        self.assertEqual(self.c8(sys.executable, (False, "godot: no")), ("fail", "godot: no"))


class CommandTests(TempFolder):
    """The command line says what is wrong in a sentence, never with a traceback."""

    def command(self, *args, godot_bin):
        return subprocess.run([sys.executable, str(ROOT / "tools" / "godot_run.py"), *map(str, args)], capture_output=True,
                              env=dict(os.environ, GODOT_BIN=str(godot_bin)), encoding="utf-8", errors="replace", timeout=60)

    def test_problems(self):
        way_out = ".*`python tools/setup_computer.py`"
        for args, godot_bin, said in ((("play", TEMPLATE), "none", "there is no Godot on this computer yet" + way_out),
                                      (("setup", TEMPLATE), self.tmp / "no", "Godot is not where it should be: " + way_out),
                                      (("setup", TEMPLATE), self.tmp, "this is a folder, and Godot is the program in it" + way_out),
                                      (("setup", self.tmp), sys.executable, "is not a Godot game of this studio"),
                                      (("edit", TEMPLATE, "Assets/Editor/no.gd"), sys.executable, "Assets/Editor/no.gd is not there"),
                                      (("play", TEMPLATE, "--variant", "E-0001/a"), sys.executable, "--tuning and --variant belong together"),
                                      (("boot", TEMPLATE), "none", "there is no Godot on this computer yet"),
                                      (("picture", TEMPLATE, TEMPLATE / "game.json"), sys.executable, "game.json does not end in .png")):
            p = self.command(*args, godot_bin=godot_bin)
            self.assertEqual((p.returncode, p.stdout), (1, ""), args)
            self.assertRegex(p.stderr, rf"\APROBLEM: .*{said}.*\n\Z")

    def main(self, *args, **functions):
        """The command line in this process, with some of the functions behind it replaced. Returns (exit code, out, err)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            for name, function in functions.items():
                stack.enter_context(mock.patch.object(godot_run, name, function))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            try:
                code = godot_run.main([str(arg) for arg in args])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_what_stands_behind_the_two_dashes_goes_to_the_script_as_it_is(self):
        given = []
        for more in ([], ["--"], ["--", "one", "two three", "--", "--times", "-x"]):
            self.main("edit", "a game", "x.gd", *more, edit=lambda *args: given.append(args) or {})
        self.assertEqual(given, [("a game", "x.gd", []), ("a game", "x.gd", []), ("a game", "x.gd", ["one", "two three", "--", "--times", "-x"])])
        code, out, err = self.main("sync", "a game", "--", "x", sync=self.fail)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("only `edit` takes something behind --", err)

    def test_what_was_done_is_said_by_name(self):
        done = {"a.gd.uid": "new", "b.tscn": "gone", "project.godot": "changed"}
        self.assertEqual(self.main("edit", "g", "x.gd", edit=lambda *args: done), (0, "Godot wrote: a.gd.uid (new), project.godot\nTaken away: b.tscn\n", ""))
        self.assertEqual(self.main("edit", "g", "x.gd", edit=lambda *args: {"b.tscn": "gone"}), (0, "Taken away: b.tscn\n", ""))
        self.assertEqual(self.main("sync", "g", sync=lambda game: (["a.cs.uid"], ["b.png.import"])),
                         (0, "Godot wrote: a.cs.uid\nTaken away: b.png.import\n", ""))
        self.assertEqual(self.main("sync", "g", sync=lambda game: ([], []))[1][:14], "Nothing to do:")
        self.assertEqual(self.main("setup", "g", setup=lambda game: ["a", "b"]), (0, "Godot wrote: a, b\n", ""))
        self.assertEqual(self.main("setup", "g", setup=lambda game: [])[1][:14], "Nothing to do:")
        self.assertEqual(self.main("play", "g", play=lambda *args: None), (0, "", ""))
        self.assertEqual(self.main("play", "g", play=lambda *args: godot_run.Problem("the game exited 1", "ERROR: x\n   at: y")), (1, "", "ERROR: x\n   at: y\nPROBLEM: the game exited 1\n"))
        self.assertEqual(self.main("boot", "g", boot=lambda game, only: "15/15"), (0, "The boot test: 15/15 passed\n", ""))
        self.assertEqual(self.main("boot", "g", "--only", "the frog", boot=lambda game, only: {"the frog": "2/2"}[only[0]]),
                         (0, "The boot test: 2/2 passed, and the others were not played: C8 plays them all\n", ""))
        self.assertEqual(self.main("picture", "g", "a.png", picture=lambda *args: godot_run.Problem(repr(args))), (1, "", "PROBLEM: ('g', 'a.png', None, None, None, None)\n"))
        self.assertEqual(self.main("picture", "g", "--ticks", "9,5", "--tape", "t.json", picture=lambda *args: godot_run.Problem(repr(args))),
                         (1, "", "PROBLEM: ('g', None, [9, 5], None, None, 't.json')\n"))
        self.assertEqual(self.main("picture", "g", "--ticks", "9", "5", "7", "--tape", "t.json", picture=lambda *args: godot_run.Problem(repr(args))),
                         (1, "", "PROBLEM: ('g', None, [9, 5, 7], None, None, 't.json')\n"), "PowerShell makes three words of 9,5,7")
        self.assertEqual(self.main("edit", "g", "a.gd", "--", "--ticks", "9", "5", edit=lambda *args: self.assertEqual(args[2], ["--ticks", "9", "5"]) or {})[0], 0)
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", new_callable=io.StringIO) as said:
            godot_run.main(["picture", "g", "--ticks", "9,x"])
        self.assertIn("such as 120,300,480", said.getvalue())

    def test_the_problem_is_the_last_line_behind_what_godot_said(self):
        def edit(*args):
            raise godot_run.Problem("it failed", "SCRIPT ERROR: x\n   at: y")
        self.assertEqual(self.main("edit", "g", "x.gd", edit=edit), (1, "", "SCRIPT ERROR: x\n   at: y\nPROBLEM: it failed\n"))
        self.assertEqual(self.main("sync", "g", sync=mock.Mock(side_effect=PermissionError(13, "Permission denied", "a.cs"))),
                         (1, "", "PROBLEM: [Errno 13] Permission denied: 'a.cs'\n"))
        self.assertEqual(self.main("sync", "g", sync=mock.Mock(side_effect=godot_run.Blocked("C12 no."))), (1, "", "BLOCKED [C12] C12 no.\n"))
        # A script that prints in every frame does so a million times in a minute, and the reason would stand behind all of that.
        code, _, err = self.main("play", "g", play=lambda *args: godot_run.Problem("it failed", "x\n" * 100000))
        self.assertEqual((code, err.count("\n"), err.split("\n")[-2]), (1, 62, "PROBLEM: it failed"))

    def test_a_command_that_is_stopped_says_in_which_state_the_game_is(self):
        hear_who_stops_it(self)

        def stopped(number):
            def command(*args):
                self.assertNotEqual(signal.getsignal(number), signal.SIG_DFL, "this would end the tests")
                signal.raise_signal(number)
                self.fail("it went on")
            return command
        for number in (signal.SIGINT, *godot_run.STOPS):
            for name, more in (("setup", ()), ("sync", ()), ("edit", ("x.gd",))):
                self.assertEqual(self.main(name, "g", *more, **{name: stopped(number)}),
                                 (128 + number, "", "PROBLEM: stopped before it was done. The game is as it was\n"))
            self.assertEqual(self.main("play", "g", play=stopped(number)), (128 + number, "", "PROBLEM: stopped before it was done.\n"))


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

    def test_what_holds_for_every_game_names_nothing_of_this_one(self):
        """Else the first ticket of a new game would have to go through it."""
        numbers = re.findall(r'new Number\("(\w+)"', self.read("Assets/Sim/Pong/PongGame.cs"))
        self.assertIn("paddle_speed", numbers)
        for name in ("Assets/Tests/EveryGame.cs", "SimTests/EveryGame.cs", "SimTests/Program.cs"):
            # One test asks whether the page for whoever plays (ABOUT.txt) still tells of this one
            text = "\n".join(line for line in self.read(name).lower().splitlines() if "about" not in line)
            for word in ["pong", "paddle", '"move"', *numbers]:
                self.assertNotIn(word, text, name)

    def test_every_script_has_the_uid_that_godot_gave_it(self):
        scripts = {p.relative_to(TEMPLATE).as_posix() for p in (TEMPLATE / "Assets").rglob("*.cs")}
        uids = {p.relative_to(TEMPLATE).as_posix()[:-4] for p in (TEMPLATE / "Assets").rglob("*.uid")}
        self.assertEqual(scripts - uids, set(), "run `python tools/godot_run.py sync templates/godot-game`")
        self.assertEqual(uids - scripts, set(), "left behind by a script that is gone")
        self.assertTrue(scripts)

    def test_godot_does_not_look_into_the_folders_that_are_not_the_game(self):
        folders = {p.name for p in TEMPLATE.iterdir() if p.is_dir() and not p.name.startswith(".")}
        self.assertTrue({"Assets", "SimTests", "tests"} <= folders, folders)
        for folder in folders - {"Assets"}:
            self.assertTrue((TEMPLATE / folder / ".gdignore").is_file(), folder)

    def test_the_boot_test_does_not_sleep_between_its_frames(self):
        self.assertRegex(self.read("Assets/Tests/EveryGame.cs"),
                         r"void _Initialize\(\)\s*\{\s*OS\.LowProcessorUsageModeSleepUsec = 1000;.*\s*RunAll\(\);")

    def test_the_test_program_is_not_compiled_into_the_game(self):
        self.assertIn('<Compile Remove="SimTests/**" />', self.read("Game.csproj"))


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "there is no Godot here, or dotnet is not installed")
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
        return checks.godot_tier(checks.Runner(self.game), GODOT)

    def caught(self, *said):
        ok, detail = self.tier()
        self.assertFalse(ok, detail)
        for words in said:
            self.assertIn(words, detail)

    def test_the_template_passes_every_check(self):
        env = dict(os.environ, STUDIO_ROOT=str(self.tmp), STUDIO_EVENTS=str(self.tmp / "events.jsonl"))
        before = {p.relative_to(self.game): p.read_bytes() for p in self.game.rglob("*") if p.is_file()}
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "checks.py"), str(self.game), "--godot"], env=env,
                           capture_output=True, encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C8\s+boot smoke\s+PASS .*; godot 4\.8\.0: (\d+)/\1 boot tests\n")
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

    def test_a_part_of_the_boot_test_in_the_game(self):
        """Its own Check would come before the one that the tests mean, and every test of the game would pass."""
        for text in ("namespace Game.Tests { public sealed partial class BootTest { private static new void Check(bool ok, string otherwise) { } } }",
                     "namespace Game { namespace Tests { static class Math { } } }"):
            (self.game / "Assets/Game/More.cs").write_text(text + "\n", encoding="utf-8")
            status, detail = checks.check_c7(checks.Runner(self.game))
            self.assertEqual(status, "fail")
            self.assertIn("forbidden in the game More.cs:1: the boot test, which only Assets/Tests may name", detail)

    def test_another_ball_speed(self):
        self.change("Assets/Sim/Pong/PongGame.cs", '"ball_start_speed", 1000,', '"ball_start_speed", 1001,')
        status, detail = checks.check_c9(checks.Runner(self.game))
        self.assertEqual(status, "fail")
        self.assertRegex(detail, r"sample\.json: hash [0-9a-f]{12} != expected 68d570a0a000")

    def test_rules_that_ignore_one_of_their_numbers(self):
        rules = (self.game / "Assets/Sim/Pong/PongGame.cs").read_text(encoding="utf-8")
        for said, value in (("ball_start_speed", 1000), ("ball_max_speed", 2200)):
            with self.subTest(said):
                self.change("Assets/Sim/Pong/PongGame.cs", "N = Numbers.With(tuning);", 'N = new Dictionary<string, int>(Numbers.With(tuning)) { ["%s"] = %d };' % (said, value))
                status, detail = checks.check_c8(checks.Runner(self.game), False)
                self.assertEqual(status, "fail")
                self.assertIn(said + " matters to nothing", detail)
                (self.game / "Assets/Sim/Pong/PongGame.cs").write_text(rules, encoding="utf-8")

    def test_numbers_of_which_half_is_no_use_matter_all_the_same(self):
        """Half of the highest speed is less than the first speed here, and half of 0 is 0."""
        for name, was, now in (("ball_start_speed", 1000, 1200), ("ai_dead_zone", 1500, 0)):
            self.change("Assets/Sim/Pong/PongGame.cs", '"%s", %d,' % (name, was), '"%s", %d,' % (name, now))
        detail = checks.check_c8(checks.Runner(self.game), False)[1]
        self.assertIn("values the rules cannot run with", detail)  # which names the numbers of the template
        self.assertNotIn("every number changes the game", detail)

    # ---- with Godot
    @unittest.skipUnless(sys.platform.startswith("linux"), "a crash made on purpose ends in another way each time there (docs/engine-seams.md, fault 3)")
    def test_a_test_that_crashes_godot(self):
        """Once, as Godot does by itself now and then, and each time: what the game does is no accident. Both stand in a file that nobody
        has named anywhere, as the tests of a place do."""
        (self.game / "Assets/Tests/ForestTest.cs").write_text("""using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;

namespace Game.Tests
{
    public sealed partial class BootTest
    {
        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] ForestTests =
        {
            Test("crash at first", t => t.Crash(true)),
            Test("crash each time", t => t.Crash(false)),
        };

        [System.Runtime.InteropServices.DllImport("libc")] private static extern int raise(int signal);

        private async Task Crash(bool once)
        {
            string file = ProjectSettings.GlobalizePath("res://crashed");
            if (once && System.IO.File.Exists(file)) return;
            System.IO.File.WriteAllText(file, "");
            await Frames(1);
            raise(11); // as when Godot's own code goes wrong
        }
    }
}
""", encoding="utf-8")
        self.assertIsNone(godot_run.prepare(GODOT, self.game, self.tmp / "made"))
        for words, ok, said in ("at first", True, "1/1; Godot itself crashed once, "), ("each time", False, "Godot itself crashed twice: "):
            with tempfile.TemporaryDirectory() as work:
                found = godot_run.boot_test(GODOT, self.tmp / "made", work, only="crash " + words, game=self.game)
            # How much Godot still says and with what code it ends is another thing on each computer: PartsTests holds the words for that
            self.assertEqual((found[0], found[1][:len(said)]), (ok, said), found[1])
        self.assertEqual(len(list((self.game / godot_run.CRASHES).iterdir())), 2)

    def test_a_compile_error_in_the_game_layer(self):
        self.change("Assets/Game/Boot.cs", "AddChild(runner);", "AddChild(runner)")
        self.caught("the game does not build", "Assets", "Boot.cs(", "error CS1002")

    def test_the_boot_scene_is_missing(self):
        (self.game / "Assets/Scenes/Boot.tscn").unlink()
        self.caught("Boot.tscn")

    def test_the_boot_scene_has_lost_its_script(self):
        # Godot itself exits 0 on this one: an empty node starts and does nothing. Written as Godot would write it.
        self.change("Assets/Scenes/Boot.tscn", '[ext_resource type="Script" path="res://Assets/Game/Boot.cs" id="1_fqlpf"]\n\n', "")
        self.change("Assets/Scenes/Boot.tscn", 'script = ExtResource("1_fqlpf")\n', "")
        self.caught("the boot test: ", " failed: held keys", "the game has 0 SimRunner and not one")

    def test_the_project_names_no_scene_to_start_with(self):
        self.change("project.godot", 'run/main_scene="res://Assets/Scenes/Boot.tscn"\n', "")
        self.caught("project.godot names no scene to start with")

    def test_the_game_never_ticks(self):
        self.change("Assets/Game/SimRunner.cs", "_accumulator += delta", "_accumulator += 0 * delta")
        self.caught("the simulation did not tick in one second")

    def test_the_frame_rate_leaks_into_the_simulation(self):
        # four steps a frame: a busy computer can draw fewer than 60 frames a second, and with one step a frame that would not be too fast
        self.change("Assets/Game/SimRunner.cs", "_accumulator += delta", "_accumulator = 4.5 * StepSeconds + 0 * delta")
        self.caught("is faster than 60 a second")

    def test_the_game_hangs(self):
        self.change("Assets/Game/SimRunner.cs", "_accumulator += delta", "while (World.Tick >= 5) { }\n            _accumulator += delta")
        with mock.patch.object(godot_run, "BOOT_LIMIT", 12), mock.patch.object(godot_run, "BOOT_SLOW", 0):
            self.caught("the boot test did not end by itself within ",
                        " when it was played once more, alone: it hangs, or this computer is very busy")

    def test_an_exception_on_every_frame(self):
        # Godot prints it and goes on, and exits 0.
        self.change("Assets/Game/Kit/Stage.cs", "            QueueRedraw();\n",
                    '            QueueRedraw();\n            throw new System.InvalidOperationException("boom");\n')
        self.caught("printed errors: ERROR: System.InvalidOperationException: boom")

    def test_an_error_that_is_only_logged(self):
        self.change("Assets/Game/Boot.cs", "public override void _Ready()\n        {\n",
                    'public override void _Ready()\n        {\n            GD.PushError("something is wrong");\n')
        self.caught("printed errors: ERROR: something is wrong", "although its results say ")

    def test_the_keys_do_nothing(self):
        self.change("Assets/Game/InputSource.cs", "Ignored.RemoveWhere(key => !IsDown(key));", "if (into != null) return;")
        self.caught("held keys move the paddle (W moved the paddle from 45000 to 45000)", "the rules are told nothing of what the test does")

    def test_nothing_is_drawn(self):
        self.change("Assets/Game/Kit/Stage.cs", "\n            QueueRedraw();", "")
        self.caught("the picture is drawn (the view was drawn")

    def test_nothing_but_a_light_is_there_in_three_dimensions(self):
        self.change("Assets/Game/Kit/Stage.cs", "\n            QueueRedraw();", "")
        self.change("Assets/Game/Kit/Stage.cs", "Art = new Art(this);", "Art = new Art(this); AddChild(new Camera3D()); AddChild(new OmniLight3D());")
        self.caught("the picture is drawn (the view was drawn")

    def test_a_sound_that_somebody_would_hear_as_a_fault(self):
        """The command says it, and so does the game's own test. What is listed is what the code makes, under the names that it has there."""
        self.change("Assets/Game/PongView.cs", "Waves.Knock(210f, 0.12f)", "Waves.Hum(300f)[30..9000]")
        self.change("Assets/Game/PongView.cs", "Waves.Chime(659f)", "Waves.Once(0.5f, t => Mathf.Sin(t * 2000f) * (t > 0.2f && t < 0.3f ? 0f : 1f))")
        self.change("Assets/Game/PongView.cs", "new Tune(Mood.Calm, 1);", "new Tune(Mood.Calm, 1, theme: Fox); private static readonly Melody Fox = new Melody(4);")  # C# makes the tune first
        said = []
        godot_run.sounds(self.game, self.tmp / "waves", report=said.append)
        whole = "\n".join(said)
        for words in ("Paddle: 0.16 s, ", ", at 330 Hz\n", "  WRONG Wall: it begins with a click", "  WRONG Wall: it ends with a click", "  WRONG Point: it clicks 0.2", "  WRONG Song: the game has a melody of its own, and this tune has nothing of it", "a loop, a tune: Calm, "):
            self.assertIn(words, whole)
        self.assertEqual(whole.count("WRONG"), 4, whole)
        self.assertEqual((self.game / godot_run.HEARD).read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(sorted(path.name for path in (self.tmp / "waves").iterdir()), ["Fox.wav", "Paddle.wav", "Point.wav", "Song.wav", "Wall.wav"])
        self.caught("no sound has a fault that somebody would hear (Wall: it begins with a click")

    def test_the_sounds_of_a_game_with_an_older_kit_or_with_none(self):
        shutil.rmtree(self.game / "Assets/Tests")
        for name in ("Art", "Frame", "Trying", "Settings", "Best", "Kept", "Curtain"):  # of today: they ask for the kit, or came with it
            (self.game / f"Assets/Game/{name}.cs").unlink()
        for name, first, last in (("Boot", "            Settings.Begin();", ""), ("Boot", "            Frame frame = new Frame();", "AddChild(frame);"),
                                  ("SimRunner", "        /// <summary>Goes on at the end of a recording", "            return true;\n        }"),
                                  ("BugReporter", "            TextSize.DefaultFont = Art.Plain;", "")):
            file = self.game / f"Assets/Game/{name}.cs"
            text = file.read_text(encoding="utf-8")
            begin = text.index(first)
            file.write_text(text[:begin] + text[text.index("\n", text.index(last, begin) + len(last)) + 1:], encoding="utf-8")
        self.change("Assets/Game/Boot.cs", "Curtain.Before(this, Build);", "Build();")
        self.change("Assets/Game/BugReporter.cs", " && Runtime.Frame.Now?.Comes != true", "")
        (self.game / "Assets/Game/PongView.cs").write_text("namespace Game.Runtime { public sealed partial class PongView : Godot.Node2D { public SimRunner Runner; "
                                                           "private static readonly float[] Pick = Waves.Chime(880f); } }\n", encoding="utf-8")
        (self.game / "Assets/Game/Pulse.cs").write_text("namespace Game.Runtime { public sealed partial class Pulse : Godot.Node { public SimRunner Runner; public static long RulesTook, RulesSteps; "  # its board is drawn
                                                        "public static string Lately() { return \"\"; } } }\n", encoding="utf-8")
        waves = (self.game / "Assets/Game/Kit/Waves.cs").read_text(encoding="utf-8")
        for path in (self.game / "Assets/Game/Kit").iterdir():
            path.unlink()
        (self.game / "Assets/Game/Kit/Waves.cs").write_text(waves.replace("HashSet<float[]> Loops", "HashSet<float[]> Older").replace("Loops.Add", "Older.Add"), encoding="utf-8")
        said = []
        godot_run.sounds(self.game, report=said.append)
        self.assertRegex(said[0], r"^Pick: 0\.9 s, -\d+ dB, at 880 Hz$")
        self.assertEqual(len(said), 2)
        (self.game / "Assets/Game/Kit/Waves.cs").unlink()
        with self.assertRaisesRegex(godot_run.Problem, "in a way of its own"):
            godot_run.sounds(self.game)

    def test_what_is_done_stands_a_tick_late_on_the_tape(self):
        self.change("Assets/Game/SimRunner.cs", "Tape.Add(World.Tick, ", "Tape.Add(World.Tick + 1, ")
        self.caught("the recorded tape ends in the same state (in the middle of the game")

    def test_a_picture_that_godot_cannot_draw(self):
        """The game may show it only at its end, and nobody would know before."""
        shutil.copyfile(self.game / "Assets/Art/ball.svg", self.game / "Assets/Art/won.svg")
        self.change("Assets/Art/won.svg", 'viewBox="-2 -2 4 4"', "")
        shutil.copyfile(self.game / "Assets/Art/ball.svg", self.game / "Assets/Art/half.svg")
        self.change("Assets/Art/half.svg", "</svg>", "")
        self.caught("half: Assets/Art/half.svg is broken: ", "won: Assets/Art/won.svg has no viewBox with four numbers")

    def test_what_the_game_makes_while_its_pictures_are_tried_is_no_fault(self):
        """On a busy computer a ship came into sight meanwhile, and its picture was taken for one that is not drawn any more."""
        self.change("Assets/Game/Kit/Stage.cs", "            QueueRedraw();\n", "            QueueRedraw();\n            AddChild(new Node());\n")
        ok, detail = self.tier()
        self.assertTrue(ok, detail)
        self.change("Assets/Game/Kit/Stage.cs", "            AddChild(new Node());\n", "")
        self.change("Assets/Game/Art.cs", "on.TreeExiting += () => { Forget(); Free(); ", "on.TreeExiting += () => { ")
        self.caught("every picture in Assets/Art can be drawn (pictures that are not drawn any more leave objects of Godot's behind)")

    def test_a_picture_is_made_anew_seldom_and_never_huge(self):
        """Each time costs up to a fifth of a second. A node that shook was never of quite the same size, so all were made anew every few frames."""
        self.change("Assets/Art/ball.svg", '<svg ', '<!-- once it was viewBox="0 0 9 9" --><svg ')
        self.change("Assets/Game/Art.cs", "picture.Texture = ImageTexture.CreateFromImage(image);",
                    "picture.Texture = ImageTexture.CreateFromImage(image);\n            Count++; Wide = Mathf.Max(Wide, picture.Texture.GetWidth()); Seen = picture.Box;")
        self.change("Assets/Game/Art.cs", "        private int _still;\n", "        private int _still;\n        public static int Count, Wide; public static Rect2 Seen;\n")
        self.change("Assets/Tests/EveryGame.cs", "private async Task PicturesCanBeDrawn()\n        {\n", """private async Task PicturesCanBeDrawn()
        {
            Node2D shaken = new Node2D();
            Art seen = new Art(shaken);
            float large = 1f;
            shaken.Draw += () => { seen.Begin(new Vector2(960f, 540f)); seen.Draw("ball", Vector2.Zero, 0f, new Vector2(large, large)); };
            CurrentScene.AddChild(shaken);
            async Task<int> Made(Action<int> change)
            {
                int before = Art.Count;
                for (int i = 0; i < 60; i++) { change(i); shaken.QueueRedraw(); await Frames(1); }
                return Art.Count - before;
            }
            int shook = await Made(i => shaken.Rotation = 0.02f * Mathf.Sin(i * 0.7f)), grew = await Made(i => shaken.Scale = Vector2.One * (1f + i / 2 / 30f));
            int rested = await Made(i => { });
            large = 1e6f;
            await Made(i => { });
            shaken.Free();
            Check(false, "shook " + shook + ", grew " + grew + ", rested " + rested + ", wide " + Art.Wide + ", box " + Art.Seen);
""")
        self.caught("shook 1, grew 3, rested 1, wide 4096, box (-2, -2), (4, 4)")

    def test_the_game_ends_by_itself_with_exit_code_0(self):
        self.change("Assets/Game/Boot.cs", "public override void _Ready()\n        {\n",
                    "public override void _Ready()\n        {\n            GetTree().Quit(0);\n")
        self.caught("it ended without writing its results")

    def test_no_boot_tests(self):
        path = self.game / "Assets/Tests/BootTest.cs"
        text = path.read_text(encoding="utf-8")
        start = text.index("            Test(\"held keys")
        path.write_text(text[:start] + text[text.index("        };\n", start):], encoding="utf-8")
        self.caught("the game has no test of its own")

    def test_the_boot_test_is_missing(self):
        for name in ("BootTest.cs", "BootTest.cs.uid"):
            (self.game / "Assets/Tests" / name).unlink()
        self.caught("the game does not build")
        for name in ("EveryGame.cs", "EveryGame.cs.uid"):
            (self.game / "Assets/Tests" / name).unlink()
        self.caught("it ended without writing its results")

    def test_an_old_results_file_is_left_in_place(self):
        # The test ends at once with exit code 0, and the file of an earlier, passing run lies where the new one belongs.
        self.change("Assets/Tests/EveryGame.cs", "            RunAll();\n", "            Quit(0);\n")
        work, really = self.tmp / "work", checks.tempfile.mkdtemp
        (work / "1").mkdir(parents=True)
        (work / "1" / "results.json").write_text(
            '{"run": "0123456789abcdef0123456789abcdef", "total": 1, "passed": 1, "tests": [{"name": "a", "passed": true, "message": ""}]}', encoding="utf-8")

        def the_folder_of_the_check(suffix=None, prefix=None, folder=None):  # every other temporary folder is a real one
            return str(work) if prefix == "studio-godot-" else really(suffix, prefix, folder)
        with mock.patch.object(checks.tempfile, "mkdtemp", the_folder_of_the_check):
            self.caught("the results file is of another run")

    # ---- setup
    def test_setup_remakes_what_godot_writes_and_then_has_nothing_to_do(self):
        (self.game / "project.godot").unlink()
        shutil.rmtree(self.game / "Assets/Scenes")
        for uid in (self.game / "Assets").rglob("*.uid"):
            uid.unlink()
        game = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        (self.game / "game.json").write_text(json.dumps(dict(game, title='My "Game" \u00e9')), encoding="utf-8")
        written = godot_run.setup(self.game)
        self.assertEqual(written[:2], ["Assets/Scenes/Boot.tscn", "project.godot"])
        self.assertIn('config/name="My \\"Game\\" \u00e9"', (self.game / "project.godot").read_text(encoding="utf-8"))
        for uid in (TEMPLATE / "Assets").rglob("*.uid"):
            self.assertTrue((self.game / uid.relative_to(TEMPLATE)).is_file(), uid.name)
        self.assertFalse((self.game / ".godot").exists())
        self.assertEqual(godot_run.setup(self.game), [])
        self.assertIsNone(self.amiss())

    def test_setup_leaves_the_game_alone_when_something_is_wrong(self):
        self.change("Assets/Game/Boot.cs", "AddChild(runner);", "AddChild(runner)")
        (self.game / "project.godot").unlink()
        with self.assertRaisesRegex(godot_run.Problem, "does not build"):
            godot_run.setup(self.game)
        self.assertFalse((self.game / "project.godot").exists())

    def test_setup_does_not_overwrite_a_boot_scene_that_is_something_else(self):
        # A new game, because its project names no scene. One that names one keeps all its scenes (GodotWritesTests).
        (self.game / "project.godot").unlink()
        self.change("Assets/Scenes/Boot.tscn", 'script = ExtResource("1_fqlpf")\n', "")
        before = (self.game / "Assets/Scenes/Boot.tscn").read_bytes()
        with self.assertRaisesRegex(godot_run.Problem, "is there but does not start Boot.cs"):
            godot_run.setup(self.game)
        self.assertEqual((self.game / "Assets/Scenes/Boot.tscn").read_bytes(), before)

    # ---- edit and sync
    def edit(self, script, *arguments):
        """Run a script as an edit. Returns (what it did, what it said)."""
        (self.game / "Assets/Editor").mkdir(exist_ok=True)
        (self.game / "Assets/Editor/change.gd").write_text(script, encoding="utf-8")
        said = []
        return godot_run.edit(self.game, "Assets/Editor/change.gd", arguments, said.append), "\n".join(said)

    def amiss(self):
        """What C8 says about the files that Godot writes."""
        with tempfile.TemporaryDirectory(dir=self.tmp) as work:
            made = Path(work) / "game"
            return godot_run.prepare(GODOT, self.game, made) or godot_run.amiss(GODOT, self.game, made)

    def test_the_edit_that_the_documentation_shows(self):
        # Both pieces in one script: a new scene that the game starts with, and a node in the scene of the template.
        script, change = (godot_run.__doc__.split(words + ":\n\n")[1].split("\n\nTo ")[0]
                          for words in ("is the copy of the game", "without an owner is not saved"))
        boot = self.game / "Assets/Scenes/Boot.tscn"
        was = boot.read_text(encoding="utf-8")
        done, said = self.edit(re.sub(r"(?m)^  ", "", script.replace("      quit()", change + "\n      quit()")))
        self.assertEqual((done, said), ({"Assets/Editor/change.gd.uid": "new", "Assets/Scenes/Boot.tscn": "changed",
                                         "Assets/Scenes/Menu.tscn": "new", "project.godot": "changed"}, ""))
        self.assertIn('run/main_scene="res://Assets/Scenes/Menu.tscn"\n', (self.game / "project.godot").read_text(encoding="utf-8"))
        now = boot.read_text(encoding="utf-8")
        self.assertEqual(now[:len(was)], was)
        self.assertRegex(now[len(was):], r'\A\n\[node name="Title" type="Label" parent="\."[^\n]*\]\n\Z')
        # The game has a scene of its own now. Nothing puts the old one back.
        boot.unlink()
        self.assertEqual(godot_run.setup(self.game), [])
        self.assertEqual([p.name for p in (self.game / "Assets/Scenes").iterdir()], ["Menu.tscn"])

    MANY_KINDS = """
extends SceneTree

func _initialize() -> void:
	var tiles := TileSet.new()
	var atlas := TileSetAtlasSource.new()
	atlas.texture = load("res://Assets/dot \u753b\u50cf.svg")
	tiles.add_source(atlas)
	atlas.create_tile(Vector2i(0, 0))
	ResourceSaver.save(tiles, "res://Assets/tiles.tres")
	var root: Node2D = load("res://Assets/Game/Enemy.cs").new()
	root.name = "Gr\u00f6\u00dfe"
	root.set("Speed", 0.1)
	var map := TileMapLayer.new()
	map.name = "Map"
	map.tile_set = load("res://Assets/tiles.tres")
	map.set_cell(Vector2i(3, -1), 0, Vector2i(0, 0))
	root.add_child(map)
	var walk := Animation.new()
	walk.track_set_path(walk.add_track(Animation.TYPE_VALUE), ^"Map:position")
	walk.track_insert_key(0, 0.7, Vector2(1.0 / 3.0, -3.25))
	var steps := AnimationLibrary.new()
	steps.add_animation(&"walk", walk)
	var player := AnimationPlayer.new()
	player.name = "Player"
	player.add_animation_library(&"", steps)
	root.add_child(player)
	var shape := CollisionShape2D.new()
	shape.name = "Shape"
	shape.shape = CircleShape2D.new()
	shape.shape.radius = 12.5
	root.add_child(shape)
	for child in root.get_children():
		child.owner = root
	var scene := PackedScene.new()
	scene.pack(root)
	print("saved: ", ResourceSaver.save(scene, "res://Assets/Scenes/" + OS.get_cmdline_user_args()[0]))
	root.free()
	var grass := MultiMesh.new()
	grass.mesh = QuadMesh.new()
	grass.instance_count = 2
	grass.buffer = PackedFloat32Array([1, 0, 0, 3, 0, 1, 0, 4, 1, 0, 0, 30, 0, 1, 0, 40])
	ResourceSaver.save(grass, "res://Assets/grass.tres")
	quit()
"""

    def test_what_godot_wrote_is_sound(self):
        # A scene with an exported value, a tile map, an animation, a resource of its own and others outside, and names in other alphabets.
        (self.game / "Assets/dot \u753b\u50cf.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>', encoding="utf-8")
        (self.game / "Assets/Game/Enemy.cs").write_text("using Godot;\nnamespace Game.Runtime\n{\n    public sealed partial class Enemy : Node2D\n    {\n"
                                                        "        [Export] public float Speed = 2.5f;\n    }\n}\n", encoding="utf-8")
        done, said = self.edit(self.MANY_KINDS, "B\u00f6 se.tscn")
        self.assertEqual(said, "saved: 0")
        self.assertEqual(done, dict.fromkeys(["Assets/Editor/change.gd.uid", "Assets/Game/Enemy.cs.uid", "Assets/Scenes/B\u00f6 se.tscn",
                                              "Assets/dot \u753b\u50cf.svg.import", "Assets/grass.tres", "Assets/tiles.tres"], "new"))
        self.assertIn("buffer = PackedFloat32Array(1, 0, 0, 3, 0, 1, 0, 4, 1, 0, 0, 30, 0, 1, 0, 40)\n", (self.game / "Assets/grass.tres").read_text(encoding="utf-8"))
        # C8 finds a broken file, and not who wrote a sound one.
        (self.game / "Assets/Scenes/Hand.tscn").write_text(
            '[gd_scene load_steps=2 format=3]\n\n[ext_resource type="Script" path="res://Assets/Game/Enemy.cs" id="1"]\n\n'
            '[node name="Hand" type="Node2D"]\nscript = ExtResource("1")\n', encoding="utf-8")
        self.assertIsNone(self.amiss())

    def test_an_edit_mends_a_game_whose_first_scene_is_gone(self):
        # Godot complains of that at every import, so also before the script has run.
        (self.game / "Assets/Scenes/Boot.tscn").unlink()
        with self.assertRaisesRegex(godot_run.Problem, "Boot.tscn, which is not there. Put it back, or name another scene with an edit"):
            godot_run.setup(self.game)
        done, _ = self.edit("""extends SceneTree

func _initialize() -> void:
	var start: Node = load("res://Assets/Game/Boot.cs").new()
	start.name = "Start"
	var scene := PackedScene.new()
	scene.pack(start)
	start.free()
	ResourceSaver.save(scene, "res://Assets/Scenes/Start.tscn")
	ProjectSettings.set_setting("application/run/main_scene", "res://Assets/Scenes/Start.tscn")
	ProjectSettings.save()
	quit()
""")
        self.assertEqual(done, {"Assets/Editor/change.gd.uid": "new", "Assets/Scenes/Start.tscn": "new", "project.godot": "changed"})

    def test_an_edit_that_fails_leaves_the_game_as_it_was(self):
        before = {p: p.read_bytes() for p in self.game.rglob("*") if p.is_file()}
        script = 'extends SceneTree\n\nfunc _initialize() -> void:\n\tDirAccess.remove_absolute("res://Assets/Scenes/Boot.tscn")\n\t%s\n\tquit()\n'
        with mock.patch.object(godot_run, "ERROR_LIMIT", 1), mock.patch.object(godot_run, "build", return_value=None):
            with self.assertRaisesRegex(godot_run.Problem, r"printed errors: SCRIPT ERROR: .* It did not come to its end") as caught:
                self.edit(script % "print(OS.get_cmdline_user_args()[7])")  # the error ends the function, so quit() is never reached
            self.assertIn("change.gd:5", caught.exception.said)
            with self.assertRaisesRegex(godot_run.Problem, r"after Assets/Editor/change\.gd the import printed errors: ERROR: .*Boot\.tscn"):
                self.edit(script % "pass")
        (self.game / "Assets/Editor/change.gd").unlink()
        self.assertEqual({p: p.read_bytes() for p in self.game.rglob("*") if p.is_file()}, before)

    def test_a_scene_that_godot_loads_although_it_is_broken(self):
        # It prints an error, or only a warning when the scene is built, and goes on without the part that it does not know.
        scenes = self.game / "Assets/Scenes"
        (scenes / "Enemy.tscn").write_text('[gd_scene format=3]\n\n[node name="Enemy" type="Node2D"]\n', encoding="utf-8")
        (scenes / "Level.tscn").write_text('[gd_scene format=3]\n\n[ext_resource type="PackedScene" path="res://Assets/Scenes/Enemy.tscn" id="1_a"]\n\n'
                                           '[node name="Level" type="Node2D"]\n\n[node name="Enemy" parent="." instance=ExtResource("1_a")]\n', encoding="utf-8")
        with self.assertRaisesRegex(godot_run.Problem, r"after Assets/Editor/change\.gd Assets/Scenes/Level\.tscn is not sound \(it needs Assets/Scenes/Enemy\.tscn, "
                                                       r"which is gone\)\. The game is as it was"):
            self.edit('extends SceneTree\n\nfunc _initialize() -> void:\n\tDirAccess.remove_absolute("res://Assets/Scenes/Enemy.tscn")\n\tquit()\n')
        (self.game / "Assets/Editor/change.gd").unlink()
        self.assertTrue((scenes / "Enemy.tscn").is_file())
        (scenes / "Hand.tscn").write_text('[gd_scene format=3]\n\n[node name="Hand" type="Node2D"]\nspeed = 3\n\n[node name="Ball" type="Bal" parent="."]\n\n'
                                          '[node name="Shadow" type="Sprite2D" parent="Bal"]\n', encoding="utf-8")
        self.assertEqual(self.amiss(), "not sound: Assets/Scenes/Hand.tscn (its node Hand is a Node2D, which has no speed, its node Ball is a Bal, and Godot has no "
                                       "such kind, its node Shadow is below Bal, which is not in the scene). Put back what is gone, or mend the scene with a script and "
                                       f"`python tools/godot_run.py edit {godot_run.factory_common.typed(self.game.resolve())} <script.gd>`")

    def test_what_a_first_import_complains_of_although_nothing_is_wrong(self):
        # project.godot names a theme with a picture and a mouse cursor, and Godot looks for both before this import has made them.
        # And it names the first scene by its uid, as the editor does it, which a Godot without the editor drops when it saves that scene.
        (self.game / "Assets/dot.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>', encoding="utf-8")
        self.change("project.godot", 'run/main_scene="res://Assets/Scenes/Boot.tscn"', 'run/main_scene="uid://c8vu1wj4d5iai"')
        self.change("Assets/Scenes/Boot.tscn", "[gd_scene format=3]", '[gd_scene format=3 uid="uid://c8vu1wj4d5iai"]')
        done, _ = self.edit("""extends SceneTree

func _initialize() -> void:
	var there: PackedScene = load("res://Assets/Scenes/Boot.tscn")
	var root := there.instantiate(PackedScene.GEN_EDIT_STATE_MAIN)
	root.set_meta("edited", 1)
	there.pack(root)
	ResourceSaver.save(there)
	root.free()
	var box := StyleBoxTexture.new()
	box.texture = load("res://Assets/dot.svg")
	var theme := Theme.new()
	theme.set_stylebox("panel", "Panel", box)
	ResourceSaver.save(theme, "res://Assets/theme.tres")
	ProjectSettings.set_setting("gui/theme/custom", "res://Assets/theme.tres")
	ProjectSettings.set_setting("display/mouse_cursor/custom_image", "res://Assets/dot.svg")
	ProjectSettings.save()
	quit()
""")
        self.assertEqual(done, {"Assets/Editor/change.gd.uid": "new", "Assets/Scenes/Boot.tscn": "changed", "Assets/dot.svg.import": "new", "Assets/theme.tres": "new",
                                "project.godot": "changed"})
        self.assertRegex((self.game / "Assets/Scenes/Boot.tscn").read_text(encoding="utf-8"), r'\A\[gd_scene format=3 uid="uid://c8vu1wj4d5iai"\]\n[^\0]*\nmetadata/edited = 1\n')
        self.assertIsNone(self.amiss())

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_files_that_have_got_another_name(self):
        # The builder makes a copy and deletes the old file, and may not touch what Godot has written. Here a picture with settings
        # of its own and a script, both named by the first scene, and a table that gets one language more.
        assets, picture = self.game / "Assets", '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>'
        code = "namespace Game.Runtime\n{\n    public sealed partial class %s : Godot.Node\n    {\n    }\n}\n"
        (assets / "ball.svg").write_text(picture, encoding="utf-8")
        (assets / "words.csv").write_text("keys,en,de\nHELLO,Hello,Hallo\n", encoding="utf-8")
        (assets / "Game/Old.cs").write_text(code % "Old", encoding="utf-8")
        self.assertEqual(godot_run.sync(self.game), (["Assets/Game/Old.cs.uid", "Assets/ball.svg.import", "Assets/words.csv.import"], []))
        self.change("Assets/ball.svg.import", "\nsvg/scale=1.0\n", "\nsvg/scale=2.0\n")
        script = """extends SceneTree

func _initialize() -> void:
	var there: PackedScene = load("res://Assets/Scenes/Boot.tscn")
	var root := there.instantiate(PackedScene.GEN_EDIT_STATE_MAIN)
	if not root.has_node(^"Look"):
		var node := Node.new()
		node.name = "Look"
		root.add_child(node)
		node.owner = root
	root.get_node(^"Look").set_script(load(OS.get_cmdline_user_args()[0]))
	root.get_node(^"Look").set_meta("picture", load(OS.get_cmdline_user_args()[1]))
	there.pack(root)
	ResourceSaver.save(there)
	root.free()
	quit()
"""
        self.edit(script, "res://Assets/Game/Old.cs", "res://Assets/ball.svg")
        for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "x"]):
            subprocess.run(["git", *args], cwd=self.game, check=True, capture_output=True)
        uid = re.search(r"uid://\w+", (assets / "ball.svg.import").read_text(encoding="utf-8"))[0]
        (assets / "Look").mkdir()
        (assets / "Look/hero.svg").write_text(picture, encoding="utf-8")
        (assets / "ball.svg").unlink()
        (assets / "Game/New.cs").write_text(code % "New", encoding="utf-8")
        (assets / "Game/Old.cs").unlink()
        (assets / "words.csv").write_text("keys,en,de,fr\nHELLO,Hello,Hallo,Salut\n", encoding="utf-8")
        with self.assertRaisesRegex(godot_run.Problem, r"res://Assets/Game/Old\.cs.* mend that first, with an edit$"):
            godot_run.sync(self.game)
        done, _ = self.edit(script, "res://Assets/Game/New.cs", "res://Assets/Look/hero.svg")
        self.assertEqual(done, {"Assets/Look/hero.svg.import": "new", "Assets/Game/New.cs.uid": "new", "Assets/Scenes/Boot.tscn": "changed",
                                "Assets/ball.svg.import": "gone", "Assets/words.csv.import": "changed"})
        settings = (assets / "Look/hero.svg.import").read_text(encoding="utf-8")
        for line in (f'uid="{uid}"', 'source_file="res://Assets/Look/hero.svg"', "svg/scale=2.0"):
            self.assertIn("\n" + line + "\n", settings)
        self.assertIn("words.fr.translation", (assets / "words.csv.import").read_text(encoding="utf-8"))
        self.assertEqual(godot_run.sync(self.game), ([], ["Assets/Game/Old.cs.uid"]))  # its class has another name, too, so it is another file
        self.assertIsNone(self.amiss())

    def test_translations(self):
        (self.game / "Assets/words.csv").write_text("keys,en,de\nHELLO,Hello,Hallo\n", encoding="utf-8")
        done, _ = self.edit("extends SceneTree\n\nfunc _initialize() -> void:\n\tProjectSettings.set_setting('internationalization/locale/translations', "
                            "PackedStringArray(['res://Assets/words.de.translation', 'res://Assets/words.en.translation']))\n\tProjectSettings.save()\n\tquit()\n")
        self.assertEqual(done, {"Assets/Editor/change.gd.uid": "new", "Assets/words.csv.import": "new", "project.godot": "changed"})
        self.assertIsNone(self.amiss())

    def test_sync(self):
        (self.game / "Assets/Game/PongView.cs").rename(self.game / "Assets/Game/View.cs")
        (self.game / "Assets/dot.svg").write_text("no picture", encoding="utf-8")
        (self.game / "Assets/dot.svg.import").write_text('[remap]\n\nimporter="texture"\nvalid=false\n', encoding="utf-8")  # as Godot leaves it behind
        self.caught("the import printed errors: ERROR: ", "Assets/dot.svg")
        (self.game / "Assets/dot.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>', encoding="utf-8")
        # Godot unpacks the picture of the model beside it and imports that, too. It is not in the game, so nothing of it is missing.
        (self.game / "Assets/model.glb").write_bytes(self.model())
        # Either of these two makes Godot run another boot test. Godot has made neither.
        for name in ("BootTest.cs.import", "BootTest.cs.remap"):
            (self.game / "Assets/Tests" / name).write_text('[remap]\n\npath="res://Assets/Game/View.cs"\n', encoding="utf-8")
        gone = ["Assets/Game/PongView.cs.uid", "Assets/Tests/BootTest.cs.import", "Assets/Tests/BootTest.cs.remap"]
        self.caught("godot: Assets/Game/View.cs.uid, Assets/model.glb.import are missing and Assets/dot.svg.import is not what Godot makes of the file beside it now "
                    f"and {', '.join(gone)} are left over from a file that is gone, or not made by Godot: run `python tools/godot_run.py sync ")
        self.assertEqual(godot_run.sync(self.game), (["Assets/Game/View.cs.uid", "Assets/dot.svg.import", "Assets/model.glb.import"], gone))
        self.assertEqual(sorted(p.name for p in (self.game / "Assets").iterdir() if p.is_file()), ["ABOUT.txt", "ORIGINS.txt", "dot.svg", "dot.svg.import", "model.glb", "model.glb.import"])
        self.assertEqual(godot_run.sync(self.game), ([], []))

    @staticmethod
    def model():
        """The smallest 3D model with a picture in it, a .glb file: one triangle, and 4 by 4 dots of black."""
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        picture = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 4, 4, 8, 2, 0, 0, 0))
                   + chunk(b"IDAT", zlib.compress(bytes(4 * (1 + 3 * 4)))) + chunk(b"IEND", b""))
        data = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0) + struct.pack("<6f", 0, 0, 1, 0, 0, 1) + picture + bytes(-len(picture) % 4)
        said = json.dumps({
            "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "Part"}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
            "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}], "textures": [{"source": 0}],
            "images": [{"name": "skin", "mimeType": "image/png", "bufferView": 2}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]},
                          {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC2"}],
            "bufferViews": [{"buffer": 0, "byteOffset": at, "byteLength": size} for at, size in ((0, 36), (36, 24), (60, len(picture)))],
            "buffers": [{"byteLength": len(data)}]}).encode("ascii")
        said += b" " * (-len(said) % 4)
        return (b"glTF" + struct.pack("<II", 2, 28 + len(said) + len(data)) + struct.pack("<I", len(said)) + b"JSON" + said
                + struct.pack("<I", len(data)) + b"BIN\0" + data)

    # ---- play, but without the window
    def test_play_tells_the_game_where_its_bug_reports_go_and_which_values_it_plays(self):
        self.change("Assets/Game/Boot.cs", "public override void _Ready()\n        {\n", """public override void _Ready()
        {
            string[] told = OS.GetCmdlineUserArgs();
            string bugs = told[0].Substring("--bugs=".Length) + "/20261225T101500Z";
            System.IO.Directory.CreateDirectory(bugs);
            System.IO.File.WriteAllLines(bugs + "/told.txt", told);
            GD.Print("tuning: E-0001/a of the test");
""")
        values = self.tmp / "E-0001-a.json"
        values.write_text("{}", encoding="utf-8")
        run, said = godot_run.run, []

        def without_a_window(cmd, *more, **how):
            return run([cmd[0], "--headless", "--quit-after", "30", *cmd[1:]] if "--" in cmd else cmd, *more, **how)
        apart = mock.patch.dict(os.environ, STUDIO_TRACE=str(self.tmp / "trace.jsonl"))  # as in PlayTests
        with apart, mock.patch.object(godot_run, "run", without_a_window), mock.patch.object(godot_run, "SHORT", 0):
            self.assertIsNone(godot_run.play(self.game, values, "E-0001/a", said.append))
        self.assertIn("tuning: E-0001/a of the test", said)
        bugs = self.game.resolve() / "bugs"
        self.assertEqual(said[-1], f"New bug report: {bugs / '20261225T101500Z'}")
        self.assertEqual((bugs / "20261225T101500Z" / "told.txt").read_text(encoding="utf-8").splitlines(),
                         [f"--bugs={bugs}", "--commit=unknown", f"--tuning={values.resolve()}", "--variant=E-0001/a"])

    # ---- picture
    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_picture_shows_the_game_after_so_many_ticks(self):
        made = self.tmp / "made"
        self.assertIsNone(godot_run.prepare(GODOT, self.game, made))
        pictures = []
        with mock.patch.object(godot_run, "prepare", lambda godot, game, to, **_: shutil.copytree(made, to) and None):
            for name, ticks in (("one", 60), ("the same", 60), ("later", 600)):
                self.assertIsNone(godot_run.picture(self.game, self.tmp / f"{name}.png", ticks, report=lambda line: None))
                pictures.append((self.tmp / f"{name}.png").read_bytes())
        self.assertEqual(pictures[0][:24], b"\x89PNG\r\n\x1a\n" + struct.pack(">I4s2I", 13, b"IHDR", 1152, 648))  # as big as the window
        self.assertEqual(pictures[0], pictures[1])
        self.assertNotEqual(pictures[0], pictures[2])

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_picture_of_an_older_game_has_no_technical_line_and_that_of_a_variant_has_its_tag(self):
        """Older games show that line from the start, over their own lives and points. The dashboard shows these pictures to the person."""
        pictures, values = [], self.tmp / "a.json"
        values.write_text('{"paddle_speed": 1200}', encoding="utf-8")  # as the game has it
        for name, more in (("new", {}), ("older", {}), ("tagged", {"tuning": values, "variant": "E-0001/a"})):
            if name == "older":
                self.change("Assets/Game/DebugOverlay.cs", "private bool _visible;", "private bool _visible = true;")
            self.assertIsNone(godot_run.picture(self.game, self.tmp / "a.png", 30, report=lambda line: None, **more))
            pictures.append((self.tmp / "a.png").read_bytes())
        self.assertEqual(pictures[0], pictures[1])
        self.assertNotEqual(pictures[1], pictures[2])

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_picture_of_a_recorded_game_shows_that_game_and_nothing_else(self):
        tape, sheet, said, lines = self.game / "tests/tapes/sample.json", self.tmp / "sheet.png", [], []
        # This game picks its seed by the clock and adds a command of its own, as games of the studio do.
        self.change("Assets/Game/SimRunner.cs", "            Restart(Seed);", "            Restart(System.Environment.TickCount);")
        self.change("Assets/Game/SimRunner.cs", "InputSource.Poll(_commands);", 'InputSource.Poll(_commands); _commands.Add(new Command(2, "move", 1));')
        real = godot_run.run

        def run(cmd, *more, **others):
            ended = real(cmd, *more, **others)
            lines.extend(line for line in ended.out.split("\n") if line.startswith("tape: "))
            return ended
        with mock.patch.object(godot_run, "run", run):
            self.assertIsNone(godot_run.picture(self.game, sheet, tape=tape, ticks=[600, 90, 300], report=said.append))
            self.assertIsNone(godot_run.picture(self.game, None, tape=tape, ticks=[90, 300], report=said.append))
            self.assertIsNone(godot_run.picture(self.game, self.tmp / "alone.png", tape=tape, ticks=300, report=said.append))
            self.assertIsNone(godot_run.picture(self.game, self.tmp / "nobody.png", ticks=300, report=said.append))
        its = json.loads((self.game / "tests/expected.json").read_text(encoding="utf-8"))["sample.json"]
        self.assertEqual(lines[:2], ["tape: seed 12345, 600 ticks", f"tape: ended with STATE_HASH={its}"], "as SimTests -- --replay says")
        self.assertEqual(len(lines), 4, "and nothing of it without a recording")
        self.assertIn(f"Saved: {sheet.resolve()} (row by row, from the left, after tick 600, 90 / 300)", said)
        wide, high = struct.unpack(">2I", sheet.read_bytes()[16:24])
        self.assertTrue(1800 < wide <= 1920 and 900 < high <= 1080, (wide, high))
        alone = (self.tmp / "alone.png").read_bytes()
        look = self.game / ".studio/look.png"
        self.assertEqual(look.read_bytes(), alone, "the same moment, whatever was asked for beside it")
        self.assertNotEqual((self.tmp / "nobody.png").read_bytes(), alone)
        self.assertIsNone(godot_run.picture(self.game, None, tape=tape, report=said.append))
        film = self.game / godot_run.FILM
        self.assertEqual(godot_run.film_in(film), {"moments": 100, "across": 10, "rate": 10})
        raw = film.read_bytes()
        self.assertEqual([int.from_bytes(raw[at:at + 3], "little") + 1 for at in (24, 27)], [6400, 3600], "ten rows of ten, each 640 wide")
        self.assertEqual([n & 0x3FFF for n in struct.unpack("<2H", raw[44:48])], [6400, 3600], "and so does the picture in it say")
        self.assertTrue(godot_run.whole(film))
        small = look.with_suffix(".webp")  # the same once more, small, for the album of the game
        self.assertEqual((small.read_bytes()[8:12], small.stat().st_mtime_ns), (b"WEBP", look.stat().st_mtime_ns))
        for file in (small, film):
            self.assertLess(file.stat().st_size, 800_000)
        # When nothing but a page is there at the end, the page of the dashboard shows the game all the same.
        self.change("Assets/Game/PongView.cs", "if (_pong == null) return;\n            DrawRect(", "if (_pong == null || Runner.World.Tick >= 250) return;\n            DrawRect(")
        self.assertIsNone(godot_run.picture(self.game, None, tape=tape, ticks=[90, 300], report=said.append))
        self.assertEqual(said[-1], f"Saved: {look.resolve()} (after tick 90 alone)")

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_late_moment_is_the_same_picture_although_the_way_to_it_takes_a_few_frames(self):
        """7685 of 10636 ticks, each in a frame of its own, were all that a busy computer came to."""
        tape, script, made = self.tmp / "long.json", godot_run.PICTURE.read_text(encoding="utf-8"), self.tmp / "made"
        tape.write_text(json.dumps({"seed": 3, "ticks": 2400, "commands": [[at, 1, "move", 1 if at // 50 % 2 else -1] for at in range(2300)]}), encoding="utf-8")
        # What this view knows it has found by comparing, tick by tick: how often the ball has touched something, and the last ten places of it.
        self.change("Assets/Game/PongView.cs", "        protected override void Write() { }", """        private readonly System.Collections.Generic.List<Vector2> _was = new System.Collections.Generic.List<Vector2>();
        private int _turns, _last;
        public override void _Process(double delta) { base._Process(delta); int way = Mathf.Sign(_pong.BallVx); if (way != _last) _turns++; _last = way;
            if (Tick == 700 && System.Environment.GetEnvironmentVariable("AMISS") != null) throw new System.Exception("the lamp fell over");
            _was.Add(new Vector2(_pong.BallX, _pong.BallY) / Unit); if (_was.Count > 10) _was.RemoveAt(0); }
        protected override void Write() { foreach (Vector2 at in _was) DrawCircle(at, 3f, WordColor); Words.Say(_turns + " / " + Tick, 480f, 500f, 30); }""")
        self.assertIsNone(godot_run.prepare(GODOT, self.game, made, tape=True))
        goes, there = [], "\t_draw(drawn)\n"
        self.assertEqual(script.count(there), 1)
        real = godot_run.run

        def run(cmd, *more, **others):
            ended = real(cmd, *more, **others)
            goes.append(ended.out.count("FRAME\n"))
            ended.out = ended.out.replace("FRAME\n", "")
            return ended
        pictures = []
        with mock.patch.object(godot_run, "prepare", lambda godot, game, to, **_: shutil.copytree(made, to) and None), mock.patch.object(godot_run, "run", run), \
                mock.patch.object(godot_run, "PICTURE_LIMIT", 450):  # one of them gives every tick its frame
            for settles in (godot_run.AT_REST, 100000):
                file = self.tmp / "picture.gd"
                file.write_text(script.replace(there, there + '\tprint("FRAME")\n'), encoding="utf-8", newline="\n")
                with mock.patch.object(godot_run, "PICTURE", file), mock.patch.object(godot_run, "AT_REST", settles):
                    self.assertIsNone(godot_run.picture(self.game, self.tmp / "a.png", tape=tape, ticks=[1500, 2390], report=lambda line: None))
                pictures.append((self.tmp / "a.png").read_bytes())
            with mock.patch.dict(os.environ, AMISS="1"):
                self.assertIn("the lamp fell over", str(godot_run.picture(self.game, self.tmp / "b.png", tape=tape, ticks=1500, report=lambda line: None)), "nobody looked")
        self.assertEqual(*pictures)
        self.assertTrue(goes[0] < 150 and goes[1] > 2390, goes)

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_what_happens_where_nobody_looks_counts_as_in_a_frame_of_its_own(self):
        """A game that began anew on the way to a late moment had a picture all the same, rests were played through, and a camera with a margin looked elsewhere."""
        self.change("Assets/Game/PongView.cs", "        protected override void Write() { }", """        private sealed partial class Counts : Node { public int All; public override void _PhysicsProcess(double delta) { All++; } }
        private readonly string _amiss = System.Environment.GetEnvironmentVariable("AMISS");
        private int _rest; private bool _once; private Counts _counts; private Camera2D _eye;
        public override void _Process(double delta)
        {
            base._Process(delta);
            int tick = Runner.World.Tick;
            if (_amiss == "physics" && _counts == null) AddChild(_counts = new Counts());
            if (_amiss == "margin" && _eye == null) { AddChild(_eye = new Camera2D { DragHorizontalEnabled = true }); _eye.MakeCurrent(); }
            if (_eye != null) _eye.Position = new Vector2(tick >= 100 && tick < 200 ? 1380f : 480f, 270f);
            if (_rest > 0 && --_rest == 0) Runner.Resting = false;
            if (tick != 100 || _once) return;
            _once = true;
            if (_amiss == "anew") Runner.Restart(1);
            if (_amiss == "stands" || _amiss == "rests") Runner.Resting = true;
            if (_amiss == "rests") _rest = 30;
        }
        protected override void Write() { Words.Say(_rest + " " + _counts?.All, 480f, 500f, 30); }""")
        made, tape, goes, real = self.tmp / "made", self.tmp / "long.json", [], godot_run.run
        self.assertIsNone(godot_run.prepare(GODOT, self.game, made, tape=True))
        tape.write_text(json.dumps({"seed": 3, "ticks": 420, "commands": []}), encoding="utf-8")
        script = godot_run.PICTURE.read_text(encoding="utf-8")
        (self.tmp / "picture.gd").write_text(script.replace("\t_draw(drawn)\n", '\t_draw(drawn)\n\tprint("FRAME")\n'), encoding="utf-8", newline="\n")

        def run(cmd, *more, **others):
            ended = real(cmd, *more, **others)
            goes.append(ended.out.count("FRAME\n"))
            ended.out = ended.out.replace("FRAME\n", "")
            return ended

        def look(how, settles=godot_run.AT_REST):
            with mock.patch.dict(os.environ, AMISS=how), mock.patch.object(godot_run, "_settles", lambda game: settles):
                problem = godot_run.picture(self.game, self.tmp / "a.png", tape=tape, ticks=400, report=lambda line: None)
            return str(problem) if problem else (self.tmp / "a.png").read_bytes()
        with mock.patch.object(godot_run, "prepare", lambda godot, game, to, **_: shutil.copytree(made, to) and None), mock.patch.object(godot_run, "run", run), \
                mock.patch.object(godot_run, "PICTURE", self.tmp / "picture.gd"), mock.patch.object(godot_run, "PICTURE_LIMIT", 450):  # as above
            for how, said in (("anew", "the game began anew by itself after tick 100, and the recorded game goes on there"),
                              ("stands", "the recorded game stands still after tick 100. The game waits for something")):
                with self.subTest(how):
                    self.assertIn(said, str(look(how))[:400])
            for how in ("rests", "physics", "margin"):
                with self.subTest(how):
                    goes.clear()
                    self.assertTrue(look(how) == look(how, 100000), "another picture")
                    self.assertTrue(how != "rests" or 90 < goes[0] < 130, goes)

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_recorded_game_that_stands_still_or_begins_anew_is_no_picture_of_it(self):
        tape = self.game / "tests/tapes/sample.json"
        runner = "Assets/Game/SimRunner.cs"
        self.change(runner, "if (Paused) return;", "if (Paused || World.Tick == 50) return;")
        problem = godot_run.picture(self.game, self.tmp / "a.png", tape=tape, ticks=100, report=lambda line: None)
        self.assertIn("the recorded game stands still after tick 50. The game waits for something", str(problem))
        self.assertFalse((self.tmp / "a.png").exists())
        self.change(runner, "if (Paused || World.Tick == 50) return;", "if (Paused) return; if (World.Tick == 50) Restart(1);")
        problem = godot_run.picture(self.game, self.tmp / "a.png", tape=tape, ticks=100, report=lambda line: None)
        self.assertIn("the game began anew by itself after tick 50, and the recorded game goes on there", str(problem))
        self.assertFalse((self.tmp / "a.png").exists())

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_moment_that_the_window_never_showed_is_no_picture_of_it(self):
        runner, tape = "Assets/Game/SimRunner.cs", self.game / "tests/tapes/sample.json"
        amiss = '(System.Environment.GetEnvironmentVariable("AMISS") == "%s"'
        self.change(runner, "_failed = false;\n                _accumulator -= StepSeconds;", "_failed = false; if " + amiss % "anew"
                    + " && World.Tick == 50) { Restart(1); break; }\n                _accumulator -= StepSeconds;")
        self.change(runner, "_accumulator += delta * TimeScale;", "_accumulator += delta * " + amiss % "fast" + " ? 3 : 1);")
        self.change(runner, "        public override void _Process(double delta)\n        {\n", "        public override void _PhysicsProcess(double delta) { if "
                    + amiss % "physics" + ") _Process(delta); }\n        public override void _Process(double delta)\n        {\n            if "
                    + amiss % "physics" + " && !Engine.IsInPhysicsFrame()) return;\n")
        pictures = []
        for how in ("", "physics"):
            with mock.patch.dict(os.environ, AMISS=how):
                self.assertIsNone(godot_run.picture(self.game, self.tmp / "right.png", tape=tape, ticks=100, report=lambda line: None))
            pictures.append((self.tmp / "right.png").read_bytes())
        self.assertEqual(*pictures, "one tick less was shown for a game that ticks in _PhysicsProcess")
        for how, tick, said in (("anew", 50, "the game began anew by itself after tick 49"), ("fast", 100, r"the game went from tick \d+ to tick \d+ in one frame")):
            with mock.patch.dict(os.environ, AMISS=how):
                problem = godot_run.picture(self.game, self.tmp / "a.png", tape=tape, ticks=tick, report=lambda line: None)
            self.assertRegex(str(problem), said)
            self.assertFalse((self.tmp / "a.png").exists())

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_a_picture_is_the_one_that_a_player_sees_although_not_every_frame_is_drawn(self):
        """Particles stood still while nothing was drawn, and nothing was seen to come into view."""
        made, script = self.tmp / "made", godot_run.PICTURE.read_text(encoding="utf-8")
        self.assertIsNone(godot_run.prepare(GODOT, self.game, made))
        there = "\tcurrent_scene = scene"
        self.assertEqual((script.count(there), script.count("const DRAWN := 5")), (1, 1))
        self.assertNotIn("render_loop_enabled =", script, "it stops the clock of the shaders, and not the drawing of a game "
                         "that makes a polygon in every frame: 155 seconds for 2400 ticks, and 6 without")
        things = """
	var thing := GPUParticles2D.new()
	thing.process_material = ParticleProcessMaterial.new()
	thing.position = Vector2(700, 200)
	thing.lifetime = 3.0
	thing.use_fixed_seed = true
	var bar := ColorRect.new()
	root.add_child(bar)
	var view := VisibleOnScreenNotifier2D.new()
	view.position = Vector2(400, 400)
	view.screen_entered.connect(func() -> void: bar.size = Vector2(3 * _played, 40))
	root.add_child(thing)
	root.add_child(view)
"""
        pictures = []
        with mock.patch.object(godot_run, "prepare", lambda godot, game, to, **_: shutil.copytree(made, to) and None):
            for drawn in (5, 100000):
                file = self.tmp / "picture.gd"
                file.write_text(script.replace(there, things + there).replace("DRAWN := 5", f"DRAWN := {drawn}"), encoding="utf-8", newline="\n")
                with mock.patch.object(godot_run, "PICTURE", file):
                    self.assertIsNone(godot_run.picture(self.game, self.tmp / "a.png", 100, report=lambda line: None))
                pictures.append((self.tmp / "a.png").read_bytes())
        self.assertEqual(*pictures)

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_without_a_graphics_card_only_the_film_of_three_dimensions_is_coarser_and_what_is_there_in_time_is_saved(self):
        made, script, tape, said = self.tmp / "made", godot_run.PICTURE.read_text(encoding="utf-8"), self.tmp / "tape.json", []
        tape.write_text('{"seed": 1, "ticks": 24, "commands": []}', encoding="utf-8")
        there, slow, late = "\tcurrent_scene = scene", "\t_slow = (", "Time.get_ticks_msec() < 1000 * _seconds"
        self.assertEqual([script.count(text) for text in (there, slow, late)], [1, 1, 1])
        things = """
	var eye := Camera3D.new()
	eye.position = Vector3(0, 1, 4)
	root.add_child(eye)
	var thing := MeshInstance3D.new()
	thing.mesh = BoxMesh.new()
	thing.rotation = Vector3(0.3, 0.5, 0.2)
	root.add_child(thing)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-1, 0.5, 0)
	sun.shadow_enabled = true
	root.add_child(sun)
	root.msaa_3d = Viewport.MSAA_4X
	root.canvas_cull_mask = 0  # the flat game would hide it
"""
        script = script.replace(there, things + there)
        self.assertIsNone(godot_run.prepare(GODOT, self.game, made, tape=True))
        pictures = []
        with mock.patch.object(godot_run, "prepare", lambda godot, game, to, **_: shutil.copytree(made, to) and None), \
                mock.patch.object(godot_run, "PICTURE_LIMIT", 450):  # the first draws every frame as on a graphics card
            for text in (script.replace(slow, "\t_slow = false and ("), script.replace(slow, "\t_slow = true or ("), script.replace(late, "_played < 13")):
                file = self.tmp / "picture.gd"
                file.write_text(text, encoding="utf-8", newline="\n")
                with mock.patch.object(godot_run, "PICTURE", file):
                    problem = godot_run.picture(self.game, None, tape=tape, report=said.append)
                pictures.append([(self.game / name).read_bytes() for name in (godot_run.LOOKS, godot_run.LOOK, godot_run.FILM)])
                moments = godot_run.film_in(self.game / godot_run.FILM)["moments"]
                self.assertEqual((problem is None, moments), (len(pictures) < 3, 4 if len(pictures) < 3 else 2), problem)
        self.assertEqual(pictures[0][:2], pictures[1][:2], "the moments are what the person would see")
        self.assertTrue(pictures[0][2] != pictures[1][2], "the film is not drawn coarser")
        self.assertIn("the picture of tick 16 and 18 and 21 and 24 is missing, and the end of the film. What was there by then is saved", str(problem))

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_without_a_graphics_card_nothing_is_missed_by_drawing_less(self):
        """A game went two ticks in a frame, and its picture was of a tick long before. A camera had a light of its own that grows, and it began anew."""
        made, script, pictures = self.tmp / "small", godot_run.PICTURE.read_text(encoding="utf-8"), []
        made.mkdir()
        (made / "project.godot").write_text('config_version=5\n[application]\nrun/main_scene="res://main.tscn"\n[display]\n'
                                            'window/size/viewport_width=160\nwindow/size/viewport_height=90\n', encoding="utf-8")
        (made / "main.tscn").write_text('[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://main.gd" id="1"]\n'
                                        '[node name="Main" type="Node3D"]\nscript = ExtResource("1")\n', encoding="utf-8")
        (made / "main.gd").write_text("""extends Node3D
var bar := ColorRect.new()
var tick := 0
func _ready() -> void:
	add_child(bar)
	if OS.get_environment("STUDIO_TAPE"):
		return
	var eye := Camera3D.new()
	eye.environment = Environment.new()
	eye.environment.volumetric_fog_enabled = true
	add_child(eye)
	var lamp := OmniLight3D.new()
	lamp.position = Vector3(0, 0, -4)
	add_child(lamp)
func _process(_delta: float) -> void:
	tick += 2
	bar.size = Vector2(tick, 9)
	Engine.set_meta(&"studio_tick", tick)
""", encoding="utf-8")
        slow = "\t_slow = ("
        self.assertEqual(script.count(slow), 1)
        for tape, more in (("x", []), ("", [f"--film={self.tmp / 'film.webp'}", "--film-ticks=6,12"])):
            for how in ("false and ", "true or "):  # as with a graphics card, and without one
                file, out = self.tmp / "picture.gd", self.tmp / "a.png"
                file.write_text(script.replace(slow, f"\t_slow = {how}("), encoding="utf-8", newline="\n")
                ran = godot_run.run([*godot_run._screen(), GODOT, "--path", made, "--audio-driver", "Dummy", "--fixed-fps", "60", "--script", file, "--",
                                     f"--picture={out}", "--ticks=20", *more], made, 450, also={**godot_run._apart(self.tmp / "home"), "STUDIO_TAPE": tape})
                self.assertEqual(ran.code, 0, ran.out + ran.err)
                pictures.append([out.read_bytes(), more and (self.tmp / "film.webp").read_bytes()])
        self.assertEqual(pictures[0], pictures[1], "the picture is of another tick")
        self.assertEqual(pictures[2], pictures[3], "the light is another one")

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("xvfb-run"), "no xvfb-run, so there would be a window on somebody's screen")
    def test_the_template_passes_in_a_window_too(self):
        """checks.py has no window, and so it never sees the picture that belongs to a bug report."""
        made, results = self.tmp / "made", self.tmp / "results.json"
        self.assertIsNone(godot_run.prepare(GODOT, self.game, made))
        went = subprocess.run([shutil.which("xvfb-run"), "-a", "-s", "-screen 0 1920x1080x24", GODOT, "--path", str(made), "--audio-driver", "Dummy",
                               "--rendering-method", "gl_compatibility", "--script", "res://Assets/Tests/BootTest.cs", "--", "--run=1", "--results=" + str(results)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, env={**os.environ, **godot_run.AFRESH})
        self.assertTrue(results.is_file(), went.stdout[-2000:] + went.stderr[-2000:])
        told = json.loads(results.read_text(encoding="utf-8"))
        self.assertEqual([(t["name"], t["message"]) for t in told["tests"] if not t["passed"]], [])
        self.assertEqual((went.returncode, told["passed"]), (0, told["total"]), went.stdout[-2000:])


class StillFitTests(unittest.TestCase):
    """What GodotRunTests breaks on purpose still stands in the template. Each of them is played up to where it would start a program: whoever
    changes the template hears of it here in a few seconds, and not only from GitHub's machines. Where one breaks several things in turn, only
    the first is seen."""

    def test_each_break_still_fits(self):
        class Far(Exception):
            pass

        def far(*_, **__):
            raise Far
        for name in unittest.TestLoader().getTestCaseNames(GodotRunTests):
            one = GodotRunTests(name)
            with self.subTest(name), mock.patch.object(subprocess, "Popen", far), mock.patch.object(godot_run, "run", far):
                try:
                    one.setUp()
                    getattr(one, name)()
                except (Far, unittest.SkipTest):
                    pass
                finally:
                    one.doCleanups()


if __name__ == "__main__":
    unittest.main()
