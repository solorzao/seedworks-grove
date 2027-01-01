"""Tests of tools/carry.py (C12): work goes from one computer to GitHub and on to the next, with git as it is. `home` and `cloud` are
two clones of a bare repository that stands for the person's own on GitHub.
"""
import contextlib
import http.server
import io
import json
import os
import re
import shlex
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "tools"), str(Path(__file__).resolve().parent)]
import carry  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402
import sketch  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import worktree  # noqa: E402
from studio_case import REPO  # noqa: E402
from test_a_worktree import GAME, TICKET, Repos, remove_tree, write  # noqa: E402

NEW = {"Assets/Game/New.cs": "class New { }\n"}


class Carrying(Repos):
    def setUp(self):
        super().setUp()
        self.first, self.hub = self.root, self.tmp / "hub"
        self.git("init", "-q", "--bare", "-b", "main", self.hub)
        self.git("remote", "add", "origin", self.hub.as_uri())
        self.git("push", "-q", "origin", "HEAD:main")

    def home(self):
        os.environ.pop("CLAUDE_CODE_REMOTE", None)
        self.at(self.first)

    def cloud(self, name="cloud"):
        """The machine of a session in the cloud. A new one has the newest commit alone, and a branch of its own."""
        there = self.tmp / name
        if not there.exists():
            self.git("clone", "-q", "--depth", "1", self.hub.as_uri(), there)
            self.git("switch", "-q", "-c", "claude/night", at=there)
        os.environ["CLAUDE_CODE_REMOTE"] = "true"
        self.at(there)

    def at(self, there):
        os.environ["STUDIO_ROOT"] = str(there)
        self.root, self.game, self.events = there, there / "games" / "pong", there / "log" / "events.jsonl"

    def carry(self, *words, role=None):
        """(exit code, all that was printed) of carry.py."""
        self.forget()  # the other computer has the same folder here, and other things in it
        said = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role} if role else {}), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = carry.main(list(words))
        self.assertNotIn("Traceback", said.getvalue())
        return code, said.getvalue()

    def carried(self, *words):
        code, said = self.carry(*words)
        self.assertEqual(code, 0, said)
        return said

    def stopped(self, *words, says=(), role=None):
        code, said = self.carry(*words, role=role)
        self.assertEqual(code, 1, said)
        for text in (says,) if isinstance(says, str) else says:
            self.assertIn(text, said)
        return said

    def there(self):
        """{branch: commit} on GitHub."""
        return {name: commit for commit, name in (line.split() for line in self.git(
            "for-each-ref", "--format=%(objectname) %(refname:lstrip=2)", at=self.hub).splitlines())}

    def commit(self, files, message="Something else"):
        write(self.game, files)
        self.git("add", *["games/pong/" + name for name in files])
        self.git("commit", "-q", "-m", message, "--", *["games/pong/" + name for name in files])

    def begun(self, tid="T-0001", files=NEW):
        """A ticket that is half built, as an evening leaves it: its stage and the log are not committed."""
        self.yes("create", tid)
        self.move(tid, "building")
        write(self.copy_of(tid), files)
        self.yes("save", tid, "-m", "%s begun" % tid, role="builder")

    def not_committed(self):
        return self.git("status", "--porcelain")

    def settled(self, said, wanted, code=0):
        """Run the line that was printed for what the person wants. Returns what it says."""
        words = shlex.split(re.search(r"(?m)^  python tools/carry\.py (settle .* %s\b.*)$" % wanted, said)[1])
        words[2] = str(self.root / words[2])
        return self.stopped(*words) if code else self.carried(*words)


class ThereAndBackTests(Carrying):
    def test_tickets_of_several_games_are_named_with_their_game(self):
        """Each game has a T-0001: "what is saved of T-0001, T-0001 goes along" said nothing."""
        write(self.root, {"studio.json": json.dumps({"projects": [{"slug": name, "path": "games/" + name} for name in ("pong", "blocks")]}),
                          "games/blocks/game.json": json.dumps({"slug": "blocks", "title": "Falling Blocks"}),
                          "games/blocks/tickets/T-0001.md": TICKET % ("T-0001", "It falls", "ready", "It falls")})
        self.git("add", "studio.json", "games/blocks")
        self.git("commit", "-q", "-m", "Two games")
        self.begun()
        blocks = self.root / "games" / "blocks"
        self.yes("create", "T-0001", game=blocks)
        write(worktree.worktree_path(blocks, "T-0001") / "games" / "blocks", NEW)
        self.yes("save", "T-0001", "-m", "begun", role="builder", game=blocks)
        self.assertIn("what is saved of T-0001 (Falling Blocks), T-0001 (pong) goes along", self.carried("push"))

    def test_a_ticket_goes_on_in_the_cloud_and_at_home_again(self):
        self.git("config", "merge.ff", "only")  # what this person has set once must not stop it
        self.begun()
        self.assertRegex(self.carried("push"), r"^GitHub has everything that is committed here: main is at \w{7}, and what is saved of T-0001 goes along[.]\n$")
        self.assertEqual((self.not_committed(), set(self.there())), ("", {"main", "ticket/pong-T-0001"}))

        self.cloud()
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "1")
        self.assertIn("python tools/carry.py fetch", self.no("create", "T-0001", says="git has only the newest part of the history here"))
        said = self.carried("fetch")
        self.assertIn("T-0001 was begun on another computer. Its work is here now, on the branch ticket/pong-T-0001.\n", said)
        self.assertTrue(said.endswith("Everything that GitHub has is here.\n"), said)
        self.assertIn("has a copy again", self.yes("create", "T-0001"))
        write(self.copy_of("T-0001"), {"Assets/Game/Cloud.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        self.move("T-0001", "review")
        self.carried("push")

        self.home()
        self.move("T-0002", "building")  # at home the log and a stage are always ahead of the last commit
        before = self.not_committed()
        self.assertEqual(before.count("\n"), 1)
        self.no("verify", "T-0001", role="reviewer", says=())  # still in stage building here
        said = self.carried("fetch")
        self.assertIn("T-0001 went on on another computer. Its work is here now, in its copy.\n", said)
        self.assertIn("New here, the oldest first:\n  The event log, and where the tickets stand\n", said)
        self.assertTrue((self.copy_of("T-0001") / "Assets" / "Game" / "Cloud.cs").is_file())
        self.assertEqual((self.not_committed(), self.git("stash", "list")), (before, ""))
        self.assertEqual([e["data"].get("to") for e in self.kept("ticket.moved")], ["building", "review", "building"])
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.assertIn("T-0001 is done: The ball is red", self.git("log", "-1", "--format=%s"))
        self.carried("push")
        self.assertEqual(self.carried("push").count("\n"), 1)  # there is nothing more, and that is said in one line

        self.cloud("another")
        self.carried("fetch")
        self.assertEqual(self.git("branch", "--list", "ticket/*"), "")  # it has landed
        self.assertIn("ticket/pong-T-0001", self.there())

    def test_why_a_ticket_waits_is_told(self):
        self.cloud()
        self.commit({"docs/one.md": "x\n"}, "pong: T-0002 is blocked\n\nWhat is it called?\nI suggest: Bob.\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        self.commit({"docs/two.md": "x\n"}, "T-0001 is done: The ball is red\n\nStudio-Ticket: T-0001")
        self.carried("push")
        self.home()
        self.assertEqual(self.carried("fetch"), "New here, the oldest first:\n  pong: T-0002 is blocked\n      What is it called?\n      I suggest: Bob.\n"
                         "  T-0001 is done: The ball is red\nEverything that GitHub has is here.\n")
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")

    def test_what_was_given_up_stays_there(self):
        self.begun()
        self.carried("push")
        self.typed(re.search(r"To throw it away for good:  (git .*)", self.yes("remove", "T-0001", "--force"))[1])
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.assertEqual(self.git("branch", "--list", "ticket/*"), "")

    def test_a_game_with_a_repository_of_its_own(self):
        """It does not go along with the studio, and that is said for as long as GitHub does not have all of it."""
        hub = self.tmp / "own hub"
        self.git("init", "-q", "--bare", "-b", "main", hub)
        write(self.root, {"studio.json": json.dumps({"projects": [
            {"slug": "pong", "path": "games/pong"}, {"slug": "tetris", "path": str(self.own)}, {"slug": "chess", "path": str(self.tmp / "not here")}]})})
        self.git("commit", "-q", "-am", "Three games")
        said = self.carried("push")
        self.assertEqual(said.count("NOTE"), 1, said)
        line = re.search(r"NOTE .* has a repository of its own .*:  python tools/carry\.py (push --project-dir .*)\n", said)[1]
        said = self.stopped(*shlex.split(line), says="README.md says how to get one")
        self.typed(re.search(r"\n  (git -C .* remote add origin) https://github.com/your-name/your-repository\n", said)[1] + " " + hub.as_uri())
        self.carried(*shlex.split(line))
        self.assertNotIn("NOTE", self.carried("push"))
        write(self.own, {"notes.md": "x\n"})
        self.assertIn(line, self.carried("push"))
        (self.own / "notes.md").unlink()
        self.yes("create", "T-0001", game=self.own)
        write(self.copy_of("T-0001", self.own), NEW)
        self.yes("save", "T-0001", "-m", "x", role="builder", game=self.own)
        self.assertIn("what is saved of T-0001 goes along", self.carried("push", "--project-dir", str(self.own)))
        self.assertEqual(self.git("branch", "--format=%(refname:short)", at=hub).split(), ["main", "ticket/tetris-T-0001"])
        self.yes("remove", "T-0001", "--force", game=self.own)
        self.git("branch", "-D", "ticket/tetris-T-0001", at=self.own)
        self.git("reset", "-q", "--hard", at=self.own)


    def test_a_game_outside_the_studio_that_nobody_has_saved_in_git(self):
        game, hub = self.tmp / "loose" / "chess", self.tmp / "own hub"
        self.git("init", "-q", "--bare", "-b", "main", hub)
        write(game, {"game.json": json.dumps({"slug": "chess"})})
        write(self.root, {"studio.json": json.dumps({"projects": [{"slug": "pong", "path": "games/pong"}, {"slug": "chess", "path": str(game)}]})})
        self.git("commit", "-q", "-am", "Two games")
        said = self.carried("push")
        self.assertIn("NOTE chess lies outside the studio and does not go along with it, and nothing of it is saved in git yet. These lines save", said)
        for line in re.findall(r"(?m)^  (git .*)$", said):
            self.typed(line)
        self.git("remote", "add", "origin", hub.as_uri(), at=game)
        self.carried(*shlex.split(re.search(r"(?m)^  python tools/carry\.py (push --project-dir .*)$", said)[1]))
        self.assertNotIn("NOTE", self.carried("push"))


class AnewTests(Carrying):
    def test_a_save_that_git_has_written_anew_on_another_computer(self):
        """The person has put a forgotten file into the last save. In the cloud nobody has that save itself, and nothing is missing."""
        tests = {"SimTests/New.cs": "class NewTest { }\n"}
        for tid in ("T-0001", "T-0002"):
            self.begun(tid, {"Assets/Game/%s.cs" % tid[-1]: "x\n"})
        write(self.copy_of("T-0002"), tests)
        self.yes("save", "T-0002", "-m", "A test", role="qa")
        self.move("T-0002", "review")
        for tid in ("T-0001", "T-0002"):
            write(self.copy_of(tid), {"Assets/Game/Forgotten%s.cs" % tid[-1]: "x\n"})
            self.git("add", "-A", at=self.copy_of(tid))
            self.git("commit", "-q", "--amend", "--no-edit", at=self.copy_of(tid))
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        for tid in ("T-0001", "T-0002"):
            self.yes("create", tid)
        self.assertNotIn("The last save", self.yes("list"))
        time.sleep(1.1)  # git writes down whole seconds
        write(self.copy_of("T-0001"), {"Assets/Game/Cloud.cs": "x\n"})
        self.assertRegex(self.yes("save", "T-0001", "-m", "In the cloud", role="builder"), r"Saved for builder as \w{7}, 1 file:\n  Assets/Game/Cloud.cs\n")
        self.carried("push")
        said = self.no("verify", "T-0002", role="reviewer", says=("BLOCKED [C5]", '"A test": it says that it is by qa, but the event log knows no such save'))
        self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])
        self.assertIn("SimTests/New.cs\n", self.printed(said, "save", role="qa"))
        self.yes("verify", "T-0002", role="reviewer")
        self.home()  # what was written anew here is older than the last save now
        self.git("pull", "-q", "--no-rebase", "origin", "main")
        write(self.copy_of("T-0001"), NEW)
        self.no("save", "T-0001", "-m", "At home", role="builder", says='The last save for this ticket is not in its copy: "In the cloud", by builder')


class BothTests(Carrying):
    """The two computers went on side by side."""

    def test_the_same_lines_in_the_main_version(self):
        self.cloud()
        self.commit({"docs/spec.md": "from the cloud\n"})
        self.begun("T-0002")
        self.carried("push")
        self.home()
        self.commit({"docs/spec.md": "from home\n"})
        mine, before = self.git("rev-parse", "HEAD"), self.there()
        said = self.stopped("fetch", says=("the one here have changed the same lines", "\n  games/pong/docs/spec.md\n"))
        self.assertIn("T-0002 was begun on another computer", said)  # that comes all the same
        self.assertNotIn("Code and tests", said)
        self.assertEqual((self.git("rev-parse", "HEAD"), self.not_committed()), (mine, ""))
        beside = "aside/main-" + mine[:7]
        self.stopped("push", says="lies there beside it until then:\n  %s\n" % beside)
        self.assertEqual(self.there(), {**before, beside: mine})
        self.assertNotIn("beside its place", self.stopped("fetch"))  # a branch here holds it
        self.cloud()
        line = re.search(r"Each line shows one:\n  (git .*)\n", self.carried("fetch"))[1]
        self.assertTrue(line.endswith("log -p HEAD..origin/" + beside), line)
        self.assertIn("+from home\n", self.typed(line))
        self.home()
        self.move("T-0001", "building")  # the log and a stage are nearly always ahead of the last commit, and git would stop at them
        first, then = re.findall(r"(?m)^  (git .*)$", self.stopped("fetch").partition("In the conversation with the person:")[2])
        self.typed(first)
        self.assertEqual(self.not_committed(), "")
        with self.assertRaisesRegex(AssertionError, "Merge conflict in games/pong/docs/spec.md"):  # the line that it gives marks the places
            self.typed(then)
        self.stopped("fetch", says="a git merge was begun in ")
        write(self.game, {"docs/spec.md": "from both\n"})
        self.git("commit", "-q", "-a", "-m", "Both")
        self.carried("push")
        self.assertEqual(self.there()["main"], self.git("rev-parse", "HEAD"))
        self.cloud()
        self.assertTrue(self.carried("fetch").endswith("Everything that GitHub has is here.\n"))  # it has come with main

    def test_the_same_lines_of_code(self):
        for place in (self.cloud, self.home):
            place()
            self.commit({"Assets/Sim/World.cs": "class World { int %s; }\n" % place.__name__})
            if place == self.cloud:
                self.carried("push")
        self.stopped("fetch", says=("\n  games/pong/Assets/Sim/World.cs\n", "Code and tests are no question for them", "python tools/checks.py <game> --godot"))

    def of_qa_on_both(self):
        """qa saves a test at home, and later another one in the cloud, which goes to GitHub."""
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        for place, name in ((self.home, "Home"), (self.cloud, "Cloud")):
            place()
            write(self.copy_of("T-0001"), {"SimTests/%s.cs" % name: "class %s { }\n" % name})
            self.yes("save", "T-0001", "-m", "A test at %s" % name, role="qa")
        self.carried("push")
        self.home()

    def test_a_test_that_is_gone_is_named_though_qa_has_saved_later_on_the_other(self):
        """Whoever saves there is not told of it, for that computer does not know the test."""
        self.of_qa_on_both()
        self.git("reset", "-q", "--hard", "HEAD~1", at=self.copy_of("T-0001"))
        self.carried("fetch")
        self.assertTrue((self.copy_of("T-0001") / "SimTests" / "Cloud.cs").exists())
        self.move("T-0001", "qa")
        self.no("verify", "T-0001", role="qa", says=("this was saved for it, and is not on its branch any more", '"A test at Home"  (qa)\nqa looks'))

    def test_the_others_alone_after_another_ticket_has_landed(self):
        """In between, before anybody has saved what the person has chosen."""
        self.of_qa_on_both()
        said = self.stopped("fetch")
        self.move("T-0001", "qa")
        self.no("verify", "T-0001", says='The last save for this ticket is not in its copy: "A test at Cloud", by qa')  # the person too decides first
        done = self.settled(said, "there")
        self.commit_in_game({"Assets/Game/Landed.cs": "x\n"})
        saved = self.printed(done, "save")
        self.assertIn("what was made on the other computer alone. These files are not as this computer had them, or not there:\n  SimTests/Home.cs\n", saved)
        self.assertNotIn("checkout", saved.split("what was made on")[1], "this would bring back what the person did not want")

    def test_the_others_alone_and_main_has_changed_the_same_lines(self):
        """The builder could solve that, but not take out the test that qa has saved here."""
        view = GAME["Assets/Game/View.cs"]
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/View.cs": view.replace("red = 1", "red = 11")})
        self.yes("save", "T-0001", "-m", "In the cloud", role="builder")
        self.carried("push")
        self.home()
        write(self.copy_of("T-0001"), {"SimTests/Home.cs": "class Home { }\n"})
        self.yes("save", "T-0001", "-m", "A test at home", role="qa")
        self.commit({"Assets/Game/View.cs": view.replace("red = 1", "red = 12")})
        for wanted, who in (("both", ""), ("there", "the person saves, after everything is solved: with that also goes what the builder may not take out.")):
            said = self.settled(self.stopped("push"), wanted)
            self.assertIn("  Assets/Game/View.cs  (builder)\n", said)
            self.assertEqual(re.findall(r"(?m)^.* saves, after .*$", said), [who] if who else [])
            if not who:
                self.printed(said, "update")
        write(self.copy_of("T-0001"), {"Assets/Game/View.cs": view.replace("red = 1", "red = 112")})
        self.printed(said, "save")
        self.assertFalse((self.copy_of("T-0001") / "SimTests" / "Home.cs").exists())

    def test_a_file_on_the_other_computer_and_a_folder_of_its_name_here(self):
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/global.json": "{}\n"})
        self.yes("save", "T-0001", "-m", "In the cloud", role="qa")
        self.carried("push")
        self.home()
        write(self.copy_of("T-0001"), {"Assets/global.json/Home.cs": "class Home { }\n"})
        self.yes("save", "T-0001", "-m", "At home", role="builder")
        said = self.stopped("push")
        for wanted, now in (("there", "main is in the copy of T-0001 now, and nothing else was brought in"), ("both", "the copy of T-0001 was left as it is")):
            self.assertRegex(self.settled(said, wanted, code=1), r"^STOP %s: this is a file in the one version and a folder in the other\. Whoever .*\n"
                                                                 r"  Assets/global\.json\n$" % now)
        (self.copy_of("T-0001") / "Assets" / "global.json").rename(self.copy_of("T-0001") / "Assets" / "Home")
        self.yes("save", "T-0001", "-m", "Another name", role="builder")
        self.printed(self.settled(said, "both"), "save")
        self.assertEqual([(self.copy_of("T-0001") / "Assets" / name).is_file() for name in ("global.json", "Home/Home.cs")], [True, True])

    def test_two_tickets_with_the_same_number(self):
        """docs/layout.md says which one keeps it: one that is begun, for its work lies on the branch with that number."""
        self.assertIn("the one whose `stage` is further than `ready`", (REPO / "docs" / "layout.md").read_text(encoding="utf-8"))
        for place in (self.cloud, self.home):
            place()
            self.commit({"tickets/T-0009.md": TICKET % ("T-0009", "Made in the %s" % place.__name__, "ready", "T-0009")})
            if place == self.cloud:
                self.begun("T-0009")
                self.carried("push")
        merge = re.search(r"(?m)^  (git .* merge origin/main)$", self.stopped("fetch", says=(
            "T-0009 was begun on another computer. Its work is here now", "\n  games/pong/tickets/T-0009.md\n",
            "Two tickets that only have the same number are no question for them")))[1]
        subprocess.run(shlex.split(merge), cwd=self.root, capture_output=True)
        text = (self.game / "tickets/T-0009.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?s)<<<<<<<.*Made in the home.*stage: ready.*=======.*Made in the cloud.*stage: building.*>>>>>>>")
        self.git("checkout", "--theirs", "--", "games/pong/tickets/T-0009.md")
        self.git("commit", "-q", "-am", "The one of the cloud keeps its number")
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")
        self.assertIn('"T-0009 begun"', self.yes("create", "T-0009"))

    def test_what_comes_in_with_a_merge_is_no_new_decision(self):
        """The hook would ask for a commit before anything else, and git's marks still stand in the files."""
        for place in (self.cloud, self.home):
            place()
            factory_common.emit("gate.decided", "Human approved: %s gate" % place.__name__, project="pong", actor="human")
            self.commit({"docs/spec.md": "from %s\n" % place.__name__})
            self.git("commit", "-q", "-m", "decided", "--", "log/events.jsonl")
            if place == self.cloud:
                self.carried("push")
        line = re.findall(r"(?m)^  (git .* merge origin/main)$", self.stopped("fetch"))[0]
        with self.assertRaisesRegex(AssertionError, "Merge conflict in games/pong/docs/spec.md"):
            self.typed(line)
        self.assertEqual({e["summary"] for e in self.kept("gate.decided")}, {"Human approved: cloud gate", "Human approved: home gate"})
        self.assertEqual(studio_view.not_committed(self.events), [])
        factory_common.emit("gate.decided", "Human approved: meanwhile", project="pong", actor="human")
        self.assertEqual([what for *_, what in studio_view.not_committed(self.events)], ["Human approved: meanwhile"])

    def test_the_same_game_in_other_places(self):
        """Each side was checked alone."""
        told = "games/pong was changed here and on another computer, and no check has seen the two together."
        self.cloud()
        self.commit({"Assets/Sim/Cloud.cs": "class Cloud { }\n"})
        self.carried("push")
        self.home()
        self.commit({"docs/spec.md": "from home\n"})  # nothing that a check looks at
        self.assertNotIn(told, self.carried("push"))
        self.cloud()
        self.commit({"SimTests/Cloud.cs": "class Tested { }\n"})
        self.carried("push")
        self.home()
        self.commit({"Assets/Sim/Home.cs": "class Home { }\n"})
        self.assertIn(told + " Before somebody plays it, or a ticket of it goes on:  python tools/checks.py games/pong --godot\n", self.carried("fetch"))
        self.assertNotIn(told, self.carried("fetch"))
        self.carried("push")
        for place in (self.cloud, self.home):  # both bring in the same newer studio
            place()
            if place == self.cloud:
                self.carried("fetch")
            self.commit({"Assets/Sim/Newer.cs": "class Newer { }\n", "docs/spec.md": "from %s\n" % place.__name__} if place == self.cloud else
                        {"Assets/Sim/Newer.cs": "class Newer { }\n"})
            self.assertNotIn(told, self.carried("push"))

    def both_built(self, overnight=False):
        """T-0001 went on on both computers, and what was made in the cloud has its place on GitHub. Returns its commit there. overnight: before
        that T-0002 landed in the cloud, and came into the copy of T-0001 there too, for which qa has written a test."""
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        if overnight:
            self.built("T-0002", {"Assets/Game/Night.cs": "x\n", "Assets/Game/View.cs": GAME["Assets/Game/View.cs"].replace("red = 1", "red = 9")})
            self.yes("land", "T-0002")
            self.yes("update", "T-0001")
            write(self.copy_of("T-0001"), {"SimTests/Cloud.cs": "x\n"})
            self.yes("save", "T-0001", "-m", "Tested in the cloud", role="qa")
        for place in (self.cloud, self.home):
            place()
            write(self.copy_of("T-0001"), {"Assets/Game/%s.cs" % place.__name__: "x\n"})
            self.yes("save", "T-0001", "-m", "Made in " + place.__name__, role="builder")
        self.cloud()
        self.carried("push")
        self.home()
        return self.there()["ticket/pong-T-0001"]

    def test_which_of_the_two_goes_on(self):
        """The person says it, and the line that was printed does it. What has landed overnight stays in the game whatever they want."""
        for overnight in (False, True):
            theirs = self.both_built(overnight)
            said = self.stopped("fetch", says="T-0001 went on here and on another computer, each without the other.")
            self.assertNotIn("hold work that none here has", said)  # that would be the same once more
            shows = [self.typed(line) for line in re.findall(r"(?m)^  (git .* log -p .*T-0001.*)$", said)]
            self.assertEqual([set(re.findall(r"\+\+\+ b/games/pong/(.*)", one)) - {"SimTests/Cloud.cs"} for one in shows],
                             [{"Assets/Game/cloud.cs"}, {"Assets/Game/home.cs"}], "nothing that both have, and nothing that landed")
            before = self.tmp / ("before%d" % overnight)
            for name in (self.root.name, "hub"):
                shutil.copytree(self.tmp / name, before / name)
            for wanted, holds in (("both", {"cloud", "home"}), ("here", {"home"}), ("there", {"cloud"})):
                with self.subTest(wanted, overnight=overnight):
                    for name in (self.root.name, "hub"):
                        remove_tree(self.tmp / name)
                        shutil.copytree(before / name, self.tmp / name)
                    said = self.stopped("fetch")
                    done, copy = self.settled(said, wanted), self.copy_of("T-0001")
                    self.assertIn("and it is not saved yet.", done)
                    holds = holds | ({"Night"} if overnight else set())
                    self.assertEqual({path.stem for path in (copy / "Assets" / "Game").glob("*.cs")} - {"New", "View"}, holds)
                    self.stopped("fetch", says="went on here and on another computer")  # as long as nobody has saved it
                    self.no("update", "T-0001", says="What was made on another computer was brought into the copy of T-0001 and that is not saved yet")
                    saved = self.printed(done, "save")
                    alone = {"here": ("this computer", "the other computer"), "there": ("the other computer", "this computer")}.get(wanted)
                    self.assertIn("what was made on %s alone. These files are not as %s had them, or not there:\n" % alone if alone else
                                  "what was made on both computers and nothing else.", saved)
                    self.assertEqual(set(re.findall(r"(?m)^  ((?:Assets|SimTests)/\S+)$", saved)), {"both": set(), "there": {"Assets/Game/home.cs"}}.get(
                        wanted, {"Assets/Game/cloud.cs"} | ({"SimTests/Cloud.cs"} if overnight else set())))
                    self.assertEqual('what is saved now does not have it:\n' in saved, overnight and wanted == "here", saved)
                    self.assertNotIn("answers for them now", saved, "nobody has left there what the person has chosen")
                    self.assertEqual(self.git("status", "--porcelain", at=copy), "")
                    self.carried("push")
                    self.git("merge-base", "--is-ancestor", theirs, self.there()["ticket/pong-T-0001"], at=self.hub)
                    self.move("T-0001", "qa")
                    self.yes("verify", "T-0001", role="qa")
                    self.yes("land", "T-0001")
                    self.assertEqual({path.stem for path in (self.game / "Assets" / "Game").glob("*.cs")} - {"New", "View"}, holds)
                    self.assertEqual("red = 9" in (self.game / "Assets/Game/View.cs").read_text(encoding="utf-8"), overnight)
                    self.assertEqual((self.game / "SimTests" / "Cloud.cs").exists(), overnight and wanted != "here")
            if not overnight:
                self.doCleanups()
                self.setUp()

    def test_the_main_version_was_newer_here(self):
        """The one of the cloud goes on, and what landed at home before that stays."""
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/cloud.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        self.carried("push")
        self.home()
        self.commit({"Assets/Game/View.cs": GAME["Assets/Game/View.cs"].replace("red = 1", "red = 9"), "docs/spec.md": "from home\n"})
        self.yes("update", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/home.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made at home", role="builder")
        said = self.settled(self.stopped("fetch"), "there")
        self.assertTrue(self.printed(said, "save", role="builder"), "for nothing of the main version has changed")
        copy = self.copy_of("T-0001")
        self.assertEqual({path.stem for path in (copy / "Assets" / "Game").glob("*.cs")}, {"New", "View", "cloud"})
        self.assertIn("red = 9", (copy / "Assets/Game/View.cs").read_text(encoding="utf-8"))
        self.assertEqual((copy / "docs/spec.md").read_text(encoding="utf-8"), "from home\n")

    def test_the_ticket_and_the_main_version_have_the_same_lines(self):
        """What landed overnight changed a line that the ticket has changed at home, or the other way round."""
        red = lambda n: GAME["Assets/Game/View.cs"].replace("red = 1", "red = %d" % n)
        for at_home in (True, False):
            with self.subTest(at_home=at_home):
                self.begun()
                self.carried("push")
                self.cloud()
                self.carried("fetch")
                self.yes("create", "T-0001")
                if at_home:  # the ticket's change is made at home, and that of the main version in the cloud
                    self.commit({"Assets/Game/View.cs": red(9), "Assets/Boot.tscn": "from the cloud\n"})
                    self.yes("update", "T-0001")
                else:
                    write(self.copy_of("T-0001"), {"Assets/Game/View.cs": red(5), "Assets/Boot.tscn": "from the ticket\n"})
                    self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
                self.carried("push")
                self.home()
                if not at_home:
                    self.commit({"Assets/Game/View.cs": red(9), "Assets/Boot.tscn": "from the cloud\n"})
                    self.yes("update", "T-0001")
                write(self.copy_of("T-0001"), {"Assets/Game/View.cs": red(5), "Assets/Boot.tscn": "from the ticket\n"} if at_home else {"Assets/Game/home.cs": "x\n"})
                self.yes("save", "T-0001", "-m", "Made at home", role="builder")
                copy, wanted = self.copy_of("T-0001"), "here" if at_home else "there"
                view, sides = copy / "Assets/Game/View.cs", ("The ticket and main" if at_home else "The other computer and main") + " changed the same lines."
                said = self.stopped("fetch")
                if at_home:
                    first = self.settled(said, wanted, code=1)
                    for text in ("the copy of T-0001 was left as it is: the ticket and main changed the same lines.", "When they are solved and saved, run this again."):
                        self.assertIn(text, first)
                    done = self.printed(first, "update")
                else:
                    done = self.settled(said, wanted)
                for text in (sides, "  Assets/Game/View.cs  (builder)\n", "  Assets/Boot.tscn  (", "Godot writes it. The version of main is taken; make the change of the %s "
                             "again with tools/godot_run.py" % ("ticket" if at_home else "other computer")):
                    self.assertIn(text, done)
                self.assertEqual((copy / "Assets/Boot.tscn").read_text(encoding="utf-8"), "from the cloud\n")
                self.no("save", "T-0001", "-m", "x", says="in these files the marks <<<<<<< and >>>>>>> still stand")
                self.assertRegex(view.read_text(encoding="utf-8"), "(?s)<<<<<<< %s\n.*red = 5;\n=======\n.*red = 9;\n>>>>>>> " % (
                    "HEAD" if at_home else "origin/ticket/pong-T-0001"))
                if not at_home:
                    self.assertIn("is again as it was saved last", self.printed(done, "update"))
                    self.assertEqual(self.git("status", "--porcelain", at=copy), "")
                    self.assertIn("red = 9", view.read_text(encoding="utf-8"))
                    self.settled(said, wanted)
                write(copy, {"Assets/Game/View.cs": red(14)})
                self.printed(done, "save")
                if at_home:
                    self.printed(self.settled(said, wanted), "save")
                self.carried("push")
                self.assertEqual((view.read_text(encoding="utf-8"), (copy / "Assets/Game/home.cs").exists()), (red(14), False))
            self.doCleanups()
            self.setUp()

    def test_the_main_versions_had_gone_apart_too(self):
        """What the conversation has solved once in the main version, nobody has to solve again in a ticket's copy."""
        self.begun()
        self.carried("push")
        for place, n in ((self.cloud, 5), (self.home, 9)):
            place()
            if place == self.cloud:
                self.carried("fetch")
                self.yes("create", "T-0001")
            self.commit({"docs/spec.md": "from %s\n" % place.__name__})
            self.yes("update", "T-0001")
            write(self.copy_of("T-0001"), {"Assets/Game/%s.cs" % place.__name__: "x\n"})
            self.yes("save", "T-0001", "-m", "Made in " + place.__name__, role="builder")
            if place == self.cloud:
                self.carried("push")
        self.stopped("fetch", says="games/pong/docs/spec.md")
        self.git("commit", "-q", "-a", "-m", "The event log")
        with self.assertRaisesRegex(AssertionError, "CONFLICT.*docs/spec.md"):
            self.git("merge", "origin/main")
        write(self.game, {"docs/spec.md": "from both\n"})
        self.git("commit", "-q", "-a", "-m", "Both")
        write(self.copy_of("T-0001"), {"Assets/Game/half.cs": "x\n"})
        said = self.stopped("fetch", says="Save everything in the copy here first")
        self.yes("save", "T-0001", "-m", "The rest")
        done = self.settled(said, "both")
        self.assertNotIn("changed the same lines", done)
        self.printed(done, "save")
        copy = self.copy_of("T-0001")
        self.assertEqual((copy / "docs/spec.md").read_text(encoding="utf-8"), "from both\n")
        self.assertEqual({path.stem for path in (copy / "Assets" / "Game").glob("*.cs")}, {"New", "View", "cloud", "home", "half"})

    def test_what_landed_there_and_could_not_go_to_its_place(self):
        """The cloud's main version lies in aside/main-... then, and its ticket goes on from that. With `here` alone, what had landed there
        would go out of the game when this ticket lands."""
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        self.home()
        self.commit({"docs/spec.md": "home\n"})
        self.carried("push")
        self.cloud()
        self.commit({"docs/spec.md": "cloud\n", "Assets/Game/Night.cs": "x\n"}, "T-0002 landed")
        self.yes("update", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/Cloud.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud")
        self.stopped("push", says="aside/main-")
        self.home()
        write(self.copy_of("T-0001"), {"Assets/Game/Home.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made at home")
        said = self.stopped("fetch")
        tip = self.git("rev-parse", "HEAD", at=self.copy_of("T-0001"))
        for wanted in ("here", "both", "there"):
            stop = self.settled(said, wanted, code=1)
            self.assertIn("goes on from a main version that is not here yet", stop)
        self.assertEqual((self.git("rev-parse", "HEAD", at=self.copy_of("T-0001")), self.git("status", "--porcelain", at=self.copy_of("T-0001"))), (tip, ""))
        with self.assertRaisesRegex(AssertionError, "CONFLICT.*docs/spec.md"):  # the lines as they stand there: the event log first, for git stops at it
            for line in re.findall(r"(?m)^  (git .*)$", stop):
                self.typed(line)
        write(self.game, {"docs/spec.md": "both\n"})
        self.git("commit", "-q", "-am", "Both main versions")
        self.printed(self.settled(said, "here"), "save")
        self.assertEqual({path.name for path in (self.copy_of("T-0001") / "Assets/Game").glob("*.cs")}, {"View.cs", "New.cs", "Night.cs", "Home.cs"})
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001")
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets/Game/Night.cs").exists())

    def test_the_ticket_has_landed_there(self):
        """Then what was made there is in the game, and the only question is what to do with what is here."""
        for wanted, files in (("both", {"Home.cs"}), ("there", set())):
            with self.subTest(wanted):
                self.setUp() if wanted == "there" else None
                self.begun()
                self.carried("push")
                self.cloud()
                self.carried("fetch")
                self.built("T-0001", {"Assets/Game/Cloud.cs": "x\n"})
                self.carried("push")
                self.yes("land", "T-0001")
                self.carried("push")
                self.home()
                write(self.copy_of("T-0001"), {"Assets/Game/Home.cs": "x\n"})
                self.yes("save", "T-0001", "-m", "Made at home")
                said = self.stopped("fetch", says="T-0001 has landed on another computer, so what was made there is in the game. It went on here without that.")
                self.assertNotRegex(said, r"settle .* here\b")
                self.assertIn("Made at home", self.typed(re.search(r"(?m)^  (git .* log -p .*)$", said)[1]))
                self.printed(self.settled(said, wanted), "save")
                self.assertEqual({path.name for path in (self.copy_of("T-0001") / "Assets/Game").glob("*.cs")}, {"View.cs", "New.cs", "Cloud.cs"} | files)
                self.carried("push")

    def test_after_the_reset_that_verify_prints(self):
        """What GitHub has of it was committed by hand, and qa has saved the same in its own name."""
        self.begun()
        copy = self.copy_of("T-0001")
        write(copy, {"SimTests/Ball.cs": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "By hand", at=copy)
        self.carried("push")
        self.move("T-0001", "qa")
        self.typed(re.search(r"git -C \S+ reset --soft \w+", self.no("verify", "T-0001", role="qa"))[0])
        self.yes("save", "T-0001", "-m", "Looked through", role="qa")
        said = self.stopped("push", says="After a `git reset` in its copy, with nobody at work elsewhere, it is the one here.")
        self.printed(self.settled(said, "here"), "save")
        self.carried("push")
        self.yes("verify", "T-0001", role="reviewer")
        write(copy, {"SimTests/Ball.cs": "y\n"})  # what comes after such a merge counts as ever
        self.git("commit", "-q", "-am", "By hand again", at=copy)
        said = self.no("verify", "T-0001", role="qa", says='"By hand again": it counts as the builder\'s')
        self.assertNotIn('"By hand":', said)

    def test_what_was_taken_away_here_after_both_had_brought_main_in(self):
        """They have two newest commits in common then. A ticket that has made a second file out of one, and then deleted the first, looks from one
        of these as if git had left that out. Also when a folder stands in its place now."""
        page = "".join("line %d\n" % n for n in range(12))
        for at, instead in enumerate(({}, {"Assets/levels/one.json": "1\n", "Assets/levels/two.json": "2\n"})):
            with self.subTest(instead):
                self.setUp() if at else None
                self.commit({"Assets/levels": page})
                self.begun(files={"Assets/levels": page.replace("line 6", "the ticket's"), "Assets/bonus": page.replace("line 11", "another")})
                self.carried("push")
                self.commit({"docs/more.md": "x\n"})
                self.carried("push")
                self.cloud()
                self.carried("fetch")
                self.yes("create", "T-0001")
                for place, name in ((self.home, "Home"), (self.cloud, "Cloud")):
                    place()
                    self.yes("update", "T-0001", role="builder")
                    if name == "Home":
                        (self.copy_of("T-0001") / "Assets/levels").unlink()
                        write(self.copy_of("T-0001"), instead)
                    write(self.copy_of("T-0001"), {"Assets/Game/%s.cs" % name: "x\n"})
                    self.yes("save", "T-0001", "-m", name, role="builder")
                self.carried("push")
                self.home()
                self.settled(self.stopped("fetch"), "both")
                self.assertEqual(self.git("status", "--porcelain", at=self.copy_of("T-0001")), "A  games/pong/Assets/Game/Cloud.cs")
                self.assertEqual(len(self.git("merge-base", "--all", "HEAD", "MERGE_HEAD", at=self.copy_of("T-0001")).split()), 2)

    def test_the_main_version_has_come_and_nothing_else(self):
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {".gitignore": "/.godot/\n", "Assets/notes.local": "theirs\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud")
        self.carried("push")
        self.home()
        write(self.copy_of("T-0001"), {"Assets/notes.local": "mine\n", "Assets/Game/Home.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made at home")
        self.commit({"docs/spec.md": "home\n"})
        said = self.settled(self.stopped("fetch"), "both", code=1)
        self.assertIn("STOP main is in the copy of T-0001 now, and nothing else was brought in, for a new file comes where one stands that no save holds:\n"
                      "  Assets/notes.local", said)
        self.assertEqual((self.copy_of("T-0001") / "docs/spec.md").read_text(encoding="utf-8"), "home\n")
        self.assertEqual((self.copy_of("T-0001") / "Assets/notes.local").read_text(encoding="utf-8"), "mine\n")

    def test_in_a_game_with_a_repository_of_its_own(self):
        """There no folder around the game shows a save that something of the main version is missing."""
        hub, other, new = self.tmp / "own hub", self.tmp / "elsewhere" / "tetris", {"Assets/Game/New.cs": "x\n"}
        self.git("init", "-q", "--bare", "-b", "main", hub)
        self.git("remote", "add", "origin", hub.as_uri(), at=self.own)
        self.yes("create", "T-0001", game=self.own)
        write(self.copy_of("T-0001", self.own), new)
        self.yes("save", "T-0001", "-m", "x", role="builder", game=self.own)
        self.carried("push", "--project-dir", str(self.own))
        self.git("clone", "-q", hub.as_uri(), other)
        write(self.copy_of("T-0001", self.own), {"Assets/Game/own.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "x", role="builder", game=self.own)
        self.cloud()
        self.carried("fetch", "--project-dir", str(other))
        write(other, {"Assets/Game/Night.cs": "x\n"})
        self.git("add", "Assets", at=other)
        self.git("commit", "-q", "-m", "What landed in the night", "--", "Assets", at=other)
        self.yes("create", "T-0001", game=other)
        self.yes("update", "T-0001", game=other)
        write(other.parent / self.copy_of("T-0001", self.own).relative_to(self.own.parent), {"Assets/Game/elsewhere.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "x", role="builder", game=other)
        self.carried("push", "--project-dir", str(other))
        self.home()
        for wanted in ("here", "there", "both"):
            said = self.stopped("fetch", "--project-dir", str(self.own), says=("T-0001 went on here and on another computer", "settle --project-dir"))
            done, copy = self.settled(said, wanted), self.copy_of("T-0001", self.own)
            self.assertEqual({path.stem for path in (copy / "Assets/Game").glob("*.cs")} - {"View"}, {"New", "Night"} | {
                "here": {"own"}, "there": {"elsewhere"}, "both": {"own", "elsewhere"}}[wanted])
            if wanted != "both":
                self.printed(done, "update", game=self.own)
        self.printed(done, "save", game=self.own)
        words = shlex.split(re.search(r"(?m)^Then:  python tools/carry\.py (push --project-dir .*)$", done)[1])
        self.assertIn("GitHub has everything", self.carried("push", "--project-dir", str(self.root / words[2])))

    def test_what_has_to_come_before_that(self):
        self.both_built()
        said, copy = self.stopped("fetch"), self.copy_of("T-0001")
        words = ("settle", "--project-dir", str(self.game), "T-0001")
        write(copy, {"Assets/Game/half.cs": "x\n"})
        self.stopped(*words, "both", says=("not everything in the copy of T-0001 is saved", "Assets/Game/half.cs"))
        (copy / "Assets/Game/half.cs").unlink()
        self.stopped(*words, "both", "--with", "aside/pong-T-0001-1234567", says="knows no branch origin/aside/pong-T-0001-1234567 on GitHub")
        self.stopped(*words, "both", "--with", "aside/pong-T-0002-1234567", says="aside/pong-T-0002-1234567 holds no work on it")
        self.stopped("settle", "--project-dir", str(self.game), "T-0002", "both", says="T-0002 has no copy.")
        self.stopped("settle", "--project-dir", str(self.game), "x", "both", says="is not a ticket id")
        self.assertIn("does not carry work between computers", self.stopped(*words, "both", role="qa"))
        self.assertEqual(self.git("status", "--porcelain", at=copy), "")
        after = self.settled(said, "both")
        self.stopped(*words, "both", says="that is not saved yet, so nothing can be brought into it. This was said about it:\n" + after.strip())

    def test_it_is_cut_off(self):
        """All of it is in the copy afterwards or nothing, never the one with what belongs to the other."""
        self.both_built()
        said, copy, real = self.stopped("fetch"), self.copy_of("T-0001"), worktree.git
        self.yes("update", "T-0001")  # a cut-off in this has its own tests

        def dead(*_):
            raise KeyboardInterrupt

        def git(folder, *words, **more):
            if words[:2] == ("read-tree", "-m"):
                if really:
                    real(folder, *words, **more)
                else:
                    write(copy, {"Assets/Game/cloud.cs": ""})
                raise KeyboardInterrupt
            return real(folder, *words, **more)
        for really in (False, True):
            with self.subTest(really=really):
                with mock.patch.multiple(worktree, git=git, _settle=dead), mock.patch.object(carry, "git", git), self.assertRaises(KeyboardInterrupt):
                    self.settled(said, "there")
                self.assertIn("They are in order again: all of them are what they were before.", self.yes("list"))
                self.assertEqual((self.git("status", "--porcelain", at=copy), (copy / "Assets/Game/home.cs").exists()), ("", True))
        self.settled(said, "there")
        self.assertFalse((copy / "Assets/Game/home.cs").exists())

    def test_the_same_ticket(self):
        theirs = self.both_built()
        mine = self.git("rev-parse", "ticket/pong-T-0001")
        self.stopped("fetch", says="T-0001 went on here and on another computer, each without the other.")
        self.stopped("push", says="beside it until then:\n  aside/pong-T-0001-%s\n" % mine[:7])
        there = self.there()
        self.assertEqual((there["ticket/pong-T-0001"], there["aside/pong-T-0001-" + mine[:7]]), (theirs, mine))
        self.assertEqual(there["main"], self.git("rev-parse", "HEAD"))  # the rest has arrived
        self.assertEqual(self.git("rev-parse", "ticket/pong-T-0001"), mine)

    def test_what_no_commit_holds_here(self):
        self.commit({"docs/spec.md": "one\ntwo\nthree\nfour\nfive\nsix\n", "docs/two.md": "x\n"})
        self.carried("push")
        self.cloud()
        write(self.game, {"docs/new.md": "from the cloud\n"})
        self.commit({"docs/spec.md": "ONE\ntwo\nthree\nfour\nfive\nsix\n", "docs/new.md": "from the cloud\n"})
        self.carried("push")
        self.home()
        head = self.git("rev-parse", "HEAD")
        for files, says in (({"docs/spec.md": "eins\ntwo\nthree\nfour\nfive\nsix\n"}, "changed the same lines as somebody here, and no commit holds"),
                            ({"docs/spec.md": "one\ntwo\nthree\nfour\nfive\nsechs\n", "docs/new.md": "from home\n"}, "a new file where one stands")):
            write(self.game, files)
            before = self.not_committed()
            self.stopped("fetch", says=(says, "games/pong/docs/"))
            self.assertEqual((self.git("rev-parse", "HEAD"), self.not_committed(), self.git("stash", "list")), (head, before, ""))
            for name, text in files.items():
                self.assertEqual((self.game / name).read_text(encoding="utf-8"), text)
        (self.game / "docs" / "new.md").unlink()
        self.assertIn("NOTE no commit holds this, so it stays on this computer:\n  games/pong/docs/spec.md\n", self.carried("push"))
        self.assertEqual((self.game / "docs" / "spec.md").read_text(encoding="utf-8"), "ONE\ntwo\nthree\nfour\nfive\nsechs\n")
        self.assertEqual(self.not_committed(), "M games/pong/docs/spec.md")

    def test_a_decision_that_only_the_second_copy_of_the_log_still_has(self):
        factory_common.emit("gate.decided", "Human approved: concept gate", project="pong", actor="human")
        self.git("checkout", "-q", "--", "log/events.jsonl")  # as "discard changes" does in many a program
        self.stopped("push", says="no commit holds it yet:\n  pong: Human approved: concept gate\n")
        self.events.unlink()
        self.stopped("push", says="no commit holds it yet:\n  pong: Human approved: concept gate\n")
        self.git("commit", "-q", "-m", "decided", "--", "log/events.jsonl")
        self.carried("push")
        self.assertIn("concept gate", self.git("show", "main:log/events.jsonl", at=self.hub))

    def test_somebody_pushes_at_the_same_moment(self):
        self.cloud()
        self.commit({"docs/one.md": "x\n"}, "From the cloud")
        self.home()
        self.commit({"docs/two.md": "x\n"}, "From home")
        real, there = carry.git, self.tmp / "cloud"

        def git(folder, *words, **more):
            if words[0] == "push" and "From the cloud" not in self.git("log", "--format=%s", "main", at=self.hub):
                self.git("push", "-q", "origin", "HEAD:main", at=there)
            return real(folder, *words, **more)
        with mock.patch.object(carry, "git", git):
            self.assertIn("  From the cloud\n", self.carried("push"))
        self.assertLessEqual({"From home", "From the cloud"}, set(self.git("log", "--format=%s", "main", at=self.hub).splitlines()))


class OtherBranchTests(Carrying):
    """Work that lies on a branch of its own is named."""

    def test_a_branch_of_a_session_in_the_cloud(self):
        """It has sent its own branch, and not asked this tool."""
        self.cloud()
        self.commit({"docs/night.md": "x\n"})
        self.git("push", "-q", "origin", "HEAD")
        self.home()
        said = self.carried("fetch")
        self.assertIn("NOTE these branches on GitHub hold work that none here has.", said)
        self.assertTrue(said.endswith("Everything else that GitHub has is here.\n"), said)
        self.assertIn("+++ b/games/pong/docs/night.md", self.typed(re.search(r"\n  (git .* log -p HEAD\.\.origin/claude/night)\n", said)[1]))

    def test_a_branch_that_is_here_alone(self):
        self.git("switch", "-q", "-c", "an-idea")
        self.commit({"docs/idea.md": "x\n"})
        self.git("switch", "-q", "main")
        self.assertIn("NOTE these branches have commits that are nowhere else, and they do not go to GitHub:\n  an-idea\n", self.carried("push"))

    def test_a_session_at_home_that_has_a_folder_of_its_own(self):
        """What it tries is not the main version."""
        other, before = self.tmp / "trial", self.there()
        self.git("worktree", "add", "-q", "-b", "worktree-trial", other)
        self.at(other)
        self.commit({"docs/trial.md": "x\n"})
        self.stopped("push", says=("this folder is on worktree-trial", "git merge worktree-trial"))
        self.assertEqual(self.there(), before)
        self.home()
        self.assertIn("nowhere else, and they do not go to GitHub:\n  worktree-trial\n", self.carried("push"))
        self.git("merge", "-q", "worktree-trial")
        self.assertNotIn("worktree-trial", self.carried("push"))

    def test_what_was_saved_after_the_ticket_had_landed_here(self):
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        self.home()
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.cloud()
        write(self.copy_of("T-0001"), {"Assets/Game/Late.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        self.carried("push")
        self.home()
        self.assertRegex(self.carried("fetch"), r"(?s)hold work that none here has.*\n  git .* log -p HEAD\.\.origin/ticket/pong-T-0001\n")

    def test_work_on_a_ticket_that_lies_beside_its_place(self):
        """The cloud had begun when one more save went up from home, so what was made in the night could not go to its place."""
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.home()
        write(self.copy_of("T-0001"), {"Assets/Game/Home.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Before bed", role="builder")
        self.carried("push")
        self.cloud()
        self.yes("create", "T-0001")
        for name in ("One", "Two"):  # two pushes in the night: the second holds the first
            write(self.copy_of("T-0001"), {"Assets/Game/%s.cs" % name: "x\n"})
            self.yes("save", "T-0001", "-m", name, role="builder")
            self.stopped("push", says="lies there beside it until then:\n  aside/pong-T-0001-")
        aside = "origin/aside/pong-T-0001-" + self.git("rev-parse", "ticket/pong-T-0001")[:7]
        self.home()
        self.carried("fetch")
        write(self.copy_of("T-0001"), {"Assets/Game/Home.cs": "y\n"})
        self.no("save", "T-0001", "-m", "x", role="builder", says=("The last save for this ticket is not in its copy", "python tools/carry.py fetch"))
        write(self.copy_of("T-0001"), {"Assets/Game/Home.cs": "x\n"})
        said = self.carried("fetch")
        self.assertIn("NOTE T-0001 went on here and on another computer, each without the other.", said)
        self.assertEqual((said.count("NOTE "), set(re.findall(r"origin/\S+", said.replace("..", " ")))), (1, {aside}))
        self.assertTrue(said.endswith("Everything else that GitHub has is here.\n"), said)
        self.assertTrue(self.printed(self.settled(said, "both"), "save", role="builder").endswith(", what was made on both computers and nothing else.\n"))
        self.assertEqual({path.stem for path in (self.copy_of("T-0001") / "Assets" / "Game").glob("*.cs")}, {"View", "New", "Home", "One", "Two"})
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")
        self.carried("push")

    def test_the_copy_of_a_ticket_that_has_landed_there(self):
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.carried("push")
        self.home()
        write(self.copy_of("T-0001"), {"Assets/Game/Half.cs": "x\n"})
        says = "NOTE T-0001 is in the game now, and its copy is still here%s:  python tools/worktree.py remove --project-dir games/pong T-0001\n"
        self.assertIn(says % ", with something in it that nobody has saved", self.carried("fetch"))
        self.git("add", "-A", at=self.copy_of("T-0001"))
        self.git("commit", "-q", "-m", "By hand", at=self.copy_of("T-0001"))
        self.assertIn(says % ", with something in it that did not land", self.carried("fetch"))
        self.git("reset", "-q", "--hard", "HEAD^", at=self.copy_of("T-0001"))
        said = self.carried("fetch")
        self.assertIn(says % "", said)
        self.printed(said, "remove")
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")

    def test_what_went_on_there_after_it_was_given_up_here(self):
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/Late.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        self.home()
        said = self.yes("remove", "T-0001", "--force")
        self.assertNotIn("T-0001", self.carried("fetch"))  # still what was given up
        self.typed(re.search(r"To throw it away for good:  (git .*)", said)[1])
        self.cloud()
        self.carried("push")
        self.home()
        self.assertIn("T-0001 was begun on another computer. Its work is here now", self.carried("fetch"))
        self.assertIn("Late.cs", self.git("ls-tree", "-r", "--name-only", "ticket/pong-T-0001"))

    def test_work_that_was_given_up_and_taken_up_again(self):
        self.begun()
        self.yes("remove", "T-0001", "--force")
        self.assertIn("has a copy again", self.yes("create", "T-0001"))
        self.carried("push")
        self.cloud()
        self.assertIn("T-0001 was begun on another computer", self.carried("fetch"))

    def test_the_same_with_a_studio_of_before(self):
        """There `create` did not write down whether it went on from work that was there."""
        def as_before():
            for log in (self.events, self.root / ".studio" / "kept.jsonl"):
                text = log.read_text(encoding="utf-8")
                self.assertIn('"goes_on"', text)
                log.write_text(re.sub(r', "goes_on": \w+', "", text), encoding="utf-8")
        self.begun()
        self.yes("remove", "T-0001", "--force")
        self.yes("create", "T-0001")
        as_before()
        self.carried("push")
        self.begun("T-0002")
        self.typed(re.search(r"To throw it away for good:  (git .*)", self.yes("remove", "T-0002", "--force"))[1])
        self.yes("create", "T-0002")
        as_before()
        write(self.copy_of("T-0002"), {"Assets/Game/Anew.cs": "x\n"})
        self.yes("save", "T-0002", "-m", "Begun anew", role="builder")  # what was thrown away is not missing
        self.cloud()
        self.assertIn("T-0001 was begun on another computer", self.carried("fetch"))


class UnsavedTests(Carrying):
    """What no commit holds stays as it is, whatever comes from GitHub and whatever goes wrong meanwhile."""

    def setUp(self):
        super().setUp()
        self.commit({"docs/spec.md": "one\ntwo\nthree\nfour\nfive\nsix\n", "docs/two.md": "x\n", "docs/old.md": "x\n"})
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "class New { int cloud; }\n", "Assets/Game/Cloud.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        (self.game / "docs" / "old.md").unlink()
        self.commit({"docs/spec.md": "ONE\ntwo\nthree\nfour\nfive\nsix\n", "docs/two.md": "from the cloud\n", "docs/new.md": "from the cloud\n"})
        self.git("commit", "-q", "-a", "-m", "docs/old.md is not needed")
        self.carried("push")
        self.home()
        self.move("T-0002", "building")
        write(self.game, {"docs/spec.md": "one\ntwo\nthree\nfour\nfive\nsechs\n", "Assets/Sim/World.cs": "class World { int home; }\n", "docs/odd.md": "from home\n"})

    def here(self):
        """{file: what is in it} in the whole studio but the copies, and what git says of them."""
        files = {path.relative_to(self.root).as_posix(): path.read_bytes() for path in sorted(self.root.rglob("*"))
                 if path.is_file() and not {".git", ".studio", ".worktrees"} & set(path.relative_to(self.root).parts)}
        return files, self.git("status", "--porcelain"), self.git("rev-parse", "HEAD"), self.git("stash", "list")

    def cut_off(self, words, before=lambda: None, really=False):
        """A fetch in which the computer goes off while git does this: nothing behind it happens, and no tidying up either."""
        real, off = worktree.git, []

        def git(folder, *given, **more):
            if off or given[:len(words)] == words:
                if not off:
                    before()
                    if really:
                        real(folder, *given, **more)
                    off.append(words)
                raise KeyboardInterrupt
            return real(folder, *given, **more)
        with mock.patch.object(worktree, "git", git), mock.patch.object(carry, "git", git), self.assertRaises(KeyboardInterrupt):
            self.carry("fetch")
        self.assertTrue(off)

    def test_both_have_changed_the_same_files_and_more(self):
        self.carried("fetch")
        files, status, _, aside = self.here()
        self.assertEqual({name: files.get("games/pong/" + name) for name in ("docs/spec.md", "docs/two.md", "docs/new.md", "docs/odd.md", "docs/old.md", "Assets/Sim/World.cs")}, {
            "docs/spec.md": b"ONE\ntwo\nthree\nfour\nfive\nsechs\n", "docs/two.md": b"from the cloud\n", "docs/new.md": b"from the cloud\n",
            "docs/odd.md": b"from home\n", "docs/old.md": None, "Assets/Sim/World.cs": b"class World { int home; }\n"})
        self.assertEqual((sorted(line.split()[-1] for line in status.splitlines()), aside), (
            ["games/pong/Assets/Sim/World.cs", "games/pong/docs/odd.md", "games/pong/docs/spec.md", "games/pong/tickets/T-0002.md", "log/events.jsonl"], ""))
        self.assertEqual([e["data"].get("to") for e in self.kept("ticket.moved")], ["building", "building"])

    def test_the_computer_goes_off_while_git_writes(self):
        def half():
            write(self.game, {"docs/two.md": "from the", "docs/new.md": "from the cloud\n"})
            (self.game / "docs" / "old.md").unlink()

        def half_of_both():
            write(self.game, {"docs/spec.md": "ONE\ntw"})
        shutil.copytree(self.root, self.tmp / "whole")
        for words, before, really in ((("checkout", "-q", "HEAD"), None, False), (("checkout", "-q", "HEAD"), None, True), (("reset", "-q"), half_of_both, False),
                                      (("reset", "-q"), None, False), (("reset", "-q"), None, True), (("merge", "-q", "--ff-only"), None, False),
                                      (("merge", "-q", "--ff-only"), half, False), (("merge", "-q", "--ff-only"), None, True)):
            with self.subTest(words, half=before, really=really):
                remove_tree(self.root)
                shutil.copytree(self.tmp / "whole", self.root)
                self.cut_off(words, before or (lambda: None), really)
                if before is not half_of_both:  # somebody may read the file now, before a tool of the studio is started again
                    self.assertTrue((self.game / "docs" / "spec.md").read_bytes().endswith(b"\ntwo\nthree\nfour\nfive\nsechs\n"))
                self.assertIn("They are in order again", self.carried("fetch"))
                self.test_both_have_changed_the_same_files_and_more()

    def test_a_file_that_has_another_name_on_one_side(self):
        """git finds out by itself that it is the same file, once a commit holds what is here."""
        for name in ("there", "here"):
            with self.subTest(name):
                old, new, text = "docs/%s.md" % name, "docs/new %s.md" % name, "\n".join(name + str(n) for n in range(30)) + "\n"
                self.home()
                self.git("checkout", "-q", "--", "games/pong/docs", "games/pong/Assets")
                self.carried("fetch")
                self.commit({old: text})
                self.carried("push")
                self.cloud()
                self.carried("fetch")
                for place in ("there", "here"):
                    if place == name:
                        self.git("mv", "games/pong/" + old, "games/pong/" + new)
                    else:
                        write(self.game, {old: text + "more words\n"})
                    if place == "there":
                        self.git("commit", "-q", "-a", "-m", "x")
                        self.carried("push")
                        self.home()
                before = self.here()
                self.stopped("fetch", says=("one of the two moved or replaced it, and no commit holds what is here", "\n  games/pong/%s\n" % old))
                self.assertEqual(self.here(), before)
                self.git("commit", "-q", "-a", "-m", "x")  # as that says
                self.carried("push")
                self.assertEqual((self.game / new).read_text(encoding="utf-8"), text + "more words\n")
                self.assertFalse((self.game / old).exists())

    def test_what_is_ready_for_a_commit_and_is_none_yet(self):
        """git makes no merge of its own as long as there is something in its index."""
        self.commit({"docs/home.md": "x\n"})
        self.git("add", "games/pong/docs/spec.md", "games/pong/docs/odd.md", "games/pong/Assets/Sim/World.cs")
        self.test_both_have_changed_the_same_files_and_more()
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Bring what was done on another computer into main")

    def test_hundreds_of_files_are_half_written(self):
        self.cloud()
        self.commit({"Assets/Pics/%d.txt" % n: "from the cloud\n" for n in range(400)}, "Pictures")
        self.carried("push")
        self.home()
        before = self.here()
        self.cut_off(("merge", "-q", "--ff-only"), lambda: write(self.game, {"Assets/Pics/%d.txt" % n: "from" for n in range(300)}))
        with mock.patch.object(carry, "bring", return_value={}):
            self.assertRegex(self.carried("fetch"), r"NOTE what was half written in .*\n?.* is kept for some weeks:  git -C \. show \w{40}\n")
        self.assertEqual((self.here(), (self.game / "Assets" / "Pics").exists()), (before, False))
        self.assertIn("Pictures", self.carried("fetch"))
        self.assertEqual((self.game / "Assets" / "Pics" / "399.txt").read_bytes(), b"from the cloud\n")
        self.test_both_have_changed_the_same_files_and_more()

    def test_git_refuses_and_the_computer_goes_off_as_all_is_in_order_again(self):
        """What is in order is not taken out of the files once more."""
        before, real, back = self.here(), worktree.git, []

        def git(folder, *given, **more):
            if given[:3] == ("merge", "-q", "--ff-only"):
                given, more = ("merge", "-q", "no-such-commit"), {"fine": None}
            result = real(folder, *given, **more)
            if given[:2] == ("restore", "-q"):
                back.append(given)
                raise KeyboardInterrupt
            return result
        with mock.patch.object(worktree, "git", git), mock.patch.object(carry, "git", git), self.assertRaises(KeyboardInterrupt):
            self.carry("fetch")
        self.assertEqual((len(back), (self.game / "docs" / "spec.md").read_bytes()), (1, b"one\ntwo\nthree\nfour\nfive\nsechs\n"))
        with mock.patch.object(carry, "bring", return_value={}):
            self.assertRegex(self.carried("fetch"), r"^NOTE a command was cut off .* all of them are what they were before\.\n")
        self.assertEqual(self.here(), before)

    def test_an_event_that_is_written_while_git_writes(self):
        """Another conversation is at work in the same folder."""
        shutil.copytree(self.root, self.tmp / "whole")
        for words, after in ((("checkout", "-q", "HEAD"), False), (("checkout", "-q", "HEAD"), True), (("reset", "-q"), True), (("merge", "-q", "--ff-only"), True)):
            with self.subTest(words, after=after):
                remove_tree(self.root)
                shutil.copytree(self.tmp / "whole", self.root)
                real, said = worktree.git, []

                def git(folder, *given, **more):
                    now = given[:len(words)] == words and not said
                    if now and not after:
                        said.append(factory_common.emit("note", "Said meanwhile", project="pong"))
                    result = real(folder, *given, **more)
                    if now and after:
                        said.append(factory_common.emit("note", "Said meanwhile", project="pong"))
                    return result
                with mock.patch.object(worktree, "git", git), mock.patch.object(carry, "git", git):
                    self.assertNotIn("half written", self.carried("fetch"))
                self.assertEqual(len(said), 1)
                self.test_both_have_changed_the_same_files_and_more()
                self.assertEqual([e["summary"] for e in self.kept("note")], ["Said meanwhile"])

    def test_a_file_that_gitignore_names_where_a_new_one_comes(self):
        """git writes over such a file without a word."""
        self.cloud()
        write(self.game, {"docs/own.local": "from the cloud\n"})
        self.git("add", "-f", "games/pong/docs/own.local")
        self.git("commit", "-q", "-m", "It is needed everywhere")
        self.carried("push")
        self.home()
        write(self.game, {"docs/own.local": "from home\n"})
        before = self.here()
        self.assertIn("games/pong/docs/own.local  (.gitignore names it)\n", self.stopped("fetch"))
        self.assertEqual(self.here(), before)

    def test_a_folder_where_the_file_was(self):
        """Also when git's index has another version of the file, which goes together with the one on GitHub."""
        write(self.game, {"docs/spec.md": "one\ntwo\nthree\nfour\nfive\nsechs\n"})
        self.git("add", "games/pong/docs/spec.md")
        for name in ("two", "spec"):
            (self.game / "docs" / (name + ".md")).unlink()
            write(self.game, {"docs/%s.md/one.txt" % name: "from home\n"})
            before = self.here()
            self.stopped("fetch", says="\n  games/pong/docs/%s.md\n" % name)
            self.assertEqual(self.here(), before)
            remove_tree(self.game / "docs" / "two.md")
            write(self.game, {"docs/two.md": "x\n"})

    def test_a_folder_where_a_file_was_that_github_has_not_any_more(self):
        (self.game / "docs" / "old.md").unlink()
        write(self.game, {"docs/old.md/one.txt": "from home\n"})
        before = self.here()
        self.stopped("fetch", says=("one of the two moved or replaced it", "\n  games/pong/docs/old.md\n"))
        self.assertEqual(self.here(), before)
        self.git("add", "games/pong/docs/old.md/one.txt")  # git would take it away without a word now
        before = self.here()
        self.stopped("fetch", says="\n  games/pong/docs/old.md/one.txt\n")
        self.assertEqual(self.here(), before)
        self.commit({"docs/old.md/one.txt": "from home\n"})
        self.carried("fetch")
        self.assertEqual((self.game / "docs" / "old.md" / "one.txt").read_bytes(), b"from home\n")

    def test_a_file_where_a_folder_was_that_github_has_not_any_more(self):
        """git itself refuses that, and would have the person move or remove something."""
        self.git("checkout", "-q", "--", "games/pong/docs", "games/pong/Assets")
        self.carried("fetch")
        self.commit({"docs/pics/a.md": "x\n"})
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.git("rm", "-q", "-r", "games/pong/docs/pics")
        self.git("commit", "-q", "-m", "x")
        self.carried("push")
        self.home()
        remove_tree(self.game / "docs" / "pics")
        write(self.game, {"docs/pics": "from home\n"})
        before = self.here()
        self.stopped("fetch", says=("games/pong/docs/pics", "\nDelete nothing for that: commit what is named here, and run this again."))
        self.assertEqual(self.here(), before)

    def test_a_file_where_a_folder_was(self):
        for more in (False, True):  # with something in the folder here that no commit holds
            with self.subTest(more=more):
                name = "docs/pics %d" % more
                self.git("checkout", "-q", "--", "games/pong/docs", "games/pong/Assets")
                self.carried("fetch")
                self.commit({name + "/a.md": "x\n", name + "/deep/b.md": "x\n"})
                self.carried("push")
                self.cloud()
                self.carried("fetch")
                remove_tree(self.game / name)
                self.git("rm", "-q", "-r", "--cached", "games/pong/" + name)
                self.commit({name: "from the cloud\n"})
                self.carried("push")
                self.home()
                if more:
                    write(self.game, {name + "/deep/c.md": "from home\n"})
                    before = self.here()
                    self.assertIn("\n  games/pong/%s\nCommit it or put it somewhere else" % name, self.stopped("fetch"))
                    self.assertEqual(self.here(), before)
                else:
                    self.carried("fetch")
                    self.assertEqual((self.game / name).read_bytes(), b"from the cloud\n")

    def test_a_folder_where_an_old_file_was(self):
        """GitHub brings something else, and git would have put the file back and the folder away."""
        (self.game / "docs" / "home.md").write_bytes(b"x\n")
        self.git("add", "games/pong/docs/home.md")
        self.git("commit", "-q", "-m", "At home", "--", "games/pong/docs/home.md")
        (self.game / "docs" / "home.md").unlink()
        write(self.game, {"docs/home.md/one.txt": "from home\n"})
        self.carried("fetch")
        self.assertEqual((self.game / "docs" / "home.md" / "one.txt").read_bytes(), b"from home\n")
        self.assertEqual((self.game / "docs" / "two.md").read_bytes(), b"from the cloud\n")

    def test_what_nobody_has_saved_in_a_copy(self):
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/Game/New.cs": "class New { int home; }\n", "Assets/Game/Cloud.cs": "from home\n"})
        tip = self.git("rev-parse", "HEAD", at=copy)
        said = self.stopped("fetch", says="\n  games/pong/Assets/Game/New.cs\n")
        self.assertEqual((self.git("rev-parse", "HEAD", at=copy), (copy / "Assets/Game/New.cs").read_text(encoding="utf-8"),
                          (copy / "Assets/Game/Cloud.cs").read_text(encoding="utf-8"), self.git("stash", "list")),
                         (tip, "class New { int home; }\n", "from home\n", ""))
        self.no("save", "T-0001", "-m", "x", role="builder", says="the conversation with the person brings it, before anything else is saved here")
        self.printed(said, "save")
        done = self.settled(self.stopped("fetch"), "both")  # both have changed the same line, and both have the same new file
        for name, mine, theirs in (("New", "class New { int home; }", "class New { int cloud; }"), ("Cloud", "from home", "x")):
            self.assertIn("  Assets/Game/%s.cs  (builder)\n" % name, done)
            self.assertRegex((copy / "Assets/Game" / (name + ".cs")).read_text(encoding="utf-8"), r"<<<<<<< .*\n%s\n=======\n%s\n>>>>>>> .*\n" % (
                re.escape(mine), re.escape(theirs)))

    def test_what_was_brought_into_a_copy_and_is_not_saved(self):
        """An `update` that ended at the same lines, and an hour of work on them. In the cloud the ticket has gone on meanwhile."""
        self.git("checkout", "-q", "--", "games/pong/Assets/Sim/World.cs")
        self.commit({"Assets/Game/New.cs": "class New { int other; }\n"})
        self.yes("update", "T-0001")
        copy, tip = self.copy_of("T-0001"), self.git("rev-parse", "ticket/pong-T-0001")
        write(copy, {"Assets/Game/New.cs": "class New { int both; }\n"})
        said = self.stopped("fetch", says="something was brought into its copy (`worktree.py update`, `carry.py settle`) and is not saved yet.")
        self.assertEqual((self.git("rev-parse", "HEAD", at=copy), (copy / "Assets/Game/New.cs").read_text(encoding="utf-8")), (tip, "class New { int both; }\n"))
        shutil.copytree(self.root, self.tmp / "whole")
        self.assertIn("Everything as it was until now is kept for some weeks", self.printed(said, "update"))
        self.assertIn("T-0001 went on on another computer. Its work is here now, in its copy.", self.carried("fetch"))
        self.assertTrue((copy / "Assets/Game/Cloud.cs").is_file())
        remove_tree(self.root)
        shutil.copytree(self.tmp / "whole", self.root)
        self.yes("save", "T-0001", "-m", "One text of both", role="builder")
        self.stopped("fetch", says="T-0001 went on here and on another computer, each without the other.")
        self.assertEqual((copy / "Assets/Game/New.cs").read_text(encoding="utf-8"), "class New { int both; }\n")

    def test_a_copy_that_git_does_not_find_any_more(self):
        """The studio's folder was moved, or somebody has deleted the copy."""
        folder, tip = self.copy_of("T-0001").parent.parent, self.git("rev-parse", "ticket/pong-T-0001")
        away = folder.with_name("away")
        folder.rename(away)
        said = self.stopped("fetch", says="T-0001 went on on another computer, and that was not brought here")
        self.assertEqual(self.git("rev-parse", "ticket/pong-T-0001"), tip)
        away.rename(folder)
        self.carried("fetch")
        self.assertIn("worktree repair", said)
        self.assertEqual(self.git("status", "--porcelain", at=folder), "")


class RefusedTests(Carrying):
    def test_what_the_person_decided_goes_first(self):
        factory_common.emit("gate.decided", "Human approved: concept gate (heavy, like a lamp)", project="pong", actor="human")
        before = self.there()
        self.stopped("push", says=("no commit holds it yet:\n  pong: Human approved: concept gate (heavy, like a lamp)\n", "Commit log/events.jsonl together with"))
        self.assertEqual(self.there(), before)
        self.git("commit", "-q", "-a", "-m", "decided")
        self.carried("push")
        self.assertEqual(self.there()["main"], self.git("rev-parse", "HEAD"))

    def test_no_game_goes_to_the_studio_that_everybody_begins_with(self):
        for address in ("https://github.com/solorzao/seedworks-grove", "git@github.com:Solorzao/seedworks-grove.git",
                        "http://local_proxy@127.0.0.1:1234/git/solorzao/seedworks-grove/"):
            self.git("remote", "set-url", "origin", address)
            self.stopped("push", says='"A place of your own"')
        for address in ("https://github.com/somebody/seedworks-grove", "https://github.com/solorzao/seedworks-grove-games"):
            self.assertIsNone(carry.EVERYBODYS.search(address))
        self.git("remote", "set-url", "origin", self.hub.as_uri())
        with mock.patch.object(carry, "EVERYBODYS", re.compile("hub$")):  # who has made a place of their own on the way, and not here
            self.assertRegex(self.carried("fetch"), "is here[.]\nNOTE .*\"A place of your own\"[.]\n$")

    def test_only_the_conversation_with_the_person_carries(self):
        for role in ("builder", "qa", "tech-lead", "system"):
            for name in ("fetch", "push"):
                self.assertIn("BLOCKED [C12] ", self.stopped(name, role=role, says="role '%s' does not carry work" % role))
        self.assertEqual({(e["type"], e["control"], e["data"]["command"]) for e in self.trace()}, {
            ("control.blocked", "C12", "carry.py fetch"), ("control.blocked", "C12", "carry.py push")})

    def test_github_refuses_a_part(self):
        """Then it takes nothing of the same push: a file that is too large, or a password, would keep the tickets back too."""
        hook = self.hub / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nwhile read old new name; do case $name in refs/heads/main)\n"
                        "echo 'error: File big.bin is 123.00 MB; this exceeds the limit' >&2; exit 1;; esac; done\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        before = self.there()
        self.begun()
        self.stopped("push", says=("GitHub has not taken this, but the rest. Nothing of it is lost here.\n  main\nIt says:\n",
                                   "  error: File big.bin is 123.00 MB; this exceeds the limit\n"))
        self.assertEqual(self.there(), {**before, "ticket/pong-T-0001": self.git("rev-parse", "ticket/pong-T-0001")})

    def test_without_a_place_on_github(self):
        self.git("remote", "set-url", "origin", (self.tmp / "not there").as_uri())
        for name in ("fetch", "push"):  # push has committed the event log here before it asks
            self.stopped(name, says="GitHub could not be asked, so nothing came from there, and nothing went there.")
        self.git("remote", "remove", "origin")
        for name in ("fetch", "push"):
            self.stopped(name, says="README.md says how to get one")

    def test_github_wants_to_know_who_asks(self):
        """git may not ask for it here, for an agent's command would wait for ever. So the person is told how to log in."""
        class Asks(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="GitHub"')
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *words):
                pass
        # the library's own way asks the network for this computer's name, and a Mac waits half a minute for it
        with mock.patch.object(http.server.HTTPServer, "server_bind", socketserver.TCPServer.server_bind):
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Asks)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.git("remote", "set-url", "origin", "http://127.0.0.1:%d/games.git" % server.server_address[1])
        with mock.patch.dict(os.environ, no_proxy="127.0.0.1", NO_PROXY="127.0.0.1"):
            for name in ("GIT_ASKPASS", "SSH_ASKPASS"):  # such a program would ask in a window
                os.environ.pop(name, None)
            self.stopped("push", says=("GitHub could not be asked", "could not read Username", "The person logs in once", "  gh auth login\n"))
            os.environ["CLAUDE_CODE_REMOTE"] = "true"  # nobody logs in there: Claude's own way to GitHub does it
            self.assertNotIn("gh auth", self.stopped("push", says="could not read Username"))

    def test_a_new_repository(self):
        hub = self.tmp / "new hub"
        self.git("init", "-q", "--bare", "-b", "main", hub)
        self.git("remote", "set-url", "origin", hub.as_uri())
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")
        self.carried("push")
        self.assertEqual(self.git("rev-parse", "main", at=hub), self.git("rev-parse", "HEAD"))
        begun = self.tmp / "begun with a README"
        self.git("init", "-q", "-b", "main", begun)
        write(begun, {"README.md": "x\n"})
        self.git("add", "-A", at=begun)
        self.git("commit", "-q", "-m", "first", at=begun)
        self.git("remote", "set-url", "origin", begun.as_uri())
        self.stopped("push", says="It has to be empty in the beginning.")


class SketchTests(Carrying):
    """The sketch of a game never lands, and can be played only in its copy."""
    PNG, END = b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82"

    def setUp(self):
        super().setUp()
        write(self.root / "templates" / "sketch", {"AWAY.txt": "Assets/Game/View.cs\n", "Assets/Game/Kit.cs": "class Kit { }\n"})
        self.commit({"tickets/T-0003.md": (TICKET % ("T-0003", "A first sketch to play", "ready", "T-0003")).replace("kind: code", "kind: sketch")})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "What a sketch begins with")
        self.git("push", "-q", "origin", "HEAD:main")

    def film(self, word):
        held = b"\r\0\xff\n" * 4 + word
        return godot_run.as_film(b"RIFF\0\0\0\0WEBPVP8 " + len(held).to_bytes(4, "little") + held + b"\0" * (len(held) % 2), 42)

    def looks(self, at, word=b"one"):
        """Its picture and film, as they were made at this time of a game that is a little older: else it is not done (tools/ticket.py)."""
        for file in (self.copy_of("T-0003") / "Assets").rglob("*.*"):
            os.utime(file, (at - 1, at - 1))
        folder = self.copy_of("T-0003") / ".studio"
        folder.mkdir(exist_ok=True)
        for name, now in (("look.png", word), ("looks.png", word * 3), ("film.webp", None)):
            (folder / name).write_bytes(self.PNG + now + self.END if now else self.film(word))
            os.utime(folder / name, (at, at))

    def sketched(self, stage="done", at=1_700_000_000):
        self.yes("create", "T-0003")
        self.move("T-0003", "building")
        write(self.copy_of("T-0003"), {"Assets/Game/Bee.cs": "class Bee { }\n"})
        self.yes("save", "T-0003", "-m", "A bee", role="builder")
        if stage != "building":
            self.looks(at)
            self.move("T-0003", "review")
        if stage == "done":
            self.move("T-0003", "done")

    def its_look(self):
        return (self.copy_of("T-0003") / ".studio" / "look.png").read_bytes().removeprefix(self.PNG).removesuffix(self.END)

    def test_what_was_made_on_one_computer_can_be_played_on_the_other(self):
        self.sketched()
        made = studio_view._sketch(self.game, [])
        self.carried("push")
        self.git("-c", "core.autocrlf=true", "clone", "-q", "-c", "core.autocrlf=true", "--depth", "1", self.hub.as_uri(), self.tmp / "a cloud", at=self.tmp)
        self.cloud("a cloud")
        said = self.carried("fetch")
        self.assertIn("T-0003 is the sketch of pong. Its copy is here now: games/.worktrees/pong-T-0003/games/pong\n", said)
        self.assertNotIn("NOTE", said)
        self.assertEqual((sketch.of(self.game)["copy"], studio_view._sketch(self.game, [])), (self.copy_of("T-0003"), made))
        self.assertEqual((made["at"][:10], made["film"]["moments"]), ("2023-11-14", 42))
        copy = self.copy_of("T-0003")
        self.assertEqual((copy / ".studio" / "film.webp").read_bytes(), self.film(b"one"))
        self.assertTrue((copy / "Assets/Game/Bee.cs").is_file() and not (copy / "Assets/Game/View.cs").exists())
        self.assertEqual((self.git("status", "--porcelain", at=copy), self.not_committed()), ("", ""))
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")
        before = self.there()
        self.assertEqual((self.carried("push").count("\n"), self.there()), (1, before))  # the same pictures do not go twice
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", "origin/look/pong-T-0003").split(), ["film.webp", "look.png", "looks.png"])
        self.assertNotIn(".png", self.git("ls-tree", "-r", "--name-only", "HEAD", "--", "games/pong/.studio"))

    def test_the_newer_pictures_go_on_and_older_ones_never_take_their_place(self):
        self.sketched()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.looks(1_700_000_100, b"two")
        (self.copy_of("T-0003") / ".studio" / "film.webp").unlink()  # the film of one that went on is made later than its picture, or never
        self.carried("push")
        self.home()
        self.looks(1_700_000_050, b"older")
        self.carried("push")
        self.carried("fetch")
        self.assertEqual((self.its_look(), studio_view._sketch(self.game, [])["film"]), (b"two", None))
        self.looks(1_700_000_200, b"three")
        self.carried("fetch")
        self.assertEqual(self.its_look(), b"three")
        self.cloud()
        self.carried("fetch")
        self.assertEqual(self.its_look(), b"two")
        self.home()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.assertEqual(self.its_look(), b"three")

    def test_one_that_is_still_being_made_is_taken_up_where_it_stood(self):
        self.sketched("building")
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.assertFalse(self.copy_of("T-0003").exists())
        with contextlib.redirect_stdout(io.StringIO()) as said:
            sketch.show(self.game)
        self.printed(said.getvalue(), "create")
        self.assertTrue((self.copy_of("T-0003") / "Assets/Game/Bee.cs").is_file())
        self.looks(1_700_000_000)
        self.move("T-0003", "review")
        self.carried("push")
        self.cloud("another")  # somebody has to look at it there, and then it is done
        self.carried("fetch")
        self.assertEqual((sketch.making(self.game)["stage"], self.its_look()), ("review", b"one"))
        with contextlib.redirect_stderr(io.StringIO()) as said:  # git has written its files just now, so nobody knows whether the picture shows them
            self.assertEqual(1, ticket.move_ticket(self.game, "T-0003", "done"))
        for piece in ("its copy is newer than its picture", "dotnet build", "sketch.py try"):
            self.assertIn(piece, said.getvalue())
        self.looks(1_700_000_200)
        self.move("T-0003", "done")
        self.assertEqual(sketch.of(self.game)["ticket"], "T-0003")

    def test_a_copy_that_was_taken_away_stays_gone_and_the_other_computer_is_told(self):
        self.sketched()
        self.carried("push")
        self.yes("remove", "T-0003")
        self.cloud()  # which does not know of it yet
        self.carried("fetch")
        self.assertIsNotNone(sketch.of(self.game))
        self.move("T-0001", "building")
        self.carried("push")
        self.home()
        for what in ("fetch", "push", "fetch"):
            self.assertNotIn("sketch", self.carried(what))
            self.assertIsNone(sketch.of(self.game))
        self.cloud()
        said = self.carried("fetch")
        self.assertIn("NOTE the sketch T-0003 has done its work, and its copy was taken away on another computer.", said)
        self.printed(said, "remove")
        self.assertEqual((self.carried("fetch"), sketch.of(self.game)), ("Everything that GitHub has is here.\n", None))
        self.cloud("another")
        self.assertNotIn("sketch", self.carried("fetch"))
        self.assertIsNone(sketch.of(self.game))

    def test_the_making_of_its_copy_was_cut_off(self):
        self.sketched()
        self.carried("push")
        self.cloud()
        with mock.patch.object(worktree, "_make", side_effect=worktree.Stop("the disk is full")):
            self.stopped("fetch", says=("not everything has come:\n", "The sketch T-0003 of pong could not be laid out here: the disk is full"))
        self.carried("fetch")
        place = worktree.find_place(self.game)
        worktree.being_made(place, worktree.copy_for(place, "T-0003")).write_bytes(b"")
        write(self.copy_of("T-0003"), {"half.cs": "x\n"})  # somebody took it for a whole one
        said = self.carried("fetch")
        self.assertEqual(((self.copy_of("T-0003") / "half.cs").exists(), self.its_look()), (False, b"one"))
        kept = re.search(r"What was written in it is kept for some weeks:  git -C \S+ show (\w+)", said)[1]
        self.assertEqual(self.git("show", kept + ":games/pong/half.cs"), "x")

    def test_a_session_that_has_a_folder_of_its_own_takes_it_from_nobody(self):
        """git allows one copy of it on a computer, and such a folder goes away with its session."""
        self.sketched()
        self.carried("push")
        main, other, second = self.root, self.tmp / "trial", self.tmp / "second"
        self.git("worktree", "add", "-q", "-b", "worktree-trial", other)
        self.at(other)
        self.assertIn("NOTE the sketch T-0003 of pong is on this computer already, in another folder of the studio: ", self.carried("fetch"))
        self.git("clone", "-q", self.hub.as_uri(), second)
        self.at(second)
        self.git("worktree", "add", "-q", "-b", "worktree-second", self.tmp / "its own")
        self.at(self.tmp / "its own")
        self.assertIn("NOTE the sketch T-0003 of pong can be played in the studio's own folder", self.carried("fetch"))
        self.assertFalse(self.copy_of("T-0003").exists())
        self.at(second)
        self.carried("fetch")
        self.assertIsNotNone(sketch.of(self.game))
        self.at(main)
        self.assertIsNotNone(sketch.of(self.game))

    def test_pictures_that_cannot_be_read_hold_up_no_work(self):
        self.sketched()
        self.begun()
        real = carry.git

        def git(folder, *words, **more):
            if words[0] == "hash-object":
                raise carry.Stop("a program has it open")
            return real(folder, *words, **more)
        with mock.patch.object(carry, "git", git):
            self.assertIn("NOTE the pictures of the sketch T-0003 stay on this computer: a program has it open", self.carried("push"))
        self.assertEqual(sorted(self.there()), ["main", "ticket/pong-T-0001", "ticket/pong-T-0003"])
        self.carried("push")
        self.assertIn("look/pong-T-0003", self.there())

    def test_a_branch_of_somebody_who_names_it_look_is_told_as_any_other(self):
        self.cloud()
        self.git("switch", "-q", "-c", "look/new-colours")
        self.commit({"docs/colours.md": "blue\n"})
        self.git("push", "-q", "origin", "look/new-colours")
        self.home()
        self.assertIn("origin/look/new-colours", self.carried("fetch"))

    def test_while_both_differ_each_keeps_the_pictures_of_its_own(self):
        self.sketched()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        for place, at in ((self.cloud, 1_700_000_500), (self.home, 1_700_000_400)):
            place()
            write(self.copy_of("T-0003"), {"Assets/Game/%s.cs" % place.__name__.title(): "x\n"})
            self.yes("save", "T-0003", "-m", "Made at %s" % place.__name__)
            self.looks(at, place.__name__.encode())
            if place == self.cloud:
                self.carried("push")
        before = self.there()["look/pong-T-0003"]
        self.stopped("fetch")
        self.assertEqual(self.its_look(), b"home")
        self.looks(1_700_000_600, b"home")
        self.stopped("push")
        self.assertEqual(self.there()["look/pong-T-0003"], before)
        self.cloud()
        self.carried("fetch")
        self.assertEqual(self.its_look(), b"cloud")

    def test_both_computers_have_changed_it(self):
        """Nothing is lost, and the game itself does not come into the sketch: what the sketch took away would be in the way."""
        for wanted, left in (("both", {"Home.cs", "Cloud.cs"}), ("here", {"Home.cs"}), ("there", {"Cloud.cs"})):
            with self.subTest(wanted):
                if wanted == "both":
                    self.sketched()
                    self.carried("push")
                    self.cloud()
                    self.carried("fetch")
                for place in (self.cloud, self.home):
                    place()
                    write(self.copy_of("T-0003"), {"Assets/Game/%s.cs" % place.__name__.title(): "%s\n" % wanted})
                    self.yes("save", "T-0003", "-m", "Made at %s" % place.__name__)
                    if place == self.cloud:
                        self.commit({"Assets/Game/View.cs": "class View { }  // %s\n" % wanted, "Assets/Game/Kit.cs": "of the game\n"})
                        self.carried("push")
                tip = self.git("rev-parse", "HEAD", at=self.copy_of("T-0003"))
                said = self.stopped("fetch", says="T-0003 went on here and on another computer, each without the other")
                self.assertEqual(self.git("rev-parse", "HEAD", at=self.copy_of("T-0003")), tip)
                self.printed(self.settled(said, wanted), "save")
                self.carried("push")
                here = {path.name: path.read_text(encoding="utf-8") for path in (self.copy_of("T-0003") / "Assets" / "Game").glob("*.cs")}
                self.assertEqual(({name for name in ("Home.cs", "Cloud.cs") if here.get(name) == wanted + "\n"}, "View.cs" in here, here["Kit.cs"]),
                                 (left, False, "class Kit { }\n"))
                self.cloud()
                self.carried("fetch")
                self.assertEqual(self.git("rev-parse", "HEAD", at=self.copy_of("T-0003")), self.there()["ticket/pong-T-0003"])


class LeftTests(Carrying):
    def test_in_the_cloud_nothing_goes_away_unseen(self):
        """That computer is thrown away. What lies aside goes to GitHub too, and what cannot go is named."""
        self.cloud()
        self.begun()
        write(self.copy_of("T-0001"), {"Assets/Game/Half.cs": "x\n"})
        write(self.game, {"SimTests/Odd.cs": "who wrote this?\n"})
        self.git("stash", "push", "-q", "-u", "--", "games/pong/SimTests/Odd.cs")
        kept = self.git("rev-parse", "refs/stash")
        self.assertIn("so it stays on this computer and is lost with it:\n  games/pong/Assets/Game/Half.cs  (in the copy of T-0001)\n", self.carried("push"))
        self.assertEqual(self.there()["aside/stash-" + kept[:7]], kept)
        self.assertIn("SimTests/Odd.cs", self.git("show", "--name-only", "--format=", kept + "^3", at=self.hub))
        self.home()
        said = self.carried("fetch")
        self.assertIn("SimTests/Odd.cs", self.typed(re.search(r"Each line shows one:\n  (git .*origin/aside/stash-\w+)\n", said)[1]))
        self.typed(re.search(r"goes away for good with:  (git .*)", said)[1])
        self.assertEqual(self.carried("fetch"), "Everything that GitHub has is here.\n")
        self.assertNotIn("aside/stash-" + kept[:7], self.there())

    def test_another_change_of_a_ticket_is_not_committed_by_the_way(self):
        self.move("T-0001", "building")
        self.move("T-0002", "building")
        self.change(self.game, "tickets/T-0002.md", "The paddle is bigger", "The paddle is smaller")
        self.assertIn("stays on this computer:\n  games/pong/tickets/T-0002.md\n", self.carried("push"))
        self.assertEqual(self.git("show", "--name-only", "--format=%s", "HEAD").split("\n"),
                         ["The event log, and where the tickets stand", "", "games/pong/tickets/T-0001.md", "log/events.jsonl"])


if __name__ == "__main__":
    unittest.main()
