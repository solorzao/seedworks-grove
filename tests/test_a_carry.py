"""Tests of tools/carry.py (C12): work goes from one computer to GitHub and on to the next, with git as it is. `home` and `cloud` are
two clones of a bare repository that stands for the person's own on GitHub.
"""
import contextlib
import io
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "tools"), str(Path(__file__).resolve().parent)]
import carry  # noqa: E402
import factory_common  # noqa: E402
from test_a_worktree import Repos, write  # noqa: E402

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
        self.assertEqual((self.git("rev-parse", "HEAD"), self.not_committed()), (mine, ""))
        beside = "aside/main-" + mine[:7]
        self.stopped("push", says="lies there beside it until then:\n  %s\n" % beside)
        self.assertEqual(self.there(), {**before, beside: mine})
        self.assertNotIn("beside its place", self.stopped("fetch"))  # a branch here holds it
        self.cloud()
        line = re.search(r"NOTE this lies on GitHub beside its place, .*\n  (git .*)\n", self.carried("fetch"))[1]
        self.assertTrue(line.endswith("log -p HEAD..origin/" + beside), line)
        self.assertIn("+from home\n", self.typed(line))
        self.home()
        with self.assertRaisesRegex(AssertionError, "Merge conflict in games/pong/docs/spec.md"):  # the line that it gives marks the places
            self.typed(re.search(r"In the conversation with the person:  (git .*)", said)[1])
        self.stopped("fetch", says="a git merge was begun in ")
        write(self.game, {"docs/spec.md": "from both\n"})
        self.git("commit", "-q", "-a", "-m", "Both")
        self.carried("push")
        self.assertEqual(self.there()["main"], self.git("rev-parse", "HEAD"))
        self.cloud()
        self.assertNotIn("beside its place", self.carried("fetch"))  # it has come with main

    def test_the_same_ticket(self):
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
        theirs = self.there()["ticket/pong-T-0001"]
        self.home()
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
                            ({"docs/spec.md": "one\ntwo\nthree\nfour\nfive\nsechs\n", "docs/new.md": "from home\n"}, "untracked")):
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
