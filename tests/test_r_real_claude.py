"""What the studio that works by itself expects of Claude Code, tried with the real program and a pretended model (pretended_model.py).

Controls: C16, C19. Everything else about the hooks is tested by starting them the way we believe that Claude Code does it. Here it does it itself.
Without a `claude` on this computer that is new enough these tests are left out. Started by hand they are red then: python tests/test_r_real_claude.py
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pretended_model  # noqa: E402
import setup_computer  # noqa: E402
from pretended_model import Claude, call, say, shell  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RUN = "<command-name>/run-studio"  # stands in every request of the conversation that runs the studio, and in none of its agents
AGENT = "Look around in the studio and say what you see."
LOOK_AROUND = call("Agent|Task", description="Look around", prompt=AGENT, subagent_type="reviewer", run_in_background=True)
BELL = shell("python tools/whats_next.py --bell", run_in_background=True)
LIMIT = 90  # seconds. Windows needs several for each program that starts
WAIT = 20   # seconds that a question stands in the window here. Longer than it takes until Claude Code says that nobody has answered


class RealClaudeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = pretended_model.program()
        wanted = "%d.%d.%d" % setup_computer.CLAUDE
        if not cls.program:
            raise unittest.SkipTest("there is no Claude Code (`claude`) on this computer, so nobody can see here what it does with the hooks")
        if pretended_model.version(cls.program) < setup_computer.CLAUDE:
            raise unittest.SkipTest("the Claude Code on this computer is older than %s, which README.md asks for" % wanted)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.studio = self.tmp / "studio"
        self.studio.mkdir()
        for name in (".claude", "catalog", "dashboard", "docs", "hooks", "templates", "tools"):
            shutil.copytree(REPO / name, self.studio / name, ignore=shutil.ignore_patterns("__pycache__", "settings.local.json", "worktrees"))
        for name in ("CLAUDE.md", ".gitignore", ".gitattributes"):
            shutil.copy(REPO / name, self.studio)
        about = json.loads((REPO / "studio.json").read_text(encoding="utf-8"))
        (self.studio / "studio.json").write_text(json.dumps(dict(about, projects=[], newer=False)), encoding="utf-8")
        for what in (["init", "-q"], ["config", "user.name", "Test"], ["config", "user.email", "test@example.com"], ["add", "-A"],
                     ["commit", "-q", "-m", "A studio"]):
            subprocess.run(["git", *what], cwd=self.studio, check=True, capture_output=True, timeout=60)
        self.model = pretended_model.Model()
        self.addCleanup(self.model.close)
        self.claude = self.page = None
        self.addCleanup(self.stop_the_bell)

    def run(self, result=None):
        try:
            return super().run(result)
        except BaseException:  # after Ctrl+C unittest leaves the cleanups out, and Claude Code would go on with its bell for hours
            self.doCleanups()
            raise

    def game(self, slug):
        folder = self.studio / "games" / slug
        folder.mkdir(parents=True)
        (folder / "game.json").write_text(json.dumps({"slug": slug}), encoding="utf-8")
        return folder

    def wait_shorter(self):
        """In this studio of the test alone a question in the window stands there for a few seconds only."""
        hook = self.studio / "hooks" / "keep_going.py"
        before = hook.read_bytes()
        after = re.sub(rb"(?m)^WAIT = \d+", b"WAIT = %d" % WAIT, before)
        self.assertNotEqual(before, after)
        hook.write_bytes(after)

    # ---------------------------------------------------------------- the programs

    def start(self, mode="auto"):
        self.claude = Claude(self.program, self.studio, self.tmp / "claude", self.model, mode)
        self.addCleanup(self.claude.close)

    def open_the_page(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        self.page = "http://127.0.0.1:%d" % port
        with open(self.tmp / "page.txt", "wb") as said:
            server = subprocess.Popen([sys.executable, "dashboard/server.py", "--port", str(port)], cwd=self.studio, stdin=subprocess.DEVNULL,
                                      stdout=said, stderr=said, env=pretended_model.environment(PYTHONDONTWRITEBYTECODE="1"))
        self.addCleanup(server.wait, 20)
        self.addCleanup(server.kill)
        self.until(self.view, "the page answers")

    def ask_the_page(self, route, body=None):
        """What the page gets, and what it sends with a click."""
        ask = urllib.request.Request(self.page + route, None if body is None else json.dumps(body).encode(),
                                     {} if body is None else {"Content-Type": "application/json", "Origin": self.page})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask, timeout=30) as answer:
            return json.loads(answer.read())

    def view(self):
        try:
            return self.ask_the_page("/api/studio")
        except (OSError, ValueError):
            return None

    def now(self):
        return self.view() or self.red("an answer of the page")

    def stop_the_bell(self):
        """It ends by itself when Claude Code is gone. Nothing may stay behind when it does not."""
        pid, ends = (self.run_file().get("bell") or {}).get("pid"), time.monotonic() + 15
        there = running_window(pid)
        while there() and time.monotonic() < ends:
            time.sleep(0.2)
        if there():
            os.kill(pid, 9)
            self.fail("the bell went on without its Claude Code")

    # ---------------------------------------------------------------- what can be seen

    def run_file(self):
        try:
            return json.loads((self.studio / ".studio" / "run.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):  # there is none yet, or it is being written
            return {}

    def trace(self):
        try:
            lines = (self.studio / ".studio" / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        return [json.loads(line) for line in lines if line.endswith("}")]

    def behind(self):
        """What the bell said, and the page: Claude Code names the file of the one, and the other writes into one of the test."""
        named = re.findall(r"Output is being written to: (.+?\.output)", "\n".join(one.said for one in list(self.model.asked)))
        said = []
        for path in [*map(Path, dict.fromkeys(named)), self.tmp / "page.txt"]:
            if path.is_file():
                said.append("%s: %s" % (path.name, pretended_model.cut(path.read_text(encoding="utf-8", errors="replace"), 3000)))
        return "\n".join(said)

    def red(self, what):
        """All that is known: whoever reads this cannot look at the computer that it happened on."""
        seen = ["NOT SEEN: " + what, "=== what came to the pretended model", self.model.story(),
                "=== what the programs in the background printed", self.behind(),
                "=== .studio/run.json", json.dumps(self.run_file(), indent=1),
                "=== the trace", *(pretended_model.cut(event, 900) for event in self.trace())]
        if self.claude:
            ended = "ended with %s" % self.claude.process.returncode if self.claude.ended(0) else "not ended"
            seen += ["=== what Claude Code printed (it has %s)" % ended, self.claude.story()]
        self.fail("\n".join(seen))

    def until(self, which, what, limit=LIMIT):
        """Wait for what `which` gives. When nothing came, the test is red and tells what did."""
        ends = time.monotonic() + limit
        while True:
            found = which()
            if found:
                return found
            if time.monotonic() >= ends or self.claude and self.claude.process.poll() is not None and not which():
                self.red(what)
            time.sleep(0.1)

    def asked(self, which, what, since=0):
        """The first request to the model, from number `since` on, that is so."""
        return self.until(lambda: next((one for one in list(self.model.asked)[since:] if which(one)), None), what)

    def check(self, true, what):
        if not true:
            self.red(what)

    @staticmethod
    def results(one):
        return "\n".join(pretended_model.words(part) for part in one.new if part.get("type") == "tool_result")

    def used(self):
        """The calls that stand in the trace, and whether they failed."""
        names = {"Bash": "shell", "PowerShell": "shell"}
        return [(names.get(event["data"]["tool_name"], event["data"]["tool_name"]), event["data"].get("failed", False))
                for event in self.trace() if event["type"] == "tool.used"]

    # ---------------------------------------------------------------- the promises

    def test_the_hooks_speak_to_the_conversation_and_refuse_and_write_down(self):
        scene = self.studio / "games" / "frog" / "Main.tscn"
        self.model.will("Good morning", [call("Write", file_path=str(scene), content="[gd_scene format=3]\n")],
                        [shell("echo x > games/frog/Main.tscn")], [shell("python tools/whats_next.py")], [say("That was it.")])
        self.start()
        self.claude.say("Good morning")
        last = self.asked(lambda one: one.answer == [say("That was it.")], "the four steps of the conversation")
        first, by_a_tool, by_a_command = self.model.asked[:3]
        self.check("This session does not run in the cloud" in first.all, "the lines of hooks/session_facts.py in the first request")
        self.check("denied" in self.results(by_a_tool) and not scene.exists(), "that a scene is not written")  # the deny rule speaks before the hook
        self.check("BLOCKED [C24]" in self.results(by_a_command), "the studio's own words at a command that writes a scene")
        self.check("does not run the studio" in self.results(last), "what a command of the studio prints")
        self.until(lambda: any(event["type"] == "agent.stopped" for event in self.trace()), "the end of the turn in the trace")
        self.check(self.used() == [("Write", True), ("shell", True), ("shell", False)], "every call in the trace, the refused ones as failed")
        self.check(any(event["type"] == "control.blocked" and event["control"] == "C24" for event in self.trace()), "the refusal in the trace")

    def test_a_run_rests_and_a_click_on_the_page_wakes_it_and_it_ends_with_its_window(self):
        page, seen = self.game("frog") / "docs" / "concept.md", threading.Event()
        self.addCleanup(seen.set)
        self.model.will(RUN, [shell("python tools/running.py begin")], [call("Write", file_path=str(page), content="# A frog\n")],
                        [say("Nothing left.")], [BELL], [say("Now I rest.")],
                        [shell("git add log/events.jsonl")], [shell("git commit -q -m 'What the person has said'")],
                        [BELL, LOOK_AROUND],
                        [say("I rest again.")], [say("It is through.")])
        self.model.will(AGENT, lambda: seen.wait(LIMIT) and [] or [say("I have looked around.")])
        self.start()
        self.claude.say("/run-studio")
        rests = self.asked(lambda one: one.answer == [say("Now I rest.")], "the run with its bell")
        refused, sent_on = self.model.asked[2:4]
        self.check("BLOCKED [C3]" in self.results(refused) and not page.exists(), "the studio's own words at an edit of a page that is the person's")
        self.check("no bell waits that would wake it" in sent_on.said, "the words of the hook Stop at a turn that ended without a bell")
        self.until(lambda: self.run_file().get("state") == "resting" and self.run_file().get("bell"), "a run that rests")
        self.open_the_page()
        self.check(self.now()["run"]["state"] == "resting", "a run that rests, on the page")
        so_far = len(self.model.asked)
        self.check(self.model.asked[-1] is rests, "that the hook Stop lets a turn end that has a bell")

        self.claude.mode("default")  # before an agent begins, the mode auto has it checked where the real models are, and asks when nobody does that
        self.check(len(self.model.asked) == so_far, "a bell that waits until there is a click")
        clicked = time.time()
        self.ask_the_page("/api/wish", {"project": "", "text": "A game about a frog", "kind": "new-game", "title": "Frog", "about": ""})
        woken = self.asked(lambda one: "<task-notification>" in one.said, "the notice that the bell has ended", so_far)
        print("%.1f s from the click to the request that it woke the conversation with" % (woken.at - clicked), file=sys.stderr)

        self.asked(lambda one: one.answer == [say("I rest again.")], "an agent in the background, and the end of the turn")
        self.until(lambda: [a for a in self.now()["working"] if a["agent_id"]], "the agent at work, on the page")
        self.until(lambda: self.run_file().get("state") == "resting", "a run that rests beside an agent at work")
        self.check(self.run_file().get("helpers") == 1, "the agent among what the run left at work")
        seen.set()
        self.asked(lambda one: one.answer == [say("It is through.")], "the notice that the agent has ended")
        self.until(lambda: not self.now()["working"], "nobody at work any more, on the page")
        self.until(lambda: self.now()["run"]["state"] == "resting", "a run that rests once more, on the page")

        self.check(self.claude.end(), "the end of Claude Code when its window closes")
        stands = self.now()["run"]
        self.check((stands["state"], stands["gone"]) == ("silent", True), "a run whose window was closed, on the page: " + json.dumps(stands))

    def test_a_question_in_the_window_gets_a_no_and_a_run_that_was_killed_is_gone(self):
        self.wait_shorter()
        by_force = "python tools/worktree.py remove T-0001 --force"  # Claude Code asks before this one in every mode
        self.model.will(RUN, [shell("python tools/running.py begin")], [LOOK_AROUND, shell(by_force, description="Ask for the conversation")], [BELL],
                        [say("Now I rest.")])
        self.model.will(AGENT, [shell(by_force, description="Ask for the agent")], [say("I did without it.")])
        self.open_the_page()
        self.start("default")
        self.claude.say("/run-studio")
        self.until(lambda: self.now()["run"]["state"] == "asking", "that Claude Code asks in its window, on the page")
        self.until(lambda: len(self.claude.questions()) == 2, "both questions in the window itself, where the person could answer them")
        for step, who in ([BELL], "the conversation"), ([say("I did without it.")], "the agent"):
            no = self.asked(lambda one: one.answer == step, "that the question of %s gets a no when nobody answers" % who)
            self.check("nobody was there to answer" in self.results(no), "the no of hooks/keep_going.py to " + who)
        undone = ["Ask for the agent", "Ask for the conversation"]
        self.until(lambda: sorted(event["data"].get("left_undone") or "" for event in self.trace() if event["type"] == "control.blocked") == undone,
                   "in the trace what was left undone")
        self.check(sorted(news["text"] for news in self.now()["news"] if news["kind"] == "left-undone") == undone, "the same on the page")
        self.until(lambda: self.now()["run"]["state"] == "resting", "a run that rests, on the page")
        self.claude.kill()
        self.until(lambda: self.now()["run"]["gone"], "on the page that the Claude Code of the run is gone")
        self.check(self.now()["run"]["state"] == "silent", "a run of which nothing is heard, on the page")


def running_window(pid):
    """A function that says whether this process is still there."""
    import running
    return running.window({"pid": pid, "on": running._on()}) if pid else lambda: False


class ItselfTests(unittest.TestCase):
    """What these tests promise to whoever starts them. No Claude Code is needed here."""

    def test_what_a_test_has_started_ends_also_with_ctrl_c(self):
        ended = []

        class Stopped(RealClaudeTests):
            def setUp(self):
                self.addCleanup(ended.append, "Claude Code")

            def runTest(self):
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            Stopped().run(unittest.TestResult())
        self.assertEqual(ended, ["Claude Code"])

    def test_a_request_that_is_no_turn_is_told_but_not_counted(self):
        model = pretended_model.Model()
        self.addCleanup(model.close)
        with self.assertRaises(urllib.error.HTTPError) as no:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(model.url + "/news", timeout=30)
        no.exception.close()
        self.assertEqual(model.asked, [])
        self.assertIn("GET /news", model.story())

    def test_a_claude_code_that_ends_at_once_is_told_with_what_it_printed(self):
        with tempfile.TemporaryDirectory(prefix="studio-test-") as tmp:
            model = pretended_model.Model()
            self.addCleanup(model.close)
            claude = Claude(sys.executable, Path(tmp), Path(tmp) / "claude", model)  # python knows no such options, and says so
            self.addCleanup(claude.close)
            self.assertTrue(claude.ended(30))
            claude.say("Good morning")
            self.assertIn("option", claude.story())
            claude.close()  # Windows removes no file that is still open


if __name__ == "__main__":
    ran = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if ran.wasSuccessful() and ran.testsRun and not ran.skipped else 1)
