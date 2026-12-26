"""Tests of tools/carry.py (C12): work goes from one computer to GitHub and on to the next, with git as it is. `home` and `cloud` are
two clones of a bare repository that stands for the person's own on GitHub.
"""
import contextlib
import io
import os
import re
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "tools"), str(Path(__file__).resolve().parent)]
import carry  # noqa: E402
import factory_common  # noqa: E402
import studio_view  # noqa: E402
import worktree  # noqa: E402
from test_a_worktree import Repos, remove_tree, write  # noqa: E402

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


class ThereAndBackTests(Carrying):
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
        hub = self.tmp / "own hub"
        self.git("init", "-q", "--bare", "-b", "main", hub)
        self.git("remote", "add", "origin", hub.as_uri(), at=self.own)
        self.yes("create", "T-0001", game=self.own)
        write(self.copy_of("T-0001", self.own), NEW)
        self.yes("save", "T-0001", "-m", "x", role="builder", game=self.own)
        self.assertIn("what is saved of T-0001 goes along", self.carried("push", "--project-dir", str(self.own)))
        self.assertEqual(self.git("branch", "--format=%(refname:short)", at=hub).split(), ["main", "ticket/tetris-T-0001"])
        self.yes("remove", "T-0001", "--force", game=self.own)
        self.git("branch", "-D", "ticket/tetris-T-0001", at=self.own)
        self.git("reset", "-q", "--hard", at=self.own)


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

    def test_two_tickets_with_the_same_number(self):
        for place in (self.cloud, self.home):
            place()
            self.commit({"tickets/T-0009.md": "Made in %s\n" % place.__name__})
            if place == self.cloud:
                self.carried("push")
        self.stopped("fetch", says=("\n  games/pong/tickets/T-0009.md\n", "Two tickets that only have the same number are no question for them"))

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

    def both_built(self):
        """T-0001 went on on both computers, and what was made in the cloud has its place on GitHub. Returns its commit there."""
        self.begun()
        self.carried("push")
        self.cloud()
        self.carried("fetch")
        self.yes("create", "T-0001")
        for place in (self.cloud, self.home):
            place()
            write(self.copy_of("T-0001"), {"Assets/Game/%s.cs" % place.__name__: "x\n"})
            self.yes("save", "T-0001", "-m", "Made in " + place.__name__, role="builder")
        self.cloud()
        self.carried("push")
        self.home()
        return self.there()["ticket/pong-T-0001"]

    def test_which_of_the_two_goes_on(self):
        """The person says it, and the lines that were printed do it."""
        theirs = self.both_built()
        said = self.stopped("fetch", says="T-0001 went on here and on another computer, each without the other.")
        self.assertNotIn("hold work that none here has", said)  # that would be the same once more
        shows, *ways = [re.findall(r"(?m)^  (git .*)$", part) for part in re.split("for (?:both of them|the one here alone|the other's alone):", said)]
        self.assertIn("+++ b/games/pong/Assets/Game/cloud.cs", self.typed(shows[0]))
        self.assertIn("+++ b/games/pong/Assets/Game/home.cs", self.typed(shows[1]))
        self.assertNotIn("New.cs", self.typed(shows[0]) + self.typed(shows[1]))  # that is in both
        for name in (self.root.name, "hub"):
            shutil.copytree(self.tmp / name, self.tmp / "before" / name)
        for lines, holds in zip(ways, ({"cloud.cs", "home.cs"}, {"home.cs"}, {"cloud.cs"}), strict=True):
            with self.subTest(holds):
                for name in (self.root.name, "hub"):
                    remove_tree(self.tmp / name)
                    shutil.copytree(self.tmp / "before" / name, self.tmp / name)
                for line in lines:
                    self.typed(line)
                self.printed(said, "save")
                self.assertEqual({path.name for path in (self.copy_of("T-0001") / "Assets" / "Game").glob("*.cs")} - {"New.cs", "View.cs"}, holds)
                self.assertEqual(self.git("status", "--porcelain", at=self.copy_of("T-0001")), "")
                self.carried("push")
                self.git("merge-base", "--is-ancestor", theirs, self.there()["ticket/pong-T-0001"], at=self.hub)
                self.move("T-0001", "qa")
                self.yes("verify", "T-0001", role="qa")
                self.yes("land", "T-0001")
                self.assertEqual({path.name for path in (self.game / "Assets" / "Game").glob("*.cs")} - {"New.cs", "View.cs"}, holds)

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
        self.typed(re.search(r"for both of them:\n  (git .*)", said)[1])
        self.assertTrue(self.printed(said, "save", role="builder").endswith(", what was made on both computers and nothing else.\n"))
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
        (self.copy_of("T-0001") / "Assets/Game/Half.cs").unlink()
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
        shutil.copytree(self.root, self.tmp / "whole")
        for words, before, really in ((("checkout", "-q", "HEAD"), lambda: None, False), (("checkout", "-q", "HEAD"), lambda: None, True),
                                      (("merge", "-q", "--ff"), lambda: None, False), (("merge", "-q", "--ff"), half, False),
                                      (("merge", "-q", "--ff"), lambda: None, True), (("restore", "-q"), lambda: None, False), (("restore", "-q"), lambda: None, True)):
            with self.subTest(words, half=before is half, really=really):
                remove_tree(self.root)
                shutil.copytree(self.tmp / "whole", self.root)
                self.cut_off(words, before, really)
                self.assertIn("They are in order again", self.carried("fetch"))
                self.test_both_have_changed_the_same_files_and_more()

    def test_hundreds_of_files_are_half_written(self):
        self.cloud()
        self.commit({"Assets/Pics/%d.txt" % n: "from the cloud\n" for n in range(400)}, "Pictures")
        self.carried("push")
        self.home()
        before = self.here()
        self.cut_off(("merge", "-q", "--ff"), lambda: write(self.game, {"Assets/Pics/%d.txt" % n: "from" for n in range(300)}))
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
            if given[:3] == ("merge", "-q", "--ff"):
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
        for words, after in ((("checkout", "-q", "HEAD"), False), (("checkout", "-q", "HEAD"), True), (("merge", "-q", "--ff"), True), (("restore", "-q"), True)):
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
        (self.game / "docs" / "two.md").unlink()
        write(self.game, {"docs/two.md/one.txt": "from home\n"})
        before = self.here()
        self.stopped("fetch", says="games/pong/docs/two.md")
        self.assertEqual(self.here(), before)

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
        aside, back = re.findall(r"(?m)^  (git -C .* stash .*)$", said)
        self.typed(aside)
        self.carried("fetch")
        self.assertEqual((copy / "Assets/Game/Cloud.cs").read_text(encoding="utf-8"), "x\n")
        with self.assertRaisesRegex(AssertionError, "CONFLICT"):  # both have changed the same line, and now the file says so
            self.typed(back)
        self.assertIn("int home;", (copy / "Assets/Game/New.cs").read_text(encoding="utf-8"))

    def test_what_was_brought_into_a_copy_and_is_not_saved(self):
        """An `update` that ended at the same lines, and an hour of work on them. In the cloud the ticket has gone on meanwhile."""
        self.git("checkout", "-q", "--", "games/pong/Assets/Sim/World.cs")
        self.commit({"Assets/Game/New.cs": "class New { int other; }\n"})
        self.yes("update", "T-0001")
        copy, tip = self.copy_of("T-0001"), self.git("rev-parse", "ticket/pong-T-0001")
        write(copy, {"Assets/Game/New.cs": "class New { int both; }\n"})
        said = self.stopped("fetch", says="something was brought into its copy (`worktree.py update`) and is not saved yet.")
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
        for name in ("fetch", "push"):
            self.stopped(name, says="GitHub could not be asked")
        self.git("remote", "remove", "origin")
        for name in ("fetch", "push"):
            self.stopped(name, says="README.md says how to get one")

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
