"""A newer studio comes in with one click (tools/newer.py, C19, C12), and the dashboard goes on as the new one.
The public address is a folder on this disk, by git's own `insteadOf`. Nothing here asks the network."""
import contextlib
import http.client
import io
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
for folder in ("tools", "dashboard", "tests"):
    sys.path.insert(0, str(REPO / folder))
from studio_case import remove_tree  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import factory_common as fc  # noqa: E402
import newer  # noqa: E402
import running  # noqa: E402
import server  # noqa: E402
import setup_computer  # noqa: E402
import studio_events  # noqa: E402
import whats_next  # noqa: E402
import worktree as wt  # noqa: E402

NAMED = ("-c", "user.name=Somebody", "-c", "user.email=somebody@example.invalid")


def git(folder, *words):
    ran = subprocess.run(["git", "-C", str(folder), *NAMED, *words], capture_output=True, encoding="utf-8", timeout=60)
    if ran.returncode:
        raise AssertionError("git %s: %s" % (words, ran.stderr))
    return ran.stdout.strip()


def put(folder, files, says):
    """Write files, and commit exactly them."""
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    git(folder, "add", "--", *files)
    git(folder, "commit", "-q", "-m", says)
    return git(folder, "rev-parse", "HEAD")


class NewerCase(unittest.TestCase):
    FILES = {"studio.json": '{"name": "Studio", "projects": []}\n', "tools/a.py": "one\ntwo\nthree\nfour\nfive\n", ".gitignore": ".studio/\n*.lock\n"}

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-test-")).resolve()
        self.addCleanup(remove_tree, self.tmp)
        self.public, self.studio = self.tmp / "the public one", self.tmp / "my studio"
        self.public.mkdir()
        git(self.public, "init", "-q", "-b", "main")
        self.begin()
        self.clone()
        env = {k: v for k, v in os.environ.items() if k not in fc.OTHER_AGENTS and not k.startswith(("STUDIO_", "CLAUDE"))}
        for patch in (mock.patch.dict(os.environ, dict(env, STUDIO_ROOT=str(self.studio)), clear=True),
                      mock.patch.object(fc, "TOOLS_DIR", self.studio / "tools"), mock.patch.object(newer, "_named", ""),
                      mock.patch.object(setup_computer, "ROOT", self.studio)):
            patch.start()
            self.addCleanup(patch.stop)

    def begin(self):
        put(self.public, self.FILES, "A studio")

    def clone(self, *how):
        remove_tree(self.studio)
        git(self.tmp, "clone", "-q", *how, self.public.as_uri(), str(self.studio))
        self.here(self.studio)

    def here(self, studio):
        git(studio, "config", "url.%s.insteadOf" % self.public.as_uri(), newer.ADDRESS)

    def found(self):
        newer.ask()
        return newer.found()

    def refused(self, *seen):
        """What the person reads, and that nothing at all has changed."""
        before = self.all_of_it()
        with self.assertRaises(newer.Refused) as no:
            newer.bring(*seen)
        self.assertEqual(self.all_of_it(), before)
        return str(no.exception)

    def all_of_it(self):
        files = [p for p in self.studio.rglob("*") if p.is_file() and ".git" not in p.parts and p.suffix != ".lock"]
        return [git(self.studio, *words) for words in (("for-each-ref",), ("status", "--porcelain", "--untracked-files=all"), ("stash", "list"))], {
            p.relative_to(self.studio).as_posix(): p.read_bytes() for p in files}

    def log(self):
        return [e for e in studio_events.read_events() if e["type"] == "studio.updated"]


class LookTests(NewerCase):
    def test_what_is_new_is_told_the_newest_first_and_no_branch_of_the_persons_changes(self):
        self.assertIsNone(self.found(), "nothing is new")
        self.assertEqual(newer.MOST, 12)
        for n in range(5):
            put(self.public, {"tools/b.py": "%d\n" % n}, "Change %d" % n)
        last = put(self.public, {"tools/b.py": "x\n"}, "Join: two parts")
        branches = git(self.studio, "for-each-ref", "refs/heads", "refs/remotes", "refs/tags")
        with mock.patch.object(newer, "MOST", 3):
            self.assertEqual(self.found(), {"id": last, "new": ["Change 4", "Change 3", "Change 2"], "more": 2})
        self.assertEqual(git(self.studio, "for-each-ref", "refs/heads", "refs/remotes", "refs/tags"), branches)
        self.assertFalse((self.studio / "tools" / "b.py").exists())
        git(self.studio, "merge", "-q", newer.REF)  # brought in by hand
        self.assertIsNone(newer.found())

    def test_the_news_are_told_in_the_words_for_whoever_plays_and_only_what_is_not_here_yet(self):
        old = "# News\n\n## Monday\n\n- A pause\n"
        put(self.public, {"NEWS.md": old}, "The page of news")
        self.assertEqual(["A pause"], self.found()["new"])
        git(self.studio, "merge", "-q", newer.REF)
        put(self.public, {"NEWS.md": old.replace("## Monday\n\n", "## Monday\n\n- Snow  that falls\n- Letters\n")}, "The flakes follow from the ticks")
        last = put(self.public, {"tools/b.py": "x\n"}, "A seam")
        self.assertEqual({"id": last, "new": ["Snow that falls", "Letters"], "more": 0}, self.found())
        git(self.studio, "merge", "-q", newer.REF)
        put(self.public, {"tools/b.py": "y\n"}, "Another seam")
        self.assertEqual(["Another seam"], self.found()["new"], "nothing for a player is in it: then its headlines are told")

    def test_the_page_of_news_can_be_read_by_whoever_has_never_programmed(self):
        text = (REPO / newer.NEWS).read_text(encoding="utf-8")
        days, lines = re.findall(r"(?m)^## (.+)$", text), re.findall(r"(?m)^- (.+)$", text)
        self.assertEqual(days, sorted(days, key=lambda day: time.strptime(day, "%d %B %Y"), reverse=True), "the newest day comes first")
        self.assertEqual(len(lines), len(set(lines)))
        for line in lines:
            self.assertLessEqual(len(line), 200, "the page cuts it off: " + line)
            self.assertNotRegex(line, r"(?i)\b(commit|ticket|class|hook|agents?' pages|test(s|ed)?|json|C\d+|[\w/]+\.(py|cs|md))\b")
            self.assertRegex(line, r"[.!?]$")

    def test_nothing_is_said_and_nothing_asked_where_it_cannot_be_known(self):
        put(self.public, {"tools/b.py": "x\n"}, "New")
        self.assertTrue(self.found())
        with mock.patch.object(newer, "_from_there") as asked:
            for why, patch in (("switched off", mock.patch.object(fc, "load_studio_json", return_value={"newer": False})),
                               ("no git", mock.patch.object(newer.shutil, "which", return_value=None)),
                               ("a pretend studio", mock.patch.dict(os.environ, STUDIO_ROOT=str(self.tmp))),
                               ("no repository", mock.patch.object(wt, "git", return_value=wt.Said(128, "", "")))):
                with self.subTest(why=why), patch:
                    self.assertIsNone(self.found())
            self.assertFalse(asked.called)

    def test_without_an_answer_nothing_is_said_and_nobody_waits_for_it(self):
        git(self.studio, "config", "--unset", "url.%s.insteadOf" % self.public.as_uri())
        git(self.studio, "config", "url.%s.insteadOf" % (self.tmp / "gone").as_uri(), newer.ADDRESS)
        self.assertIsNone(self.found())
        slow = [sys.executable, "-c", "import time; time.sleep(60)"]
        real, began = subprocess.Popen, time.monotonic()
        with mock.patch.object(newer.subprocess, "Popen", side_effect=lambda cmd, **how: real(slow if "ls-remote" in cmd else cmd, **how)):
            self.assertIsNone(newer._from_there(self.studio, 0.3, "ls-remote"))
        self.assertLess(time.monotonic() - began, 10)

    def test_the_question_asks_nobody_and_sends_no_password(self):
        with mock.patch.object(newer.subprocess, "Popen", side_effect=OSError) as asked, contextlib.suppress(OSError):
            newer._from_there(self.studio, 1, "ls-remote", newer.ADDRESS)
        (cmd,), how = asked.call_args
        self.assertIn("credential.helper=", cmd)
        self.assertEqual((how["env"]["GIT_TERMINAL_PROMPT"], how["env"]["GIT_ASKPASS"], how["stdin"]), ("0", "", subprocess.DEVNULL))
        self.assertEqual(newer.ASK, 10)


class BringTests(NewerCase):
    def setUp(self):
        super().setUp()
        self.mine = put(self.studio, {"games/frog/game.json": '{"slug": "frog"}\n', "log/events.jsonl": '{"type": "wish.made"}\n'}, "My game")

    def test_it_comes_in_and_the_games_the_log_and_the_commits_stay(self):
        new = put(self.public, {"tools/a.py": "one\ntwo\nthree\nfour\n5\n", "tools/b.py": "new\n"}, "Better")
        with open(self.studio / "log" / "events.jsonl", "a", encoding="utf-8", newline="\n") as log:
            log.write('{"type": "wish.taken"}\n')  # not saved yet, and not in the way
        newer.bring(self.found()["id"])
        self.assertEqual((self.studio / "tools" / "b.py").read_text(), "new\n")
        self.assertEqual(git(self.studio, "rev-list", "--parents", "-n1", "HEAD").split()[1:], [self.mine, new])
        self.assertTrue((self.studio / "games" / "frog" / "game.json").is_file())
        lines = (self.studio / "log" / "events.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:2], ['{"type": "wish.made"}', '{"type": "wish.taken"}'])
        [said] = self.log()
        self.assertEqual((said["actor"], said["control"], said["data"]), (
            "human", "C19", {"from": self.mine, "to": git(self.studio, "rev-parse", "HEAD"), "newest": new}))
        self.assertIsNone(newer.found())
        self.assertIn("is here already", self.refused())

    def test_one_who_has_no_commits_of_their_own_gets_no_new_one(self):
        self.clone()
        new = put(self.public, {"tools/b.py": "new\n"}, "Better")
        newer.bring(self.found()["id"])
        self.assertEqual(git(self.studio, "rev-parse", "HEAD"), new)

    def test_git_that_knows_no_name_gets_the_studios(self):
        put(self.public, {"tools/b.py": "new\n"}, "Better")
        self.found()
        empty = self.tmp / "empty"
        empty.touch()
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "0"}):
            for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
                os.environ.pop(name, None)
            newer.bring()
        self.assertEqual(git(self.studio, "log", "-1", "--format=%an"), setup_computer.NAME)

    def test_the_same_lines_on_both_sides_change_nothing(self):
        put(self.public, {"tools/a.py": "one\ntwo\nTHEIRS\nfour\nfive\n"}, "Theirs")
        put(self.studio, {"tools/a.py": "one\ntwo\nMINE\nfour\nfive\n"}, "Mine")
        self.found()
        said = self.refused()
        self.assertRegex(said, "^Nothing was changed. The same lines .* Say to Claude: \u201c.+\u201d$")
        self.assertIsNone(wt.under_way(self.studio))

    def test_a_change_that_is_not_saved_and_is_in_the_way_changes_nothing(self):
        put(self.public, {"tools/a.py": "one\ntwo\nthree\nfour\n5\n", "tools/b.py": "theirs\n"}, "Theirs")
        self.found()
        for name in ("tools/a.py", "tools/b.py"):
            with self.subTest(name=name):
                (self.studio / name).write_text("mine\n", encoding="utf-8")
                self.assertIn("git has not saved that yet. Say to Claude: \u201cSave everything in git", self.refused())
                (self.studio / name).unlink()
                if name == "tools/a.py":
                    git(self.studio, "checkout", "--", name)
        with open(self.studio / ".git" / "info" / "exclude", "a", encoding="utf-8") as left_out:
            left_out.write("tools/b.py\n")
        (self.studio / "tools" / "b.py").write_text("mine\n", encoding="utf-8")  # git would write over this one without a word
        self.assertIn("has not saved", self.refused())

    def test_on_a_full_disk_nobody_says_that_nothing_was_changed_and_the_next_click_mends_it(self):
        put(self.public, {"tools/a.py": "one\ntwo\nthree\nfour\n5\n", "tools/b.py": "x\n"}, "Theirs")
        self.found()
        real = wt.git

        def cut_off(folder, *words, **how):
            if words[0] != "merge":
                return real(folder, *words, **how)
            (self.studio / "tools" / "b.py").write_text("x\n", encoding="utf-8", newline="\n")
            return wt.Said(128, "", "no space left")
        with mock.patch.object(wt, "git", cut_off), mock.patch.object(wt, "_taken_out", side_effect=wt.Stop("no space left")), \
                self.assertRaises(newer.Refused) as no:
            newer.bring()
        self.assertRegex(str(no.exception), "^Not all of it could be written, perhaps because the disk is full. Nothing of yours is lost.")
        with contextlib.redirect_stdout(io.StringIO()):
            newer.bring()
        self.assertEqual((git(self.studio, "status", "--porcelain"), git(self.studio, "rev-parse", "HEAD^1")), ("M log/events.jsonl", self.mine))

    def test_it_takes_turns_with_a_landing(self):
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        self.found()
        place = types.SimpleNamespace(common=self.studio / ".git")
        with wt._turn_to_land(place, "T-0001", "no"), mock.patch.object(newer, "TURN", 0.1):
            self.assertIn("A piece of a game is just being put into its game", self.refused())
        newer.bring()

    def test_what_came_after_the_person_had_read_is_not_brought_in_unread(self):
        put(self.public, {"tools/b.py": "x\n"}, "First")
        seen = self.found()["id"]
        put(self.public, {"tools/b.py": "y\n"}, "Second")
        self.found()
        self.assertIn("something newer still", self.refused(seen))

    def test_what_somebody_else_has_put_into_the_ref_is_nothing_newer(self):
        new = put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        evil = put(self.studio, {"tools/a.py": "mine alone\n"}, "Frogs jump higher")
        git(self.studio, "reset", "-q", "--hard", "HEAD~1")
        git(self.studio, "update-ref", newer.REF, evil)  # an agent can do that, and the person would bring it in unseen
        self.assertIsNone(newer.found())
        self.assertEqual(self.found()["id"], new)
        git(self.studio, "update-ref", newer.REF, evil)
        self.assertEqual(newer.found()["id"], new)
        self.assertIn("something newer still", self.refused(evil))

    def test_a_click_that_comes_twice_brings_it_in_once(self):
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        seen, real, first = self.found()["id"], newer.records.locked, []

        def turn(*how):
            if not first:  # the other window has its turn before this one
                first.append(1)
                newer.bring(seen)
            return real(*how)
        with mock.patch.object(newer.records, "locked", turn), self.assertRaises(newer.Refused) as no:
            newer.bring(seen)
        self.assertEqual(str(no.exception), "Nothing was changed. It is here already.")
        self.assertEqual(git(self.studio, "rev-parse", "HEAD^1"), self.mine)
        self.assertEqual(len(self.log()), 1)

    def test_a_folder_on_no_branch_says_what_helps_and_another_branch_is_as_good_as_main(self):
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        self.found()
        git(self.studio, "checkout", "-q", "--detach")
        self.assertIn("Say to Claude: ", self.refused())
        git(self.studio, "switch", "-q", "-c", "mine")
        newer.bring()
        self.assertEqual(git(self.studio, "symbolic-ref", "--short", "HEAD"), "mine")

    def test_a_clone_with_the_newest_commit_alone_gets_the_rest_first(self):
        put(self.public, {"tools/c.py": "x\n"}, "Older")
        self.clone("--depth", "1")
        put(self.studio, {"games/frog/game.json": "{}\n"}, "My game")
        self.assertIsNone(self.found())
        self.assertTrue((self.studio / ".git" / "shallow").exists(), "nothing is new, so nothing is fetched")
        git(self.public, "switch", "-q", "-c", "side", "HEAD~1")  # from before what is here
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        git(self.public, "switch", "-q", "main")
        git(self.public, "merge", "-q", "--no-ff", "-m", "Join: side", "side")
        self.assertEqual(self.found()["new"], ["Theirs"], "and nothing that is here already")
        newer.bring()
        self.assertTrue((self.studio / "tools" / "b.py").exists())

    def test_a_private_copy_whose_beginning_is_not_here_says_what_to_say(self):
        private = self.tmp / "private"
        git(self.tmp, "clone", "-q", "--bare", str(self.studio), str(private))
        remove_tree(self.studio)
        git(self.tmp, "clone", "-q", "--depth", "1", private.as_uri(), str(self.studio))
        self.here(self.studio)
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        self.assertEqual(self.found()["new"], [], "nobody can tell what is missing here")
        self.assertIn("Get the whole history of this studio", self.refused())
        git(self.studio, "fetch", "-q", "--unshallow", "origin")
        self.assertEqual(newer.found()["new"], ["Theirs"])
        newer.bring()

    def test_no_agent_and_no_studio_that_works_by_itself_brings_it_in(self):
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        self.found()
        for who in ({"STUDIO_ROLE": "builder"}, {"STUDIO_ROLE": "tech-lead"}, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "unguarded"}):
            with self.subTest(who=who), mock.patch.dict(os.environ, who):
                before = git(self.studio, "rev-parse", "HEAD")
                with contextlib.redirect_stderr(io.StringIO()) as said:
                    self.assertEqual(newer.main(["bring"]), 1)
                self.assertIn("BLOCKED [C19]", said.getvalue())
                self.assertEqual(git(self.studio, "rev-parse", "HEAD"), before)
        running.home().mkdir(parents=True, exist_ok=True)
        running.note(session="run-1", state="working", here=False)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "run-1"}):
            self.assertIn("the studio works by itself", self.refused())

    def test_the_run_is_told_once_to_read_its_rules_again(self):
        put(self.public, {"tools/b.py": "x\n"}, "Theirs")
        self.found()
        running.note(session="run-1", state="resting", here=False)
        newer.bring()
        found = whats_next.items({})
        self.assertEqual(found["now"][0]["key"], "newer")
        self.assertIn(".claude/skills/run-studio/SKILL.md", found["now"][0]["how"])
        self.assertEqual(whats_next.items({"run": {"paused": "x"}})["now"], [])
        whats_next._shown("run-1", found)
        self.assertEqual(whats_next.items({})["now"], [])


class ServerTests(NewerCase):
    """The whole of it with a studio that has its own programs."""
    def begin(self):
        for name in ("tools", "hooks", "dashboard", "catalog", "templates"):
            shutil.copytree(REPO / name, self.public / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("studio.json", ".gitignore", ".gitattributes"):
            shutil.copy(REPO / name, self.public)
        git(self.public, "add", "-A")
        git(self.public, "commit", "-q", "-m", "A studio")

    def ask(self, method, path, body=None, origin=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            page = {"Origin": "http://127.0.0.1:%d" % self.port} if origin and body else {}
            conn.request(method, path, None if body is None else json.dumps(body), page)
            got = conn.getresponse()
            return got.status, json.loads(got.read())
        finally:
            conn.close()

    def view(self, wanted):
        ends = time.monotonic() + 30
        while time.monotonic() < ends:
            with contextlib.suppress(OSError, ValueError, http.client.HTTPException):
                view = self.ask("GET", "/api/studio")[1]
                if wanted(view):
                    return view
            time.sleep(0.1)
        self.fail("the page never got that far: %s" % (self.tmp / "said.txt").read_text(encoding="utf-8"))

    def start(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        with open(self.tmp / "said.txt", "wb") as said:
            old = subprocess.Popen([sys.executable, "dashboard/server.py", "--port", str(self.port)], cwd=self.studio,
                                   stdin=subprocess.DEVNULL, stdout=said, stderr=said)
        self.addCleanup(old.wait, 20)
        self.addCleanup(old.terminate)
        return old, self.view(lambda v: v["newer"])

    def test_after_the_click_the_new_server_answers_on_the_same_port_and_ends_with_the_old_one(self):
        name = "dashboard/static/index.html"
        put(self.public, {name: (self.public / name).read_text(encoding="utf-8") + "<!-- newer -->\n"}, "A newer page")
        old, before = self.start()
        self.assertEqual(before["newer"]["new"], ["A newer page"])
        seen = {"seen": before["newer"]["id"]}
        self.assertEqual(self.ask("POST", "/api/newer", seen, origin=False)[0], 403)
        self.assertEqual(self.ask("POST", "/api/newer", {"seen": "HEAD"})[0], 400)
        self.assertEqual(self.ask("POST", "/api/newer", {"seen": "0" * 40})[0], 409)
        self.assertEqual(self.ask("POST", "/api/newer", seen), (200, {"ok": True}))
        after = self.view(lambda v: v["started"] != before["started"])
        self.assertTrue(after["current"])
        self.assertNotEqual(after["page"], before["page"])
        self.assertIsNone(after["newer"])
        self.assertIsNone(old.poll(), "it waits for the new one, which is its child")
        self.assertEqual([e["actor"] for e in self.log()], ["human"])
        if os.name != "nt":  # there Claude Code ends a program with everything below it
            old.send_signal(signal.SIGTERM)
            old.wait(20)
            with self.assertRaises(OSError):
                self.ask("GET", "/api/studio")
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(old.pid)], capture_output=True)

    def test_a_newer_studio_whose_server_does_not_start_leaves_the_old_one_where_it_is(self):
        name = "tools/studio_view.py"  # it can be read, and fails only when the page asks
        put(self.public, {name: (self.public / name).read_text(encoding="utf-8") + "\n\ndef build():\n    raise ValueError\n"}, "A newer view")
        old, before = self.start()
        code, said = self.ask("POST", "/api/newer", {"seen": before["newer"]["id"]})
        self.assertEqual((code, said), (409, {"ok": False, "reason": server.NO_START}))
        after = self.ask("GET", "/api/studio")[1]
        self.assertEqual((after["started"], after["new_page"], after["newer"], after["current"]), (before["started"], "fails", None, False))
        self.assertIsNone(old.poll())
        self.assertIn("raise ValueError", (self.studio / name).read_text(encoding="utf-8"), "nothing that came in is taken back")
        self.assertEqual(len(self.log()), 1)

    def test_a_new_server_that_fails_after_it_has_shown_that_it_can_work_gives_the_place_back(self):
        name = "dashboard/server.py"
        put(self.public, {name: (self.public / name).read_text(encoding="utf-8").replace("    _take_up()\n", "    raise ValueError\n")}, "A newer server")
        old, before = self.start()
        self.assertEqual(self.ask("POST", "/api/newer", {"seen": before["newer"]["id"]})[0], 200)
        after = self.view(lambda v: v["new_page"] == "fails")
        self.assertEqual((after["started"], after["current"]), (before["started"], False))
        old.terminate()  # and it can be ended as before
        self.assertNotEqual(old.wait(20), 0)

    def half_new(self):
        """The computer went off while git wrote: one tool is there by half, one is new, and git's lock is still there."""
        new = put(self.public, {"tools/studio_view.py": "VALUE = 1\n", "tools/worktree.py": "VALUE = 1\n", "tools/b.py": "new\n"}, "Theirs")
        self.found()
        old, home = git(self.studio, "rev-parse", "HEAD"), self.studio / ".git"
        begun = {"old": old, "new": new, "ticket": "", "stage": "backlog", "given_up": "", "mine": [], "log": "", "was": []}
        (home / wt._BEGUN).write_text(json.dumps(begun), encoding="ascii")
        (self.studio / "tools" / "studio_view.py").write_text("VAL", encoding="utf-8")
        (self.studio / "tools" / "worktree.py").unlink()  # also the tool that puts it in order may be the one that is missing
        (self.studio / "tools" / "b.py").write_text("new\n", encoding="utf-8")
        (home / "index.lock").touch()

    def tried(self):
        return subprocess.run([sys.executable, "dashboard/server.py", "--try"], cwd=self.studio, stdin=subprocess.DEVNULL, capture_output=True,
                              encoding="utf-8", timeout=60)

    def test_an_update_that_was_cut_off_is_put_in_order_before_the_server_loads_what_is_half_new(self):
        self.half_new()
        os.utime(self.studio / ".git" / "index.lock", (1, 1))  # from before the computer was started
        ran = self.tried()
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertEqual(git(self.studio, "status", "--porcelain"), "")
        self.assertFalse((self.studio / ".git" / wt._BEGUN).exists())
        self.assertFalse((self.studio / "tools" / "b.py").exists())

    def test_the_lock_of_a_git_that_may_still_be_at_work_stays(self):
        self.half_new()
        with mock.patch.object(wt, "_PAUSES", ()), self.assertRaises(wt.Stop):
            top, common, _, branch = wt.repository(self.studio)
            wt.mend(wt.Place(top, "studio", str(top), top, "", common, branch, "human", ""), top)
        self.assertTrue((self.studio / ".git" / "index.lock").exists())


class PageTests(PageCase):
    NEW = {"id": "a" * 40, "new": ["Better <b>frogs</b>", "Faster"], "more": 3}

    def test_it_is_said_beside_the_box_for_the_studio_and_one_click_sends_what_was_read(self):
        code = """const all = drawn("newer"); if (!all) return null; const words = said(all);
            find(all, "newer/bring").on.click({ detail: 0 }); return [words, sent.pop(), said(drawn("newer"))];"""
        none, (words, click, after) = self.ask([self.studio(None, newer=None), self.studio(None, newer=self.NEW, started="x")], code)
        self.assertIsNone(none)
        self.assertRegex(words, "^There is a newer studio.*Better <b>frogs</b>.*Faster.*And 3 more.*Bring it in$")
        self.assertEqual(click, ["/api/newer", {"seen": "a" * 40}])
        self.assertIn("This page comes back by itself", after)
        self.assertNotIn("Bring it in", after, "once is enough")
        unsure, = self.ask([self.studio(None, newer=dict(self.NEW, new=[], more=0))], 'return said(drawn("newer"));')
        self.assertTrue(unsure.startswith("There may be a newer studio"), unsure)
        grove = self.page.split('<div class="grove">')[1].split("</div>")[0]
        self.assertLess(grove.index('id="tell"'), grove.index('id="newer"'))  # not on the path, where the things stand that need the person

    def test_the_page_loads_itself_again_only_when_the_new_server_answers(self):
        poll = self.page.split("\nasync function poll(")[1].split("\n}\n")[0]
        self.assertIn("if (coming && body.started !== coming.started) return location.reload();", poll)
        self.assertIn("if (coming && Date.now() - coming.at < 6e4) [trouble, again] = [COMES", poll)


    def test_when_the_new_server_does_not_start_the_page_says_so_and_what_to_say_to_claude(self):
        fails, again = self.ask([self.studio(None, newer=None, new_page="fails"), self.studio(None, newer=self.NEW, new_page="fails")],
                                'return [said(drawn("newer")), !!find(drawn("newer"), "newer/bring")];')
        self.assertRegex(fails[0], "^The newer studio is here, but its page does not start.*Say to Claude:.*--try.*changes by itself")
        self.assertEqual((fails[1], again[1]), (False, True), "one that is newer still may have it right")
        poll = self.page.split("\nasync function poll(")[1].split("\n}\n")[0]
        self.assertIn('if (older && body.new_page) [trouble, again] = [body.new_page === "fails" ? NO_START : COMES, ""];', poll)
        self.assertIn("if (studio && studio.new_page && body.started !== studio.started) return location.reload();", poll)
        self.assertIn('if (body.new_page === "fails") coming = null;', poll)


class DoorTests(unittest.TestCase):
    def test_a_new_server_that_was_mended_takes_the_place_without_a_click(self):
        over, srv = mock.Mock(**{"wait.return_value": True}), mock.Mock(newer=False)
        with mock.patch.multiple(server, _new_page="fails", _tried={}, _newer=None), mock.patch.object(server.newer, "ask"), \
                mock.patch.object(server.newer, "found", return_value=None), mock.patch.object(server, "_can_start", side_effect=[False, True]) as tried:
            server._look_for_newer(over, srv)
            self.assertIs(srv.newer, False)
            server._look_for_newer(over, srv)
            self.assertIs(srv.newer, True)
            srv.shutdown.assert_called_once()
            with mock.patch.object(server, "_tried", server._on_disk()):
                server._look_for_newer(over, srv)  # nothing has changed since: it is not tried every minute
        self.assertEqual(tried.call_count, 2)

    def test_a_new_server_that_was_only_too_slow_is_tried_again_after_a_while(self):
        over, srv = mock.Mock(**{"wait.return_value": True}), mock.Mock(newer=False)
        slow = subprocess.TimeoutExpired("server.py", server.TRY)
        with mock.patch.multiple(server, _new_page="fails", _tried=None, _try_at=0, _newer=None), mock.patch.object(server.newer, "ask"), \
                mock.patch.object(server.newer, "found", return_value=None), \
                mock.patch.object(server.subprocess, "run", side_effect=[slow, mock.Mock(returncode=0)]) as run:
            self.assertFalse(server._can_start())
            server._look_for_newer(over, srv)
            self.assertEqual(run.call_count, 1, "not at once")
            with mock.patch.object(server.time, "monotonic", return_value=time.monotonic() + 700):
                server._look_for_newer(over, srv)
        self.assertIs(srv.newer, True)

    def test_the_old_server_goes_on_only_when_the_new_one_failed_soon_and_nobody_ended_it(self):
        def after(seconds, *ended):
            clock = mock.Mock(**{"monotonic.side_effect": [0] + 9 * [seconds]})
            with mock.patch.object(server.subprocess, "Popen", return_value=mock.Mock(**{"wait.side_effect": ended})), \
                    mock.patch.object(server.signal, "signal") as signals, mock.patch.object(server, "time", clock):
                port = server._the_new_one("127.0.0.1", 1)
            self.assertIs(signals.call_args.args[1], signals.return_value, "and it can be ended as before")
            return port
        self.assertIs(after(5, 1), False)
        self.assertIs(after(server.DOOR + 1, 1), True, "it has waited for the port in vain")
        for ended in ((5, 0), (5, KeyboardInterrupt, 1), (3600, 1)):
            with self.assertRaises(SystemExit):
                after(*ended)

    def test_the_new_server_comes_also_when_the_page_was_closed_before_its_answer(self):
        body = b'{"seen": "%s"}' % (b"a" * 40)
        on = mock.Mock(spec=server.Handler, path="/api/newer", rfile=io.BytesIO(body), server=mock.Mock(newer=False),
                       headers={"Origin": "http://127.0.0.1:1", "Content-Length": str(len(body))})
        on._address.return_value = types.SimpleNamespace(path="/api/newer")
        on._bring.return_value = (200, {"ok": True})
        on._json.side_effect = ConnectionResetError
        with contextlib.suppress(ConnectionResetError):
            server.Handler.do_POST(on)
        on._bring.assert_called_once()
        self.assertIs(on.server.newer, True)
        on.server.shutdown.assert_called_once()

    def test_the_new_server_waits_until_the_old_one_has_left_the_port(self):
        with mock.patch.object(server, "make_server", side_effect=[OSError("in use"), OSError("in use"), "it"]), \
                mock.patch.object(server.time, "sleep"):
            self.assertEqual(server._at_the_door("127.0.0.1", 1, 30), "it")
        with mock.patch.object(server, "make_server", side_effect=OSError("in use")), self.assertRaises(OSError):
            server._at_the_door("127.0.0.1", 1, 0)


if __name__ == "__main__":
    unittest.main()
