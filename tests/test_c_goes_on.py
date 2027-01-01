"""tools/goes_on.py: what takes longer than an agent's shell waits goes on in the background, and the same line asks again where it stands."""
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = """
import os, sys, time
sys.path.insert(0, %r)
import goes_on
goes_on.SHOWS, goes_on.LIVES = float(os.environ["SHOWS"]), 0.1

def main():
    with open("began", "a") as file:
        file.write("x")
    print("it begins")
    goes_on.at("2 of 5 tests have ended")
    while not os.path.exists("end"):
        time.sleep(0.05)
    print("RESULT: FAIL", file=sys.stderr)
    return 3

if __name__ == "__main__":
    if "land" in sys.argv:  # the work changes what it goes by itself
        sys.exit(goes_on.run(main, "tool.py", ends=lambda: open("tip").read()))
    sys.exit(goes_on.run(main, "tool.py", lambda: goes_on.files(*goes_on.named())))
""" % str(REPO / "tools")


class GoesOnTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.addCleanup(self.end)
        (self.home / "game").mkdir()
        (self.home / "game" / "a.cs").write_text("1", encoding="utf-8")
        (self.home / "tool.py").write_text(TOOL, encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("STUDIO_", "CLAUDE"))}
        self.env.update(STUDIO_ROOT=str(self.home), STUDIO_EVENTS=str(self.home / "log.jsonl"), STUDIO_TRACE=str(self.home / ".studio" / "trace.jsonl"))

    def end(self):
        (self.home / "end").write_text("", encoding="utf-8")
        ends = time.monotonic() + 10
        while time.monotonic() < ends and any(not (its / "code").is_file() for its in self.runs()):
            time.sleep(0.05)

    def runs(self):
        return list((self.home / ".studio" / "goes-on").glob("*/*"))

    def begin(self, shows, *args, **env):
        return subprocess.Popen([sys.executable, "tool.py", *args], cwd=self.home, env={**self.env, "CLAUDECODE": "1", "SHOWS": str(shows), **env},
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def ask(self, shows, *args, **env):
        process = self.begin(shows, *args, **env)
        out, err = process.communicate(timeout=60)
        return process.returncode, out, err

    def began(self):
        try:
            return len((self.home / "began").read_text(encoding="utf-8"))
        except OSError:
            return 0

    def until(self, what):
        ends = time.monotonic() + 30
        while not what():
            self.assertLess(time.monotonic(), ends)
            time.sleep(0.05)

    def test_it_goes_on_and_the_same_line_shows_the_same_run_to_its_end_and_only_once(self):
        code, out, _ = self.ask(3, "game")
        self.assertEqual((code, out.splitlines()[-1]), (75, "RESULT: STILL RUNNING"))
        self.assertIn("it begins\nNot done yet: 2 of 5 tests have ended.", out)
        self.assertIn("python tools/tool.py game", out)
        code, out, _ = self.ask(1, "game")
        self.assertEqual((code, self.began()), (75, 1), "nothing was begun a second time")
        (self.home / "end").write_text("", encoding="utf-8")
        self.assertEqual(self.ask(30, "game"), (3, "it begins\n", "RESULT: FAIL\n"))
        self.assertEqual((self.ask(30, "game")[0], self.began()), (3, 2), "an end counts once, and then all is done anew")

    def test_when_a_file_has_changed_the_run_that_was_left_is_stopped_and_its_end_counts_for_nothing(self):
        self.ask(3, "game")
        (old,) = self.runs()
        (self.home / "game" / "a.cs").write_text("22", encoding="utf-8")
        self.assertEqual((self.ask(3, "game")[0], self.began()), (75, 2))
        self.until(lambda: (old / "code").is_file() or not old.exists())
        self.assertFalse((self.home / "end").exists(), "it was stopped, and did not come to its end")

    @unittest.skipIf(os.name == "nt", "there the system does not say when a file was changed, only what a program has written down for it")
    def test_a_file_that_was_changed_and_given_its_old_time_has_changed(self):
        self.ask(3, "game")
        file = self.home / "game" / "a.cs"
        its = file.stat()
        file.write_text("2", encoding="utf-8")
        os.utime(file, ns=(its.st_atime_ns, its.st_mtime_ns))
        self.assertEqual((self.ask(3, "game")[0], self.began()), (75, 2))

    def test_the_game_is_found_wherever_it_stands_in_the_line(self):
        for words in (("--only", "a wall", "game"), ("--only=a wall", "--project-dir=game")):
            with self.subTest(words):
                (self.home / "began").unlink(missing_ok=True)
                out = self.ask(3, *words)[1]
                again = shlex.split(re.search(r"python tools/tool.py (.*)", out)[1])
                self.assertEqual(again, list(words), "the line can be given as it stands there")
                (self.home / "game" / "a.cs").write_text("more" + out, encoding="utf-8")
                self.assertEqual((self.ask(3, *words)[0], self.began()), (75, 2))

    def test_an_end_that_nobody_has_read_does_not_answer_for_what_was_saved_since(self):
        """A landing ends red, nobody is there any more, the builder mends it, qa says yes: the next landing is a new one."""
        tip = self.home / "tip"
        for saved, began in ("one", 1), ("two", 2):
            with self.subTest(saved):
                tip.write_text("one", encoding="utf-8")
                for name in ("began", "end"):
                    (self.home / name).unlink(missing_ok=True)
                self.assertEqual(self.ask(3, "land")[0], 75)
                (its,) = self.runs()
                (self.home / "end").write_text("", encoding="utf-8")
                self.until(lambda: (its / "code").is_file())
                tip.write_text(saved, encoding="utf-8")
                self.assertEqual((self.ask(30, "land")[0], self.began()), (3, began))

    def test_a_run_that_was_killed_is_not_thought_to_live_because_the_clock_was_put_back(self):
        self.ask(3, "game")
        (its,) = self.runs()
        (self.home / "end").write_text("", encoding="utf-8")
        self.until(lambda: (its / "code").is_file())
        (its / "code").unlink()
        os.utime(its / "lives", (time.time() + 3600,) * 2)
        self.assertEqual((self.ask(30, "game")[0], self.began()), (3, 2))

    def test_another_line_and_another_role_have_a_run_of_their_own(self):
        self.ask(3, "game")
        self.assertIn("python tools/tool.py game --more\n", self.ask(3, "game", "--more")[1])
        self.ask(3, "game", STUDIO_ROLE="qa")
        self.assertEqual(self.began(), 3)

    def test_the_person_waits_as_long_as_it_takes_and_nothing_lies_there(self):
        (self.home / "end").write_text("", encoding="utf-8")
        self.assertEqual(self.ask(0, "game", CLAUDECODE=""), (3, "it begins\n", "RESULT: FAIL\n"))
        self.assertEqual(self.runs(), [])

    @unittest.skipIf(os.name == "nt", "there a command is ended together with all that it has started")
    def test_a_command_that_is_ended_before_it_has_left_its_run_takes_it_along(self):
        process = self.begin(60, "game")
        self.until(self.began)
        process.send_signal(signal.SIGKILL)
        process.communicate()
        (its,) = self.runs()
        self.until(lambda: (its / "code").is_file())
        self.assertEqual((its / "code").read_text(encoding="utf-8"), "1")
        (self.home / "end").write_text("", encoding="utf-8")
        self.assertEqual((self.ask(30, "game")[0], self.began()), (3, 2), "what was cut off has found nothing, so the next one begins anew")

    def test_a_shell_that_lets_nothing_go_on_is_waited_for_to_the_end(self):
        """In a sandbox all that a command has started ends with it. Then each further command would begin from nothing and leave it again."""
        self.ask(3, "game")
        (its,) = self.runs()
        (self.home / "end").write_text("", encoding="utf-8")
        self.until(lambda: (its / "code").is_file())
        (its / "code").unlink()
        os.utime(its / "lives", (1, 1))
        (self.home / "end").unlink()
        process = self.begin(1, "game")
        time.sleep(3)
        self.assertIsNone(process.poll())
        (self.home / "end").write_text("", encoding="utf-8")
        process.communicate(timeout=60)
        self.assertEqual(process.returncode, 3)

    def test_the_commands_that_run_the_checks_go_on_and_no_other_one_of_the_same_files(self):
        said = {name: (REPO / "tools" / name).read_text(encoding="utf-8").partition('if __name__ == "__main__":')[2] for name in (
            "checks.py", "worktree.py", "godot_run.py", "program.py")}
        for name, text in said.items():
            self.assertIn('goes_on.run(main, "%s"' % name, text)
        self.assertIn('{"verify": {"of": _newest_saved}, "land": {"ends": _newest_saved}}', said["worktree.py"])
        self.assertIn('["boot"]', said["godot_run.py"])


if __name__ == "__main__":
    unittest.main()
