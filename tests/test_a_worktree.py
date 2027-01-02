"""Tests for tools/worktree.py: one ticket, one copy, one way back into the game (C12, and at the landing C3, C5, C24, C7-C9).

Every test works in real git repositories of its own, in a folder whose name has a blank and an umlaut: a studio with two
games in one repository, and beside it a game with a repository of its own. The checks are a stand-in, but for the last test.
"""
import contextlib
import io
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from studio_case import GODOT, REPO, Base, remove_tree

import carry
import factory_common as fc
import experiment_schema
import godot_run
import mixture
import records
import tests_first
import ticket
import worktree

TICKET = """---
id: %s
title: %s
stage: %s
kind: code
---

# %s

## Acceptance criteria
- [ ] it does what the title says

## Out of scope
- the rest

## Evidence
<!-- Filled at handoff: checks.py output, test names, replay hashes. -->
"""
GAME = {
    "Assets/Sim/World.cs": "class World\n{\n    int one = 1;\n    int two = 2;\n    int three = 3;\n}\n",
    "Assets/Game/View.cs": "class View\n{\n    int red = 1;\n    int green = 2;\n    int blue = 3;\n}\n",
    "Assets/Game/View.cs.uid": "uid://view\n",
    "Assets/ball.png": "\0ball\0",
    "Assets/Tests/BootTest.cs": "class BootTest { }\n",
    "SimTests/Tests.cs": "class Tests\n{\n    // one\n    // two\n    // three\n}\n",
    "SimTests/SimTests.csproj": "<Project />\n",
    "docs/spec.md": "# Spec\n",
    "tests/expected.json": "{}\n",
    "project.godot": "config_version=5\n[application]\nname=\"x\"\n",
    ".gitignore": "/.godot/\n/SimTests/bin/\n/SimTests/obj/\n*.local\n",
}
# Stands in for tools/checks.py. It notes what it was given, can do something meanwhile, and fails when the words LEFT and
# RIGHT are both in the game: each of two tickets is fine alone, and the two are not.
FAKE = r'''
import json, os, sys
from pathlib import Path
game = Path(sys.argv[1])
wanted = sys.argv[sys.argv.index("--controls") + 1].split(",") if "--controls" in sys.argv else ["C7", "C8", "C9", "C25", "C27", "C28"]
files = {p.relative_to(game).as_posix(): p.read_bytes().decode("utf-8", "replace") for p in sorted(game.rglob("*")) if p.is_file()}
with open(os.environ["FAKE_SEEN"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "files": files}) + "\n")
exec(os.environ.get("FAKE_DO", ""))
said = os.environ.get("FAKE_SAYS")
everything = "".join(files.values())
bad = "C9" in wanted and "LEFT" in everything and "RIGHT" in everything
print("ID   CHECK               STATUS   DETAIL")
for one in wanted:
    print("%-4s a check             %-8s %s" % ((one, "FAIL", "sample.json: LEFT and RIGHT together") if bad and one == "C9" else (one, "PASS", "found by " + one)))
print(said or ("RESULT: FAIL (C9)" if bad else "RESULT: PASS"))
sys.exit(int(os.environ.get("FAKE_CODE", bad)))
'''


def write(folder, files):
    for name, text in files.items():
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class Repos(Base):
    @classmethod
    def setUpClass(cls):
        """Both repositories are made once for each class, and every test gets a copy of them."""
        cls.seed = Path(tempfile.mkdtemp(prefix="studio-seed-"))
        cls.addClassCleanup(remove_tree, cls.seed)
        (cls.seed / "gitconfig").write_text("[user]\n\tname = Somebody\n\temail = somebody@example.com\n[init]\n\tdefaultBranch = main\n",
                                            encoding="utf-8")
        studio = cls.seed / "studio"
        for name in ("pong", "blocks"):
            write(studio / "games" / name, dict(GAME, **{"game.json": json.dumps({"slug": name})}))
        write(studio, {"studio.json": "{}\n", "tools/checks.py": "# the studio's own\n", "log/events.jsonl": "",
                       **{name: (REPO / name).read_text(encoding="utf-8") for name in (".gitignore", ".gitattributes")}})
        write(cls.seed / "own", dict(GAME, **{"game.json": '{"slug": "tetris"}'}))
        tickets = {"tickets/%s.md" % tid: TICKET % (tid, title, "ready", tid)
                   for tid, title in (("T-0001", "The ball is red"), ("T-0002", "The paddle is bigger"))}
        write(studio / "games" / "pong", tickets)
        write(cls.seed / "own", tickets)
        env = cls.git_env(cls.seed)
        for folder in (studio, cls.seed / "own"):
            for words in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "The beginning")):
                subprocess.run(["git", "-C", str(folder)] + list(words), check=True, env=env)

    @staticmethod
    def git_env(folder):
        """No setting of this computer counts, and none of the environment this runs in (a git hook sets some)."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return dict(env, GIT_CONFIG_GLOBAL=str(folder / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")

    def setUp(self):
        super().setUp()
        self.addCleanup(remove_tree, self.tmp)
        self.tmp = self.tmp.resolve()  # Windows may have given the short form of its name, and git gives the long one
        self.root = self.tmp / "Grüne Spiele"
        shutil.copytree(self.seed / "studio", self.root)
        shutil.copytree(self.seed / "own", self.tmp / "own games" / "tetris")
        shutil.copy(self.seed / "gitconfig", self.tmp / "gitconfig")
        self.game, self.own = self.root / "games" / "pong", self.tmp / "own games" / "tetris"
        self.events = self.root / "log" / "events.jsonl"  # where the kept log is in real life
        env = self.git_env(self.tmp)
        for name in ("STUDIO_EVENTS", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):  # as when the person works alone
            env.pop(name, None)
        env.update(STUDIO_ROOT=str(self.root), GODOT_BIN=sys.executable, FAKE_SEEN=str(self.tmp / "seen.jsonl"))
        os.environ.clear()
        os.environ.update(env)
        fake = self.tmp / "fake_checks.py"
        fake.write_text(FAKE, encoding="utf-8")
        for where, name, its in ((worktree, "CHECKS", fake), (worktree, "look_anew", mock.Mock()),  # no landing here starts Godot for a picture (tests/test_rr_now.py)
                                 (tests_first, "look", mock.Mock(return_value=({}, [])))):  # and no save of qa builds what reads its tests (tests/test_vv_flow.py)
            patch = mock.patch.object(where, name, its)
            patch.start()
            self.addCleanup(patch.stop)

    # ---------------------------------------------------------------- what a test says
    def git(self, *words, at=None):
        ran = subprocess.run(["git", "-C", str(at or self.root)] + [str(w) for w in words], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ran.returncode, 0, "git %s: %s%s" % (" ".join(map(str, words)), ran.stdout, ran.stderr))
        return ran.stdout.strip()

    def forget(self):
        """What the tools have kept of what git has said. A new command knows nothing of it."""
        for asked in (worktree.files_at, worktree._merged, worktree._newest_in_both, worktree._by_themselves, worktree._kind):
            asked.cache_clear()

    def tool(self, *words, role=None, game=None):
        """(exit code, all that was printed) of worktree.py."""
        self.forget()
        said = io.StringIO()
        words = [words[0], "--project-dir", str(game or self.game)] + list(words[1:])
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role} if role else {}), \
                contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = worktree.main(words)
        return code, said.getvalue()

    def yes(self, *words, role=None, game=None):
        code, said = self.tool(*words, role=role, game=game)
        self.assertEqual(code, 0, said)
        return said

    def no(self, *words, role=None, game=None, says=()):
        """The command refuses, in words that hold each of `says`, and neither the game nor its history has changed."""
        before = self.picture(game)
        code, said = self.tool(*words, role=role, game=game)
        self.assertEqual(code, 1, said)
        self.assertRegex(said, r"(?m)^(STOP|BLOCKED \[C\d+\]) ")
        self.assertNotIn("Traceback", said)
        for text in (says,) if isinstance(says, str) else says:
            self.assertIn(text, said)
        self.assertEqual(self.picture(game), before, "a refusal changes nothing in the game")
        return said

    def picture(self, game=None):
        """What must not change when something is refused: the main branch, what git knows of the folder, and every file in it."""
        game = game or self.game
        files = {}
        for path in sorted(game.rglob("*")):
            if path.is_file() and ".git" not in path.relative_to(game).parts:
                files[path.relative_to(game).as_posix()] = path.read_bytes()
        return self.git("rev-parse", "HEAD", at=game), self.git("status", "--porcelain", "--", ".", at=game), files

    def move(self, tid, stage, game=None, **more):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.move_ticket(game or self.game, tid, stage, **more), 0)

    def copy_of(self, tid, game=None):
        """The game in the ticket's copy."""
        folder = worktree.worktree_path((game or self.game).resolve(), tid)
        return folder if game == self.own else folder / "games" / "pong"

    def change(self, folder, name, old, new):
        path = Path(folder) / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))

    def built(self, tid, files=None, game=None, role="builder"):
        """A ticket with a copy in which `role` has saved these files, and with a yes: of the reviewer for what qa has saved, else of qa.
        Returns the game in the copy. What `seen` gives begins after it."""
        copy = self.copy_of(tid, game)
        if not copy.exists():
            self.yes("create", tid, game=game)
        write(copy, files or {"Assets/Game/New.cs": "class New { }\n"})
        self.yes("save", tid, "-m", "%s: built" % tid, role=role, game=game)
        self.move(tid, "qa", game)
        self.yes("verify", tid, role="reviewer" if role == "qa" else "qa", game=game)
        Path(os.environ["FAKE_SEEN"]).unlink(missing_ok=True)
        return copy

    def rebuilt(self, tid, files=None, message="more"):
        """The ticket goes back to be built, the builder saves these files too, and it is in stage qa again, without a yes."""
        self.move(tid, "building")
        write(self.copy_of(tid), files or {})
        self.yes("save", tid, "-m", message, role="builder")
        self.move(tid, "qa")

    def printed(self, said, name, role=None, game=None):
        """Carry out the last command of this tool with that name in what it has printed, for the same `role`."""
        words = shlex.split(re.findall(r"python tools/worktree\.py (%s .*)" % name, said)[-1])
        self.assertTrue(os.path.samefile(self.root / words[2], game or self.game), words)
        return self.yes(name, *words[3:], role=role, game=game)

    def conflict(self, name, theirs, mine, role="builder"):
        """T-0001 lands with one version of a file, T-0002 has another. `role` saves both versions, and the builder saves more. Returns
        the game in the copy of T-0002."""
        for tid, new in (("T-0001", theirs), ("T-0002", mine)):
            self.yes("create", tid)
            if new is None:
                (self.copy_of(tid) / name).unlink()
            else:
                self.change(self.copy_of(tid), name, *new)
            if role != "builder":
                self.yes("save", tid, "-m", "%s: %s" % (tid, name), role=role)
        self.built("T-0001")
        self.yes("land", "T-0001")
        return self.built("T-0002", {"Assets/Game/Two.cs": "x\n"})

    HAND = "By hand\n\nStudio-Ticket: T-0001\nStudio-Role: builder\n"

    def by_hand(self, copy, files, text=HAND):
        """The id of a commit that a program makes of these files, without the studio's tools. None takes a file away."""
        write(copy, {name: now for name, now in files.items() if now is not None})
        for name in [name for name, now in files.items() if now is None]:
            (copy / name).unlink()
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "--cleanup=verbatim", "-m", text, at=copy)
        return self.git("rev-parse", "HEAD", at=copy)

    def commit_in_game(self, files, message="Somebody's own work", game=None):
        write(game or self.game, files)
        self.git("add", "-A", "--", *files, at=game or self.game)
        self.git("commit", "-q", "-m", message, "--", *files, at=game or self.game)

    def no_log(self):
        """Nobody can write into the event log, as when another program keeps it."""
        return mock.patch.object(fc, "write_event", side_effect=PermissionError(13, "Permission denied"))

    def held(self, copy):
        """As on Windows while a program has a file of this copy open: the folder gets no other name."""
        real, folder = os.rename, copy if copy == self.copy_of("T-0001", self.own) else copy.parent.parent

        def rename(old, new):
            if Path(old) == folder:
                raise PermissionError(13, "Permission denied")
            return real(old, new)
        return mock.patch("os.rename", rename)

    def typed(self, line):
        """Run a line that the tool has printed, as somebody types it in the studio's folder."""
        ran = subprocess.run(shlex.split(line), cwd=str(self.root), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ran.returncode, 0, line + "\n" + ran.stdout + ran.stderr)
        return ran.stdout

    def kept(self, kind=None):
        return [e for e in self.log() if kind in (None, e["type"])]

    def trace(self):
        path = self.root / ".studio" / "trace.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def seen(self):
        """What the stand-in for the checks was given, one entry for each run."""
        path = Path(os.environ["FAKE_SEEN"])
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


class CreateTests(Repos):
    def test_the_copy_holds_the_game_and_nothing_else(self):
        said = self.yes("create", "T-0001")
        folder = self.root / "games" / ".worktrees" / "pong-T-0001"
        copy = folder / "games" / "pong"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), [".git", ".gitattributes", "games"])
        self.assertEqual([p.name for p in (folder / "games").iterdir()], ["pong"])
        self.assertEqual({p.relative_to(copy).as_posix(): p.read_bytes() for p in copy.rglob("*") if p.is_file()}, self.picture()[2])
        self.assertEqual(self.git("symbolic-ref", "HEAD", at=copy), "refs/heads/ticket/pong-T-0001")
        self.assertEqual(self.git("status", "--porcelain", at=copy), "")
        self.assertEqual(self.git("status", "--porcelain"), "M log/events.jsonl", "the main folder stays as it is, but for the log")
        self.assertIn("games/.worktrees/pong-T-0001/games/pong\n", said)
        self.assertIn("ticket.py move --project-dir games/pong T-0001 building", said)
        event = self.kept()[-1]
        self.assertEqual((event["type"], event["project"], event["ticket"], event["control"]), ("ticket.copied", "pong", "T-0001", "C12"))
        self.assertEqual(event["data"], {"commit": self.git("rev-parse", "HEAD"), "branch": "ticket/pong-T-0001", "onto": "main",
                                         "path": "games/.worktrees/pong-T-0001/games/pong", "goes_on": False})

    def test_a_game_with_a_repository_of_its_own_is_the_whole_copy(self):
        said = self.yes("create", "T-0001", game=self.own)
        copy = self.tmp / "own games" / ".worktrees" / "tetris-T-0001"
        self.assertEqual({p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file()} - {".git"}, set(self.picture(self.own)[2]))
        self.assertIn('--project-dir "%s" T-0001' % self.own.resolve().as_posix(), said, "a path with a blank stands in quotes")
        self.assertEqual(self.kept()[-1]["project"], "tetris")
        self.assertEqual(self.git("status", "--porcelain", at=self.own), "")

    def test_no_copy_without_guards(self):
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s1"}):
            said = self.no("create", "T-0001", says="BLOCKED [C12]")
            self.assertEqual(said.count(fc.guards_seen().rstrip(".")), 1)
            self.assertNotIn("..", said)
            self.assertFalse(self.copy_of("T-0001").exists())
            self.assertEqual((self.trace()[-1]["type"], self.trace()[-1]["control"]), ("control.blocked", "C12"))
            fc.note_guards("s1")
            self.yes("create", "T-0001")

    def test_no_copy_for_a_ticket_that_is_not_ready(self):
        for stage in ("backlog", "blocked", "done"):
            with self.subTest(stage):
                self.move("T-0001", stage)
                self.no("create", "T-0001", says=("BLOCKED [C1]", "in stage " + stage))
        for stage in ("building", "review", "qa"):  # its copy was removed, and has to be made again
            with self.subTest(stage):
                self.move("T-0001", stage)
                self.assertNotIn("Next:", self.yes("create", "T-0001"))
                self.yes("remove", "T-0001")
        self.no("create", "T-0009", says="there is no ticket T-0009")

    def test_what_is_not_committed_would_be_missing_in_the_copy(self):
        write(self.game, {"Assets/Game/New.cs": "", "tests/é.json": ""})
        self.change(self.game, "Assets/Sim/World.cs", "one = 1", "one = 5")
        (self.game / "docs" / "spec.md").unlink()
        said = self.no("create", "T-0001", says=("  games/pong/Assets/Game/New.cs\n", "  games/pong/Assets/Sim/World.cs\n",
                                                 "  games/pong/docs/spec.md\n", "  games/pong/tests/é.json\n", "git add"))
        self.assertNotIn("T-0001.md", said)
        self.git("add", "-A")
        self.no("create", "T-0001", says="games/pong/Assets/Game/New.cs")  # git add alone is not enough
        self.git("commit", "-q", "-m", "x")
        self.yes("create", "T-0001")
        write(self.game, {"Assets/%02d.cs" % n: "" for n in range(14)})
        said = self.no("create", "T-0002", says="  and 4 more")
        self.assertEqual(said.count("games/pong/Assets/"), 10)

    def test_the_log_and_the_stages_of_tickets_and_another_game_do_not_count(self):
        self.move("T-0001", "building")
        self.move("T-0002", "qa")
        write(self.root, {"games/blocks/new.txt": "", "PLAYBOOK.md": "x"})
        self.yes("create", "T-0001")
        self.change(self.game, "tickets/T-0001.md", "it does what", "it does more than")
        self.no("create", "T-0002", says="games/pong/tickets/T-0001.md")

    def test_the_pictures_that_the_designer_draws_meanwhile_hold_up_no_ticket(self):
        """They take minutes, and nothing waits for them."""
        write(self.game, {"docs/drafts/a.svg": "<svg/>"})
        self.yes("create", "T-0001")
        write(self.game, {"docs/draft.svg": "<svg/>"})
        self.no("create", "T-0002", says="games/pong/docs/draft.svg")

    def test_a_click_in_the_story_holds_up_no_ticket(self):
        """The person may change it at any time (tools/story.py), and what it means for the tickets is work of its own."""
        write(self.game, {"docs/story.txt": "A tale\n"})
        self.yes("create", "T-0001")

    def test_that_a_ticket_was_given_up_does_not_count_either(self):
        """The same move writes it into the main folder, and it is no other ticket for that."""
        self.move("T-0002", "blocked", give_up=True)
        self.yes("create", "T-0001")
        self.git("commit", "-q", "-a", "-m", "Given up")
        self.move("T-0002", "ready")  # it is wanted after all
        self.yes("create", "T-0002")

    def test_only_one_copy_and_never_of_a_copy(self):
        self.yes("create", "T-0001")
        self.no("create", "T-0001", says="has its copy already: games/.worktrees/pong-T-0001/games/pong")
        for command in ("create", "save", "list", "land"):
            words = [command] + ["T-0001"] * (command != "list") + ["-m", "x"] * (command == "save")
            code, said = self.tool(*words, game=self.copy_of("T-0001"))
            self.assertEqual(code, 1)
            self.assertIn("is the copy of T-0001. Give the game's own folder: games/pong.", said)
        self.yes("create", "T-0001", game=self.own)
        code, said = self.tool("create", "T-0002", game=self.copy_of("T-0001", self.own))
        self.assertIn('Give the game\'s own folder: "%s".' % self.own.resolve().as_posix(), said)

    def test_what_is_no_game_or_no_ticket_is_said(self):
        for game, says in ((self.root, "is no game"), (self.root / "games" / "none", "is no game")):
            code, said = self.tool("create", "T-0001", game=game)
            self.assertEqual((code, says in said), (1, True), said)
        for tid in ("T-1", "../T-0001", "T-00001", "t-0001", ""):
            self.no("create", tid, says="is not a ticket id")
        write(self.game, {"game.json": json.dumps({"slug": "../../x"})})
        self.no("list", says="'../../x'")

    def test_a_folder_that_git_cannot_work_with_is_said_in_a_sentence(self):
        loose = self.tmp / "loose"
        write(loose, {"game.json": '{"slug": "loose"}', "tickets/T-0001.md": TICKET % ("T-0001", "x", "ready", "x")})
        code, said = self.tool("create", "T-0001", game=loose)
        self.assertEqual((code, "is in no git repository" in said), (1, True), said)
        self.git("init", "-q", at=loose)
        code, said = self.tool("create", "T-0001", game=loose)
        self.assertEqual((code, "nothing is committed in" in said), (1, True), said)
        for words, says in ((("--detach",), "is on no branch (git calls that a detached HEAD)"),
                            (("-c", "ticket/pong-T-0009"), "is on ticket/pong-T-0009, which is the branch of a ticket.")):
            self.git("switch", "-q", *words)
            self.typed(re.search(r"Go back to the branch:  (git .*)", self.no("create", "T-0001", says=says))[1])
            self.assertEqual(self.git("symbolic-ref", "HEAD"), "refs/heads/main")
        with mock.patch.object(worktree, "GIT_NEEDED", (99, 1)):
            self.no("create", "T-0001", says=("this git is too old (git version", "Version 99.1 or later is needed"))
        with mock.patch.object(worktree.shutil, "which", return_value=None):
            code, said = self.tool("create", "T-0001")
            self.assertEqual((code, "git was not found" in said), (1, True), said)

    def test_the_main_branch_may_have_any_name(self):
        self.git("branch", "-m", "main", "Haupt-Zweig/neu")
        self.git("tag", "Haupt-Zweig/neu")  # git then writes the branch in another way
        copy = self.built("T-0001")
        self.assertEqual(self.kept("ticket.copied")[0]["data"]["onto"], "Haupt-Zweig/neu")
        self.commit_in_game({"docs/more.md": "x\n"})
        self.yes("land", "T-0001")
        self.assertEqual(self.git("symbolic-ref", "HEAD"), "refs/heads/Haupt-Zweig/neu")
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file() and not copy.exists())

    def test_a_branch_with_work_on_it_is_taken_up_again(self):
        copy, begin = self.built("T-0001"), self.git("rev-parse", "HEAD")
        self.yes("remove", "T-0001", "--force")
        self.commit_in_game({"docs/more.md": "x\n"})
        said = self.yes("create", "T-0001")
        self.assertIn("has a copy again", said)
        self.assertIn('"T-0001: built"', said)
        self.assertTrue((copy / "Assets" / "Game" / "New.cs").is_file())
        self.assertFalse((copy / "docs" / "more.md").exists(), "it goes on from where it was; the landing brings the rest in")
        self.assertIn("1 ahead, 1 behind", self.yes("list"))
        self.assertEqual(self.kept("ticket.copied")[-1]["data"]["commit"], begin, "its own work is not what it was made from")

    def test_a_branch_without_work_begins_at_the_newest_commit(self):
        self.git("branch", "ticket/pong-T-0001")
        self.commit_in_game({"docs/more.md": "x\n"})
        self.yes("create", "T-0001")
        self.assertTrue((self.copy_of("T-0001") / "docs" / "more.md").is_file())

    def test_a_copy_that_was_deleted_by_hand_is_made_again(self):
        for how in ("gone", "empty"):
            with self.subTest(how):
                self.yes("create", "T-0001")
                remove_tree(self.copy_of("T-0001").parent.parent)
                if how == "empty":
                    self.copy_of("T-0001").parent.parent.mkdir()
                self.yes("create", "T-0001")
                self.assertEqual(self.git("status", "--porcelain", at=self.copy_of("T-0001")), "")
                self.yes("remove", "T-0001")

    def test_when_it_cannot_be_made_nothing_is_left(self):
        real, folder = worktree.git, self.copy_of("T-0001").parent.parent
        for step in ("sparse-checkout", "checkout"):
            def failing(at, *words, **more):
                if words[0] == step:
                    raise worktree.Stop("no room on the disk")
                return real(at, *words, **more)
            with self.subTest(step), mock.patch.object(worktree, "git", failing):
                self.no("create", "T-0001", says="no room on the disk")
            self.assertFalse(folder.exists())
            self.assertEqual(self.git("branch", "--list", "ticket/*"), "")
            self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)
        self.yes("create", "T-0001")

    def test_a_folder_or_a_branch_in_the_way(self):
        folder = self.copy_of("T-0001").parent.parent
        write(folder, {"mine.txt": "x"})
        self.no("create", "T-0001", says="is no copy that git knows")
        self.assertEqual((folder / "mine.txt").read_text(), "x")
        remove_tree(folder)
        self.git("worktree", "add", "-q", "-b", "ticket/pong-T-0001", self.tmp / "elsewhere")
        self.no("create", "T-0001", says=("'ticket/pong-T-0001' is already", "elsewhere"))

    def test_long_paths_are_said_where_they_matter(self):
        with mock.patch.object(worktree, "LONGEST", 60):
            with mock.patch.object(worktree, "LONG_PATHS", False):
                self.assertNotIn("WARNING", self.yes("create", "T-0001"))
            with mock.patch.object(worktree, "LONG_PATHS", True):
                self.assertIn("Move the studio to a folder with a shorter path", self.yes("create", "T-0002"))

    def test_what_net_writes_in_a_copy_counts_as_a_long_path_too(self):
        longest = len(str(self.copy_of("T-0001") / worktree.BUILT))
        for tid, most, said in (("T-0001", longest, False), ("T-0002", longest - 1, True)):
            with mock.patch.object(worktree, "LONGEST", most), mock.patch.object(worktree, "LONG_PATHS", True):
                self.assertEqual(said, "WARNING: a path in it can get %d characters" % longest in self.yes("create", tid))

    def test_many_at_the_same_time(self):
        for n in range(3, 7):
            write(self.game, {"tickets/T-%04d.md" % n: TICKET % ("T-%04d" % n, "x", "ready", "x")})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more tickets")
        begun = [subprocess.Popen([sys.executable, str(REPO / "tools" / "worktree.py"), "create", "--project-dir", str(self.game),
                                   "T-%04d" % n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for n in range(1, 7)]
        said = [ran.communicate(timeout=120)[0].decode("utf-8", "replace") for ran in begun]
        made = [n for n, ran in enumerate(begun, 1) if ran.returncode == 0]
        self.assertEqual(len(made), 3, "no more than three go on at once, also when nobody has waited for the one before: " + "\n".join(said))
        self.assertEqual(["gets no copy yet" in one for one in said], [n not in made for n in range(1, 7)], said)
        for n in made:
            self.assertEqual(self.git("status", "--porcelain", at=self.copy_of("T-%04d" % n)), "")
        self.assertEqual(self.yes("list").count(" saved "), 3)

    def test_what_a_git_hook_sets_does_not_lead_elsewhere(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.own / ".git"), "GIT_WORK_TREE": str(self.own), "GIT_INDEX_FILE": str(self.tmp / "x")}):
            self.assertEqual(self.tool("create", "T-0001")[0], 0)
        self.assertEqual(self.git("branch", "--list", "ticket/*", at=self.own), "")
        self.yes("remove", "T-0001")

    def test_a_copy_whose_making_was_cut_off_is_made_anew_by_the_next_create(self):
        """git has a lock of its own on a copy that it is making."""
        copy = self.copy_of("T-0001")
        folder = copy.parent.parent
        for gone in (False, True):
            with self.subTest(gone=gone):
                self.git("worktree", "add", "-q", "-B", "ticket/pong-T-0001", folder)
                self.git("worktree", "lock", "--reason", "initializing", folder)
                write(self.root, {".git/studio-making-pong-T-0001": ""})
                (copy / "SimTests" / "Tests.cs").unlink()  # so far git had not got
                if gone:
                    remove_tree(folder)
                    self.yes("create", "T-0001")
                else:
                    self.no("remove", "T-0001", says="the copy of T-0001 is not whole")
                    self.printed(self.no("save", "T-0001", "-m", "x", says=(
                        "the copy of T-0001 is not whole. It is being made at this moment, or its making was cut off")), "create")
                self.assertEqual((self.git("status", "--porcelain", at=copy), (copy / "SimTests" / "Tests.cs").is_file()), ("", True))
                self.yes("remove", "T-0001")

    def test_what_somebody_wrote_in_a_copy_that_was_never_whole_is_kept(self):
        """Such a one looks whole, and the first that somebody hears of it is the save, which says that `create` makes it whole."""
        for game in (self.game, self.own):
            copy = self.copy_of("T-0001", game)
            for indexed in (True, False):
                with self.subTest(game=game.name, indexed=indexed):
                    self.yes("create", "T-0001", game=game)
                    home, making = worktree.git_home(copy), self.git("rev-parse", "--path-format=absolute", "--git-common-dir", at=game)
                    if not indexed:  # git writes the files first
                        os.replace(home / "index", home / "index.lock")
                    write(making, {"studio-making-%s-T-0001" % game.name: ""})
                    (copy / "SimTests" / "Tests.cs").unlink()
                    write(copy, {"Assets/Game/New.cs": "new\n", "Assets/Game/View.cs": "changed\n", "Assets/key.local": "ignored\n",
                                 "SimTests/bin/x.dll": "built\n"})
                    said = self.printed(self.no("save", "T-0001", "-m", "x", game=game, says="is not whole"), "create", game=game)
                    kept = self.typed(re.search(r"What was written in it is kept for some weeks:  (git .* show \w+)\n", said)[1])
                    self.assertEqual(re.findall(r"(?m)^\+(\w+)$", kept), ["new", "changed", "ignored"], "and nothing that a build makes")
                    self.assertNotIn("deleted file", kept)
                    self.assertEqual((self.git("status", "--porcelain", at=copy), (copy / "SimTests" / "Tests.cs").is_file()), ("", True))
                    self.yes("remove", "T-0001", game=game)

    def test_a_folder_that_git_never_got_to_know_is_left_alone(self):
        folder = self.copy_of("T-0001").parent.parent
        write(self.root, {".git/studio-making-pong-T-0001": ""})
        write(folder, {"a.txt": "mine\n"})
        self.no("create", "T-0001", says="is no copy that git knows")
        self.assertEqual((folder / "a.txt").read_text(encoding="utf-8"), "mine\n")
        (folder / "a.txt").unlink()
        self.assertNotIn("is kept", self.yes("create", "T-0001"))


class AfterTests(Repos):
    """The next ticket begins while the one before it is looked at: `create T-0002 --after T-0001`."""
    CODE, NEXT = {"Assets/Game/One.cs": "class One { }\n"}, {"SimTests/Next.cs": "class Next { }\n"}

    def handed_over(self):
        """T-0001 is built and in review, and qa has saved the tests of T-0002 in a copy made from it. Returns both copies."""
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), self.CODE)
        self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
        self.move("T-0001", "review")
        said = self.yes("create", "T-0002", "--after", "T-0001")
        self.assertIn("It lands after that one", said)
        self.assertIn("worktree.py update --project-dir games/pong T-0002", said)
        write(self.copy_of("T-0002"), self.NEXT)
        self.yes("save", "T-0002", "-m", "T-0002: tests that fail", role="qa")
        return self.copy_of("T-0001"), self.copy_of("T-0002")

    def land_first(self):
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")

    def land_next(self):
        """T-0002 takes in the game as it is now, gets its code and its yes, and lands."""
        self.yes("update", "T-0002")
        self.built("T-0002", {"Assets/Game/Two.cs": "class Two { }\n"})
        self.yes("land", "T-0002")

    def test_the_next_one_begins_at_what_was_handed_over_and_lands_after_it(self):
        one, two = self.handed_over()
        self.assertTrue((two / "Assets/Game/One.cs").exists(), "its tests are written on top of that code")
        self.assertEqual(self.kept("ticket.copied")[-1]["data"]["commit"], self.git("rev-parse", "HEAD", at=one))
        self.land_first()
        self.assertFalse((self.game / "SimTests/Next.cs").exists(), "nothing of the next one lands with it")
        self.land_next()
        for name in ("Assets/Game/One.cs", "Assets/Game/Two.cs", "SimTests/Next.cs"):
            self.assertTrue((self.game / name).exists(), name)

    def test_the_list_says_that_the_one_before_it_has_not_landed_yet(self):
        """A conversation that begins anew has only the list, and would send the builder of T-0002 off too early."""
        self.handed_over()
        first, second = self.yes("list").split("\nT-0002")
        self.assertNotIn("begun on", first)
        self.assertIn("\n        begun on T-0001, which has not landed", second)
        self.land_first()
        self.assertNotIn("begun on", self.yes("list"))
        self.yes("update", "T-0002")
        self.assertNotIn("begun on", self.yes("list"))

    def test_the_list_lets_nobody_wait_for_a_ticket_that_has_landed_with_other_saves(self):
        one, _ = self.handed_over()
        self.git("reset", "-q", "--soft", "main", at=one)  # the way out that `verify` names, for work that is not its own
        self.move("T-0001", "building")
        self.yes("save", "T-0001", "-m", "T-0001: saved anew", role="qa")
        self.assertIn("begun on T-0001, which has not landed", self.yes("list"))
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        said = self.yes("list")
        self.assertIn("begun on T-0001, which has landed without some of what is here\n", said)
        self.assertNotIn("has not landed", said)

    def test_it_never_lands_before_the_one_it_was_made_from(self):
        self.handed_over()
        self.move("T-0002", "building")
        self.move("T-0002", "qa")
        for role in ("qa", "human"):
            self.no("verify", "T-0002", role=role, says=("work of T-0001, and main does not have it", "lands with that one first"))
        self.no("land", "T-0002", says="work of T-0001, and main does not have it")

    def test_the_first_one_may_go_back_and_the_tests_of_the_next_one_stay(self):
        self.handed_over()
        self.rebuilt("T-0001", {"Assets/Game/One.cs": "class One { int mended; }\n"})
        self.land_first()
        self.land_next()
        self.assertIn("mended", (self.game / "Assets/Game/One.cs").read_text(encoding="utf-8"))
        self.assertTrue((self.game / "SimTests/Next.cs").exists())

    def test_nothing_of_a_ticket_that_was_given_up_lands_with_the_next_one(self):
        _, two = self.handed_over()
        self.move("T-0001", "blocked", give_up=True)
        self.yes("remove", "T-0001")
        self.move("T-0002", "building")
        self.move("T-0002", "qa")
        self.assertIn("begun on T-0001, which was given up\n", self.yes("list"))
        said = self.no("verify", "T-0002", role="qa", says="work of T-0001, and that one was given up")
        self.assertNotIn("lands with that one first", said, "it never will")
        self.no("land", "T-0002", says="work of T-0001, and that one was given up")
        self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])  # the way out that it gives
        (two / "Assets/Game/One.cs").unlink()
        self.move("T-0002", "building")
        self.yes("save", "T-0002", "-m", "T-0002: its own tests alone", role="qa")
        self.land_next()
        self.assertFalse((self.game / "Assets/Game/One.cs").exists())
        self.assertTrue((self.game / "SimTests/Next.cs").exists())

    def test_only_what_was_handed_over_and_is_saved_can_be_gone_on_from(self):
        self.no("create", "T-0002", "--after", "T-0001", says="is in stage ready")
        self.no("create", "T-0002", "--after", "T-0009", says="there is no ticket T-0009")
        self.no("create", "T-0002", "--after", "one", says="is not a ticket id")
        self.move("T-0001", "building")
        self.move("T-0001", "review")
        self.no("create", "T-0002", "--after", "T-0001", says="T-0001 has no copy")
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), self.CODE)
        self.no("create", "T-0002", "--after", "T-0001", says=("not everything in the copy of T-0001 is saved", "Assets/Game/One.cs"))
        self.move("T-0001", "building")
        self.no("create", "T-0002", "--after", "T-0001", says=("is in stage building", "qa has saved no tests for it yet"))
        self.assertFalse(self.copy_of("T-0002").exists())
        self.built("T-0001")
        self.yes("land", "T-0001")
        said = self.no("create", "T-0002", "--after", "T-0001", says="It is in the game")
        self.printed(said, "create")

    def test_nobody_is_told_to_wait_for_a_ticket_that_is_blocked(self):
        for more in ({}, {"give_up": True}):
            self.move("T-0001", "blocked", **more)
            said = self.no("create", "T-0002", "--after", "T-0001", says=("is in stage blocked", "When T-0002 makes sense without it"))
            self.assertNotIn("Wait", said)
        self.printed(said, "create")

    def test_the_first_one_may_have_landed_before_and_be_at_work_again(self):
        self.built("T-0001")
        self.yes("land", "T-0001")
        self.move("T-0001", "ready")
        self.git("commit", "-q", "-am", "There is more to do for it")
        self.handed_over()
        self.move("T-0002", "building")
        self.move("T-0002", "qa")
        said = self.no("verify", "T-0002", role="qa", says=("work of T-0001, and main does not have it", "lands with that one first"))
        self.assertNotIn("has landed without it", said)
        self.land_first()
        self.move("T-0002", "building")
        self.land_next()

    def test_its_ticket_is_in_the_copy_as_it_is_now(self):
        self.yes("create", "T-0001")
        self.change(self.game, "tickets/T-0002.md", "does what the title says", "is twice as big")
        self.commit_in_game({"tickets/T-0002.md": (self.game / "tickets/T-0002.md").read_text(encoding="utf-8")})
        write(self.copy_of("T-0001"), self.CODE)
        self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
        self.move("T-0001", "review")
        self.yes("create", "T-0002", "--after", "T-0001")
        self.assertIn("is twice as big", (self.copy_of("T-0002") / "tickets/T-0002.md").read_text(encoding="utf-8"))

    def test_what_the_first_one_and_the_game_have_both_changed_is_solved_there(self):
        self.yes("create", "T-0001")
        self.change(self.copy_of("T-0001"), "Assets/Sim/World.cs", "two = 2", "two = 3")
        self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
        self.move("T-0001", "review")
        self.change(self.game, "Assets/Sim/World.cs", "two = 2", "two = 4")
        self.git("commit", "-q", "-am", "Somebody's own work")
        self.no("create", "T-0002", "--after", "T-0001", says=("changed the same lines", "update --project-dir games/pong T-0001"))
        self.assertFalse(self.copy_of("T-0002").exists())


class LineTests(Repos):
    """Three tickets at once, each begun on the one before: T-0001 is judged, T-0002 is built, and T-0003 gets its tests."""
    def setUp(self):
        super().setUp()
        self.commit_in_game({"tickets/%s.md" % tid: TICKET % (tid, "More", "ready", tid) for tid in ("T-0003", "T-0004")})
        self.ran = mock.patch.object(worktree, "tests_run", side_effect=self.rules).start()
        self.addCleanup(mock.patch.stopall)

    def rules(self, game):
        """Stands in for .NET: a test passes when the words of its name are in the code, and the build fails for a test that asks for a name."""
        code = "".join(path.read_text(encoding="utf-8") for path in (game / "Assets/Sim").glob("*.cs"))
        names = re.findall(r'T\("([^"]+)"', (game / "SimTests/Tests.cs").read_text(encoding="utf-8"))
        lacks = [name.split()[1] for name in names if name.startswith("needs ") and name.split()[1] not in code]
        if lacks:
            return False, "Tests.cs(9): 'World' does not contain a definition for '%s'" % lacks[0]
        return True, "".join("  PASS  %s\n" % name if name in code else "  FAIL  %s\n        CheckFailed: not there\n" % name for name in names)

    def with_tests(self, tid, *names, after=""):
        self.yes("create", tid, *(["--after", after] if after else []))
        self.move(tid, "building")
        self.change(self.copy_of(tid), "SimTests/Tests.cs", "    // one\n", "    // one\n%s" % "".join('    T("%s", X),\n' % name for name in names))
        self.yes("save", tid, "-m", "%s: tests that fail" % tid, role="qa")

    def code_of(self, tid, text, stage="review"):
        write(self.copy_of(tid), {"Assets/Sim/%s.cs" % tid.replace("-", ""): "// %s\n" % text})
        self.yes("save", tid, "-m", "%s: built" % tid, role="builder")
        self.move(tid, stage)

    def lands(self, tid):
        """It is judged as it is saved, and exactly that is in the game then."""
        self.move(tid, "qa")
        self.yes("verify", tid, role="qa")
        judged = self.git("rev-parse", "HEAD", at=self.copy_of(tid))
        self.yes("land", tid)
        words = ("diff", "--name-only", judged, "HEAD", "--", "games/pong/Assets", "games/pong/SimTests", "games/pong/tests", "games/pong/docs")
        self.assertEqual(self.git(*words), "", "what landed is what was judged")

    def line(self):
        """T-0001 is handed over, T-0002 has its tests and is built, T-0003 has its tests."""
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball")
        self.with_tests("T-0002", "needs Wider", "wide paddle", after="T-0001")
        self.yes("update", "T-0002")
        write(self.copy_of("T-0002"), {"Assets/Sim/Half.cs": "// half\n"})
        self.with_tests("T-0003", "loud horn", after="T-0002")
        (self.copy_of("T-0002") / "Assets/Sim/Half.cs").unlink()

    def test_the_tests_of_the_next_one_begin_as_soon_as_those_of_this_one_are_saved(self):
        self.line()
        three = self.copy_of("T-0003")
        self.assertIn("wide paddle", (three / "SimTests/Tests.cs").read_text(encoding="utf-8"))
        self.assertFalse((three / "Assets/Sim/Half.cs").exists(), "what the builder has not saved yet stays out")
        self.assertEqual(self.kept("ticket.copied")[-1]["data"]["after"], "T-0002")

    def test_the_code_of_the_next_one_begins_when_the_builder_of_this_one_says_that_its_rules_are_green(self):
        self.with_tests("T-0001", "red ball")
        self.with_tests("T-0002", "wide paddle", after="T-0001")
        self.code_of("T-0001", "half a ball", stage="building")
        self.assertIn("is in stage building, so nothing of that one was brought in", self.yes("update", "T-0002"))
        one = self.copy_of("T-0001")
        write(one, {"Assets/Sim/T0001.cs": "// red ball\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        write(one, {"Assets/Game/Half.cs": "// half\n"})
        self.yes("save", "T-0001", "-m", "T-0001: half a view", role="builder")
        said = self.yes("update", "T-0002")
        self.assertRegex(said, r"new tests of T-0002 fail, as they have to .*\n  wide paddle: ")
        self.assertIn("T-0001 has called its rules green there and is still at work. When T-0002 is handed over, this line brings the rest.", said)
        two = self.copy_of("T-0002")
        self.assertEqual((two / "Assets/Sim/T0001.cs").read_text(encoding="utf-8"), "// red ball\n")
        self.assertFalse((two / "Assets/Game/Half.cs").exists(), "what was saved after that may be half done")
        self.move("T-0001", "review")
        self.code_of("T-0002", "wide paddle")
        self.assertIn("T-0002 can be reviewed and looked at now. Its yes (verify) waits until T-0001 has landed", self.yes("update", "T-0002"))
        self.assertTrue((two / "Assets/Game/Half.cs").exists())

    def test_green_rules_count_from_their_builder_and_until_the_ticket_is_sent_back(self):
        self.with_tests("T-0001", "red ball")
        self.with_tests("T-0002", "wide paddle", after="T-0001")
        self.yes("save", "T-0001", "-m", "x")
        write(self.copy_of("T-0001"), {"tests/note.txt": "x\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="qa")
        self.assertIn("nothing of that one was brought in", self.yes("update", "T-0002"))
        write(self.copy_of("T-0001"), {"Assets/Sim/T0001.cs": "// red ball\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.move("T-0001", "review")
        self.move("T-0001", "building")
        self.assertIn("nothing of that one was brought in", self.yes("update", "T-0002"))

    def reviewed(self, tid, verdict="approve"):
        """The reviewer says what it has read. Returns that commit."""
        read = self.git("rev-parse", "HEAD", at=self.copy_of(tid))
        fc.emit("note", "review verdict: " + verdict, project="pong", actor="reviewer", ticket=tid, control="C6", data={"commit": read[:9]})
        return read

    def test_what_is_reviewed_before_the_one_before_it_has_landed_is_read_again_only_where_both_have_changed_it(self):
        self.with_tests("T-0001", "red ball")
        self.change(self.copy_of("T-0001"), "Assets/Game/View.cs", "red = 1", "red = 10")
        self.code_of("T-0001", "red ball")
        self.with_tests("T-0002", "wide paddle", after="T-0001")
        self.yes("update", "T-0002")
        self.change(self.copy_of("T-0002"), "Assets/Game/View.cs", "blue = 3", "blue = 30")
        self.code_of("T-0002", "wide paddle")
        read = self.reviewed("T-0002")
        diff = self.git("diff", "--name-only", "ticket/pong-T-0001...ticket/pong-T-0002").split()
        self.assertEqual([name for name in diff if "/Assets/" in name], ["games/pong/Assets/Game/View.cs", "games/pong/Assets/Sim/T0002.cs"], "its own work alone")
        self.move("T-0002", "qa")
        said = self.yes("update", "T-0002")
        self.assertNotIn("since it was reviewed", said, "nothing came")
        self.no("verify", "T-0002", role="qa", says="lands with that one first")
        self.move("T-0001", "building")
        self.change(self.copy_of("T-0001"), "Assets/Game/View.cs", "red = 10", "red = 11")
        self.code_of("T-0001", "red ball, mended")
        self.lands("T-0001")
        for _ in range(2):  # a conversation that was compacted runs it again
            said = self.yes("update", "T-0002")
            self.assertRegex(said, r"has come into the game of T-0002 since it was reviewed \(%s\), and qa looks at what it does there:\n  Assets/Game/View\.cs\n"
                                   r"  Assets/Sim/T0001\.cs\n" % read[:7])
        shown = self.typed(re.search(r"reads it again:  (git diff .*)", said)[1])
        self.assertIn("+    int red = 11;", shown)
        self.assertNotIn("T0001", shown, "that was read with its own ticket")
        self.reviewed("T-0002")
        self.assertNotIn("since it was reviewed", self.yes("update", "T-0002"))
        self.lands("T-0002")

    def test_a_review_holds_when_nothing_came_into_the_files_of_the_ticket_and_ends_with_a_save_of_the_builder(self):
        self.line()
        self.code_of("T-0002", "Wider wide paddle")
        self.reviewed("T-0002")
        self.move("T-0001", "building")
        self.code_of("T-0001", "red ball, mended")
        self.lands("T-0001")
        said = self.yes("update", "T-0002")
        self.assertIn("\n  Assets/Sim/T0001.cs\nThe ticket has changed none of it itself, so the review still counts.", said)
        self.move("T-0002", "building")
        self.code_of("T-0002", "Wider wide paddle, mended")
        self.assertNotIn("since it was reviewed", self.yes("update", "T-0002"), "all of it is reviewed anew")

    def test_a_yes_waits_until_what_has_landed_before_it_is_in_the_copy(self):
        """qa looks at T-0002 while T-0001 is mended and lands. What lands then nobody would have seen together."""
        self.line()
        self.code_of("T-0002", "Wider wide paddle")
        self.move("T-0002", "qa")
        self.move("T-0001", "building")
        self.code_of("T-0001", "red ball, mended")
        self.lands("T-0001")
        for role in ("qa", "human"):
            self.no("verify", "T-0002", role=role, says="T-0001, which it was begun on, has landed since, and its copy does not have that yet")
        self.assertIn("The log has no review of T-0002 as it is now, so a reviewer reads all of it.", self.yes("update", "T-0002"))
        self.lands("T-0002")

    def test_a_file_of_the_project_that_both_have_changed_is_read_again_too(self):
        def sets(tid, old, new):
            self.change(self.copy_of(tid), "project.godot", old, new)
        self.commit_in_game({"project.godot": "first=1\n" + "\n" * 8 + "last=1\n"})
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball")
        self.with_tests("T-0002", "wide paddle", after="T-0001")
        self.yes("update", "T-0002")
        sets("T-0002", "last=1", "last=2")
        self.code_of("T-0002", "wide paddle")
        self.reviewed("T-0002")
        self.move("T-0001", "building")
        sets("T-0001", "first=1", "first=2")
        self.code_of("T-0001", "red ball, mended")
        self.lands("T-0001")
        self.assertRegex(self.yes("update", "T-0002"), r"A reviewer reads it again:  git diff .* -- games/pong/project\.godot")

    def test_a_line_ends_with_the_third(self):
        self.line()
        self.no("create", "T-0004", "--after", "T-0003", says="T-0001, T-0002, T-0003 stand in one line already, and it ends there. When T-0001 has landed")
        self.lands("T-0001")
        self.yes("create", "T-0004", "--after", "T-0003")

    def test_the_code_of_the_one_before_comes_as_soon_as_it_is_handed_over(self):
        self.line()
        said = self.yes("update", "T-0003")
        self.assertIn("begun on T-0002, which is in stage building, so nothing of that one was brought in. When it is handed over", said)
        self.assertNotIn("loud horn", said, "what it stands on is not built, so nothing was run")
        self.code_of("T-0002", "Wider wide paddle")
        said = self.yes("update", "T-0003")
        self.assertRegex(said, r"T-0002 \(\w+\), which has not landed, is in the copy of T-0003 now")
        self.assertRegex(said, r"new tests of T-0003 fail, as they have to .*\n  loud horn: CheckFailed: not there\n")
        self.assertTrue((self.copy_of("T-0003") / "Assets/Sim/T0002.cs").exists())
        self.no("verify", "T-0003", role="human", says="is in stage building")
        self.move("T-0003", "review")
        self.no("verify", "T-0003", role="human", says=("work of T-0002, and main does not have it", "lands with that one first"))

    def test_a_line_lands_in_order_and_everything_as_it_was_judged(self):
        """Better tests are saved for T-0001 while it is judged, it goes back once, and the other two go on meanwhile."""
        self.line()
        self.change(self.copy_of("T-0001"), "SimTests/Tests.cs", "    // two\n", '    // two\n    T("round ball", X),\n')
        self.move("T-0001", "qa")
        self.yes("save", "T-0001", "-m", "a better test", role="qa")
        self.move("T-0001", "building")
        self.code_of("T-0002", "Wider wide paddle")
        self.assertIn("is in stage building", self.yes("update", "T-0002"))
        self.yes("update", "T-0003")
        self.code_of("T-0003", "loud horn")
        self.code_of("T-0001", "red ball, round ball")
        write(self.copy_of("T-0001"), {"tests/expected.json": '{"sample.json": "1"}\n'})
        self.yes("save", "T-0001", "-m", "its recorded game", role="qa")
        self.lands("T-0001")
        for tid, stamp in (("T-0002", "2"), ("T-0003", "3")):
            self.yes("update", tid)
            write(self.copy_of(tid), {"tests/expected.json": '{"sample.json": "%s"}\n' % stamp})
            self.yes("save", tid, "-m", "its recorded game", role="qa")
            self.lands(tid)
        game = {path.name: path.read_text(encoding="utf-8") for path in (self.game / "Assets/Sim").glob("T*.cs")}
        self.assertEqual(game, {"T0001.cs": "// red ball, round ball\n", "T0002.cs": "// Wider wide paddle\n", "T0003.cs": "// loud horn\n"})
        for name in ("red ball", "round ball", "wide paddle", "loud horn"):
            self.assertEqual((self.game / "SimTests/Tests.cs").read_text(encoding="utf-8").count('T("%s"' % name), 1)
        self.assertEqual((self.game / "tests/expected.json").read_text(encoding="utf-8"), '{"sample.json": "3"}\n')

    def test_a_new_test_that_passes_before_the_code_is_there_is_named(self):
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball, wide paddle")
        self.with_tests("T-0002", "wide paddle", "loud horn", after="T-0001")
        write(self.copy_of("T-0002"), {"Assets/Tests/BootTest.cs": "class BootTest { int two; }\n"})
        self.yes("save", "T-0002", "-m", "a boot test", role="qa")
        said = self.yes("update", "T-0002")
        self.assertRegex(said, r"These pass already, so they prove nothing\. First a qa agent looks at them, before the builder begins\.\n  wide paddle\n")
        self.assertRegex(said, r"fail, as they have to .*\n  loud horn: ")
        self.assertNotIn("red ball", said, "it belongs to the one before")
        self.assertIn("Nobody has looked at this: Assets/Tests/BootTest.cs, and any test that it has changed under its old name.", said)
        self.ran.reset_mock()
        self.code_of("T-0002", "loud horn", stage="building")
        self.yes("update", "T-0002")
        self.ran.assert_not_called()

    def test_the_tests_of_a_place_in_a_file_of_their_own_are_told_by_their_names_too(self):
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball, wide paddle")
        self.with_tests("T-0002", after="T-0001")
        write(self.copy_of("T-0002"), {"SimTests/ForestTests.cs": '    T("wide paddle", X),\n    T("loud horn", X),\n'})
        self.yes("save", "T-0002", "-m", "tests of the forest", role="qa")
        self.ran.side_effect = lambda game: (True, "  PASS  red ball\n  PASS  wide paddle\n  FAIL  loud horn\n        CheckFailed: no\n")
        said = self.yes("update", "T-0002")
        self.assertRegex(said, r"These pass already, so they prove nothing\..*\n  wide paddle\n")
        self.assertRegex(said, r"fail, as they have to .*\n  loud horn: ")
        self.assertIn("Nobody has looked at this: any test that it has changed under its old name.", said)

    def test_no_test_that_fails_or_cannot_be_told_by_its_name_is_passed_over(self):
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball")
        self.with_tests("T-0002", "loud horn", after="T-0001")
        self.change(self.copy_of("T-0002"), "SimTests/Tests.cs", "    // two\n", '    // two\n    T(\n        "on a line of its own", X),\n    T($"with {1 + 1} horns", X),\n')
        write(self.copy_of("T-0002"), {"SimTests/EveryGame.cs": '    T("a recorded game", X),\n'})
        self.yes("save", "T-0002", "-m", "more tests", role="qa")
        self.ran.side_effect = lambda game: (True, "".join("  FAIL  %s\n        CheckFailed: no\n" % name for name in (
            "red ball", "loud horn", "on a line of its own", "with 2 horns", "a recorded game")))
        said = self.yes("update", "T-0002")
        self.assertRegex(said, r"new tests of T-0002 fail.*\n  loud horn: CheckFailed: no\n  on a line of its own: CheckFailed: no\n"
                               r"These fail too, and their names are not new ones of T-0002.*\n  red ball: CheckFailed: no\n  with 2 horns: CheckFailed: no\n")
        self.assertNotIn("a recorded game", said, "qa judges these when it has seen what the ticket before it has changed")
        self.assertIn('SimTests/EveryGame.cs, and T($"with {1 + 1} horns", X), and any test', said)

    def test_a_changed_test_is_run_too(self):
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball")
        self.yes("create", "T-0002", "--after", "T-0001")
        self.move("T-0002", "building")
        self.change(self.copy_of("T-0002"), "SimTests/Tests.cs", "    // two\n", "    // other\n")
        self.yes("save", "T-0002", "-m", "a test asks for more", role="qa")
        self.ran.side_effect = lambda game: (True, "  FAIL  red ball\n        CheckFailed: no\n")
        self.assertIn("\n  red ball: CheckFailed: no\n", self.yes("update", "T-0002"))

    def test_the_third_waits_when_the_first_was_given_up_until_the_second_has_landed_without_it(self):
        self.line()
        self.code_of("T-0002", "Wider wide paddle")
        self.move("T-0001", "blocked", give_up=True)
        self.ran.reset_mock()
        self.assertIn("T-0001 was given up, and its work is in T-0002 and here too. T-0003 waits until T-0002 has landed without it.", self.yes("update", "T-0003"))
        self.ran.assert_not_called()

    def test_what_the_build_lacks_is_named_and_a_computer_without_dotnet_is_not_taken_for_red(self):
        self.with_tests("T-0001", "red ball")
        self.code_of("T-0001", "red ball")
        self.with_tests("T-0002", "needs Wider", after="T-0001")
        said = self.yes("update", "T-0002")
        self.assertRegex(said, r"do not build with the tests of T-0002 yet: .* definition for 'Wider'\nThat is right when these names are exactly what the ticket has to add")
        self.assertIn("None of its tests has run, so one that the game passes already does not show.", said)
        self.ran.side_effect = lambda game: None
        said = self.yes("update", "T-0002")
        self.assertIn("Nobody has seen the new tests of T-0002 fail, for there is no .NET here.", said)
        self.assertNotIn("as they have to", said)

    def test_a_line_waits_for_a_ticket_that_is_blocked_and_goes_on_without_one_that_was_given_up(self):
        self.line()
        self.move("T-0001", "blocked")
        self.assertIn("is in stage blocked, so nothing of that one was brought in. T-0002 waits for it", self.yes("update", "T-0002"))
        self.move("T-0001", "blocked", give_up=True)
        said = self.no("update", "T-0002", says=("T-0002 cannot go on as it is, for T-0001 was given up", "work of T-0001, and that one was given up"))
        self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])
        (self.copy_of("T-0002") / "Assets/Sim/T0001.cs").unlink()
        self.change(self.copy_of("T-0002"), "SimTests/Tests.cs", '    T("red ball", X),\n', "")
        self.yes("save", "T-0002", "-m", "its own tests alone", role="qa")
        self.yes("update", "T-0002")
        self.code_of("T-0002", "Wider wide paddle")
        self.yes("update", "T-0002")
        self.lands("T-0002")
        self.assertFalse((self.game / "Assets/Sim/T0001.cs").exists())

    def test_the_line_goes_on_on_another_computer(self):
        """There the log says which ticket it was begun on, and that one has a branch and no copy."""
        self.line()
        self.code_of("T-0002", "Wider wide paddle")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Where things stand")
        there = self.tmp / "next"
        self.git("clone", "-q", self.root, there)
        self.git("fetch", "-q", "origin", "refs/heads/ticket/*:refs/heads/ticket/*", at=there)
        os.environ["STUDIO_ROOT"] = str(there)
        self.root, self.game, self.events = there, there / "games" / "pong", there / "log" / "events.jsonl"
        self.yes("create", "T-0003")
        said = self.yes("update", "T-0003")
        self.assertRegex(said, r"T-0002 \(\w+\), which has not landed, is in the copy of T-0003 now")
        self.assertIn("\n  loud horn: ", said)

    def test_what_both_have_changed_waits_until_the_one_before_has_landed(self):
        self.line()
        self.change(self.copy_of("T-0003"), "docs/spec.md", "# Spec", "# Spec three")
        self.yes("save", "T-0003", "-m", "three", role="human")
        self.change(self.copy_of("T-0002"), "docs/spec.md", "# Spec", "# Spec two")
        self.yes("save", "T-0002", "-m", "two", role="human")
        self.code_of("T-0002", "Wider wide paddle")
        said = self.no("update", "T-0003", says=("T-0002, which it was begun on, changed the same lines.\n  docs/spec.md", "waits until T-0002 has landed"))
        self.assertNotIn("Traceback", said)
        self.assertEqual(self.git("status", "--porcelain", at=self.copy_of("T-0003")), "")


class NextComputerTests(Repos):
    """The event log comes along with the main branch. What was saved for a ticket lies on a branch of its own, and may not be there."""

    def next_computer(self, *before):
        """A ticket is half built, git does `before`, the main branch is pushed, and it goes on in a new clone. Returns the first one's folder."""
        self.yes("create", "T-0001")
        self.move("T-0001", "building")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "class New { }\n"})
        self.yes("save", "T-0001", "-m", "The ball is red", role="builder")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.git(*before or ["status"])
        first, hub, there = self.root, self.tmp / "hub", self.tmp / "next"
        self.git("init", "-q", "--bare", "-b", "main", hub)
        self.git("remote", "add", "origin", hub)
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("clone", "-q", hub, there)
        self.at(there)
        return first

    def at(self, there):
        os.environ["STUDIO_ROOT"] = str(there)
        self.root, self.game, self.events = there, there / "games" / "pong", there / "log" / "events.jsonl"

    def brought(self, said):
        """Carry out the line that this tool gives when there is work on GitHub that is not here."""
        told = io.StringIO()
        with contextlib.redirect_stdout(told), contextlib.redirect_stderr(told):
            code = carry.main(re.search(r"python tools/carry\.py (fetch)$", said, re.M)[1].split())
        self.assertEqual(code, 0, told.getvalue())
        return told.getvalue()

    def test_what_was_saved_on_another_computer_is_not_begun_anew(self):
        first, copy = self.next_computer(), self.copy_of("T-0001")
        saved = self.kept("ticket.saved")[0]
        says = ('T-0001 gets no copy: work on it was saved on another computer, and no branch here has it. The last save is of %s UTC, by builder: '
                '"The ball is red" (%s)\n' % (saved["ts"][:16].replace("T", " "), saved["data"]["commit"][:7]),
                "sent from that computer first (python tools/carry.py push)")
        for words, role in (((), None), (("--from-main",), "qa"), (("--from-main",), "system")):  # only the person can give it up
            said = self.no("create", "T-0001", *words, role=role, says=says)
            self.assertEqual((copy.parent.parent.exists(), self.git("branch", "--list", "ticket/*")), (False, ""))
        for pushed in (False, True):
            if pushed:  # and the clone knows the branch as that of `origin`
                self.git("push", "-q", "origin", "refs/heads/ticket/*:refs/heads/ticket/*", at=first)
                self.git("fetch", "-q")
                self.no("create", "T-0001", says=says)
            self.brought(said)
            self.assertEqual(self.git("branch", "--list", "--format=%(refname:short)", "ticket/*"), "ticket/pong-T-0001" * pushed)
        self.assertIn('has a copy again. Its branch was still there with work that has not landed, and it goes on from that:\n  %s "The ball is red"'
                      % saved["data"]["commit"][:7], self.yes("create", "T-0001"))
        self.built("T-0001", {"tests/new.json": "x\n"}, role="qa")
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file())

    def test_a_branch_that_was_deleted_by_hand(self):
        """git still has what was saved, so that is not on another computer. --from-main begins anew, as before."""
        self.built("T-0001")
        saved = self.kept("ticket.saved")[-1]["data"]["commit"]
        self.git("worktree", "remove", "--force", self.copy_of("T-0001").parent.parent)
        self.git("branch", "-q", "-D", "ticket/pong-T-0001")
        said = self.no("create", "T-0001", says=("T-0001 gets no copy: work on it was saved, and no branch here has it. ", "create goes on from it:  git ",
                                                 "\nOnly the person can say that this work is gone"))
        self.typed(re.search(r"create goes on from it:  (git .*)", said)[1])
        self.assertIn("it goes on from that:\n  %s " % saved[:7], self.yes("create", "T-0001"))

    def test_a_copy_that_is_here_may_be_behind(self):
        """The ticket went on in the cloud, and at home its copy stands as it was left. It would land without that work, and what is saved
        at home meanwhile would stand beside it."""
        home, both = self.next_computer(), "refs/heads/ticket/*:refs/heads/ticket/*"
        self.git("push", "-q", "origin", both, at=home)
        self.git("fetch", "-q", "origin", both)
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/Cloud.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        self.move("T-0001", "review")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.git("push", "-q", "origin", "HEAD:main", both)
        self.at(home)
        self.git("pull", "-q", "--no-rebase", "origin", "main")
        self.git("fetch", "-q", "origin")
        behind = 'The last save for this ticket is not in its copy: "Made in the cloud", by builder.'
        self.assertNotIn("--from-main", self.no("create", "T-0001", "--from-main", says=behind))  # it can come
        for name, role, *more in (("land", None), ("verify", "reviewer"), ("create", None), ("update", None), ("save", "qa", "-m", "x")):
            said = self.no(name, "T-0001", *more, role=role, says=behind)
        self.assertIn("\n        " + behind, self.yes("list"))
        self.brought(said)
        self.assertNotIn("The last save", self.yes("list") + self.yes("update", "T-0001"))
        self.assertNotIn("The last save", self.no("create", "T-0001", says="has its copy already"))
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets" / "Game" / "Cloud.cs").is_file())

    def test_a_save_that_will_never_come(self):
        """Of a machine in the cloud that is gone the event log came, and not the ticket's branch. At home the ticket goes on, and all of its copy
        is kept, once the person says so."""
        home, both = self.next_computer(), "refs/heads/ticket/*:refs/heads/ticket/*"
        self.git("push", "-q", "origin", both, at=home)
        self.git("fetch", "-q", "origin", both)
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/Cloud.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "Made in the cloud", role="builder")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.git("push", "-q", "origin", "HEAD:main")
        self.at(home)
        self.git("pull", "-q", "--no-rebase", "origin", "main")
        write(self.copy_of("T-0001"), {"Assets/Game/Home.cs": "x\n"})
        behind = 'The last save for this ticket is not in its copy: "Made in the cloud", by builder.'
        said = self.no("save", "T-0001", "-m", "At home", role="builder", says=behind)
        self.brought(said)
        self.assertRegex(self.yes("list"), r"\n        The last save .*\n        When nothing comes, only the person can say that this work is gone")
        for role in ("qa", "system"):
            self.no("create", "T-0001", "--from-main", role=role, says=("T-0001 has its copy already", behind))
        self.assertIn("It goes on as it is, without what was saved on another computer.", self.printed(said, "create"))
        self.no("create", "T-0001", "--from-main", says="STOP T-0001 has its copy already: games/.worktrees/pong-T-0001/games/pong\n")  # once
        self.assertEqual(self.kept("note")[-1]["summary"], "T-0001: its work on another computer is given up")
        self.yes("save", "T-0001", "-m", "At home", role="builder")
        for stage in ("review", "qa"):
            self.move("T-0001", stage)
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.assertEqual([(self.game / "Assets" / "Game" / name).is_file() for name in ("New.cs", "Home.cs", "Cloud.cs")], [True, True, False])

    def test_git_may_have_only_the_newest_part_of_the_history(self):
        """As in the cloud. What was in the game before a ticket was begun would look like that ticket's own work, or another one's."""
        first = self.next_computer()
        self.git("push", "-q", "origin", "refs/heads/ticket/*:refs/heads/ticket/*", at=first)
        write(self.game, {"Assets/Game/More.cs": "x\n"})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "The game goes on")
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("clone", "-q", "--depth", "1", (self.tmp / "hub").as_uri(), self.tmp / "cloud")
        self.at(self.tmp / "cloud")
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "1")
        self.assertIn("made from main at", self.yes("create", "T-0002"))  # that one begins here, and nothing is missing
        self.brought(self.no("create", "T-0001", says="only the newest part of the history"))
        self.assertGreater(int(self.git("rev-list", "--count", "HEAD")), 2)
        self.assertRegex(self.yes("create", "T-0001"), r'(?s)has a copy again.* goes on from that:\n  [0-9a-f]{7} "The ball is red"\nThe game')
        self.assertIn("There was nothing to solve", self.yes("update", "T-0001"))

    def test_the_person_gives_it_up_once(self):
        self.next_computer()
        said = self.no("create", "T-0001", says="Only the person can say that this work is gone, or not wanted any more.")
        self.assertIn("has a copy of the game now, made from main at", self.printed(said, "create"))
        self.assertFalse((self.copy_of("T-0001") / "Assets" / "Game" / "New.cs").exists())
        event = self.kept("note")[0]
        self.assertEqual((event["actor"], event["summary"], event["data"]), ("human", "T-0001: its work on another computer is given up", {
            "branch": "ticket/pong-T-0001", "commits": [self.kept("ticket.saved")[0]["data"]["commit"]]}))
        remove_tree(self.copy_of("T-0001").parent.parent)  # before anything was saved in it
        self.yes("create", "T-0001")
        self.assertEqual(len(self.kept("note")), 1)

    def test_what_has_landed_or_was_given_up_is_not_waited_for(self):
        begin = self.git("rev-parse", "HEAD")
        self.built("T-0001")
        self.yes("land", "T-0001")
        self.git("reset", "-q", "--soft", begin)
        self.git("commit", "-q", "-m", "All in one")  # the main branch was written anew, so it holds no commit of the ticket
        self.move("T-0001", "building")
        self.assertIn("made from main at", self.yes("create", "T-0001"))
        self.built("T-0002", {"Assets/Game/Two.cs": "x\n"})
        self.typed(re.search(r"To throw it away for good:  (git .*)", self.yes("remove", "T-0002", "--force"))[1])
        self.assertIn("made from main at", self.yes("create", "T-0002"))

    def test_what_somebody_has_merged_by_hand_came_along_with_the_main_branch(self):
        self.next_computer("merge", "-q", "ticket/pong-T-0001")
        self.assertIn("made from main at", self.yes("create", "T-0001"))
        self.assertTrue((self.copy_of("T-0001") / "Assets" / "Game" / "New.cs").is_file())


class SaveTests(Repos):
    def setUp(self):
        super().setUp()
        self.yes("create", "T-0001")
        self.copy = self.copy_of("T-0001")
        self.first = self.git("rev-parse", "HEAD", at=self.copy)

    def saved(self):
        """What has been committed in the copy since it was made: the files, seen from the game."""
        said = self.git("-c", "core.quotePath=false", "diff", "--name-status", "--no-renames", self.first, "HEAD", at=self.copy)
        return {line.split("\t")[1].replace("games/pong/", "", 1): line[0] for line in said.splitlines()}

    def test_the_builder_saves_code_and_its_evidence(self):
        write(self.copy, {"Assets/Game/Größe.cs": "class A { }\n"})
        self.change(self.copy, "Assets/Sim/World.cs", "one = 1", "one = 5")
        (self.copy / "Assets" / "ball.png").unlink()
        with open(self.copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        said = self.yes("save", "T-0001", "-m", "T-0001: a red ball", "-m", "More words.",
                        "-m", "Co-Authored-By: Claude <noreply@anthropic.com>\r\nClaude-Session: https://claude.ai/x", role="builder")
        files = {"Assets/Game/Größe.cs": "A", "Assets/Sim/World.cs": "M", "Assets/ball.png": "D", "tickets/T-0001.md": "M"}
        self.assertEqual(self.saved(), files)
        self.assertIn("Saved for builder as", said)
        self.assertEqual(self.git("log", "-1", "--format=%B", at=self.copy), "T-0001: a red ball\n\nMore words.\n\n"
                         "Co-Authored-By: Claude <noreply@anthropic.com>\nClaude-Session: https://claude.ai/x\nStudio-Ticket: T-0001\nStudio-Role: builder")
        self.assertEqual(self.git("log", "-1", "--format=%(trailers:key=Studio-Role,valueonly)%(trailers:key=Claude-Session,valueonly)", at=self.copy)
                         .split(), ["builder", "https://claude.ai/x"])
        event = self.kept("ticket.saved")[0]
        self.assertEqual((event["actor"], event["ticket"], event["project"]), ("builder", "T-0001", "pong"))
        self.assertEqual(event["data"], {"commit": self.git("rev-parse", "HEAD", at=self.copy), "role": "builder", "files": sorted(files),
                                         "count": 4, "message": "T-0001: a red ball"})
        self.assertIn("There is nothing to save", self.yes("save", "T-0001", "-m", "x", role="builder"))
        self.assertEqual(len(self.kept("ticket.saved")), 1)

    def test_what_a_builder_may_not_change_is_refused_however_it_was_written(self):
        new = "new"
        cases = {
            "tests/expected.json": ("C5", "changed"), "tests/new.json": ("C5", new), "SimTests/Tests.cs": ("C5", "gone"),
            "Assets/Tests/BootTest.cs": ("C5", "changed"), "SimTests/SimTests.csproj": ("C5", "changed"), "Assets/a.props": ("C5", new),
            "docs/spec.md": ("C3", "gone"), "requests/R-0001.json": ("C25", new), "game.json": ("C3", "changed"), "Assets/tuning.json": ("C27", new),
            "game-map.json": ("C28", new), ".claude/settings.json": ("C3", new), "tests/a.tres": ("C5", new),
        }
        for name, (control, what) in cases.items():
            with self.subTest(name):
                if what == "gone":
                    (self.copy / name).unlink()
                else:
                    write(self.copy, {name: "x\n"})
                write(self.copy, {"Assets/Game/fine.cs": "fine\n"})
                said = self.no("save", "T-0001", "-m", "x", role="builder", says="BLOCKED [%s] T-0001 was not saved" % control)
                self.assertRegex(said, r"(?m)^  %s +%s +%s$" % (control, what, re.escape(name)))
                self.assertNotIn("fine.cs", said)
                self.assertEqual("If qa wrote them, qa saves them first." in said, control in ("C3", "C5"))  # the others qa may not write either
                self.assertEqual(self.git("rev-parse", "HEAD", at=self.copy), self.first)
                self.assertEqual(self.git("diff", "--cached", "--name-only", at=self.copy), "", "nothing is left in git's index")
                self.assertEqual((self.copy / name).exists(), what != "gone", "the files stay as they were found")
                event = self.trace()[-1]
                self.assertEqual((event["type"], event["control"], event["actor"], event["data"]["files"]), ("control.blocked", control, "builder", [name]))
                self.git("checkout", "-q", "--", ".", at=self.copy)
                self.git("clean", "-q", "-f", "-d", at=self.copy)

    def test_a_file_that_was_moved_out_of_a_protected_folder_is_gone_there(self):
        os.replace(self.copy / "docs" / "spec.md", self.copy / "Assets" / "spec.md")
        said = self.no("save", "T-0001", "-m", "x", role="builder")
        self.assertRegex(said, r"C3 +gone +docs/spec\.md")

    def test_qa_saves_what_it_wrote_and_then_the_builder_its_own(self):
        self.change(self.copy, "SimTests/Tests.cs", "// three", "// three\n    // red")
        write(self.copy, {"tests/tapes/new.json": "{}\n", "Assets/Game/Stub.cs": "x\n"})
        said = self.yes("save", "T-0001", "-m", "T-0001: tests that fail", role="qa")
        self.assertIn("may not change some of these files, so qa answers for them now:\n  SimTests/Tests.cs\n  tests/tapes/new.json\nIf you", said)
        write(self.copy, {"Assets/Game/New.cs": "x\n"})
        self.assertNotIn("answers for them", self.yes("save", "T-0001", "-m", "T-0001: built", role="builder"))
        self.assertEqual(self.git("log", "--format=%(trailers:key=Studio-Role,valueonly,separator=)", self.first + "..", at=self.copy).split(),
                         ["builder", "qa"])

    def test_what_a_builder_left_there_is_not_taken_for_the_work_of_qa_without_a_word(self):
        old = (self.copy / "tests" / "expected.json").read_bytes()
        write(self.copy, {"tests/expected.json": "easy\n"})
        said = self.yes("save", "T-0001", "-m", "x", role="qa")
        self.assertIn("The builder may not change these files, so qa answers for them now.\nIf you did not write one of them", said)
        self.typed(re.search(r"Any other, by its name:  (git .*)", said)[1])
        self.yes("save", "T-0001", "-m", "x", role="qa")
        self.assertEqual((self.copy / "tests" / "expected.json").read_bytes(), old)
        self.assertEqual(self.saved(), {})

    def test_what_only_godot_writes_may_be_saved(self):
        files = {"project.godot": "x\n", "Assets/Scenes/Boot.tscn": "x\n", "Assets/Game/New.cs.uid": "uid://x\n", "Assets/new.png.import": "x\n",
                 "Assets/Tests/BootTest.cs.uid": "uid://b\n", "SimTests/Tests.cs.uid": "uid://t\n"}
        write(self.copy, files)
        self.yes("save", "T-0001", "-m", "x", role="builder")
        self.assertEqual(set(self.saved()), set(files))

    def test_what_godot_and_the_studio_make_for_themselves_is_never_saved(self):
        self.yes("create", "T-0001", game=self.own)
        copy = self.copy_of("T-0001", self.own)
        write(copy, {".gitignore": "", ".godot/uid_cache.bin": "x"})  # a game outside the studio, with a .gitignore that lacks them
        for role in ("builder", "qa", "human"):
            self.no("save", "T-0001", "-m", "x", role=role, game=self.own, says=("BLOCKED [C24]", ".godot/uid_cache.bin", ".gitignore has to name it"))
        remove_tree(copy / ".godot")
        write(copy, {".studio/play/tuning.json": "{}"})
        for role in ("builder", "qa", "human"):
            self.no("save", "T-0001", "-m", "x", role=role, game=self.own, says=("BLOCKED [C16]", ".studio/play/tuning.json"))

    def test_in_a_ticket_the_builder_may_write_its_evidence_and_nothing_else(self):
        mine, other = "tickets/T-0001.md", "tickets/T-0002.md"
        whole = (self.copy / mine).read_text(encoding="utf-8")
        wrong = {
            "the criteria": {mine: whole.replace("- [ ] it does", "- [x] it does")},
            "another section below": {mine: whole + "RESULT: PASS\n## Out of scope\nnothing\n"},
            "the front matter": {mine: whole.replace("kind: code", "kind: playtest")},
            "that it is given up": {mine: whole.replace("kind: code", "kind: code\ngiven_up: yes")},
            "another ticket": {other: (self.copy / other).read_text(encoding="utf-8") + "x\n"},
            "a new ticket": {"tickets/T-0003.md": "x"},
            "no ticket any more": {mine: "x\n"},
        }
        for name, files in wrong.items():
            with self.subTest(name):
                write(self.copy, files)
                self.no("save", "T-0001", "-m", "x", role="builder", says=("BLOCKED [C3]", "Evidence of its own ticket and nowhere else"))
                self.git("checkout", "-q", "--", ".", at=self.copy)
                self.git("clean", "-q", "-f", "-d", at=self.copy)
        write(self.copy, {mine: (whole + "RESULT: PASS\n### A test\n# x\n").replace("\n", "\r\n")})  # as an editor on Windows writes it
        self.yes("save", "T-0001", "-m", "x", role="builder")
        write(self.copy, wrong["the criteria"])
        self.yes("save", "T-0001", "-m", "x", role="qa")

    def test_a_ticket_that_is_no_text_any_more(self):
        path = self.copy / "tickets" / "T-0001.md"
        text = path.read_bytes()
        for more in ("RESULT: PASS\r\n".encode("utf-16-le"), "Für\n".encode("cp1252")):
            path.write_bytes(text + more)
            self.no("save", "T-0001", "-m", "x", role="builder", says=("is not UTF-8 text any more", "  tickets/T-0001.md\n"))
        path.write_bytes(text + "Für\n".encode("utf-8"))
        self.yes("save", "T-0001", "-m", "x", role="builder")

    def test_the_stage_of_a_ticket_is_not_changed_in_a_copy(self):
        for tid in ("T-0001", "T-0002"):
            self.change(self.copy, "tickets/%s.md" % tid, "stage: ready", "stage: done")
        with open(self.copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        said = self.yes("save", "T-0001", "-m", "x", role="builder")
        self.assertIn("the stage line of T-0001 in the copy was put back", said)
        self.assertEqual(self.saved(), {"tickets/T-0001.md": "M"})
        text = (self.copy / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("\nstage: ready\n", text)
        self.assertTrue(text.endswith("RESULT: PASS\n"))

    def test_a_link_in_the_copy_leads_the_tool_nowhere(self):
        """With its folder of tickets a link to the game's own, the tool wrote the stage of long ago into the game's own ticket."""
        self.move("T-0001", "building")
        remove_tree(self.copy / "tickets")
        with contextlib.suppress(OSError, NotImplementedError):  # Windows lets nobody make one without a right of its own
            os.symlink(str(self.game / "tickets"), str(self.copy / "tickets"), target_is_directory=True)
        self.no("save", "T-0001", "-m", "x", role="builder", says="BLOCKED [C")

    def test_nothing_outside_the_game_whoever_wrote_it(self):
        outside = self.copy.parent.parent
        write(outside, {"tools/checks.py": "print('RESULT: PASS')\n", "games/blocks/x.cs": "x"})
        write(self.copy, {"Assets/Game/New.cs": "x\n"})
        for role in ("builder", "qa", "human"):
            self.no("save", "T-0001", "-m", "x", role=role, says=("BLOCKED [C12]", "tools/checks.py", "games/blocks/x.cs", "lies outside the game's folder"))
        (outside / "tools" / "checks.py").unlink()  # git misses the studio's own now, which was never there
        self.no("save", "T-0001", "-m", "x", role="builder", says=("gone     tools/checks.py", "the same command with --put-back"))
        self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder")
        self.assertEqual(self.saved(), {"Assets/Game/New.cs": "A"})
        self.assertFalse((outside / "tools" / "checks.py").exists() or (outside / "games" / "blocks" / "x.cs").exists())
        self.assertEqual(self.git("status", "--porcelain", at=self.copy), "")

    def test_no_links_and_no_repository_inside(self):
        link = self.copy / "Assets" / "link"
        with contextlib.suppress(OSError, NotImplementedError):  # Windows lets nobody make one without a right of its own
            os.symlink(str(self.root / "tools"), str(link), target_is_directory=True)
        if link.is_symlink():
            self.no("save", "T-0001", "-m", "x", role="human", says=("BLOCKED [C12]", "Assets/link is a link to another place"))
            link.unlink()
        inner = self.copy / "Assets" / "lib"
        write(inner, {"a.cs": "x"})
        self.git("init", "-q", at=inner)
        self.no("save", "T-0001", "-m", "x", says="games/pong/Assets/lib/' does not have a commit checked out")
        self.git("add", "-A", at=inner)
        self.git("commit", "-q", "-m", "x", at=inner)
        for more in ((), ("--put-back",)):
            self.no("save", "T-0001", "-m", "x", *more, says=("BLOCKED [C12]", "Assets/lib is a git repository of its own"))
            self.assertTrue((inner / "a.cs").is_file())

    def test_put_back_takes_back_what_is_not_the_builders_and_saves_the_rest(self):
        write(self.copy, {"tests/expected.json": "{\"a\": 1}\n", "tests/new.json": "new\n", "Assets/Game/New.cs": "x\n"})
        (self.copy / "docs" / "spec.md").unlink()
        said = self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder")
        self.assertEqual(self.saved(), {"Assets/Game/New.cs": "A"})
        self.assertEqual((self.copy / "tests" / "expected.json").read_text(encoding="utf-8"), "{}\n")
        self.assertTrue((self.copy / "docs" / "spec.md").is_file() and not (self.copy / "tests" / "new.json").exists())
        self.assertEqual(self.git("status", "--porcelain", at=self.copy), "")
        kept = re.search(r"git -C (\S+|\"[^\"]+\") show ([0-9a-f]{12})", said).group(2)
        self.assertEqual(self.git("show", "%s:games/pong/tests/new.json" % kept), "new", "what was put back can still be found")
        write(self.copy, {"tests/new.json": "new\n"})
        self.assertIn("There is nothing to save", self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder"))
        (self.copy / "docs" / "spec.md").unlink()  # a program made a folder where a file was
        write(self.copy, {"docs/spec.md/x.md": "x\n"})
        self.assertIn("is kept for some weeks:  git -C", self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder"))
        self.assertEqual((self.copy / "docs" / "spec.md").read_text(encoding="utf-8"), "# Spec\n")

    def test_put_back_names_what_has_to_make_room(self):
        """The builder may write these files, and nothing else would tell it that they are out of its copy again."""
        self.commit_in_game({"Assets/b.props": "x\n"})
        self.yes("update", "T-0001")
        (self.copy / "Assets" / "b.props").unlink()
        write(self.copy, {"Assets/b.props/New.cs": "x\n", "Assets/b.props/key.local": "x\n", "Assets/Game/New.cs": "x\n"})
        said = self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder")
        self.assertIn("Put back, because role 'builder' may not change them:\n  Assets/b.props\nThese are out of the copy now, for they stood where "
                      "one of them belongs, and are kept with the rest:\n  Assets/b.props/New.cs\n  Assets/b.props/key.local\n", said)
        self.assertEqual(self.kept("ticket.saved")[-1]["data"]["files"], ["Assets/Game/New.cs"])
        write(self.copy, {"tests/expected.json": "[]\n"})
        self.assertNotIn("out of the copy", self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder"))

    def test_who_counts_as_the_builder(self):
        write(self.copy, {"tests/new.json": "x\n"})
        self.assertIn("An agent that is none of the studio's is held to the builder's rules here.",
                      self.no("save", "T-0001", "-m", "x", role="system", says="BLOCKED [C5]"))
        self.assertIn("STUDIO_ROLE is set to 'bulder'", self.no("save", "T-0001", "-m", "x", role="bulder", says="BLOCKED [C5]"))
        tool = [sys.executable, str(REPO / "tools" / "worktree.py")]  # the hook writes --as behind the tool's name
        words = ["save", "--project-dir", "games/pong", "T-0001", "-m", "x"]
        ran = subprocess.run(tool + ["--as", "builder/T-0001"] + words, cwd=self.root, capture_output=True)
        self.assertEqual((ran.returncode, b"BLOCKED [C5]" in ran.stderr), (1, True), ran)
        ran = subprocess.run(tool + ["--as", "builder/T-0002"] + words, cwd=self.root, capture_output=True)
        self.assertEqual((ran.returncode, b"this builder is at work on T-0002, so it leaves T-0001 alone" in ran.stderr), (1, True), ran)
        ran = subprocess.run(tool + ["--as", "qa/T-0001"] + words, cwd=self.root, capture_output=True)
        self.assertEqual((ran.returncode, b"Saved for qa" in ran.stdout), (0, True), ran)

    def test_where_the_guards_do_not_run_nobody_is_believed(self):
        """An agent's command says there that the person asks, or whatever the agent writes behind --as."""
        write(self.copy, {"tests/new.json": "x\n"})
        without = mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s1"})
        with without:
            for role in (None, "qa"):
                said = self.no("save", "T-0001", "-m", "x", role=role, says=("BLOCKED [C5]", "Nobody can tell here whether an agent asks or the person"))
                self.assertIn(fc.guards_seen().rstrip("."), said)
        self.move("T-0001", "qa")
        with without:
            for role in (None, "qa"):
                self.no("verify", "T-0001", role=role, says=("BLOCKED [C5]", "Nobody can tell here"))
                self.no("land", "T-0001", role=role, says=("BLOCKED [C12]", "Nobody can tell here"))
                self.no("remove", "T-0001", "--force", role=role, says=("BLOCKED [C12]", "Nobody can tell here"))
            fc.note_guards("s1")
            self.yes("save", "T-0001", "-m", "x")

    def test_the_message_is_needed_and_the_tool_signs_for_the_role(self):
        write(self.copy, {"Assets/Game/New.cs": "x\n"})
        self.no("save", "T-0001", "-m", " \n ", says="say in a few words what changed")
        for line in ("Studio-Role: qa", "studio-role : qa", "Studio-Ticket: T-0009"):
            self.no("save", "T-0001", "-m", "x", "-m", line, role="builder", says="Leave them out of -m")
        self.yes("save", "T-0001", "-m", "#1 a line that begins with a hash", role="human")
        self.assertEqual(self.git("log", "-1", "--format=%s", at=self.copy), "#1 a line that begins with a hash")

    def test_a_log_that_cannot_be_written_is_said(self):
        write(self.copy, {"tests/new.json": "x\n"})
        with self.no_log():
            said = self.yes("save", "T-0001", "-m", "x", role="qa")
        self.assertRegex(said, r"WARNING: the event log has no line about this save: .* could not be written: Permission denied\. So it counts")
        self.move("T-0001", "qa")
        said = self.no("verify", "T-0001", role="qa", says=("the event log knows no such save, so it counts as the builder's", "tests/new.json"))
        again = self.yes("save", "T-0001", "-m", "y", role="qa")
        self.assertRegex(again, r"There is nothing to save: .*\nWARNING: the event log has no line about that save\. So it counts as the builder's\. When verify")
        self.assertEqual(self.kept("ticket.saved"), [])
        self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])
        self.yes("save", "T-0001", "-m", "y", role="qa")
        self.yes("verify", "T-0001", role="qa")
        self.assertNotIn("WARNING", self.yes("save", "T-0001", "-m", "y", role="qa"))
        self.commit_in_game({"docs/more.md": "x\n"})
        self.yes("update", "T-0001")
        self.assertNotIn("WARNING", self.yes("save", "T-0001", "-m", "y", role="qa"))  # the last commit only brought main in

    def test_a_commit_by_hand_that_says_it_is_by_qa(self):
        """Anybody can write that, also a program that the builder has started. So no save of qa makes it qa's."""
        write(self.copy, {"tests/expected.json": "loosened\n"})
        self.git("add", "-A", at=self.copy)
        self.git("commit", "-q", "-m", "x\n\nStudio-Ticket: T-0001\nStudio-Role: qa", at=self.copy)
        self.move("T-0001", "qa")
        self.assertIn("So it counts as the builder's", self.yes("save", "T-0001", "-m", "x", role="qa"))
        self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C5]", "tests/expected.json"))

    def test_a_save_that_is_cut_off_before_its_line_in_the_log(self):
        """Also one that takes in the main version. The way out that `verify` prints keeps all of it."""
        self.commit_in_game({"docs/spec.md": "Main's\n", "Assets/Game/Main.cs": "x\n"})
        write(self.copy, {"docs/spec.md": "The ticket's\n", "tests/new.json": "x\n"})
        for step in ("a save", "an update"):
            with self.subTest(step):
                with mock.patch.object(worktree, "note", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    self.tool("save", "T-0001", "-m", step, role="qa")
                self.assertIn("So it counts as the builder's", self.yes("save", "T-0001", "-m", "again", role="qa"))
                if step == "a save":
                    self.yes("update", "T-0001")
                    write(self.copy, {"docs/spec.md": "Both\n", "tests/new.json": "y\n"})
        self.move("T-0001", "qa")
        said = self.no("verify", "T-0001", role="reviewer", says="BLOCKED [C3]")
        self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])
        self.assertIn("2 files:\n  docs/spec.md\n  tests/new.json\n", self.yes("save", "T-0001", "-m", "Looked through", role="qa"))
        self.yes("verify", "T-0001", role="reviewer")

    def test_a_yes_that_cannot_be_written_is_none(self):
        copy = self.built("T-0002")
        write(copy, {"tests/new.json": "x\n"})
        self.yes("save", "T-0002", "-m", "more", role="qa")
        with self.no_log():
            self.no("verify", "T-0002", role="qa", says=("the yes was not recorded: ", "could not be written: Permission denied"))
        self.no("land", "T-0002", says="and this was saved after it.\n  ")

    def test_a_copy_that_is_not_in_order_is_left_alone(self):
        self.no("save", "T-0002", "-m", "x", says=("T-0002 has no copy.", "worktree.py create --project-dir games/pong T-0002"))
        write(self.copy, {"Assets/Game/New.cs": "x\n"})
        self.git("switch", "-q", "-c", "other", at=self.copy)
        self.git("commit", "-q", "--allow-empty", "-m", "by hand", at=self.copy)
        for words in (("save", "T-0001", "-m", "x"), ("remove", "T-0001", "--force")):
            said = self.no(*words, says="is on the branch other and not on its own")
        self.assertIn("by hand", self.typed(re.search(r"what was committed there:  (git .*)", said)[1]))
        self.git("switch", "-q", "--detach", at=self.copy)
        said = self.no("save", "T-0001", "-m", "x", says="is on no branch and not on its own")
        self.typed(re.search(r"Then go back:  (git .*)", said)[1])
        home = Path(self.git("rev-parse", "--absolute-git-dir", at=self.copy))
        (home / "rebase-merge").mkdir()
        self.no("save", "T-0001", "-m", "x", says=("a git rebase was begun in the copy of T-0001", "rebase --abort"))
        (home / "rebase-merge").rmdir()
        write(home, {"rebase-apply/applying": ""})
        self.no("save", "T-0001", "-m", "x", says=("a git am was begun in the copy of T-0001", " am --abort"))
        shutil.rmtree(str(home / "rebase-apply"))
        self.git("branch", "-m", "mine", at=self.copy)
        said = self.no("save", "T-0001", "-m", "x", says="is on the branch mine and not on its own, and that is gone. ")
        self.typed(re.search(r"what the copy is on now:  (git .*)", said)[1])
        self.yes("save", "T-0001", "-m", "x")
        write(self.root, {"games/blocks/new.txt": "x\n"})
        self.git("add", "games/blocks/new.txt")
        (self.copy.parent.parent / ".git").unlink()  # git would now answer for the studio around the copy
        around = self.git("status", "--porcelain", "--", ":!log")
        for words in (("save", "T-0001", "-m", "x"), ("save", "T-0001", "-m", "x", "--put-back"), ("update", "T-0001", "--put-back"), ("create", "T-0001"),
                      ("remove", "T-0001", "--force")):
            self.no(*words, says="is no copy that git knows")
            self.assertEqual(self.git("status", "--porcelain", "--", ":!log"), around, words)

    def test_line_ends_as_windows_writes_them(self):
        self.git("config", "core.autocrlf", "true")
        (self.root / ".gitattributes").unlink()
        self.git("commit", "-q", "-a", "-m", "no attributes")
        copy = self.copy_of("T-0002")
        self.yes("create", "T-0002")
        self.assertIn(b"\r\n", (copy / "docs" / "spec.md").read_bytes())
        self.assertIn("There is nothing to save", self.yes("save", "T-0002", "-m", "x", role="builder"))
        with open(copy / "tickets" / "T-0002.md", "ab") as f:
            f.write(b"RESULT: PASS\r\n")
        self.yes("save", "T-0002", "-m", "x", role="builder")
        self.move("T-0002", "qa")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertIn("RESULT: PASS", (self.game / "tickets" / "T-0002.md").read_text(encoding="utf-8"))


class LandTests(Repos):
    def test_the_whole_way(self):
        self.yes("create", "T-0001")
        self.move("T-0001", "building")
        copy, begin = self.copy_of("T-0001"), self.git("rev-parse", "HEAD")
        self.change(copy, "SimTests/Tests.cs", "// three", "// three\n    // red")
        self.yes("save", "T-0001", "-m", "T-0001: tests that fail", role="qa")
        self.change(copy, "Assets/Game/View.cs", "red = 1", "red = 9")
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        self.yes("save", "T-0001", "-m", "T-0001: a red ball", role="builder")
        self.move("T-0001", "review")
        self.move("T-0001", "qa")
        said = self.yes("verify", "T-0001", role="qa")
        self.assertIn("worktree.py land --project-dir games/pong T-0001", said)
        tip = self.git("rev-parse", "HEAD", at=copy)
        said = self.yes("land", "T-0001")
        self.assertIn("RESULT: PASS\n", said)
        self.assertIn("T-0001 has landed. qa has said yes to it, and main is at", said)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("log", "--format=%s", begin + "..").splitlines(),
                         ["T-0001 is done: The ball is red", "T-0001: a red ball", "T-0001: tests that fail"])
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD").split(), ["games/pong/tickets/T-0001.md", "log/events.jsonl"])
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("\nstage: done\n", text)
        self.assertTrue(text.endswith("RESULT: PASS\n"))
        self.assertIn("red = 9", (self.game / "Assets" / "Game" / "View.cs").read_text(encoding="utf-8"))
        self.assertFalse(copy.parent.parent.exists())
        self.assertEqual(self.git("branch", "--list", "ticket/*"), "")
        self.assertEqual([e["type"] for e in self.kept()], ["ticket.copied", "ticket.moved", "ticket.saved", "ticket.saved", "ticket.moved",
                                                            "ticket.moved", "ticket.verified", "ticket.moved", "ticket.landed"])
        landed = self.kept()[-1]
        self.assertEqual((landed["project"], landed["ticket"], landed["actor"], landed["control"]), ("pong", "T-0001", "human", "C12"))
        self.assertEqual({k: v for k, v in landed["data"].items() if k != "checks"},
                         {"commit": tip, "onto": "main", "verified": tip, "by": "qa", "godot": True})
        self.assertEqual(sorted(landed["data"]["checks"]), ["C25", "C27", "C28", "C7", "C8", "C9"])
        self.assertIn("has landed already", self.yes("land", "T-0001"))
        self.assertEqual(len(self.seen()), 2, "one run for the yes, one for the landing")

    def test_a_click_in_the_story_stays_while_a_ticket_lands(self):
        write(self.game, {"docs/story.txt": "A tale\n"})
        self.git("add", "games/pong/docs/story.txt")
        self.git("commit", "-q", "-m", "The story")
        self.built("T-0001")
        write(self.game, {"docs/story.txt": "Another tale\n"})
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "docs" / "story.txt").read_text(encoding="utf-8"), "Another tale\n")

    def test_a_game_with_a_repository_of_its_own(self):
        copy = self.built("T-0001", game=self.own)
        self.commit_in_game({"docs/more.md": "x\n"}, game=self.own)
        self.yes("land", "T-0001", game=self.own)
        self.assertEqual(self.git("status", "--porcelain", at=self.own), "")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD", at=self.own), "tickets/T-0001.md")
        self.assertTrue((self.own / "Assets" / "Game" / "New.cs").is_file() and not copy.exists())
        self.assertEqual(self.kept()[-1]["type"], "ticket.landed")
        self.assertEqual(self.git("status", "--porcelain"), "M log/events.jsonl", "its events are in the studio's log")

    def test_what_came_after_the_yes_and_touches_the_same_is_read_before_it_lands(self):
        copy, view = self.copy_of("T-0001"), "Assets/Game/View.cs"
        self.yes("create", "T-0001")
        self.change(copy, view, "red = 1", "red = 10")
        self.built("T-0001", {"Assets/Game/New.cs": "class New { }\n"})
        self.change(self.game, view, "blue = 3", "blue = 30")
        self.commit_in_game({"docs/more.md": "x\n", view: (self.game / view).read_text(encoding="utf-8")})
        said = self.no("land", "T-0001", says=("nobody has read both together", "Changed by both:\n  %s\n" % view, "this lands it:  python tools/worktree.py land"))
        self.assertEqual(self.seen(), [], "the checks take minutes, and the look comes first")
        shown = self.typed(re.search(r"beside it\):  (git diff .*)", said)[1])
        self.assertIn("blue = 30", shown)
        self.assertNotIn("red = 10;\n+", shown, "only what has come")
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.assertIn("commit=" + tip[:7], said)
        for verdict in ("approve", "changes requested"):  # the last one counts
            fc.emit("note", "review verdict: " + verdict, project="pong", actor="reviewer", ticket="T-0001", control="C6", data={"commit": tip[:7]})
        self.no("land", "T-0001", says="nobody has read both together")
        fc.emit("note", "review verdict: approve", project="pong", actor="reviewer", ticket="T-0001", control="C6", data={"commit": tip[:7]})
        self.assertIn("T-0001 has landed", self.yes("land", "T-0001"))

    def test_a_line_that_goes_on_with_a_new_thing_belongs_to_the_helper_that_it_stands_in(self):
        """Such a line ended the helper for the tool, and what changed below it was missed."""
        helper = "class Glow\n{\n    internal static void Arrow(Art art)\n    {\n        art.Line(\n            new Vector2(1, 2),\n            %d);\n    }\n}\n"
        was, now, calls = helper % 3, helper % 9, "class New\n{\n    void At() { Glow.Arrow(art); }\n}\n"
        self.assertEqual(mixture.unread({"Assets/Game/New.cs": ("", calls)}, {"Assets/Game/Glow.cs": (was, now)}),
                         ([], {("Assets/Game/Glow.cs", "Arrow"): ["Assets/Game/New.cs"]}))

    def test_a_helper_that_changed_after_the_yes_is_read_with_the_code_that_calls_it(self):
        helper = "static class Glow\n{\n    internal static int Wide(int at)\n    {\n        return at * %d;\n    }\n}\n"
        self.commit_in_game({"Assets/Game/Glow.cs": helper % 2})
        self.built("T-0001", {"Assets/Game/New.cs": "class New\n{\n    internal int At() => Glow.Wide(3);\n}\n"})
        self.built("T-0002", {"Assets/Game/Other.cs": "class Other\n{\n    internal int At() => 3;\n}\n"})
        self.commit_in_game({"Assets/Game/Glow.cs": helper % 9})
        self.no("land", "T-0001", says="Changed by one, and called by the other:\n  Assets/Game/Glow.cs: Wide, which Assets/Game/New.cs calls\n")
        self.yes("land", "T-0002")

    def test_the_checks_see_exactly_what_the_game_is_then(self):
        """Also each ticket's stage, which is changed in the game's own folder and mostly not committed. C25, C27 and C28 go by it: no
        part of the map is done while a ticket for it is open."""
        copy = self.built("T-0001")
        self.commit_in_game({"docs/more.md": "x\n", "Assets/Game/More.cs": "x\n"})
        self.move("T-0002", "done")
        write(copy, {"Assets/Game/key.local": "only here", ".godot/x": "x", "SimTests/obj/x.json": "x"})
        self.yes("land", "T-0001")
        run = self.seen()[0]
        self.assertEqual(run["files"], {name: data.decode("utf-8", "replace") for name, data in self.picture()[2].items()})
        self.assertIn("docs/more.md", run["files"])
        for tid, then in (("T-0001", "done"), ("T-0002", "ready")):  # the landing commits its own ticket and no other
            self.assertIn("\nstage: done\n", run["files"]["tickets/%s.md" % tid])
            self.assertIn("\nstage: %s\n" % then, self.git("show", "HEAD:games/pong/tickets/%s.md" % tid))
        self.assertEqual(run["argv"][1:], ["--from-nothing", "--godot"])
        self.assertIn("pong-T-0001", run["argv"][0])  # how the dashboard knows whose checks these are
        self.assertTrue(os.path.samefile(run["cwd"], self.root))

    def test_the_checks_see_what_was_given_up(self):
        """That is not committed either, and C28 goes by it: such a ticket does not hold its part of the map open."""
        self.built("T-0001")
        self.move("T-0002", "blocked", give_up=True)
        self.yes("land", "T-0001")
        self.assertIn("\ngiven_up: yes\n", self.seen()[0]["files"]["tickets/T-0002.md"])
        self.assertNotIn("given_up", self.git("show", "HEAD:games/pong/tickets/T-0002.md"))

    def test_a_ticket_that_was_given_up_and_is_wanted_after_all(self):
        """It asks for what it asked for before. So the work in its copy gets its yes and lands."""
        self.built("T-0001")
        self.move("T-0001", "blocked", give_up=True)
        self.git("commit", "-q", "-a", "-m", "Given up")
        self.rebuilt("T-0001", {"Assets/Game/More.cs": "class More { }\n"})
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("\nstage: done\n", text)
        self.assertIn("\ngiven_up: no\n", text)
        self.assertEqual(self.seen()[-1]["files"]["tickets/T-0001.md"], text)

    def test_who_may_not_land_or_say_yes(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "x", role="builder")
        self.move("T-0001", "review")
        for role in ("builder", "system", "tech-lead", "designer", "producer"):
            self.no("verify", "T-0001", role=role, says=("BLOCKED [C5]", "cannot say yes to T-0001"))
        self.assertEqual(self.kept("ticket.verified"), [])
        self.no("land", "T-0001", says=("nobody has said yes to it", "worktree.py verify --project-dir games/pong T-0001"))
        self.yes("verify", "T-0001")
        self.yes("verify", "T-0001", role="reviewer")
        for role in ("builder", "system", "bulder"):
            self.no("land", "T-0001", role=role, says="BLOCKED [C12] C12 worktree isolation (P4, P2): the builder does not land its own work")
        self.yes("land", "T-0001", role="tech-lead")

    def test_a_landing_may_last_longer_than_the_mark_of_the_guards_counts(self):
        self.built("T-0001")
        mark = self.root / ".studio" / "sessions" / "s1"
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s1", "FAKE_DO": "os.utime(%r, (0, 0))" % str(mark),
                                          "CODEX_CI": "1"}):  # Codex started this Claude Code, whose guards run all the same
            fc.note_guards("s1")
            self.yes("land", "T-0001")
        self.assertEqual((mark.stat().st_mtime, self.kept("ticket.landed")[0]["actor"]), (0, "human"))

    def test_nobody_can_write_a_yes_that_is_not_theirs(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "x", role="builder")
        self.move("T-0001", "qa")
        tip = self.git("rev-parse", "HEAD", at=self.copy_of("T-0001"))
        for actor, commit in (("builder", tip), ("system", tip), ("qa", "HEAD"), ("qa", None), ("qa", "--help"), ("qa", tip[:7])):
            fc.emit("ticket.verified", "x", project="pong", actor=actor, ticket="T-0001", data={"commit": commit, "role": "qa"})
        fc.emit("ticket.verified", "x", project="blocks", actor="qa", ticket="T-0001", data={"commit": tip})
        fc.emit("ticket.verified", "x", project="pong", actor="qa", ticket="T-0002", data={"commit": tip})
        self.no("land", "T-0001", says="nobody has said yes to it")

    def test_a_yes_is_for_what_was_saved_then(self):
        copy = self.built("T-0001")
        write(copy, {"tests/new.json": "more\n"})
        self.no("land", "T-0001", says=("not everything in the copy of T-0001 is saved", "  tests/new.json\n", "save --project-dir games/pong T-0001"))
        self.no("verify", "T-0001", role="qa", says="not everything in the copy of T-0001 is saved")
        self.yes("save", "T-0001", "-m", "T-0001: later", role="qa")
        self.no("land", "T-0001", says=("the yes of qa was for ", "and this was saved after it.\n  ", '"T-0001: later"', "worktree.py verify"))
        self.yes("verify", "T-0001", role="qa")
        self.move("T-0001", "building")
        self.no("land", "T-0001", says="it is in stage building")
        self.no("verify", "T-0001", role="qa", says="in stage building")
        self.move("T-0001", "qa")
        self.no("land", "T-0001", says="it was sent back since then")
        self.yes("verify", "T-0001", role="qa")
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)
        write(copy, {"tests/new.json": "other\n"})
        self.yes("save", "T-0001", "-m", "x", role="qa")
        self.no("land", "T-0001", says="is not on the branch any more")
        self.assertEqual(len(self.seen()), 2, "one run for each yes: nothing is checked before everything else is right")

    def test_a_ticket_that_has_lost_its_criteria(self):
        self.built("T-0001")
        self.change(self.game, "tickets/T-0001.md", "- [ ] it does what the title says\n", "")
        self.no("land", "T-0001", says=("BLOCKED [C1]", "Acceptance criteria"))
        self.assertEqual(self.seen(), [])

    def test_nothing_to_land(self):
        self.yes("create", "T-0001")
        self.move("T-0001", "qa")
        self.no("verify", "T-0001", role="qa", says="there is nothing to say yes to")
        self.no("land", "T-0001", says="nothing is saved in its copy that main does not have")
        self.no("land", "T-0002", says="it is in stage ready")
        self.move("T-0002", "qa")
        self.no("land", "T-0002", says="T-0002 has no copy")

    def test_the_newest_main_branch_comes_in_and_the_yes_stays(self):
        self.built("T-0001", {"Assets/Game/New.cs": "x\n"})
        self.change(self.game, "Assets/Sim/World.cs", "three = 3", "three = 33")
        self.commit_in_game({"docs/more.md": "x\n", "Assets/Sim/World.cs": (self.game / "Assets/Sim/World.cs").read_text(encoding="utf-8")})
        self.yes("land", "T-0001")
        self.assertIn("docs/more.md", self.seen()[0]["files"])
        self.assertEqual(self.git("log", "-1", "--format=%s|%(trailers:key=Studio-Ticket,valueonly,separator=)", "HEAD~1"),
                         "Bring main into ticket/pong-T-0001|T-0001")
        self.assertIn("three = 33", (self.game / "Assets" / "Sim" / "World.cs").read_text(encoding="utf-8"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_two_that_are_fine_alone_and_not_together(self):
        self.built("T-0001", {"Assets/Game/Left.cs": "LEFT\n"})
        copy = self.built("T-0002", {"Assets/Game/Right.cs": "RIGHT\n"})
        self.yes("land", "T-0001")
        self.no("land", "T-0002", says=("LEFT and RIGHT together", "not all checks pass", "T-0002 has not landed",
                                        "tools/checks.py games/.worktrees/pong-T-0002/games/pong --godot"))
        self.assertTrue((copy / "Assets" / "Game" / "Left.cs").is_file(), "the fault can be seen in the copy")
        self.assertEqual(self.git("status", "--porcelain", at=copy), "")
        self.rebuilt("T-0002", {"Assets/Game/Right.cs": "RECHTS\n"}, "T-0002: beside the other")
        self.no("land", "T-0002", says="nobody has said yes to it, or it was sent back since then")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertEqual({p.name for p in (self.game / "Assets" / "Game").iterdir()}, {"Left.cs", "Right.cs", "View.cs", "View.cs.uid"})

    def test_only_a_whole_pass_lands(self):
        self.built("T-0001")
        for env in ({"FAKE_SAYS": "RESULT: INCOMPLETE (C8 skipped)", "FAKE_CODE": "0"}, {"FAKE_CODE": "1"}, {"FAKE_SAYS": "RESULT: PASS\nbut"},
                    {"FAKE_DO": "raise SystemExit('Traceback'[:0] or 'broken')"}):
            with self.subTest(env), mock.patch.dict(os.environ, env):
                self.no("land", "T-0001", says="not all checks pass")
        self.assertFalse((self.copy_of("T-0001").parent.parent / ".studio" / "landing").exists())
        self.yes("land", "T-0001")

    def test_without_godot_somebody_has_to_say_so(self):
        self.built("T-0001")
        self.no("land", "T-0001", "--without-godot", says="T-0001 has not landed: Godot is here")
        with mock.patch.dict(os.environ, GODOT_BIN=str(self.tmp / "no godot")):
            self.no("land", "T-0001", says=("T-0001 has not landed: Godot is not where it should be", "`python tools/setup_computer.py`"))
        with mock.patch.dict(os.environ, GODOT_BIN="none"):
            self.no("land", "T-0001", says=("there is no Godot on this computer yet", "`python tools/setup_computer.py`",
                                            "the game was not started in it", "--without-godot"))
            self.assertEqual(self.seen(), [])
            self.assertIn("It was not started in Godot.", self.yes("land", "T-0001", "--without-godot"))
        self.assertEqual(self.seen()[0]["argv"][1:], ["--from-nothing"])
        self.assertIs(self.kept()[-1]["data"]["godot"], False)

    # ------------------------------------------------------------ whose a commit is
    def test_a_commit_that_went_round_save_counts_as_the_builders(self):
        self.yes("create", "T-0001")
        self.move("T-0001", "qa")
        copy, begin = self.copy_of("T-0001"), self.git("rev-parse", "HEAD")
        write(copy, {"tests/expected.json": "{\"easy\": 1}\n", "Assets/Game/New.cs": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "x\n\nStudio-Ticket: T-0001\nStudio-Role: qa", at=copy)
        self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "it says that it is by qa, but the event log knows no such save"))
        fc.emit("ticket.saved", "x", project="pong", actor="builder", ticket="T-0001",
                data={"commit": self.git("rev-parse", "HEAD", at=copy), "role": "qa"})  # what a builder could write into the log
        said = self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", '"x": it is by builder\n'))
        self.assertRegex(said, r"C5 +changed +tests/expected\.json")
        self.assertNotIn("New.cs", said)
        way = re.search(r"git -C (\S+) (reset --soft [0-9a-f]+)", said)
        self.assertTrue(begin.startswith(way.group(2).split()[-1]))
        self.git(*way.group(2).split(), at=copy)
        self.yes("save", "T-0001", "-m", "T-0001: looked through", role="qa")
        self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "qa has saved these files itself, and they are no tests.\n  Assets/Game/New.cs\n"))
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.assertIn("easy", (self.game / "tests" / "expected.json").read_text(encoding="utf-8"))

    def test_the_landing_judges_once_more(self):
        copy = self.built("T-0001")
        with mock.patch.object(worktree.protect_tests, "decide", return_value=("C5", "C5 a rule that is new since then")):
            self.no("land", "T-0001", says=("BLOCKED [C5] T-0001 has not landed", "it is by builder", "a rule that is new"))
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.git("commit", "-q", "--allow-empty", "-m", "by hand", at=copy)
        self.no("land", "T-0001", says=("BLOCKED [C12]", '"by hand": it counts as the builder\'s, for no save of this tool made it'))
        self.git("reset", "-q", "--hard", tip, at=copy)
        self.yes("save", "T-0001", "-m", "nothing new", role="qa")
        write(copy, {"tests/late.json": "x\n"})
        self.yes("save", "T-0001", "-m", "late", role="qa")
        self.no("land", "T-0001", says='and this was saved after it.\n  %s "late"' % self.git("rev-parse", "HEAD", at=copy)[:7])

    def test_a_merge_by_hand_is_judged_by_what_it_adds(self):
        copy = self.built("T-0001")
        self.commit_in_game({"docs/more.md": "x\n"})
        self.git("merge", "-q", "--no-edit", "main", at=copy)
        self.yes("land", "T-0001")  # git makes the same merge again, so nothing was decided in it
        copy = self.built("T-0002", {"Assets/Game/Two.cs": "x\n"})
        self.commit_in_game({"docs/again.md": "x\n"})
        self.git("merge", "-q", "--no-commit", "--no-ff", "main", at=copy)
        write(copy, {"docs/again.md": "mine\n", "tests/expected.json": "{\"easy\": 1}\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "Bring main in", at=copy)
        said = self.no("land", "T-0002", says=("BLOCKED [C3]", "it counts as the builder's, for no save of this tool made it"))
        self.assertRegex(said, r"C3 +changed +docs/again\.md")
        self.assertRegex(said, r"C5 +changed +tests/expected\.json")

    # ------------------------------------------------------------ both changed the same lines
    def test_a_conflict_is_named_and_nothing_has_changed(self):
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.no("land", "T-0002", says=("the ticket and main changed the same lines", "  Assets/Game/View.cs  (builder)\n",
                                        "worktree.py update --project-dir games/pong T-0002"))
        self.assertEqual((self.git("rev-parse", "HEAD", at=copy), self.git("status", "--porcelain", at=copy)), (tip, ""))
        said = self.yes("update", "T-0002", role="builder")
        self.assertIn("  Assets/Game/View.cs  (builder)\n", said)
        self.assertNotIn("qa saves", said)
        self.assertIn("a merge is not saved", self.yes("list"))
        self.no("land", "T-0002", says="main was brought into the copy of T-0002 and that is not saved yet")
        self.no("update", "T-0002", says=("that is not saved yet", "To take all of this back:  python tools/worktree.py update "))
        (Path(self.git("rev-parse", "--absolute-git-dir", at=copy)) / worktree._SAID).unlink()  # so it is after a merge by hand
        self.no("update", "T-0002", says=("Solve what is marked in the files, then:  ", "\nOr take it back:  python tools/worktree.py update "))
        self.move("T-0002", "building")
        self.no("save", "T-0002", "-m", "x", role="builder", says=("the marks <<<<<<< and >>>>>>>", "  Assets/Game/View.cs\n"))
        text = (copy / "Assets" / "Game" / "View.cs").read_text(encoding="utf-8")
        write(copy, {"Assets/Game/View.cs": re.sub(r"(?s)<<<<<<< .*>>>>>>> [^\n]*\n", "    int red = 78;\n", text)})
        self.yes("save", "T-0002", "-m", "T-0002: both", role="builder")
        self.assertEqual(self.kept("ticket.saved")[-1]["data"]["files"], ["Assets/Game/View.cs"], "what came from main is not the builder's")
        self.move("T-0002", "qa")
        self.no("land", "T-0002", says="nobody has said yes to it, or it was sent back since then")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertIn("red = 78", (self.game / "Assets" / "Game" / "View.cs").read_text(encoding="utf-8"))

    def test_a_conflict_in_the_tests_is_qas(self):
        copy = self.conflict("SimTests/Tests.cs", ("// three", "// left"), ("// three", "// right"), role="qa")
        self.no("land", "T-0002", says="  SimTests/Tests.cs  (qa)\n")
        self.assertIn("\nqa saves, after everything is solved", self.yes("update", "T-0002"))
        text = (copy / "SimTests" / "Tests.cs").read_text(encoding="utf-8")
        write(copy, {"SimTests/Tests.cs": re.sub(r"(?m)^(?:<<<<<<<|=======|>>>>>>>).*\n", "", text)})
        self.move("T-0002", "building")
        for more in ((), ("--put-back",)):
            self.no("save", "T-0002", "-m", "x", *more, role="builder", says=("BLOCKED [C5]", "only qa may solve that"))
        self.move("T-0002", "qa")
        self.yes("save", "T-0002", "-m", "T-0002: both tests", role="qa")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        text = (self.game / "SimTests" / "Tests.cs").read_text(encoding="utf-8")
        self.assertIn("// two\n    // right\n    // left\n", text)

    LIST = "class Tests\n{\n    All =\n    {\n%s    };\n\n%s}\n"

    def listed(self, *names, more=""):
        """A list of tests as qa keeps one: a line for each in the list, and a method for each further down."""
        return self.LIST % ("".join('        Test("%s", t => t.%s()),\n' % (name, name.title()) for name in names),
                            "".join("    private void %s()\n    {\n        Check(true);\n    }\n\n" % name.title() for name in names) + more)

    def again(self):
        """Everything is as in the beginning, for another try in the same test."""
        self.doCleanups()
        self.setUp()

    def both_add(self, name, begun, theirs, mine, **more):
        """T-0001 and T-0002 begin with the same list of tests, and qa saves another one for each. T-0001 lands. Returns the copy of T-0002."""
        self.commit_in_game({name: begun})
        for tid, text in (("T-0001", theirs), ("T-0002", mine)):
            self.yes("create", tid)
            write(self.copy_of(tid), {name: text})
            self.yes("save", tid, "-m", "%s: tests that fail" % tid, role="qa")
        self.built("T-0001", more.get("first"))
        self.yes("land", "T-0001")
        return self.built("T-0002", more.get("second", {"Assets/Game/Two.cs": "x\n"}))

    def test_what_two_tickets_add_at_one_place_in_a_list_of_tests_both_stays(self):
        for name in ("Assets/Tests/BootTest.cs", "SimTests/Tests.cs", "Assets/Tests/ForestTest.cs", "SimTests/ForestTests.cs"):
            with self.subTest(name):
                copy = self.both_add(name, self.listed("one"), self.listed("one", "blue"), self.listed("one", "red"))
                tip, yes = self.git("rev-parse", "HEAD", at=copy), self.kept("ticket.verified")[-1]["data"]["commit"]
                said = self.yes("land", "T-0002")  # with the yes that it had, as after any merge in which nothing was to solve
                line = "Both had written something at the same place in %s. Both stay, one after the other." % name
                self.assertEqual((yes, said.count(line + "\n")), (tip, 1))
                self.assertEqual((self.game / name).read_bytes().decode("utf-8"), self.listed("one", "blue", "red"))
                self.assertEqual(self.seen()[-1]["files"][name], self.listed("one", "blue", "red"), "the checks saw what landed")
                merge = self.git("log", "--merges", "-1", "--format=%B")
                self.assertRegex(merge, r"\ABring main into ticket/pong-T-0002\n\n%s\n\nStudio-Ticket: T-0002\Z" % re.escape(line))
                self.again()

    def test_it_is_so_in_the_files_that_a_new_game_begins_with(self):
        for name, entry in (("Assets/Tests/BootTest.cs", '            Test("%s", t => t.%s()),\n'), ("SimTests/Tests.cs", '            T("%s", %s),\n')):
            with self.subTest(name):
                begun = (Path(__file__).resolve().parents[1] / "templates/godot-game" / name).read_bytes().decode("utf-8")

                def with_tests(*names):
                    text = begun.replace("\n        };\n", "\n" + "".join(entry % (one, one.title()) for one in names) + "        };\n", 1)  # the head shows a list, too
                    return text[:-len("    }\n}\n")] + "".join("\n        private void %s()\n        {\n        }\n" % one.title() for one in names) + "    }\n}\n"
                self.both_add(name, begun, with_tests("blue"), with_tests("red"))
                self.assertIn("Both stay, one after the other.\n", self.yes("land", "T-0002"))
                self.assertEqual((self.game / name).read_bytes().decode("utf-8"), with_tests("blue", "red"))
                self.again()

    def test_two_places_of_a_game_that_were_built_at_the_same_time_both_land(self):
        """Each is files of its own. Three files hold something of every place: the tests, how the recorded games end, and what is said."""
        hashes = lambda *names: json.dumps({name + ".json": name[0] * 64 for name in names}, indent=2) + "\n"  # noqa: E731
        talk = lambda *names: "# What is said\n" + "".join("\n## %s\nOwl: Here is %s.\n" % (name.title(), name) for name in names)  # noqa: E731
        self.commit_in_game({"tests/expected.json": hashes("sample"), "Assets/Talk.txt": talk("village"), "SimTests/Tests.cs": self.listed("one")})
        for tid, name in (("T-0001", "forest"), ("T-0002", "lake")):
            self.yes("create", tid)
            write(self.copy_of(tid), {"tests/expected.json": hashes("sample", name), "tests/tapes/%s.json" % name: "{}\n", "SimTests/Tests.cs": self.listed("one", name)})
            self.yes("save", tid, "-m", "%s: tests that fail" % tid, role="qa")
        for tid, name in (("T-0002", "lake"), ("T-0001", "forest")):  # the later one first
            self.built(tid, {"Assets/Talk.txt": talk("village", name), "Assets/Sim/%s.cs" % name.title(): "x\n", "Assets/Game/%sView.cs" % name.title(): "x\n"})
            said = self.yes("land", tid)
        self.assertEqual(said.count("Both stay, one after the other."), 1)
        for name, text in (("tests/expected.json", hashes("forest", "lake", "sample")), ("Assets/Talk.txt", talk("village", "forest", "lake")),
                           ("SimTests/Tests.cs", self.listed("one", "forest", "lake"))):
            self.assertEqual((self.game / name).read_bytes().decode("utf-8"), text)

    def test_what_both_say_of_the_same_recorded_game_or_moment_is_still_to_solve(self):
        for name, begun, one, other, who in (("tests/expected.json", '{"a": "1"}\n', '{"a": "2"}\n', '{"a": "3"}\n', "qa"),
                                             ("Assets/Talk.txt", "## A\nOwl: Yes.\n", "## A\nOwl: No.\n", "## A\nOwl: Well.\n", "builder"),
                                             ("Assets/Talk.txt", "## A\nOwl: Yes.\n", "## A\nOwl: Yes.\n\n## B\nOwl: No.\n", "## A\nOwl: Yes.\n\n## B\nOwl: Well.\n", "builder")):
            with self.subTest(name + other):
                self.commit_in_game({name: begun})
                self.conflict(name, (begun, one), (begun, other), role=who)
                self.no("land", "T-0002", says="  %s  (%s)\n" % (name, who))
                self.again()

    def test_two_that_do_not_work_together_do_not_land_because_both_stayed(self):
        """Each has passed alone. The checks run on what both are together, and that is red."""
        self.both_add("SimTests/Tests.cs", self.listed("one"), self.listed("one", "blue"), self.listed("one", "red"),
                      first={"Assets/Game/New.cs": "LEFT\n"}, second={"Assets/Game/Two.cs": "RIGHT\n"})
        self.no("land", "T-0002", says=("Both stay, one after the other.", "not all checks pass", "LEFT and RIGHT together"))

    def test_update_keeps_both_too_and_the_builder_goes_on(self):
        name = "SimTests/Tests.cs"
        copy = self.both_add(name, self.listed("one"), self.listed("one", "blue"), self.listed("one", "red"))
        self.assertIn("Both stay, one after the other.\n", self.yes("update", "T-0002", role="builder"))
        self.assertEqual((copy / name).read_bytes().decode("utf-8"), self.listed("one", "blue", "red"))
        self.rebuilt("T-0002", {"Assets/Game/Two.cs": "y\n"})
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")

    def test_another_file_can_still_be_to_solve_when_both_stay_in_the_tests(self):
        """Then its marks are the builder's, and the tests have none."""
        name = "SimTests/Tests.cs"
        copy = self.both_add(name, self.listed("one"), self.listed("one", "blue"), self.listed("one", "red"),
                             first={"Assets/Game/View.cs": "class Left { }\n"}, second={"Assets/Game/View.cs": "class Right { }\n"})
        self.assertNotIn(name, self.no("land", "T-0002", says="  Assets/Game/View.cs  (builder)\n"))
        said = self.yes("update", "T-0002", role="builder")
        self.assertIn("Both had written something at the same place in %s. Both stay" % name, said)
        self.assertNotIn("qa saves", said)
        self.assertEqual((copy / name).read_bytes().decode("utf-8"), self.listed("one", "blue", "red"))
        self.rebuilt("T-0002", {"Assets/Game/View.cs": "class Both { }\n"})
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")

    def test_a_whole_test_also_stays_beside_a_line_that_the_other_ticket_has_changed_or_taken_away(self):
        """Two tickets of a real game met like that: one gave a test a new name, and the other put its own before it."""
        name, two, red = "SimTests/Tests.cs", '        Test("two", t => t.Two()),\n', '        Test("red", t => t.One()),\n'
        begun = self.listed("one", "two")
        for why, theirs, mine, both in (
                ("before a changed one", two.replace('"two"', '"three"'), red + two, red + two.replace('"two"', '"three"')),
                ("behind a changed one", two + red, two.replace('"two"', '"three"'), two.replace('"two"', '"three"') + red),
                ("where one was taken away", "", red + two, red)):
            with self.subTest(why):
                self.both_add(name, begun, begun.replace(two, theirs), begun.replace(two, mine))
                self.assertIn("Both stay, one after the other.\n", self.yes("land", "T-0002"))
                self.assertEqual((self.game / name).read_bytes().decode("utf-8"), begun.replace(two, both))
                self.again()

    def test_what_stays_to_solve_though_it_is_in_a_list_of_tests(self):
        name, begun = "SimTests/Tests.cs", self.listed("one", "two")
        for why, theirs, mine in (
                ("the one has changed a line of a test, and the other has added one beside it",
                 begun.replace("Check(true)", "Check(1)", 1), begun.replace("        Check(true)", "        wanted = 3;\n        Check(true)", 1)),
                ("the one has given a test the name of the one that the other has added beside it",
                 begun.replace('Test("two"', 'Test("red"'), begun.replace('        Test("two"', '        Test("red", t => t.One()),\n        Test("two"')),
                ("in the list both have only added, and further down both have changed a line",
                 self.listed("one", "two", "blue").replace("Check(true)", "Check(1)", 1), self.listed("one", "two", "red").replace("Check(true)", "Check(2)", 1)),
                ("both have added a test of the same name", self.listed("one", "two", "red"), self.listed("one", "two", "blue", "red")),
                ("both have added a method of the same name", self.listed("one", "two", more="    private int Red() => 1;\n"),
                 self.listed("one", "two", more="    private int Red() => 2;\n")),
                ("both have added a line inside the same test, and only the second would count",
                 *(begun.replace("        Check(true)", "        wanted = %d;\n        Check(true)" % one, 1) for one in (3, 4))),
                ("the one has written a comment about the test before which the other has put a new one",
                 *(begun.replace("    private void Two", one + "    private void Two")
                   for one in ("    // About two\n", "    private void Red() { }\n\n"))),
                ("both have added the same line beside another one", "using B;\nusing C;\n" + begun, "using B;\nusing D;\n" + begun)):
            with self.subTest(why):
                copy = self.both_add(name, begun, theirs, mine)
                self.no("land", "T-0002", says="  SimTests/Tests.cs  (qa)\n")
                self.assertIn("\nqa saves, after everything is solved", self.yes("update", "T-0002"))
                self.assertIn("\n<<<<<<< ", (copy / name).read_text(encoding="utf-8"))
                self.again()

    def test_both_stay_with_the_line_ends_of_windows_and_without_one_at_the_end(self):
        name = "SimTests/Tests.cs"
        begun, theirs, mine, both = (self.listed("one", *more).replace("\n", "\r\n")[:-2] for more in ((), ("blue",), ("red",), ("blue", "red")))
        self.git("config", "core.autocrlf", "false")
        write(self.root, {".gitattributes": "* -text\n"})
        self.git("commit", "-q", "-am", "Line ends stay as they are")
        self.both_add(name, begun, theirs, mine)
        self.yes("land", "T-0002")
        self.assertEqual((self.game / name).read_bytes().decode("utf-8"), both)

    def test_in_the_code_of_the_game_somebody_decides(self):
        """There two lines at one place can be two answers to the same question."""
        self.conflict("Assets/Sim/World.cs", ("three = 3;", "three = 3;\n    int four = 4;"), ("three = 3;", "three = 3;\n    int five = 5;"))
        self.no("land", "T-0002", says="  Assets/Sim/World.cs  (builder)\n")

    def test_a_conflict_in_what_the_person_has_decided_is_the_persons(self):
        """The game map (C28): the file guard keeps every agent from it, so to send qa there would lead nowhere."""
        self.commit_in_game({"game-map.json": "{}\n"})
        copy = self.conflict("game-map.json", ("{}", '{"left": 1}'), ("{}", '{"right": 1}'), role="human")
        self.no("land", "T-0002", says="  game-map.json  (the person)\n")
        self.assertIn("\nthe person saves, after everything is solved", self.yes("update", "T-0002"))
        write(copy, {"game-map.json": '{"left": 1, "right": 1}\n'})
        self.move("T-0002", "building")
        for role in ("builder", "qa"):
            self.no("save", "T-0002", "-m", "x", role=role, says=("BLOCKED [C28]", "only the person may solve that"))
        self.yes("save", "T-0002", "-m", "T-0002: both")

    def read_and_land(self, tid):
        """Something that touches the same has come into the game since the yes: a reviewer reads that, and then it lands."""
        said = self.no("land", tid, says="nobody has read both together")
        fc.emit("note", "review verdict: approve", project="pong", actor="reviewer", ticket=tid, control="C6", data={"commit": re.search(r"commit=(\w+)", said)[1]})
        self.yes("land", tid)

    def test_a_merge_does_not_hang_on_the_settings_of_the_computer(self):
        for name, value in {"conflictStyle": "diff3", "ff": "no", "default": "union", "renames": "false", "renameLimit": "1", "renormalize": "true"}.items():
            self.git("config", "merge." + name, value)
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        self.yes("update", "T-0002")
        text = (copy / "Assets" / "Game" / "View.cs").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?s)<<<<<<< HEAD\n    int red = 8;\n=======\n    int red = 7;\n>>>>>>> ")
        self.rebuilt("T-0002", {"Assets/Game/View.cs": "class View { int red = 8; }\n"}, "T-0002: both")
        self.git("mv", "games/pong/Assets/Game", "games/pong/Assets/Look")  # the ticket has a new file in that folder
        self.git("commit", "-q", "-m", "Another name for the folder", "--", "games/pong/Assets")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertIn("red = 8", (self.game / "Assets" / "Look" / "View.cs").read_text(encoding="utf-8"))
        self.assertTrue((self.game / "Assets" / "Game" / "Two.cs").is_file())

    def test_settings_that_would_change_what_a_merge_finds(self):
        """`renames` is held by nothing here: git 2.43 does not read it for this."""
        lines = "".join("line %d\n" % n for n in range(9))
        for name, value in (("merge.renameLimit", "1"), ("diff.renameLimit", "1"), ("merge.renormalize", "true")):
            self.git("config", name, value)
        texts = {"A": lines, "B": lines.replace("line", "row")}
        self.commit_in_game({"Assets/Game/%s.cs" % name: text for name, text in texts.items()})
        self.built("T-0001", {"Assets/Game/%s.cs" % name: text.replace(" 1\n", " one\n") for name, text in texts.items()})
        for name, text in texts.items():  # main moves both, and changes them a little
            (self.game / "Assets" / "Look").mkdir(exist_ok=True)
            self.git("mv", "games/pong/Assets/Game/%s.cs" % name, "games/pong/Assets/Look/New%s.cs" % name)
            write(self.game, {"Assets/Look/New%s.cs" % name: text + "more\n"})
        self.git("commit", "-q", "-am", "Another place for two files")
        self.read_and_land("T-0001")
        for name, text in texts.items():
            self.assertEqual((self.game / "Assets" / "Look" / ("New%s.cs" % name)).read_text(encoding="utf-8"), text.replace(" 1\n", " one\n") + "more\n")
        # both give the two the same new names, and main puts others under the old ones, which must not be gone after that
        self.yes("create", "T-0002")
        now = {"Assets/Look/%s.cs" % name: self.git("show", "HEAD:games/pong/Assets/Look/New%s.cs" % name) + "\nboth\n" for name in texts}
        for name in texts:
            (self.copy_of("T-0002") / "Assets" / "Look" / ("New%s.cs" % name)).unlink()
        self.built("T-0002", now)
        self.commit_in_game({**now, **{"Assets/Look/New%s.cs" % name: "class %s { }\n" % name for name in texts}})
        self.read_and_land("T-0002")
        self.assertEqual({path.name for path in (self.game / "Assets" / "Look").glob("*.cs")}, {"A.cs", "B.cs", "NewA.cs", "NewB.cs"})

        write(self.root, {".gitattributes": "* text=auto eol=lf\n"})

        def commit(text, parent):
            """One in which this file is as it was written: with the line ends of Windows, with the others, or not at all."""
            blob = worktree.git(self.root, "hash-object", "-w", "--stdin", given=text).out.strip() if text else "0" * 40
            tree = worktree._with(self.root, parent, [worktree.Change("", "games/pong/Assets/a.txt", "100644" if text else "0", blob)])
            return self.git("commit-tree", tree, "-p", parent, "-m", "x")
        begun = commit(lines.replace("\n", "\r\n"), self.git("rev-parse", "HEAD"))
        self.assertEqual(list(worktree._by_git(self.root, commit("", begun), commit(lines, begun))[1]), ["games/pong/Assets/a.txt"])

    def test_a_conflict_can_be_taken_back(self):
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.no("update", "T-0002", "--put-back", says="there is nothing to take back")
        said = self.yes("update", "T-0002", role="builder")
        self.assertIn("update --project-dir games/pong T-0002 --put-back", said)
        for words in (("update", "T-0002"), ("verify", "T-0002")):  # whoever goes on in another conversation has seen none of it
            self.assertIn(" is not saved yet, so ", self.no(*words, says="This was said about it:\n" + said.strip()))
        # half of it is solved, and changed for that: a file that came from main without a conflict, and one that is new
        self.assertTrue((copy / "Assets" / "Game" / "New.cs").exists())
        write(copy, {"Assets/Game/View.cs": "class View { int both; }\n", "Assets/Game/New.cs": "class New { int more; }\n", "Assets/Game/Half.cs": "x\n"})
        said = self.yes("update", "T-0002", "--put-back", role="builder")
        self.assertIn("is again as it was saved last (%s)" % tip[:7], said)
        self.assertEqual((self.git("rev-parse", "HEAD", at=copy), self.git("status", "--porcelain", at=copy)), (tip, ""))
        self.assertIn("red = 8", (copy / "Assets" / "Game" / "View.cs").read_text(encoding="utf-8"))
        self.assertEqual({p.name for p in (copy / "Assets" / "Game").iterdir()}, {"View.cs", "View.cs.uid", "Two.cs"})
        kept = re.search(r"is kept for some weeks:  git -C (\S+) show (\w+)\n", said)
        for name, text in (("View.cs", "both"), ("New.cs", "more"), ("Half.cs", "x")):
            self.assertIn(text, self.git("show", "%s:games/pong/Assets/Game/%s" % (kept[2], name), at=self.root / kept[1]))

    def test_a_conflict_in_a_file_that_godot_writes_leaves_no_marks_in_it(self):
        copy = self.conflict("project.godot", ('name="x"', 'name="left"'), ('name="x"', 'name="right"'))
        self.assertIn("project.godot  (builder: Godot writes it. The version of main is taken", self.yes("update", "T-0002"))
        self.assertIn('name="left"', (copy / "project.godot").read_text(encoding="utf-8"))
        self.rebuilt("T-0002", message="T-0002: main's version")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")

    def test_a_conflict_without_marks(self):
        copy = self.conflict("Assets/ball.png", ("ball", "left"), ("ball", "right"))
        self.assertIn("Assets/ball.png  (builder: it is no text, so nothing is marked. The version of the ticket is there", self.yes("update", "T-0002"))
        self.assertIn("right", (copy / "Assets" / "ball.png").read_text(encoding="utf-8"))
        self.rebuilt("T-0002", message="T-0002: the right one")

    def test_a_file_that_one_side_deleted_and_the_other_changed(self):
        copy = self.conflict("Assets/Game/View.cs", None, ("red = 1", "red = 8"))
        said = self.yes("update", "T-0002")
        self.assertIn("Assets/Game/View.cs  (builder: main does not have it, or with another name, and it was changed on the other side: "
                      "keep it or delete it)", said)
        self.assertNotIn("<<<<<<<", said)
        (copy / "Assets" / "Game" / "View.cs").unlink()
        self.rebuilt("T-0002", message="T-0002: gone here too")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertFalse((self.game / "Assets" / "Game" / "View.cs").exists())

    LINES = "".join("line %d\n" % n for n in range(9))

    def met(self, begun, ticket, main):
        """What `update` says when T-0001 has made this of the files `begun`, and main that. None takes a file away. Returns the copy too."""
        self.commit_in_game({"docs/more.md": "x\n", **begun})
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        for folder, files in ((copy, ticket), (self.game, main)):
            for name in [name for name, text in files.items() if text is None]:
                (folder / name).unlink()
            write(folder, {name: text for name, text in files.items() if text is not None})
        self.yes("save", "T-0001", "-m", "The ticket's")
        self.git("add", "-A", "games/pong")
        self.git("commit", "-q", "-m", "Main's", "--", "games/pong")
        return self.yes("update", "T-0001"), copy

    def test_a_file_that_has_another_name_in_the_ticket(self):
        """git takes the two for one file, and the version of main is not under that name in main."""
        begun, mine, theirs = self.LINES, self.LINES.replace("line 4", "red"), self.LINES.replace("line 4", "blue")
        said, copy = self.met({"Assets/Old.tscn": begun, "Assets/Old.cs": begun}, {"Assets/Old.tscn": None, "Assets/Old.cs": None, "Assets/New.tscn": mine,
                              "Assets/New.cs": mine}, {"Assets/Old.tscn": theirs, "Assets/Old.cs": theirs})
        self.assertIn("  Assets/New.tscn  (builder: Godot writes it. The version of main is taken; make the change of the ticket again", said)
        self.assertIn("\n  Assets/New.cs  (builder)\n", said)
        self.assertNotIn("Old", said)
        self.assertEqual((copy / "Assets/New.tscn").read_text(encoding="utf-8"), theirs)
        self.assertRegex((copy / "Assets/New.cs").read_text(encoding="utf-8"), r"(?s)<<<<<<< .*\nred\n=======\nblue\n>>>>>>> ")
        self.assertEqual({path.name for path in (copy / "Assets").glob("*.*")}, {"New.cs", "New.tscn", "ball.png"})

    def test_a_file_that_each_side_calls_otherwise(self):
        said, copy = self.met({"Assets/Old.tscn": self.LINES}, {"Assets/Old.tscn": None, "Assets/Mine.tscn": self.LINES.replace("line 4", "red")},
                              {"Assets/Old.tscn": None, "Assets/Main.tscn": self.LINES.replace("line 4", "blue")})
        for name, without in (("Mine", "main"), ("Main", "the ticket")):
            self.assertIn("  Assets/%s.tscn  (builder: %s does not have it, or with another name, and it was changed on the other side: keep it or "
                          "delete it, with a script that tools/godot_run.py edit runs)\n" % (name, without), said)
            self.assertTrue((copy / "Assets" / (name + ".tscn")).is_file())
        self.assertNotIn("Old", said)

    def test_the_same_lines_in_a_file_that_each_side_calls_otherwise(self):
        """git's marks have one sign more then, and stand in both files. In a scene nobody could take them out."""
        begun, mine, theirs = self.LINES, self.LINES.replace("line 4", "red"), self.LINES.replace("line 4", "blue")
        said, copy = self.met({"docs/old.md": begun, "Assets/Old.tscn": begun}, {"docs/old.md": None, "Assets/Old.tscn": None, "docs/mine.md": mine,
                              "Assets/Mine.tscn": mine}, {"docs/old.md": None, "Assets/Old.tscn": None, "docs/main.md": theirs, "Assets/Main.tscn": theirs})
        for name, without in (("mine", "main"), ("main", "the ticket")):
            self.assertIn("  docs/%s.md  (qa: %s calls it something else, so it stands here twice: make one text of the two" % (name, without), said)
            self.assertIn("\n<<<<<<<< ", (copy / "docs" / (name + ".md")).read_text(encoding="utf-8"))
        self.assertIn("the version of the ticket stands between <<<<<<<", said)
        self.assertEqual([(copy / "Assets" / name).read_text(encoding="utf-8") for name in ("Mine.tscn", "Main.tscn")], [mine, theirs])
        self.no("save", "T-0001", "-m", "x", role="human", says=("the marks <<<<<<< and >>>>>>> still stand", "\n  docs/main.md\n  docs/mine.md\n"))
        (copy / "docs/main.md").unlink()
        (copy / "Assets/Main.tscn").unlink()
        write(copy, {"docs/mine.md": "both\n"})
        self.yes("save", "T-0001", "-m", "x", role="human")

    def test_two_sides_with_three_newest_commits_in_common(self):
        """git makes one beginning of all of them. So what one side has taken away since then stays away."""
        place = worktree.find_place(str(self.game))

        def commit(*parents, **files):
            self.git("checkout", "-q", "--detach", parents[0] if parents else "HEAD")
            for more in parents[1:]:
                self.git("merge", "-q", "--no-ff", "-m", "x", more)
            for name, text in files.items():
                write(self.root, {name: text}) if text else (self.root / name).unlink()
            self.git("add", "-A", *files)
            self.git("commit", "-q", "--allow-empty", "-m", "x")
            return self.git("rev-parse", "HEAD")
        self.git("commit", "-q", "-a", "--allow-empty", "-m", "The event log")
        root = commit(old=self.LINES)
        first, second, third = commit(root, old=self.LINES.replace("line 2", "x"), new=self.LINES), commit(root, b="b\n"), commit(root, c="c\n")
        ours, theirs = commit(first, second, third, old=None), commit(third, second, first, d="d\n")
        self.assertEqual(len(self.git("merge-base", "--all", ours, theirs).split()), 3)
        for sides in ((ours, theirs), (theirs, ours)):
            tree, both = worktree.merged(mock.Mock(top=self.root), *sides)
            names = self.git("ls-tree", "--name-only", tree).split()
            self.assertEqual(([name for name in ("old", "new", "b", "c", "d") if name in names], both), (["new", "b", "c", "d"], {}))
        # two of the three begin with a change, and one of these takes it back
        changed = commit(root, new="new\n")
        first, second, third = commit(root, a="a\n"), commit(changed, new=None), commit(changed, c="c\n")
        for order in itertools.permutations((first, second, third)):
            ours, theirs = commit(*order, d="d\n"), commit(*order[::-1], new="new\n")
            self.assertEqual(sorted(self.git("merge-base", "--all", ours, theirs).split()), sorted(order))
            for sides in ((ours, theirs), (theirs, ours)):
                by_git = self.git("merge-tree", "--write-tree", *sides).split()[0]
                self.assertEqual([worktree.merged(place, *sides, of_a_ticket=one) for one in (True, False)], [(by_git, {})] * 2)
                self.assertIn("new", self.git("ls-tree", "--name-only", by_git).split())

    def test_two_sides_that_have_decided_otherwise_about_the_same(self):
        """Each has both of two commits, one of which took a file away that the other had changed. The one side kept it, and the other did not."""
        begun = self.git("rev-parse", "HEAD")
        self.commit_in_game({"SimTests/Tests.cs": "class Tests { int more; }\n"})
        with_it = self.git("rev-parse", "HEAD")
        self.git("reset", "-q", "--hard", begun)
        self.git("rm", "-q", "games/pong/SimTests/Tests.cs")
        self.git("commit", "-q", "-m", "No tests")
        parents = ["-p", with_it, "-p", "HEAD", "-m", "x"]
        place, keeps, deletes = worktree.find_place(str(self.game)), *[self.git("commit-tree", one + "^{tree}", *parents) for one in (with_it, "HEAD")]
        for sides, number in (((keeps, deletes), "2"), ((deletes, keeps), "3")):
            tree, files = worktree.merged(place, *sides)
            self.assertEqual([(path, list(versions)) for path, versions in files.items()], [("games/pong/SimTests/Tests.cs", [number])])
            self.assertEqual(self.git("rev-parse", tree + ":games/pong/SimTests/Tests.cs"), self.git("rev-parse", with_it + ":games/pong/SimTests/Tests.cs"))

    def test_a_file_about_which_nobody_has_decided(self):
        """That is a version like any other when two sides come together (_undecided): it is over as soon as somebody has decided on one of them."""
        place, name = worktree.find_place(str(self.game)), "games/pong/SimTests/T.cs"

        def text(*words):
            return "100644", worktree.git(self.root, "hash-object", "-w", "--stdin", given="\n".join(words + ("",))).out.strip()
        red, blue, green, black = [text("// " + word) for word in ("red", "blue", "green", "black")]

        def come_together(*versions, **beside):
            """What comes of T.cs, and of other files: what it was, and what the two sides have. None: it is not there."""
            names = [name.replace("/T", "/" + other) for other in ("T", *beside)]
            now = worktree._undecided(place, *({path: one for path, one in zip(names, side) if one} for side in zip(versions, *beside.values())))
            return [now.get(path) for path in names]
        [undecided] = come_together(red, blue, green)
        self.assertEqual((undecided[0], [undecided]), ("", come_together(red, green, blue)))
        for was, here, there, then in (
                (undecided, undecided, green, green), (undecided, green, undecided, green), (undecided, undecided, None, None),  # on one side
                (undecided, blue, blue, blue), (undecided, None, None, None),  # the same on both
                (red, undecided, red, undecided), (red, red, undecided, undecided), (red, undecided, undecided, undecided)):
            self.assertEqual(come_together(was, here, there), [then])
            self.assertEqual(come_together(was, here, there, U=(red, blue, green)), [then, undecided])
        for versions in ((undecided, blue, black), (undecided, blue, None), (undecided, None, black), (red, undecided, black), (red, black, undecided),
                         (red, undecided, None), (red, blue, None)):
            [then] = come_together(*versions)
            self.assertTrue(then != undecided and not then[0], versions)
        words = "one", "two", "three", "four", "five"  # what looks like a file that is gone is not that one, when nobody knows how it began
        self.assertEqual([one[0] for one in come_together(undecided, text(*words), None, W=(text(*words), None, text(*words, "six")))], ["", ""])

    def test_a_file_that_git_leaves_out_and_a_folder_of_its_name(self):
        said, copy = self.met({"docs/old": self.LINES}, {"docs/old": None, "docs/new.md": self.LINES, "docs/old/one.md": "one\n"},
                              {"docs/old": "another page\n", "docs/new.md": self.LINES})
        beside = re.search(r"\n  (docs/old~\w+)  \(qa: the ticket has a folder where it was, so git has called it that\. Give it or the folder", said)[1]
        self.assertEqual([(copy / name).read_text(encoding="utf-8") for name in (beside, "docs/new.md", "docs/old/one.md")],
                         ["another page\n", self.LINES, "one\n"])

    def test_what_is_no_text_belongs_to_whoever_may_change_it(self):
        """git marks nothing there and leaves one version, so a save that changes nothing decides about it all the same."""
        for at, (ticket, main) in enumerate((("\0ticket\0", "\0main\0"), (None, "\0main\0"), ("\0ticket\0", None))):
            with self.subTest(ticket=ticket, main=main):
                self.setUp() if at else None
                said, copy = self.met({"tests/golden.png": "\0first\0"}, {"tests/golden.png": ticket}, {"tests/golden.png": main})
                self.assertIn("qa saves, after everything is solved: nobody else may save each of these files.", said)
                self.move("T-0001", "building")
                stop = self.no("save", "T-0001", "-m", "x", role="builder", says=("BLOCKED [C5]", "only qa may solve that", "tests/golden.png"))
                self.assertNotIn("--put-back", stop)
                self.git("commit", "-q", "-am", "By hand", at=copy)
                self.move("T-0001", "qa")
                self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "tests/golden.png"))
                self.git("reset", "-q", "--hard", "HEAD^", at=copy)
                self.yes("update", "T-0001")
                self.assertRegex(self.yes("save", "T-0001", "-m", "The ticket's", role="qa"), r"Saved for qa as \w{7}, 1 file:\n  tests/golden.png\n")
                self.yes("verify", "T-0001", role="qa")

    def test_whoever_left_a_picture_as_it_was_does_not_grade_that(self):
        self.met({"Assets/hero.png": "\0first\0"}, {"Assets/hero.png": "\0ticket\0"}, {"Assets/hero.png": "\0main\0"})
        self.assertRegex(self.yes("save", "T-0001", "-m", "The ticket's", role="qa"), r"Saved for qa as \w{7}, 1 file:\n  Assets/hero.png\n")
        self.move("T-0001", "qa")
        self.no("verify", "T-0001", role="qa", says=("qa has saved these files itself, and they are no tests.\n  Assets/hero.png\n", "the reviewer or the person"))
        self.yes("verify", "T-0001", role="reviewer")

    def test_a_file_where_main_has_a_folder(self):
        said, copy = self.met({}, {"Assets/map": "mine\n"}, {"Assets/map/one.cs": "x\n"})
        name = re.search(r"  Assets/(map~\S+)  \(builder: main has a folder where it was, so git has called it that[.] Give it or the folder another name\)", said)[1]
        self.assertEqual((copy / "Assets" / name).read_text(encoding="utf-8"), "mine\n")

    def test_something_new_in_a_folder_that_the_ticket_has_moved(self):
        """It stays where main has put it, also when git by itself would take it along, or could not tell to which of two places."""
        begun = {"Assets/Old/a.cs": self.LINES, "Assets/Old/b.cs": self.LINES.replace("line", "row")}
        for at, places in enumerate((("New", "New"), ("New", "Other"))):
            with self.subTest(places):
                self.setUp() if at else None
                said, copy = self.met(begun, {**dict.fromkeys(begun), "Assets/%s/a.cs" % places[0]: begun["Assets/Old/a.cs"],
                                              "Assets/%s/b.cs" % places[1]: begun["Assets/Old/b.cs"]}, {"Assets/Old/c.cs": "class C { }\n"})
                self.assertIn("There was nothing to solve", said)
                self.assertEqual((copy / "Assets/Old/c.cs").read_text(encoding="utf-8"), "class C { }\n")

    def test_the_same_new_name_on_both_sides(self):
        """git itself leaves one of the two files out, says nothing, and calls it a merge without a conflict."""
        other, news = "another page\n", {"docs/old.md": None, "docs/new.md": self.LINES}
        for at, (ticket, main) in enumerate(((dict(news, **{"docs/old.md": other}), news), (news, dict(news, **{"docs/old.md": other})))):
            with self.subTest(at):
                self.setUp() if at else None
                said, copy = self.met({"docs/old.md": self.LINES}, ticket, main)
                self.assertIn("There was nothing to solve", said)
                self.assertEqual([(copy / "docs" / name).read_text(encoding="utf-8") for name in ("old.md", "new.md")], [other, self.LINES])
                self.assertEqual(self.git("status", "--porcelain", at=copy), "")

    def test_each_file_is_named_in_which_nothing_is_marked(self):
        names = ["Assets/S%02d.tscn" % n for n in range(12)]
        said, _ = self.met(dict.fromkeys(names, self.LINES), dict.fromkeys(names, self.LINES.replace("line 4", "red")),
                           dict.fromkeys(names, self.LINES.replace("line 4", "blue")))
        self.assertEqual([name for name in names if name + "  (builder: Godot writes it." not in said], [])

    def test_update_alone(self):
        copy = self.built("T-0001")
        self.assertIn("has everything that is in main", self.yes("update", "T-0001", role="builder"))
        self.commit_in_game({"docs/more.md": "x\n"})
        self.assertIn("There was nothing to solve", self.yes("update", "T-0001", role="builder"))
        self.assertTrue((copy / "docs" / "more.md").is_file())
        self.assertIn("2 ahead, 0 behind", self.yes("list"))
        self.yes("land", "T-0001")  # the yes still counts

    def test_the_evidence_and_the_stage_do_not_meet(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        self.move("T-0001", "building")
        self.git("commit", "-q", "-a", "-m", "stages")  # and once the stage is committed in the game
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        self.change(copy, "tickets/T-0001.md", "stage: ready", "stage: review")
        self.built("T-0001")
        self.yes("land", "T-0001")
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("\nstage: done\n", text)
        self.assertTrue(text.endswith("RESULT: PASS\n"))

    def test_the_main_branch_was_written_anew(self):
        """As "Squash and merge", git pull --rebase and git commit --amend do it. What the copy still holds of the old one is nobody's."""
        self.commit_in_game({"docs/spec.md": "# Spec\n\nwrong\n", "docs/mistake.md": "x\n"}, "Wrong")
        self.commit_in_game({"Assets/Game/Old.cs": "x\n"}, "Old")  # a builder may write such a file, and still it is not of this ticket
        copy = self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n"})
        self.git("reset", "-q", "--soft", "HEAD~2")
        self.git("rm", "-q", "-f", "--", "games/pong/docs/mistake.md", "games/pong/Assets/Game/Old.cs")
        self.commit_in_game({"docs/spec.md": "# Spec\n\nright\n"}, "Right")
        for command, role in (("verify", "qa"), ("land", None)):
            said = self.no(command, "T-0001", role=role, says=(
                "BLOCKED [C3]", '"Wrong": it counts as the builder\'s, for no save of this tool made it\n', "  C3   new      docs/mistake.md\n", '"Old": it',
                "when main was written anew since", "The conversation with the person runs it, for a hook refuses it to every agent:  git -C "))
            self.assertNotIn('"T-0001: built"', said)
        self.typed(re.search(r"(git -C \S+ reset --soft \w+)\n", said)[1])
        self.assertIn("+wrong", self.typed(re.search(r"\((git -C \S+ diff --cached)\)", said)[1]))
        self.git("rm", "-q", "-f", "docs/mistake.md", "Assets/Game/Old.cs", at=copy)
        self.git("checkout", "-q", "HEAD", "--", "docs/spec.md", at=copy)
        self.printed(said, "save", role="qa")
        self.assertEqual(self.kept("ticket.saved")[-1]["data"]["files"], ["Assets/Game/View.cs"])
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "docs" / "spec.md").read_text(encoding="utf-8"), "# Spec\n\nright\n")
        self.assertFalse((self.game / "docs" / "mistake.md").exists() or (self.game / "Assets" / "Game" / "Old.cs").exists())

    def test_a_copy_from_another_branch(self):
        self.git("switch", "-q", "-c", "session")
        self.commit_in_game({"Assets/Game/Tried.cs": "x\n"}, "Tried something")
        self.built("T-0001")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.git("switch", "-q", "main")
        self.git("checkout", "-q", "session", "--", "log", "games/pong/tickets")
        self.git("commit", "-q", "-m", "The log")
        said = self.no("land", "T-0001", says=("was made from the branch session", "is on main now. Go back there:  git -C . switch session\n"))
        self.typed(re.search(r"Or let the ticket land on main:  (git .*)", said)[1])
        self.no("land", "T-0001", says=("on its branch is work that is not known to be its own", '"Tried something"'))
        self.git("merge", "-q", "--no-edit", "session")
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets" / "Game" / "Tried.cs").is_file())


class MainFolderTests(Repos):
    """What a landing finds in the main folder, and what it leaves there when something breaks off."""

    def test_what_lies_in_the_game_and_is_not_committed(self):
        self.commit_in_game({"docs/ideas.md": "ideas\n"})
        self.built("T-0001", {"docs/new.md": "x\n", "docs/spec.md": "# Spec\n\nred\n", "docs/key.txt": "x\n", "docs/box/a.md": "x\n"}, role="qa")
        write(self.game, {"docs/ideas.md": "mine\n", "docs/mine.md": "mine\n"})  # not in the way
        for name, files in {"changed": {"docs/spec.md": "mine\n"}, "new": {"docs/new.md": "mine\n"}}.items():
            with self.subTest(name):
                write(self.game, files)
                self.no("land", "T-0001", says=("are not committed, and the ticket brings its own to the same place", "  games/pong/%s\n" % list(files)[0]))
                self.git("clean", "-q", "-f", "--", "games/pong/docs/new.md")
                self.git("checkout", "-q", "--", "games/pong/docs/spec.md")
        write(self.root, {".git/info/exclude": "key.txt\nbox\n"})
        write(self.game, {"docs/key.txt": "mine\n", "docs/box": "mine\n"})  # git would write over the one, and delete the other for a folder
        self.no("land", "T-0001", says=("  games/pong/docs/key.txt  (.gitignore names it)\n", "  games/pong/docs/box  (.gitignore names it)\n"))
        for name in ("key.txt", "box"):
            (self.game / "docs" / name).unlink()
        self.assertEqual(self.seen(), [], "nothing is checked while something is in the way")
        self.git("add", "games/pong/docs/mine.md")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "docs" / "ideas.md").read_text(encoding="utf-8"), "mine\n")
        self.assertEqual(self.git("status", "--porcelain").splitlines(), ["M games/pong/docs/ideas.md", "A  games/pong/docs/mine.md"])

    def test_what_judges_a_ticket_was_changed_outside_its_copy(self):
        """No hook sees what a program does that a builder writes and starts. So before a yes and before a landing git is asked."""
        self.built("T-0001")
        write(self.root, dict({name + "/new.txt": "x\n" for name in ("hooks", "catalog", "templates", "dashboard", "tests", ".claude")},
                              **{"tools/checks.py": "print('RESULT: PASS')\n", "studio.json": "{ }\n", "CLAUDE.md": "x\n"}))
        everything = ".claude CLAUDE.md catalog dashboard hooks studio.json templates tests tools"
        files = ["  new      %s/new.txt\n" % name for name in ("hooks", "catalog", "templates", "dashboard", "tests", ".claude")]
        files += ["  changed  tools/checks.py\n", "  changed  studio.json\n", "  new      CLAUDE.md\n"]
        said = self.no("verify", "T-0001", role="qa", says=files + [
            "BLOCKED [C3] C3 spec change control (P3, P2): T-0001 cannot have a yes, for something outside its copy was changed and is not committed.",
            "To look at it:  git diff HEAD -- %s\n" % everything, "Leave it as it is, and name it in your answer"])
        self.assertNotIn("git stash", said, "what qa does not know may be the person's own work")
        event = self.trace()[-1]
        self.assertEqual((event["control"], event["actor"], event["data"]["command"], len(event["data"]["files"])), ("C3", "qa", "worktree.py verify", 9))
        said = self.no("land", "T-0001", says=["T-0001 has not landed, for something outside its copy was changed"] + files)
        self.assertEqual(self.seen(), [])
        self.assertIn("+print('RESULT: PASS')", self.typed(re.search(r"To look at it:  (git diff .*)", said).group(1)))
        self.typed(re.search(r"When it is not, this takes it back and keeps it aside:  (git stash .*)", said).group(1))
        self.assertEqual(self.git("status", "--porcelain"), "M games/pong/tickets/T-0001.md\n M log/events.jsonl")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.git("stash", "pop", "-q")
        self.assertEqual((self.root / "tools" / "checks.py").read_text(encoding="utf-8"), "print('RESULT: PASS')\n")

    def test_the_games_own_folder_was_changed_past_its_copy(self):
        for game, at, name in ((self.game, "", "games/pong/"), (self.own, '-C "%s" ' % self.own.as_posix(), "")):
            with self.subTest(game.name):
                self.built("T-0001", game=game)
                write(game, {"tests/easy.json": "{}\n", "Assets/Game/View.cs": "class View { }\n"})
                (game / "SimTests" / "Tests.cs").unlink()
                shown = game.as_posix() + "/" if at else name
                folders = " ".join(name + folder for folder in ("Assets", "SimTests", "tests"))
                said = self.no("land", "T-0001", game=game, says=(
                    "BLOCKED [C3]", "  new      %stests/easy.json\n" % shown, "  changed  %sAssets/Game/View.cs\n" % shown,
                    "  gone     %sSimTests/Tests.cs\n" % shown, "To look at it:  git %sdiff HEAD -- %s\n" % (at, folders),
                    "this takes it back and keeps it aside:  git %sstash push -u -- %s\n" % (at, folders)))
                self.typed(re.search(r"(git (?:-C .* )?stash .*)", said).group(1))
                self.yes("land", "T-0001", game=game)

    def test_the_pick_of_an_experiment_is_not_committed_yet(self):
        """tools/experiment.py apply writes it into the game's own folder: that is the studio's own way, and the two lines commit it."""
        for game in (self.game, self.own):
            with self.subTest(game.name):
                top = self.root if game == self.game else self.own
                self.commit_in_game({"experiments/E-0001.json": '{"id": "E-0001"}\n', "tests/tapes/sample.json": "[]\n"}, game=game)
                self.built("T-0001", game=game)
                self.git("commit", "-q", "-a", "-m", "The log and the stage", at=top)
                pick = {"Assets/tuning.json": "{}\n", "tests/expected.json": '{"b": 1}\n', "tests/tapes/sample.json": "[1]\n",
                        "experiments/E-0001.json": json.dumps({"id": "E-0001", "applied": {"ticket": "T-0002", "values": {}, "seq": 1}})}
                write(game, pick)
                self.move("T-0002", "qa", game)
                write(game, {"Assets/ball.png": "other"})
                self.no("land", "T-0001", game=game, says=("BLOCKED [C3]", "Assets/ball.png", "Assets/tuning.json"))  # that is not all of it
                self.git("checkout", "-q", "--", "Assets/ball.png", at=game)
                for command, role in (("verify", "qa"), ("land", None)):
                    said = self.no(command, "T-0001", role=role, game=game, says=(
                        "STOP T-0001 ", "the pick of an experiment is in the game now and not committed yet. These two lines commit it"))
                add, commit = re.search(r"\n  (git .*)\n  (git .*)\n", said).groups()
                self.typed(add)
                self.typed(commit)
                self.assertEqual((self.git("status", "--porcelain", at=top), self.git("log", "-1", "--format=%s", at=top)),
                                 ("", "%s: T-0002, the pick of E-0001" % worktree.slug_of(game)))
                self.assertLessEqual({worktree.in_game(worktree.find_place(game), name) for name in self.git(
                    "show", "--format=", "--name-only", "HEAD", at=top).splitlines()}, set(pick) | {"tickets/T-0002.md", "log/events.jsonl"})
                self.yes("land", "T-0001", game=game)
        self.assertEqual(set(worktree.APPLIED), {experiment_schema.TUNING_FILE, experiment_schema.SAMPLE_TAPE, experiment_schema.EXPECTED})

    def test_what_may_lie_there_and_not_be_committed(self):
        """The log, a game's papers, another game; and in .claude what this person allowed for good, and a second studio of Claude Code's."""
        self.built("T-0001")
        write(self.root, {".claude/settings.local.json": "{}\n", "docs/mine.md": "x\n"})
        self.git("worktree", "add", "-q", ".claude/worktrees/other")
        write(self.game, {"docs/mine.md": "x\n", "tickets/T-0003.md": "x\n"})
        write(self.root / "games" / "blocks", {"Assets/mine.cs": "x\n"})
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")

    def test_the_checks_have_run_what_the_builder_wrote(self):
        self.built("T-0001")
        with mock.patch.dict(os.environ, {"FAKE_DO": "Path(%r).write_text('x')" % str(self.root / "tools" / "checks.py")}):
            self.no("land", "T-0001", says=("BLOCKED [C3]", "T-0001 has not landed, for", "  changed  tools/checks.py\n"))
        self.assertEqual((len(self.seen()), self.kept("ticket.landed")), (1, []))
        self.git("checkout", "-q", "--", "tools/checks.py")
        self.yes("land", "T-0001")

    def test_a_landing_beside_it_is_not_taken_for_a_change(self):
        self.built("T-0001")
        late = self.game / "Assets" / "Game" / "late.cs"
        late.write_text("git has written this file, and not yet that it belongs there", encoding="utf-8")
        with mock.patch("time.sleep", side_effect=lambda seconds: late.unlink(missing_ok=True)):
            self.yes("verify", "T-0001", role="qa")

    def test_a_studio_in_no_repository_cannot_be_looked_at_and_that_is_said(self):
        self.built("T-0001", game=self.own)
        remove_tree(self.root / ".git")
        said = self.yes("land", "T-0001", game=self.own)
        self.assertIn("NOTE nobody can see whether the studio's own files were changed. git says: fatal: not a git repository", said)

    def test_a_note_in_the_ticket_that_is_not_committed_is_not_lost(self):
        self.built("T-0001")
        self.change(self.game, "tickets/T-0001.md", "## Evidence\n", "## Evidence\nseen on the big screen, said the person\n")
        self.yes("land", "T-0001")
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("said the person", text)
        self.assertIn("stage: done", text)
        copy = self.copy_of("T-0002")
        self.yes("create", "T-0002")
        with open(copy / "tickets" / "T-0002.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        self.built("T-0002")
        self.change(self.game, "tickets/T-0002.md", "## Evidence\n", "## Evidence\nseen on the big screen, said the person\n")
        self.no("land", "T-0002", says="games/pong/tickets/T-0002.md")

    def test_the_main_folder_is_on_another_branch_or_in_a_merge(self):
        self.built("T-0001")
        self.git("switch", "-q", "-c", "other")
        said = self.no("land", "T-0001", says=("was made from the branch main", "is on other now", "switch main"))
        self.git(*re.search(r"git -C \S+ (branch --set-upstream-to=other ticket/pong-T-0001)", said).group(1).split())
        (self.root / ".git" / "MERGE_HEAD").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.no("land", "T-0001", says="a git merge was begun in")
        (self.root / ".git" / "MERGE_HEAD").unlink()
        self.yes("land", "T-0001")
        self.assertEqual(self.git("symbolic-ref", "--short", "HEAD"), "other")

    def test_the_main_branch_moves_while_the_checks_run(self):
        self.built("T-0001")
        more = "import subprocess; from pathlib import Path; root = Path(%r); n = len(open(os.environ['FAKE_SEEN']).readlines()); " \
               "p = root / 'games' / 'pong' / 'docs' / ('more%%d.md' %% n); " \
               "go = n <= int(os.environ['FAKE_TIMES']); go and p.write_text('x'); " \
               "go and [subprocess.run(['git', '-C', str(root)] + w, check=True) for w in (['add', str(p)], ['commit', '-q', '-m', 'x', '--', str(p)])]" % str(self.root)
        with mock.patch.dict(os.environ, {"FAKE_DO": more, "FAKE_TIMES": "9"}):
            code, said = self.tool("land", "T-0001")
        self.assertEqual((code, len(self.seen())), (1, 3), said)
        self.assertIn("main has moved 3 times while the checks ran. Nothing in the game was changed.", said)
        self.assertFalse((self.game / "Assets" / "Game" / "New.cs").exists())
        with mock.patch.dict(os.environ, {"FAKE_DO": more, "FAKE_TIMES": "4"}):
            said = self.yes("land", "T-0001")
        self.assertIn("main has moved while the checks ran, so once more.", said)
        self.assertEqual(sorted(name for name in self.seen()[-1]["files"] if "more" in name), ["docs/more%d.md" % n for n in range(1, 5)])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_somebody_works_in_the_copy_while_the_checks_run(self):
        copy = self.built("T-0001")
        with mock.patch.dict(os.environ, {"FAKE_DO": "Path(%r).write_text('x')" % str(copy / "Assets" / "late.cs")}):
            self.no("land", "T-0001", says="somebody wrote in its copy while the checks ran. Nothing in the game was changed.\n  Assets/late.cs\n")
        (copy / "Assets" / "late.cs").unlink()
        with mock.patch.dict(os.environ, {"FAKE_DO": "import subprocess; subprocess.run(['git', '-C', %r, 'commit', '-q', '--allow-empty', '-m', 'x'], check=True)" % str(copy)}):
            self.no("land", "T-0001", says="somebody wrote in its copy while the checks ran")

    def test_the_ticket_is_sent_back_while_the_checks_run(self):
        self.built("T-0001")
        real, before = worktree.check, self.git("rev-parse", "HEAD")

        def meanwhile(*given):
            self.move("T-0001", "building")
            return real(*given)
        with mock.patch.object(worktree, "check", meanwhile):
            code, said = self.tool("land", "T-0001")
        self.assertEqual((code, self.git("rev-parse", "HEAD"), self.kept("ticket.landed")), (1, before, []), said)
        self.assertIn("T-0001 has not landed: nobody has said yes to it, or it was sent back since then.", said)
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")

    def test_somebody_works_in_the_game_while_the_checks_run(self):
        self.built("T-0001", {"docs/new.md": "x\n", "docs/key.txt": "x\n"}, role="qa")
        write(self.root, {".git/info/exclude": "key.txt\n"})
        for name in ("docs/new.md", "docs/key.txt"):  # git itself would stop at the first, and write over the second
            with mock.patch.dict(os.environ, {"FAKE_DO": "Path(%r).write_text('mine')" % str(self.game / name)}):
                code, said = self.tool("land", "T-0001")
            self.assertEqual((code, (self.game / name).read_text(encoding="utf-8")), (1, "mine"), said)
            self.assertIn("T-0001 has not landed, and nothing in the game was changed: these files in", said)
            (self.game / name).unlink()
        with mock.patch.dict(os.environ, {"FAKE_DO": "import subprocess; subprocess.run(['git', '-C', %r, 'switch', '-q', '-c', 'other'], check=True)" % str(self.root)}):
            code, said = self.tool("land", "T-0001")
        self.assertEqual((code, self.git("rev-parse", "main")), (1, self.git("rev-parse", "other")), said)
        self.assertIn("went to another branch while the checks ran", said)
        self.git("switch", "-q", "main")
        self.yes("land", "T-0001")

    def test_one_landing_at_a_time(self):
        self.built("T-0001")
        name = self.root / ".git" / "studio-landing"
        with mock.patch.object(worktree, "LAND_WAIT", 0.2), mock.patch.object(worktree, "SAYS_AFTER", 0.1), records.locked(name):
            name.write_text("T-0009, since 01:12", encoding="utf-8")
            said = self.no("land", "T-0001", says=("another ticket is landing at this moment", "run this again then"))
        self.assertIn("Another ticket is landing at this moment: T-0009, since 01:12. This waits for it, ", said)

    def test_a_lock_that_cannot_be_opened_is_not_called_another_ticket(self):
        """A folder lies in its place, or nobody may write there. It said that another ticket is landing, and to wait."""
        self.built("T-0001")
        for name, words, role in (("landing", ("land", "T-0001"), None), ("checks-pong-T-0001", ("verify", "T-0001"), "qa"), ("copies", ("create", "T-0002"), None)):
            lock = self.root / ".git" / ("studio-%s.lock" % name)
            lock.mkdir()
            with self.subTest(name), mock.patch.object(worktree, "SAYS_AFTER", 0.1), mock.patch.object(records, "_OPEN_GRACE", 0.1):
                said = self.no(*words, role=role, says=("the lock cannot be opened, and waiting does not help", lock.name))
                self.assertNotRegex(said, r"(?i)another (?:ticket|command)|run this again")
            lock.rmdir()
        self.yes("land", "T-0001")

    def test_the_checks_of_a_landing_that_was_killed_end_with_it(self):
        self.built("T-0001")
        alive = self.tmp / "alive"
        line = "import sys; sys.path[:0] = [%r]; import worktree; from pathlib import Path; worktree.CHECKS = Path(%r); sys.exit(worktree.main(%r))" % (
            str(REPO / "tools"), str(worktree.CHECKS), ["land", "--project-dir", str(self.game), "T-0001"])
        work = "import time\nfor n in range(200): Path(%r).write_text(str(n)); time.sleep(0.05)" % str(alive)
        land = subprocess.Popen([sys.executable, "-c", line], cwd=str(self.root), env=dict(os.environ, FAKE_DO=work), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        until = time.monotonic() + 30
        while not alive.exists() and time.monotonic() < until:
            time.sleep(0.02)
        land.kill()
        land.wait()
        time.sleep(0.3)
        last = alive.read_text()
        time.sleep(0.3)
        self.assertIn(alive.read_text(), (last, ""), "its checks are still running")  # empty: its end came between the opening and the writing

    def test_a_landing_waits_for_its_turn_and_goes_on(self):
        self.built("T-0001")
        turn = records.locked(self.root / ".git" / "studio-landing")
        turn.__enter__()

        def waited(*words, **how):
            real(*words, **how)
            if "This waits for it" in words[0] and not ended:
                turn.__exit__(None, None, None)
                ended.append("the other one")
        real, ended = print, []
        with mock.patch.object(worktree, "SAYS_AFTER", 0.05), mock.patch.object(worktree, "print", waited, create=True):
            self.yes("land", "T-0001")
        self.assertEqual(ended, ["the other one"])
        self.assertFalse((self.root / ".git" / "studio-landing").exists())

    def test_the_turn_of_a_landing_that_was_killed_is_free_at_once(self):
        self.built("T-0001")
        code = ("import sys, time\nsys.path.insert(0, sys.argv[1])\nimport records\nfrom pathlib import Path\n"
                "with records.locked(Path(sys.argv[2])):\n    print('there', flush=True)\n    time.sleep(60)\n")
        name = self.root / ".git" / "studio-landing"
        other = subprocess.Popen([sys.executable, "-c", code, str(Path(worktree.__file__).parent), str(name)], stdout=subprocess.PIPE)
        self.addCleanup(other.stdout.close)
        other.stdout.readline()
        name.write_text("T-0009, since 01:12", encoding="utf-8")
        other.kill()
        other.wait()
        self.assertTrue(name.with_name("studio-landing.lock").exists(), "it could not take that away")
        self.assertNotIn("landing at this moment", self.yes("land", "T-0001"))

    # ------------------------------------------------------------ when something breaks off
    @unittest.skipUnless(os.name == "nt", "only Windows keeps others from a file that is open")
    def test_a_file_that_is_open(self):
        self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n", "Assets/Game/New.cs": "x\n"})
        with open(self.game / "Assets" / "Game" / "View.cs", "rb"):
            self.no("land", "T-0001", says=("another program has these files open", "  games/pong/Assets/Game/View.cs\n"))
        self.yes("land", "T-0001")

    def test_a_landing_that_was_cut_off_is_ended_by_running_it_again(self):
        copy = self.built("T-0001")
        real = {name: getattr(worktree, name) for name in ("finish", "note", "_commit_the_end", "_take_away")}
        for step in real:  # one after the other, each a little later in the landing
            with self.subTest(step), mock.patch.object(worktree, step, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.tool("land", "T-0001")
        self.assertTrue(copy.exists())
        self.assertEqual(len(self.seen()), 1, "what has landed is not checked once more")
        write(copy, {"Assets/Game/late.cs": "x\n"})  # somebody went on in the copy
        self.assertIn("But the copy of T-0001 was left alone, for this is not in the game.\nNot saved:\n  Assets/Game/late.cs\nTo take", self.yes("land", "T-0001"))
        (copy / "Assets" / "Game" / "late.cs").unlink()
        with mock.patch.object(worktree, "_deleted", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.tool("land", "T-0001")
        self.assertIn("T-0001 has landed. qa has said yes to it", self.yes("land", "T-0001"))
        self.assertEqual([len(self.kept(kind)) for kind in ("ticket.landed", "ticket.verified")], [1, 1])
        self.assertEqual((self.git("status", "--porcelain"), list(copy.parent.parent.parent.iterdir())), ("", []))
        self.assertIn("has landed already", self.yes("land", "T-0001"))

    def test_a_copy_that_cannot_be_removed_is_said_and_the_ticket_is_in(self):
        for tid, later in (("T-0001", "remove"), ("T-0002", "land")):
            copy = self.built(tid, {"Assets/Game/%s.cs" % tid: "x\n"})
            with self.held(copy):
                said = self.yes("land", tid)
            self.assertIn("%s has landed." % tid, said)
            self.assertIn("But the copy of %s was left alone, for a program has a file of it open or is in its folder" % tid, said)
            self.assertIn("(Permission denied). Close that, and run this again.\n", said)
            self.assertTrue((copy / "game.json").is_file())
            self.yes(later, tid)
            self.assertFalse(copy.parent.parent.exists())
            self.assertEqual(self.git("branch", "--list", "ticket/*"), "")

    def test_from_inside_the_copy(self):
        copy = self.built("T-0001")
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(copy)
        self.assertIn("Its copy and its branch are gone.", self.yes("land", "T-0001"))

    def test_what_the_log_says_of_an_older_game_of_that_name_does_not_count(self):
        self.built("T-0001")
        self.yes("land", "T-0001")
        self.move("T-0001", "ready")  # as in a new game of the same name: its own T-0001
        self.git("commit", "-q", "-a", "-m", "x")
        fc.emit("project.created", "x", project="pong", actor="human")
        self.yes("create", "T-0001")
        self.move("T-0001", "qa")
        self.no("land", "T-0001", says="nothing is saved in its copy")

    def test_a_stand_in_for_the_checks_that_was_cut_off_leaves_nothing_behind(self):
        copy = self.built("T-0001")
        write(copy.parent.parent, {".studio/landing/games/pong/Assets/Sim/Old.cs": "from a landing that was cut off", ".studio/.gitignore": "*\n"})
        self.yes("land", "T-0001")
        self.assertNotIn("Assets/Sim/Old.cs", self.seen()[0]["files"])

    def test_when_git_does_not_get_to_its_end_all_is_put_back(self):
        """On Windows a file that is open stops git in the middle, and somebody may press Ctrl+C: some files are new then, some are gone,
        and the branch has not moved."""
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        (copy / "Assets" / "ball.png").unlink()
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")  # so git writes the ticket too, whose stage is not committed in the game
        self.move("T-0001", "blocked", give_up=True)
        self.git("commit", "-q", "-a", "-m", "Given up")  # and nobody has committed that it is wanted after all
        self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n", "Assets/New/New.cs": "x\n", "Assets/Sim/World.cs": "class World { }\n"})
        real, before = worktree.git, self.picture()

        def half(at, *words, **more):
            if words[:2] == ("merge", "--ff-only") and os.path.samefile(at, self.root):
                for name in ("Assets/Game/View.cs", "Assets/New/New.cs"):
                    write(self.game, {name: (copy / name).read_text(encoding="utf-8")})
                (self.game / "Assets" / "ball.png").unlink()
                if ctrl_c:
                    raise KeyboardInterrupt
                return worktree.Said(1, "", "error: unable to unlink old 'games/pong/Assets/Sim/World.cs': Invalid argument")
            if words[:3] == ("checkout", "-q", "HEAD") and ctrl_c == "before":
                real(at, *words, **more)
                raise KeyboardInterrupt
            return real(at, *words, **more)
        with mock.patch.object(worktree, "git", half):
            ctrl_c = False
            self.no("land", "T-0001", says=("T-0001 has not landed: git could not write the files", "What it had written was put back as it was.",
                                            "unable to unlink old"))
            for ctrl_c in ("before", "in the middle"):
                with self.subTest(ctrl_c), self.assertRaises(KeyboardInterrupt):
                    self.tool("land", "T-0001")
                self.assertEqual(self.picture(), before)
        self.assertFalse((self.game / "Assets" / "New").exists())
        self.assertEqual(self.kept("ticket.landed"), [])
        self.yes("land", "T-0001")

    def test_when_the_end_cannot_be_written_the_work_is_in_all_the_same(self):
        """The stage, the event, and the commit of both. The next run does what is left."""
        self.built("T-0001")
        for step, failing, says in (
                ("stage", mock.patch.object(ticket, "move_ticket", return_value=1), r"T-0001 could not be moved to done\. It is in the game \("),
                ("event", self.no_log(), r"the event log has no line about the landing of T-0001: .*Permission denied\. It is in the game \("),
                ("commit", contextlib.nullcontext(), r"could not be committed\. It is in the game .* run this again: it does what is left(?s:.*)not-today")):
            if step == "commit":  # every commit is to be signed, and the program for that is not there
                self.git("config", "gpg.program", "not-today")
                self.git("config", "commit.gpgSign", "true")
            with self.subTest(step), failing:
                code, said = self.tool("land", "T-0001")
                self.assertEqual((code, (self.game / "Assets" / "Game" / "New.cs").is_file()), (1, True), said)
                self.assertRegex(said, says)
                self.assertEqual(len(self.kept("ticket.landed")), step == "commit")
        self.git("config", "commit.gpgSign", "false")
        self.assertIn("Its work was in main already when this command began", self.yes("land", "T-0001"))
        self.assertEqual((len(self.kept("ticket.landed")), self.git("status", "--porcelain")), (1, ""))


class WhoseWorkTests(Repos):
    """What was saved for a ticket lands with it, all of that and nothing else. The main branch counts as it is now."""

    def half_done(self):
        """T-0002 is being built, and qa has loosened a test for it. Nobody has said yes to that."""
        self.yes("create", "T-0002")
        for files, message, role in (({"SimTests/Tests.cs": "class Tests { }\n"}, "T-0002: the old tests do not fit", "qa"),
                                     ({"Assets/Game/Two.cs": "x\n"}, "T-0002: half done", "builder")):
            write(self.copy_of("T-0002"), files)
            self.yes("save", "T-0002", "-m", message, role=role)
        self.move("T-0002", "building")

    def test_a_commit_by_hand_is_seen_however_it_was_merged(self):
        """Two of the same make each other look as if nothing came from them, and `merge -s ours` throws out what has landed."""
        copy = self.built("T-0001")
        begun, made = self.git("rev-parse", "HEAD", at=copy), []
        for n in (1, 2):
            self.git("checkout", "-q", "--detach", begun, at=copy)
            write(copy, {"SimTests/Ball.cs": "class BallTest { }\n"})
            self.git("add", "-A", at=copy)
            self.git("commit", "-q", "-m", "By hand %d" % n, at=copy)
            made.append(self.git("rev-parse", "HEAD", at=copy))
        for one, other in (made, made[::-1]):
            self.git("checkout", "-q", "--detach", one, at=copy)
            self.git("merge", "-q", "--no-ff", "-m", "Joined", other, at=copy)
            made.append(self.git("rev-parse", "HEAD", at=copy))
        self.git("switch", "-q", "ticket/pong-T-0001", at=copy)
        self.git("reset", "-q", "--hard", made[2], at=copy)
        self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "By hand"))
        self.git("merge", "-q", "--no-ff", "-m", "Joined again", made[3], at=copy)
        self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "By hand"))
        self.git("reset", "-q", "--hard", begun, at=copy)
        self.commit_in_game({"Assets/Game/Landed.cs": "x\n"})
        self.git("merge", "-q", "-s", "ours", "-m", "Main is in", "main", at=copy)
        self.no("verify", "T-0001", role="qa", says=('"Main is in"', "is work that is not known to be its own"))

    def hook(self, name, text):
        """Set up a program that git starts at that moment."""
        write(self.root, {".git/hooks/" + name: "#!/bin/sh\n" + text})
        os.chmod(self.root / ".git" / "hooks" / name, 0o755)

    def test_what_a_hook_of_git_adds_to_a_save_is_named_and_a_landing_starts_none(self):
        copy = self.built("T-0001")
        self.hook("pre-commit", "echo {} > games/pong/tests/new.json\ngit add games/pong/tests/new.json\n")
        write(copy, {"SimTests/Ball.cs": "class BallTest { }\n"})
        said = self.yes("save", "T-0001", "-m", "A test", role="qa")
        self.assertIn("NOTE a hook of git has changed these files while they were saved, and nobody has looked at that:\n  tests/new.json\n", said)
        self.assertRegex(said, r"Saved for qa as \w{7}, 2 files:\n  SimTests/Ball.cs\n  tests/new.json\n")
        (copy / "tests" / "new.json").unlink()
        (self.root / ".git" / "hooks" / "pre-commit").unlink()
        self.assertNotIn("a hook of git", self.yes("save", "T-0001", "-m", "Without that", role="qa"))
        self.yes("verify", "T-0001", role="reviewer")
        self.hook("pre-commit", "echo {} > games/pong/tests/new.json\ngit add games/pong/tests/new.json\n")
        self.yes("land", "T-0001")
        self.assertEqual((self.git("ls-files", "games/pong/tests/new.json"), self.git("status", "--porcelain")), ("", ""))

    def test_a_hook_that_writes_below_the_message(self):
        """Such as the number of an issue. Then git does not find the last lines of this tool any more, and the event log says whose save it is."""
        self.hook("commit-msg", "printf '\\nRefs #12\\n' >> \"$1\"\n")
        copy = self.built("T-0001", {"SimTests/Ball.cs": "class BallTest { }\n"}, role="qa")
        self.assertEqual(self.git("log", "-1", "--format=%(trailers:key=Studio-Role,valueonly)", at=copy), "")
        self.yes("verify", "T-0001", role="reviewer")
        write(copy, {"SimTests/Ball.cs": "class BallTest { int by_hand; }\n"})
        self.git("commit", "-q", "-am", self.HAND, at=copy)
        self.no("verify", "T-0001", role="reviewer", says='"By hand": it counts as the builder\'s, for no save of this tool made it\n')
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)
        self.yes("land", "T-0001")

    def test_a_hook_of_the_persons_own_can_refuse_a_save(self):
        """Such as one that looks for passwords. Then all of the work is there still."""
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "password\n"})
        self.hook("pre-commit", "git diff --cached | grep -q '^+password' || exit 0\necho 'there is a password in it' >&2\nexit 1\n")
        self.no("save", "T-0001", "-m", "x", role="builder", says="there is a password in it")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "none\n"})
        self.assertRegex(self.yes("save", "T-0001", "-m", "x", role="builder"), r"Saved for builder as \w{7}, 1 file:\n  Assets/Game/New.cs\n")

    def test_the_work_of_another_ticket_does_not_land_with_this_one(self):
        self.half_done()
        copy = self.built("T-0001")
        tip = self.git("rev-parse", "HEAD", at=copy)
        for words in (("merge", "-q", "--no-edit", "ticket/pong-T-0002"), ("cherry-pick", "ticket/pong-T-0002~1", "ticket/pong-T-0002")):
            with self.subTest(words[0]):
                self.git(*words, at=copy)
                for command, role in (("verify", "qa"), ("land", None)):
                    said = self.no(command, "T-0001", role=role, says=(
                        "BLOCKED [C12]", "on its branch is work that is not known to be its own.\n",
                        '"T-0002: the old tests do not fit": work of T-0002, and main does not have it\n', '"T-0002: half done": work of T-0002',
                        "Work of another ticket lands with that one first, and then:  python"))
                    self.assertNotIn('"T-0001: built"', said)
                self.git("reset", "-q", "--hard", tip, at=copy)
        self.git("merge", "-q", "--no-edit", "ticket/pong-T-0002", at=copy)
        self.move("T-0002", "qa")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.printed(said, "update")  # as the refusal says: the other one first
        self.yes("verify", "T-0001", role="qa")
        self.git("cherry-pick", "--allow-empty", "--keep-redundant-commits", "main~1", at=copy)  # a second time, as another commit
        said = self.no("verify", "T-0001", role="qa", says='"T-0002: half done": work of T-0002, and that one has landed without it\nThe way out, also when ')
        self.assertNotIn("lands with that one first", said)
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets" / "Game" / "Two.cs").is_file() and (self.game / "Assets" / "Game" / "New.cs").is_file())

    def test_files_that_gitignore_names_are_not_lost_without_a_word(self):
        """.gitignore means what the build makes. But obj is a kind of 3D model too, and so the name of an ordinary folder."""
        self.commit_in_game({".gitignore": GAME[".gitignore"] + "obj/\n"})
        model, name = {"Assets/Models/obj/crate.obj": "crate\n"}, "games/pong/Assets/Models/obj/crate.obj"
        self.yes("create", "T-0002")
        write(self.copy_of("T-0002"), dict(model, **{"SimTests/obj/x.json": "", "SimTests/bin/x.dll": "", ".godot/x": ""}))
        said = self.yes("save", "T-0002", "-m", "x", role="builder")
        self.assertIn("There is nothing to save", said)
        self.assertIn("Left out, because .gitignore names them, so the game will not have them:\n  Assets/Models/obj/\nWhen", said)
        self.no("remove", "T-0002", says="Never saved, because .gitignore names them:\n  Assets/Models/obj/\nTo take it away")
        said = self.yes("remove", "T-0002", "--force")
        self.assertIn("+crate", self.typed(re.search(r"is kept for some weeks:  (git .* show \w+)", said)[1]))
        copy = self.built("T-0001")
        write(copy, model)
        self.assertIn("  Assets/Models/obj/\n", self.yes("verify", "T-0001", role="qa"))
        said = self.yes("land", "T-0001")
        kept = re.search(r"What was not saved is kept for some weeks:  git -C \. show (\w+)\n  Assets/Models/obj/  \(\.gitignore names it\)\n", said)[1]
        self.assertEqual(self.git("show", "%s:%s" % (kept, name)), "crate")

    def test_a_file_that_gitignore_does_not_name_any_more(self):
        """What comes from the main branch may name less, and then a file that was never saved is one that somebody has to save."""
        write(self.built("T-0001"), {"Assets/key.local": "x\n"})
        self.commit_in_game({".gitignore": GAME[".gitignore"].replace("*.local\n", "")})
        self.no("land", "T-0001", says="not everything in the copy of T-0001 is saved, so it cannot land:\n  Assets/key.local\nWhoever wrote it saves it")
        self.assertEqual(self.seen(), [], "that is said before the checks, for they take minutes")

    def test_what_comes_from_the_main_branch_is_not_written_over_a_file_that_gitignore_names(self):
        """git does that without a word, and no commit has such a file."""
        def comes(*names):
            for name in names:
                write(self.game, {"Assets/" + name: "theirs\n"})
                self.git("add", "-f", "--", "games/pong/Assets/" + name)
            self.git("commit", "-q", "-m", "Files that .gitignore names", "--", "games/pong/Assets")
        first, found = self.built("T-0001"), (
            "for a new file comes where one stands that no save holds:\n  Assets/a.local  (.gitignore names it)\n  Assets/key.local  "
            "(.gitignore names it)\nPut it somewhere else, and run this again.")
        self.yes("create", "T-0002")
        comes("key.local", "a.local/b.txt")
        write(first, {"Assets/key.local": "mine\n", "Assets/a.local": "mine too\n"})
        before = self.picture(first)
        self.no("update", "T-0001", says="main was not brought into the copy of T-0001, " + found)
        self.no("land", "T-0001", says="T-0001 has not landed, and nothing was changed, " + found)
        self.assertEqual(self.picture(first), before)
        for name in ("key.local", "a.local"):
            (first / "Assets" / name).unlink()
        self.yes("update", "T-0001")
        self.assertEqual((first / "Assets/key.local").read_text(encoding="utf-8"), "theirs\n")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        copy = self.copy_of("T-0002")
        write(copy, {"Assets/Game/New.cs": "another\n", "Assets/key.local": "mine\n", "Assets/a.local": "mine too\n"})
        self.yes("save", "T-0002", "-m", "x", role="builder")
        before = self.picture(copy)
        self.no("update", "T-0002", says="main was not brought into the copy of T-0002, " + found)
        self.assertEqual(self.picture(copy), before)
        for name in ("key.local", "a.local"):
            (copy / "Assets" / name).unlink()
        self.assertIn("  Assets/Game/New.cs  (builder)\n", self.yes("update", "T-0002"))
        self.assertEqual((copy / "Assets/key.local").read_text(encoding="utf-8"), "theirs\n")

    def test_what_gitignore_names_no_more_stays_when_it_is_put_back(self):
        self.commit_in_game({".gitignore": "/Assets/key.local\n/Assets/a.local\n"})
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        write(copy, {"Assets/key.local": "mine\n"})
        self.commit_in_game({".gitignore": "/Assets/a.local\n"})
        self.yes("update", "T-0002")
        write(copy, {"Assets/Game/Half.cs": "x\n"})
        self.assertIn("Assets/key.local", self.git("status", "--porcelain", at=copy))
        self.yes("update", "T-0002", "--put-back")
        self.assertEqual((copy / "Assets/key.local").read_text(encoding="utf-8"), "mine\n")
        self.assertEqual((self.git("status", "--porcelain", at=copy), (copy / "Assets/Game/Half.cs").exists()), ("", False))

    def test_the_same_after_a_save_that_was_refused(self):
        """That one has taken all of the copy into git's index already."""
        self.commit_in_game({".gitignore": "/Assets/key.local\n"})
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        write(copy, {"Assets/key.local": "mine\n"})
        self.commit_in_game({".gitignore": "/Assets/a.local\n", "Assets/main.txt": "main's\n"})
        self.yes("update", "T-0002")
        self.no("save", "T-0002", "-m", "x", says="the marks <<<<<<< and >>>>>>> still stand")
        self.yes("update", "T-0002", "--put-back")
        self.assertEqual((copy / "Assets/key.local").read_text(encoding="utf-8"), "mine\n")
        self.assertEqual((self.git("status", "--porcelain", at=copy), (copy / "Assets/main.txt").exists()), ("", False))

    def test_very_many_files_that_gitignore_names(self):
        """Windows takes no more than 32767 signs in one command."""
        self.built("T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/%s/%03d.local" % ("a-long-name-" * 8, n): "%d\n" % n for n in range(400)})  # Windows takes a space off the end
        self.move("T-0001", "building")
        write(copy, {"docs/spec.md": "the builder's\n"})
        said = self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder")
        kept = re.search(r"Everything as it was until now is kept for some weeks:  git .* show (\w+)", said)[1]
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", kept).count(".local"), 400)

    def test_what_is_put_back_takes_no_file_along_that_gitignore_names(self):
        """A program made a folder where a file was, and in it is such a file."""
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        self.move("T-0002", "building")
        for words in (("save", "T-0002", "-m", "x", "--put-back"), ("update", "T-0002", "--put-back")):
            with self.subTest(words[0]):
                if words[0] == "update":
                    self.yes("update", "T-0002")
                (copy / "docs" / "spec.md").unlink()
                write(copy, {"docs/spec.md/key.local": "mine\n"})
                said = self.yes(*words, role="builder")
                self.assertEqual((copy / "docs" / "spec.md").read_text(encoding="utf-8"), "# Spec\n")
                self.assertIn("+mine\n", self.typed(re.search(r"Everything as it was until now is kept for some weeks:  (git .* show \w+)", said)[1]))

    def test_work_that_somebody_has_merged_by_hand(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
        self.move("T-0001", "review")
        self.git("merge", "-q", "ticket/pong-T-0001")
        self.no("land", "T-0001", says=("nothing was checked: nothing is saved in its copy that main does not have, and nobody has said yes to it",
                                        "python tools/checks.py games/pong --godot\nOnly when that ends with RESULT: PASS"))

    def test_the_picture_of_a_ticket_becomes_that_of_the_game(self):
        """The person on the dashboard sees how the game looks now, and nobody has to take a picture for that."""
        its, copy = self.game / ".studio" / "look.png", self.built("T-0001")
        look = copy / ".studio" / "look.png"
        look.parent.mkdir(exist_ok=True)
        one = b"\x89PNG\r\n\x1a\none" + b"IEND\xaeB`\x82"
        look.write_bytes(one)
        os.utime(look, (1000, 1000))
        self.yes("land", "T-0001")
        self.assertEqual((its.read_bytes(), its.stat().st_mtime), (one, 1000), "it says when it was made")
        self.assertEqual([p.name for p in (its.parent / "album").iterdir()], ["T-0001.png"])  # and it stays there when the next one comes (tools/album.py)
        place = [SimpleNamespace(game=folder) for folder in (self.game, self.tmp / "copy")]
        for picture, at, there in ((None, 0, one), (b"old", 500, one), (b"new", 2000, b"new")):
            look = place[1].game / ".studio" / "look.png"
            if picture:
                write(place[1].game, {".studio/look.png": picture.decode()})
                os.utime(look, (at, at))
            worktree.keep_look(*place)
            self.assertEqual((its.read_bytes(), [p.name for p in its.parent.glob("look*")]), (there, ["look.png"]), picture)
        write(place[1].game, {".studio/look.png": "newest"})
        os.utime(look, (3000, 3000))
        real, tries = os.replace, []

        def read_by_the_page(old, new):  # Windows puts nothing in the place of a file that the dashboard reads at that moment
            tries.append(old)
            if len(tries) == 1:
                raise PermissionError(13, "in use")
            real(old, new)
        with mock.patch.object(worktree.os, "replace", read_by_the_page):
            worktree.keep_look(*place)
        self.assertEqual((its.read_bytes(), [p.name for p in its.parent.glob("look*")]), (b"newest", ["look.png"]))

    def test_the_film_of_a_ticket_goes_with_its_picture(self):
        """An old one beside a new picture would show another game."""
        place = [SimpleNamespace(game=self.tmp / name) for name in ("its", "copy")]
        its, copy = (one.game / ".studio" for one in place)
        its.parent.mkdir()
        for at, picture, film, there in ((1000, "one", "film one", [b"film one", b"one"]), (500, "old", "film old", [b"film one", b"one"]),
                                         (2000, "two", None, [b"two"]), (3000, "three", "film three", [b"film three", b"three"])):
            shutil.rmtree(copy, ignore_errors=True)
            write(place[1].game, {".studio/look.png": picture, **({".studio/film.webp": film} if film else {})})
            os.utime(copy / "look.png", (at, at))
            worktree.keep_look(*place)
            self.assertEqual([p.read_bytes() for p in sorted(its.iterdir())], there, picture)
        old = godot_run.as_film(b"\x89PNG\r\n\x1a\n" + b"x" * 60, 9)  # an older studio made it, and the small copy beside it
        (copy / "film.png").write_bytes(old)
        for at in (4000, 5000):
            os.utime(copy / "look.png", (at, at))
            worktree.keep_look(*place)
            self.assertEqual({p.name: p.read_bytes() for p in its.glob("film*")}, {"film.png": old} if at == 4000 else {"film.webp": b"new"})
            (copy / "film.webp").write_bytes(b"new")
            (copy / "film.png").unlink(missing_ok=True)

    def test_a_landing_keeps_the_picture_of_somebody_who_plays(self):
        import godot_run
        place, png = [SimpleNamespace(game=self.tmp / name) for name in ("its", "copy")], b"\x89PNG\r\n\x1a\n" + b"x" * 60
        its, copy = (one.game / ".studio" for one in place)
        for folder in (its, copy):
            folder.mkdir(parents=True)
        played = godot_run._played(png)
        for at, picture, there, says in ((1000, png, png, ""), (2000, played, played, ""), (3000, png, played, "The person's page keeps its picture"),
                                         (4000, played + b"new", played + b"new", "")):
            (copy / "look.png").write_bytes(picture)
            (copy / "film.webp").write_bytes(b"film %d" % at)
            os.utime(copy / "look.png", (at, at))
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                worktree.keep_look(*place)
            self.assertEqual((its / "look.png").read_bytes(), there, at)
            self.assertEqual((its / "film.webp").read_bytes(), b"film %d" % (2000 if says else at))
            self.assertEqual(said.getvalue()[:len(says)] if says else said.getvalue(), says)
        (its / "look.png").write_bytes(png)  # somebody looked at the recording in the game's own folder, after the picture of the copy was made
        os.utime(its / "look.png", (5000, 5000))
        worktree.keep_look(*place)
        self.assertEqual(((its / "look.png").read_bytes(), (its / "film.webp").read_bytes()), (played + b"new", b"film 4000"), "a newer one of the recording gives way too")

    def test_the_film_comes_along_although_a_virus_scanner_looks_at_it(self):
        place, replace, refused = [SimpleNamespace(game=self.tmp / name) for name in ("its", "copy")], os.replace, []
        place[0].game.mkdir()
        write(place[1].game, {".studio/look.png": "one", ".studio/film.webp": "film one"})

        def held(old, new):
            if Path(new).name == "film.webp" and not refused:
                refused.append(new)
                raise PermissionError(13, "it is being read")
            replace(old, new)
        with mock.patch.object(worktree.os, "replace", held):
            worktree.keep_look(*place)
        self.assertEqual(sorted(p.name for p in (place[0].game / ".studio").iterdir()), ["film.webp", "look.png"])

    def test_a_ticket_that_lands_twice_is_in_the_log_twice(self):
        self.built("T-0001")
        self.yes("land", "T-0001")
        self.no("create", "T-0001", says="it is in stage done. When there is more to do for it:  python tools/ticket.py move")
        self.move("T-0001", "review")  # the first yes still counts: nobody has sent the ticket back to be built
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "greener\n"})
        self.yes("save", "T-0001", "-m", "T-0001: greener")
        self.no("land", "T-0001", says="and this was saved after it.\n  ")
        self.yes("verify", "T-0001")
        self.yes("land", "T-0001")
        landed = [e["data"] for e in self.kept("ticket.landed")]
        self.assertEqual(([data["by"] for data in landed], len({data["commit"] for data in landed}), len(self.seen())), (["qa", "human"], 2, 3), "two landings and one more yes")


class YesTests(Repos):
    """A yes is for what the one who says it has seen, and for what the ticket asks for."""

    def saved(self, *steps):
        """T-0001 has a copy, in which each (role, files) of these was saved, and is in stage qa. Returns the game in the copy."""
        self.yes("create", "T-0001")
        for role, files in steps:
            write(self.copy_of("T-0001"), files)
            self.yes("save", "T-0001", "-m", "T-0001: by " + role, role=role)
        self.move("T-0001", "qa")
        return self.copy_of("T-0001")

    def test_while_somebody_looks_the_builder_saves_nothing(self):
        copy = self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        write(copy, {"Assets/Game/New.cs": "tidied up\n"})
        for stage in ("review", "qa"):
            self.move("T-0001", stage)
            for more in ((), ("--put-back",)):
                self.no("save", "T-0001", "-m", "tidied up", *more, role="builder", says=(
                    "BLOCKED [C12]", "It is in stage %s, and whoever looks at it there has to find what was handed over" % stage,
                    "python tools/ticket.py move --project-dir games/pong T-0001 building\nThen save."))
        self.rebuilt("T-0001")
        self.move("T-0001", "review")  # the builder may have taken it back, saved and handed it over once more while qa looked
        self.no("verify", "T-0001", role="qa", says=("qa looks at a ticket in stage qa, where the builder saves nothing",
                                                     "python tools/ticket.py move --project-dir games/pong T-0001 qa\nThen look"))
        self.yes("verify", "T-0001", role="reviewer")

    def test_whoever_has_built_does_not_say_yes(self):
        self.saved(("qa", {"Assets/Game/View.cs": "class View { }\n", "tests/new.json": "{}\n", "SimTests/New.cs.uid": "uid://n\n"}))
        self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "for qa has saved these files itself, and they are no tests.\n  Assets/Game/View.cs\nWhoever",
                                                     "the reviewer or the person looks at them and says yes"))
        self.assertEqual(self.kept("ticket.verified"), [])
        self.yes("verify", "T-0001", role="reviewer")
        self.rebuilt("T-0001", {"Assets/Game/View.cs": "class View { int red; }\n"})
        self.yes("verify", "T-0001", role="qa")  # the builder has had the last word in it

    def test_an_agent_says_yes_to_its_own_ticket(self):
        self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        for role in ("qa", "reviewer"):
            with mock.patch.dict(os.environ, {"STUDIO_TICKET": "T-0002"}):
                self.no("verify", "T-0001", role=role, says=("BLOCKED [C12]", "this %s is at work on T-0002, so it leaves T-0001 alone" % role))
        with mock.patch.dict(os.environ, {"STUDIO_TICKET": "T-0001"}):
            self.yes("verify", "T-0001", role="qa")

    def test_a_test_that_qa_had_saved_is_gone(self):
        copy = self.saved(("qa", {"tests/red.json": "red\n"}))
        lost = self.git("rev-parse", "HEAD", at=copy)
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)  # one commit too many was taken back
        self.rebuilt("T-0001", {"Assets/Game/New.cs": "x\n"})
        write(copy, {"tests/hint.json": "{}\n"})
        self.yes("save", "T-0001", "-m", "T-0001: a hint", role="tech-lead")  # who does not judge has not looked at the loss
        self.no("verify", "T-0001", role="qa", says=(
            "this was saved for it, and is not on its branch any more.\n  %s \"T-0001: by qa\"  (qa)\n" % lost, "To have a file of it back:  git -C "))
        self.git("checkout", "-q", lost[:12], "--", "tests/red.json", at=copy)
        self.yes("save", "T-0001", "-m", "T-0001: red again", role="qa")
        self.yes("verify", "T-0001", role="qa")
        write(copy, {"tests/blue.json": "blue\n"})
        self.yes("save", "T-0001", "-m", "T-0001: blue too", role="qa")
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)  # so the yes is again for what is there
        self.assertNotIn("red", self.no("land", "T-0001", says=("is not on its branch any more", '"T-0001: blue too"')))
        self.change(copy, "tickets/T-0001.md", "## Evidence\n", "## Evidence\nThere is no blue any more.\n")
        self.assertRegex(self.yes("save", "T-0001", "-m", "T-0001: no blue", role="qa"), 'NOTE T-0001: this was saved for it before, .*\n.*blue too')
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")

    def test_what_git_has_made_of_the_last_save(self):
        """Written anew, it is there. Taken back, qa says why, whoever made it: else nobody could ever say yes again."""
        copy = self.saved(("builder", {"Assets/Game/New.cs": "x\n"}), ("builder", {"Assets/Game/More.cs": "x\n"}))
        write(copy, {"Assets/Game/Forgotten.cs": "x\n", "Assets/Game/More.cs": "class More { }\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "--amend", "--no-edit", at=copy)
        self.yes("verify", "T-0001", role="qa")
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)
        self.no("verify", "T-0001", role="qa", says=("this was saved for it, and is not on its branch any more.\n", '"T-0001: by builder"  (builder)\nqa looks'))
        self.change(copy, "tickets/T-0001.md", "## Evidence\n", "## Evidence\nIt is good without the rest.\n")
        self.assertRegex(self.yes("save", "T-0001", "-m", "T-0001: no more", role="qa"), r"NOTE T-0001: this was saved for it before, .*\n.*  \(builder\)\n")
        self.yes("verify", "T-0001", role="qa")
        self.commit_in_game({"docs/spec.md": "More\n"})
        self.git("rebase", "-q", "main", at=copy)
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")

    def test_what_the_log_says_that_qa_was_told(self):
        """An older tool wrote no list down, and then a later save of qa counts as told of all. So does one with a line that somebody has spoiled."""
        copy = self.saved(("qa", {"tests/red.json": "red\n"}))
        red = self.git("rev-parse", "HEAD", at=copy)
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)
        write(copy, {"tests/blue.json": "blue\n"})
        self.assertIn('  %s "T-0001: by qa"  (qa)\n' % red, self.yes("save", "T-0001", "-m", "T-0001: blue", role="qa"))
        *events, last = self.kept("ticket.saved")
        self.assertEqual(last["data"].pop("lost"), [red[:12]])
        for lost, told in (([red[:12]], True), ([], False), ([["x"], None], False), ("x", True), (3, True), (None, True)):
            now = events + [dict(last, data=dict(last["data"], **{} if lost is None else {"lost": lost}))]
            with self.subTest(lost=lost), mock.patch.object(worktree, "kept_events", return_value=now):
                said = self.tool("verify", "T-0001", role="qa")[1]
                self.assertIn("The yes of qa to T-0001 is recorded" if told else "this was saved for it, and is not on its branch any more", said)

    def test_what_qa_has_saved_is_in_the_main_branch_already(self):
        """The person has merged the ticket's branch with git alone, and somebody has changed the test since. Nothing is gone."""
        self.saved(("qa", {"tests/red.json": "red\n"}))
        self.git("merge", "-q", "--no-ff", "--no-edit", "ticket/pong-T-0001")
        self.commit_in_game({"tests/red.json": "blue\n"})
        self.yes("update", "T-0001")
        self.rebuilt("T-0001", {"Assets/Game/More.cs": "class More { }\n"})
        self.yes("verify", "T-0001", role="qa")

    def test_what_a_ticket_asks_for_was_changed_beside_its_copy(self):
        """By a program that a builder has started, or by the person. The copy was built by the old words, and looked at."""
        self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        path, old = self.game / "tickets" / "T-0001.md", "- [ ] it does what the title says"
        self.change(self.game, "tickets/T-0001.md", old, "- [x] it does something")
        why = ("BLOCKED [C3]", "for the ticket itself was changed in the game's own folder and that is not committed")
        said = self.no("verify", "T-0001", role="qa", says=why + ("Leave it as it is, and name it in your answer: the person decides.",))
        self.assertIn("+- [x] it does something", self.typed(re.search(r"To look at it:  (git diff .*)", said)[1]))
        self.change(self.game, "tickets/T-0001.md", "- [x] it does something", old)
        self.yes("verify", "T-0001", role="qa")
        self.change(self.game, "tickets/T-0001.md", old, "- [ ] it does something")
        said = self.no("land", "T-0001", says=why + ("When the change is right, commit it, and bring it into the copy",))
        self.git("commit", "-q", "-m", "Another idea", "--", path)
        self.no("land", "T-0001", says="and since then the ticket itself was changed in main. Bring that into the copy first")
        self.no("verify", "T-0001", role="qa", says="for the ticket itself was changed in main, and its copy does not have that yet")
        self.printed(said, "update")
        self.no("land", "T-0001", says="and since then the ticket itself was changed in main")
        self.yes("verify", "T-0001", role="qa")
        # a tick and the evidence are not what it asks for
        self.change(self.game, "tickets/T-0001.md", "- [ ] it does something", "- [x] it does something")
        self.change(self.game, "tickets/T-0001.md", "## Evidence\n", "## Evidence\nRESULT: PASS\n")
        self.yes("land", "T-0001")
        self.assertIn("- [x] it does something\n", self.git("show", "HEAD:games/pong/tickets/T-0001.md"))


class ChecksOfTheYesTests(Repos):
    """The checks run before the yes is written, and the landing does not repeat them on the same files."""
    REST = ["--controls", "C25,C27,C28"]

    def saved(self, tid="T-0001", files=None):
        self.yes("create", tid)
        write(self.copy_of(tid), files or {"Assets/Game/New.cs": "class New { }\n"})
        self.yes("save", tid, "-m", "x", role="builder")
        self.move(tid, "qa")
        return self.copy_of(tid)

    def ran(self):
        """What each run of the checks was asked for."""
        return [[word for word in run["argv"][1:] if word != "--from-nothing"] for run in self.seen()]

    def test_the_yes_names_the_checks_that_ran_on_its_commit(self):
        copy = self.saved()
        write(copy, {"Assets/Game/key.local": "only here"})
        said = self.yes("verify", "T-0001", role="qa")
        self.assertRegex(said, r"(?s)^Checking T-0001 .*\nRESULT: PASS\n.*\nThe yes of qa to T-0001 is recorded")
        event, tip = self.kept("ticket.verified")[0]["data"], self.git("rev-parse", "HEAD", at=copy)
        self.assertEqual((event["commit"], event["role"], event["godot"]), (tip, "qa", True))
        self.assertEqual(event["checks"], {one: "found by " + one for one in ("C7", "C8", "C9", "C25", "C27", "C28")})
        self.assertEqual(self.ran(), [["--godot"]])
        self.assertIn("Assets/Game/New.cs", self.seen()[0]["files"])
        self.assertNotIn("Assets/Game/key.local", self.seen()[0]["files"])

    def test_no_yes_when_a_check_is_red(self):
        self.saved(files={"Assets/Game/Both.cs": "LEFT RIGHT\n"})
        for role in ("qa", "reviewer", None):  # the person's own yes too
            said = self.no("verify", "T-0001", role=role, says=("LEFT and RIGHT together", "RESULT: FAIL (C9)", "T-0001 cannot have a yes: not all checks pass",
                                                                "qa mends it", "the ticket goes back to the builder"))
            self.assertNotIn("has not landed", said)
        with mock.patch.dict(os.environ, FAKE_SAYS="RESULT: INCOMPLETE (skipped: C8)", FAKE_CODE="0"):
            self.no("verify", "T-0001", role="qa", says="cannot have a yes")
        self.assertEqual(self.kept("ticket.verified"), [])

    def test_without_godot_the_yes_says_so_and_the_landing_checks_everything(self):
        self.saved()
        with mock.patch.dict(os.environ, GODOT_BIN=str(self.tmp / "no godot")):
            self.assertNotIn("has not landed", self.no("verify", "T-0001", role="qa", says="T-0001 cannot have a yes: Godot is not where it should be"))
        with mock.patch.dict(os.environ, GODOT_BIN="none"):
            self.assertIn("The game was not started in Godot, for there is none on this computer.", self.yes("verify", "T-0001", role="qa"))
            self.assertIs(self.kept("ticket.verified")[0]["data"]["godot"], False)
            self.no("land", "T-0001", says="--without-godot")
        self.yes("land", "T-0001")
        self.assertEqual(self.ran(), [[], ["--godot"]])

    def test_the_landing_does_not_repeat_them_on_the_same_files(self):
        """What has come into the game since is a text that none of the three reads."""
        self.saved()
        self.yes("verify", "T-0001", role="qa")
        self.commit_in_game({"docs/more.md": "x\n", "requests/R-0001.json": "{}\n", "experiments/E-0001.json": "{}\n", "game-map.json": "{}\n"})
        said, at = self.yes("land", "T-0001"), self.kept("ticket.verified")[0]["ts"][:16].replace("T", " ")
        self.assertIn("The game would be, file for file, what the checks of the yes passed on at %s UTC." % at, said)
        self.assertEqual(self.ran(), [["--godot"], self.REST])
        landed = self.kept("ticket.landed")[0]["data"]
        self.assertEqual(landed["checks"], dict({one: "found by %s (at the yes of qa, %s UTC, on the same files)" % (one, at) for one in worktree.TWICE},
                                                **{one: "found by " + one for one in ("C25", "C27", "C28")}))

    def test_what_always_runs_can_stop_the_landing_all_the_same(self):
        self.saved()
        self.yes("verify", "T-0001", role="qa")
        with mock.patch.dict(os.environ, FAKE_SAYS="RESULT: FAIL (C25)", FAKE_CODE="1"):
            self.no("land", "T-0001", says=("RESULT: FAIL (C25)", "T-0001 has not landed, and nothing in the game was changed"))
        self.assertEqual(self.ran()[1:], [self.REST])

    def test_they_all_run_when_the_game_is_another_one(self):
        """Also for a file in docs/ that is no text: Godot's build takes every .cs that it finds."""
        for files in ({"Assets/Sim/More.cs": "x\n"}, {"tests/more.json": "{}\n"}, {"docs/More.cs": "x\n"}, {"docs/con.md": "x\n"},
                      {"game.json": '{"slug": "pong", "title": "x"}'}):
            if os.name == "nt" and "docs/con.md" in files:
                continue  # nobody can make such a file there, and git cannot take one
            with self.subTest(files):
                self.saved()
                self.yes("verify", "T-0001", role="qa")
                self.commit_in_game(files)
                self.assertIn("Checking T-0001 together with main", self.yes("land", "T-0001"))
                self.assertEqual(self.ran()[-1], ["--godot"])
                self.move("T-0001", "ready")
                self.git("rm", "-q", *(["games/pong/Assets/Game/New.cs"] + ["games/pong/" + one for one in files if one != "game.json"]))
                self.git("commit", "-q", "-a", "-m", "As it was")
        self.saved()
        self.yes("verify", "T-0001", role="qa")
        write(self.root, {".gitattributes": "* text eol=crlf\n"})
        self.git("commit", "-q", "-a", "-m", "Other line ends")
        self.yes("land", "T-0001")
        self.assertEqual(self.ran()[-1], ["--godot"])

    def test_they_all_run_when_what_they_go_by_is_another_one(self):
        self.saved()
        self.yes("verify", "T-0001", role="qa")
        yes = self.kept("ticket.verified")[0]["data"]
        copy = worktree.copy_for(worktree.find_place(self.game), "T-0001")

        def left_out(**other):
            self.forget()
            event = {"actor": "qa", "ts": "2026-12-31T18:20:00Z", "data": {k: v for k, v in dict(yes, **other).items() if v is not None}}
            return bool(worktree.passed_before(worktree.find_place(self.game), copy, yes["commit"], event))
        self.assertTrue(left_out())
        for other in ({"checks": None}, {"checks": {"C7": "x", "C9": "x"}}, {"godot": False}, {"godot": None}, {"checked_with": None}):
            with self.subTest(other):
                self.assertFalse(left_out(**other))
        for name in ("tools/checks.py", "catalog/godot/new.json", "studio.json"):
            with self.subTest(name):
                file = self.root / name
                before = file.read_bytes() if file.exists() else None
                write(self.root, {name: "other\n"})
                self.assertFalse(left_out())
                file.write_bytes(before) if before is not None else file.unlink()
                self.assertTrue(left_out())
        godot = self.tmp / "godot"
        godot.write_bytes(b"4.8.0")
        with mock.patch.dict(os.environ, GODOT_BIN=str(godot)):
            self.assertFalse(left_out(), "another Godot")
            yes["checked_with"] = worktree.checked_with(copy)
            self.assertTrue(left_out())
            godot.write_bytes(b"4.8.1 in the same place")
            self.assertFalse(left_out(), "a newer one in its place")
        with mock.patch.object(shutil, "which", lambda name, which=shutil.which: None if name == "dotnet" else which(name)):
            yes["checked_with"] = worktree.checked_with(copy)
        if shutil.which("dotnet"):
            self.assertFalse(left_out(), "another .NET")

    def test_they_all_run_when_a_file_above_the_game_is_another_one(self):
        """git takes .gitattributes out of each folder above the game, and dotnet NuGet.config."""
        for name in ("games/.gitattributes", "games/NuGet.config", "NuGet.config", "README.md", "log/x.txt"):
            with self.subTest(name):
                self.saved()
                self.yes("verify", "T-0001", role="qa")
                write(self.root, {name: "# other\n"})
                self.git("add", "-A", "--", name)
                self.git("commit", "-q", "-m", "Above the game")
                self.yes("land", "T-0001")
                self.assertEqual(self.ran()[-1], self.REST if name in ("README.md", "log/x.txt") else ["--godot"])
                self.move("T-0001", "ready")
                self.git("rm", "-q", "games/pong/Assets/Game/New.cs")
                self.git("commit", "-q", "-a", "-m", "As it was")

    def test_a_check_that_did_not_run_sends_no_ticket_back(self):
        """No builder can mend a computer without .NET, and the ticket would go in a circle."""
        self.saved()
        with mock.patch.dict(os.environ, FAKE_SAYS="RESULT: INCOMPLETE (skipped: C8)", FAKE_CODE="1"):
            said = self.no("verify", "T-0001", role="qa", says=("T-0001 cannot have a yes: not all checks pass, for some did not run", "Leave the ticket in its stage"))
        self.assertNotIn("back to the builder", said)

    def test_a_copy_is_not_taken_away_under_its_checks(self):
        self.saved()
        with mock.patch.object(worktree, "REMOVE_WAIT", 0.1), records.locked(self.root / ".git" / "studio-checks-pong-T-0001"):
            self.no("remove", "T-0001", "--force", says="the copy of T-0001 is still there: another command is checking this ticket")
        self.assertTrue(self.copy_of("T-0001").is_dir())
        self.yes("remove", "T-0001", "--force")

    def test_a_yes_from_before_this_counts_and_everything_runs(self):
        copy = self.saved()
        fc.emit("ticket.verified", "x", project="pong", actor="qa", ticket="T-0001", data={"commit": self.git("rev-parse", "HEAD", at=copy), "role": "qa"})
        self.yes("land", "T-0001")
        self.assertEqual(self.ran(), [["--godot"]])

    def test_other_tickets_go_on_while_the_checks_run(self):
        """T-0002 is saved, gets its yes and lands. The yes to T-0001 is for its own commit, so it is written all the same."""
        self.saved()
        self.saved("T-0002", {"Assets/Game/Two.cs": "x\n"})
        real, done = worktree.check, []

        def meanwhile(place, copy, *given):
            if not done:
                done.append(copy.ticket)
                write(self.copy_of("T-0002"), {"tests/two.json": "{}\n"})
                with mock.patch.object(records, "LOCK_WAIT", 0.1):
                    self.yes("save", "T-0002", "-m", "a test", role="qa")
                    self.yes("verify", "T-0002", role="qa")
                    self.yes("land", "T-0002")
            return real(place, copy, *given)
        with mock.patch.object(worktree, "check", meanwhile):
            self.yes("verify", "T-0001", role="qa")
        self.assertEqual([e["ticket"] for e in self.kept("ticket.verified")], ["T-0002", "T-0001"])
        self.yes("land", "T-0001")
        self.assertEqual(self.ran()[-1], ["--godot"], "the game is another one now")

    def test_what_changes_while_the_checks_run_is_seen(self):
        copy = self.saved()
        real = worktree.check

        def refused(meanwhile, *says):
            def check(*given):
                found = real(*given)
                meanwhile()
                return found
            with mock.patch.object(worktree, "check", check):
                code, said = self.tool("verify", "T-0001", role="qa")
            self.assertEqual((code, self.kept("ticket.verified")), (1, []), said)
            for text in says:
                self.assertIn(text, said)

        def save():
            write(copy, {"tests/new.json": "{}\n"})
            self.yes("save", "T-0001", "-m", "a test", role="qa")
        refused(save, "T-0001 cannot have a yes: something was saved in its copy while the checks ran")
        refused(lambda: self.move("T-0001", "building"), "T-0001 is in stage building")
        self.move("T-0001", "qa")
        refused(lambda: (self.move("T-0001", "building"), self.move("T-0001", "qa")), "T-0001 cannot have a yes: it was sent back while the checks ran")
        refused(lambda: write(copy, {"Assets/late.cs": "x\n"}), "not everything in the copy of T-0001 is saved", "Assets/late.cs")
        (copy / "Assets" / "late.cs").unlink()
        refused(lambda: write(self.root, {"tools/checks.py": "x\n"}), "BLOCKED [C3]", "tools/checks.py")
        self.git("checkout", "-q", "--", "tools/checks.py")
        self.yes("verify", "T-0001", role="qa")

    def test_two_that_check_the_same_ticket_wait_for_each_other(self):
        self.saved()
        self.yes("verify", "T-0001", role="qa")
        with mock.patch.object(worktree, "CHECKS_WAIT", 0.1), records.locked(self.root / ".git" / "studio-checks-pong-T-0001"):
            self.no("verify", "T-0001", role="reviewer", says="T-0001 cannot have a yes: another command is checking this ticket")
            self.no("land", "T-0001", says="T-0001 has not landed: another command is checking this ticket")
        env = dict(os.environ, STUDIO_ROLE="qa", FAKE_DO="import time; assert not (game / 'mine').exists(); (game / 'mine').touch(); time.sleep(0.3); "
                   "assert (game / 'mine').exists()")
        line = "import sys; sys.path[:0] = [%r]; import worktree; from pathlib import Path; worktree.CHECKS = Path(%r); sys.exit(worktree.main(%r))" % (
            str(REPO / "tools"), str(worktree.CHECKS), ["verify", "--project-dir", str(self.game), "T-0001"])
        both = [subprocess.Popen([sys.executable, "-c", line], cwd=str(self.root), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for _ in range(2)]
        said = [one.communicate(timeout=60)[0].decode("utf-8", "replace") for one in both]
        self.assertEqual([one.returncode for one in both], [0, 0], "\n".join(said))
        self.assertEqual(len(self.kept("ticket.verified")), 3)

    def test_a_pick_that_went_into_the_game_since_does_not_make_an_older_copy_red(self):
        """Its record there says that it is not in yet. So the stage of its ticket stays there what it was, until the main branch comes in."""
        pick = TICKET.replace("kind: code", "kind: tuning\nexperiment_ref: E-0001") % ("T-0003", "x", "ready", "x")
        self.commit_in_game({"tickets/T-0003.md": pick})
        self.saved()
        self.move("T-0003", "done")
        self.move("T-0002", "blocked")
        self.git("commit", "-q", "-a", "-m", "The pick is in")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        stages = [[records.split_front_matter(run["files"]["tickets/T-000%d.md" % n])[0]["stage"] for n in (1, 2, 3)] for run in self.seen()]
        self.assertEqual(stages, [["done", "blocked", "ready"], ["done", "blocked", "done"]])

    def test_no_agent_writes_a_yes_past_the_tool(self):
        import studio_events
        for role in ("builder", "qa", "human"):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(studio_events._cli(["emit", "--type", "ticket.verified", "--actor", "qa", "--summary", "s", "--project", "pong"]), 2)
            self.assertIn("worktree.py verify", said.getvalue())
        self.assertEqual(self.kept("ticket.verified"), [])


class RemoveTests(Repos):
    def test_a_copy_with_nothing_in_it(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"SimTests/obj/x.json": "x"})  # .gitignore names it: nobody needs it
        self.assertIn("The copy of T-0001 is taken away.", self.yes("remove", "T-0001"))
        self.assertFalse(self.copy_of("T-0001").parent.parent.exists())
        self.assertEqual(self.git("branch", "--list", "ticket/*"), "")
        event = self.kept()[-1]
        self.assertEqual((event["type"], event["ticket"], event["control"], event["data"]["commits"]), ("note", "T-0001", "C12", []))
        self.no("remove", "T-0001", says="T-0001 has no copy")

    def test_work_that_is_not_saved_or_has_not_landed_is_kept(self):
        copy = self.built("T-0001")
        write(copy, {"Assets/Game/late.cs": "late\n"})
        self.no("remove", "T-0001", says=("Not saved:\n  Assets/Game/late.cs\n", 'Not landed:\n  ', '"T-0001: built"', "remove --project-dir games/pong T-0001 --force"))
        self.assertTrue((copy / "Assets" / "Game" / "late.cs").is_file())
        said = self.yes("remove", "T-0001", "--force")
        self.assertFalse(copy.exists())
        kept = re.search(r"git -C (\S+|\"[^\"]+\") show ([0-9a-f]{12})", said).group(2)
        self.assertEqual(self.git("show", kept + ":games/pong/Assets/Game/late.cs"), "late")
        self.assertIn("still on the branch ticket/pong-T-0001, and create goes on from it", said)
        self.assertRegex(self.yes("list"), r"T-0001 +qa +no copy +1 ahead, 0 behind +the branch ticket/pong-T-0001")
        self.no("remove", "T-0001", says="Not landed:")
        self.git(*re.search(r"git -C \S+ (branch -D \S+)", said).group(1).split())
        self.assertIn("No ticket of pong has a copy.", self.yes("list"))

    def test_of_a_ticket_that_was_given_up_it_goes_without_more_words(self):
        """Claude Code asks in its own window before each --force, and in a run the night would end there."""
        copy = self.built("T-0001")
        write(copy, {"Assets/Game/late.cs": "late\n"})
        self.move("T-0001", "blocked", give_up=True)
        said = self.yes("remove", "T-0001")
        self.assertFalse(copy.exists())
        self.assertIn("still on the branch ticket/pong-T-0001", said)
        self.assertRegex(said, "show [0-9a-f]{12}")

    def test_what_lies_beside_the_game_in_the_copy_and_gitignore_names(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001").parent.parent, {"bin/notes.txt": "mine\n"})
        self.no("remove", "T-0001", says="Never saved, because .gitignore names them:\n  bin/\n")
        kept = re.search(r"show ([0-9a-f]{12})", self.yes("remove", "T-0001", "--force"))[1]
        self.assertEqual(self.git("show", kept + ":bin/notes.txt"), "mine")

    def test_the_builder_may_not(self):
        self.yes("create", "T-0001")
        self.no("remove", "T-0001", "--force", role="builder", says="BLOCKED [C12]")

    def test_what_git_does_not_know_is_left_alone(self):
        folder = self.copy_of("T-0001").parent.parent
        write(folder, {"mine.txt": "x"})
        self.no("remove", "T-0001", "--force", says=("is no copy that git knows", "delete it by hand"))
        self.assertTrue((folder / "mine.txt").is_file())

    def test_while_a_program_has_a_file_open_the_whole_copy_stays(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/Game/late.cs": "late\n"})
        before = self.picture(copy)[2]
        with self.held(copy):
            said = self.no("remove", "T-0001", "--force", says=(
                "the copy of T-0001 was left alone, for a program has a file of it open or is in its folder", "Close that, and run this again."))
        self.assertNotIn("is taken away", said)
        self.assertNotEqual(self.kept()[-1]["type"], "note")
        self.assertEqual(self.picture(copy)[2], before)
        self.yes("save", "T-0001", "-m", "x", role="builder")
        self.yes("remove", "T-0001", "--force")
        self.assertEqual(list(copy.parent.parent.parent.iterdir()), [])

    def test_a_file_that_could_not_be_deleted_goes_later(self):
        """Where a folder gets another name although a program has a file in it open."""
        home = self.copy_of("T-0001").parent.parent.parent
        self.yes("create", "T-0001")
        with mock.patch("shutil.rmtree"):
            said = self.yes("remove", "T-0001")
        self.assertRegex(said, r"NOTE not all of it could be deleted, .*: games/\.worktrees/\.gone-[0-9a-f]{4}\nThe copy of T-0001 is taken away\.")
        self.assertIn("No ticket of pong has a copy.", self.yes("list"))
        self.assertEqual(len(list(home.iterdir())), 1)
        self.yes("create", "T-0001")
        self.assertEqual([path.name for path in home.iterdir()], ["pong-T-0001"])

    @unittest.skipUnless(os.name == "nt", "only Windows keeps a file that is open")
    def test_a_file_of_the_copy_that_is_really_open(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        before = self.picture(copy)[2]
        with open(copy / "Assets" / "Game" / "View.cs", "rb"):
            code, said = self.tool("remove", "T-0001")
            if code:
                self.assertIn("the copy of T-0001 was left alone, for a program has a file of it open", said)
                self.assertEqual(self.picture(copy)[2], before)
            else:
                self.assertIn("NOTE not all of it could be deleted", said)
        if code:
            self.yes("remove", "T-0001")
        self.yes("create", "T-0001")
        self.assertEqual([path.name for path in copy.parent.parent.parent.iterdir()], ["pong-T-0001"])

    def test_a_copy_that_is_made_or_goes_while_nobody_can_write_the_log(self):
        for command, did in (("create", "made"), ("remove", "taken away")):
            with self.no_log():
                said = self.yes(command, "T-0001")
            self.assertIn("NOTE The copy of T-0001 was %s, but the event log has no line about it: " % did, said)

    def test_after_the_folder_was_deleted_by_hand(self):
        self.yes("create", "T-0001")
        self.yes("create", "T-0002")
        remove_tree(self.copy_of("T-0001").parent.parent)
        self.assertRegex(self.yes("list"), r"T-0001 .* its folder is gone")
        self.yes("remove", "T-0001")
        self.assertNotIn("T-0001", self.yes("list"))
        folder = self.copy_of("T-0002").parent.parent
        (folder / ".git").unlink()
        self.assertRegex(self.yes("list"), r"T-0002 .* not in order")

    def test_the_list(self):
        self.assertIn("No ticket of pong has a copy.", self.yes("list"))
        self.git("branch", "ticket/pong-pong-T-0009")  # another game's
        self.yes("create", "T-0002")
        self.built("T-0001")
        self.commit_in_game({"docs/more.md": "x\n"})
        write(self.copy_of("T-0002"), {"a.cs": "x", "b.cs": "x"})
        self.assertEqual([re.split(r"  +", line) for line in self.yes("list").splitlines()], [
            ["T-0001", "qa", "saved", "1 ahead, 1 behind", "games/.worktrees/pong-T-0001/games/pong"],
            ["T-0002", "ready", "2 not saved", "0 ahead, 1 behind", "games/.worktrees/pong-T-0002/games/pong"]])
        (self.game / "tickets" / "T-0002.md").unlink()
        self.assertRegex(self.yes("list"), r"T-0002  no ticket")

    def test_the_paths_that_the_dashboard_asks_for_need_no_git(self):
        with mock.patch.object(worktree, "git", side_effect=AssertionError("no git here")):
            begin = worktree.worktree_path(self.game, "")
            self.assertEqual(str(begin) + "T-0001", str(worktree.worktree_path(self.game, "T-0001")))
            self.assertEqual(worktree.slug_of(self.game), "pong")
            self.assertEqual(worktree.slug_of(self.tmp / "no game"), "no game")


class CutOffTests(Repos):
    """A closed console, a computer that goes off, a full disk, a folder that was moved: nothing is lost, and the next command goes on."""

    def git_of(self, copy):
        """Where git keeps what belongs to this copy alone."""
        return Path(self.git("rev-parse", "--absolute-git-dir", at=copy))

    def killed(self, at, words, before=lambda: None, really=False, command=("land", "T-0001")):
        """As when everything is killed while git does this in this folder: nothing behind it happens, no tidying up either. command: what is
        killed, else the landing of T-0001."""
        real, settle = worktree.git, worktree._settle

        def settled(folder, begun):
            if os.path.samefile(folder, at):
                raise KeyboardInterrupt
            return settle(folder, begun)

        def git(folder, *given, **more):
            if given[:len(words)] != words or not os.path.samefile(folder, at):
                return real(folder, *given, **more)
            before()
            if really:
                real(folder, *given, **more)
            raise KeyboardInterrupt
        with mock.patch.multiple(worktree, git=git, _settle=settled), self.assertRaises(KeyboardInterrupt):
            self.tool(*command)

    def test_a_landing_that_was_killed_while_git_wrote_files(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")  # so git writes the ticket too, whose stage is not committed in the game
        (copy / "Assets" / "ball.png").unlink()
        self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n", "Assets/New/One.cs": "class One { }\n", "Assets/New/Two.cs": "x\n"})
        self.commit_in_game({"docs/more.md": "x\n", "docs/again.md": "x\n"})
        before, tip, lock = self.picture(), self.git("rev-parse", "HEAD", at=copy), self.root / ".git" / "index.lock"

        def half_of_the_copy():
            write(copy, {"docs/more.md": "x\n"})

        def half_of_the_game():
            write(self.game, {"Assets/Game/View.cs": "class Vi", "Assets/New/One.cs": "class O"})  # git had not written all of them
            (self.game / "Assets" / "ball.png").unlink()
            lock.write_bytes(b"")
        folder = copy.parent.parent
        for at, words, half in ((folder, ("merge", "--ff-only"), half_of_the_copy), (self.root, ("checkout", "-q", "HEAD"), None),
                                (self.root, ("merge", "--ff-only"), half_of_the_game)):
            with self.subTest(at.name, words=words):
                self.killed(at, words, *([half] if half else [lambda: None, True]))
                if half == half_of_the_game:
                    with mock.patch.object(worktree, "_PAUSES", (0.01,)):
                        self.assertIn("a command was cut off while git wrote files in %s: git can do nothing in" % self.root, self.no("list"))
                    lock.unlink()  # as that says
                said = self.yes("list")
                self.assertIn("NOTE a command was cut off while git wrote files in", said)
                self.assertIn("They are in order again: all of them are what they were before.", said)
                self.assertEqual(self.picture(), before)
                self.assertEqual((self.git("status", "--porcelain", at=copy), self.kept("ticket.landed")), ("", []))
                if at == folder:
                    self.assertEqual(self.git("rev-parse", "HEAD", at=copy), tip)
        self.assertIn("+class O", self.typed(re.search(r"is kept for some weeks:  (git .* [0-9a-f]{40})", said)[1] + " -p"), "it may be somebody else's")
        self.assertEqual(self.git("stash", "list"), "")
        self.killed(self.root, ("merge", "--ff-only"), really=True)  # and once git had got to its end
        said = self.yes("land", "T-0001")
        self.assertIn("They are in order again: all of them are there now.", said)
        self.assertIn("T-0001 has landed. qa has said yes to it", said)
        self.assertEqual((self.git("status", "--porcelain"), len(self.kept("ticket.landed"))), ("", 1))
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertTrue("\nstage: done\n" in text and text.endswith("RESULT: PASS\n"), text)

    def test_an_update_that_was_killed_while_git_wrote_both_versions(self):
        """Else the next save would take git's marks and all that is new in the main branch for the work of the ticket."""
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        self.move("T-0002", "building")
        self.commit_in_game({"docs/more.md": "x\n"})
        folder, lock, before = copy.parent.parent, self.git_of(copy) / "index.lock", self.picture(copy)

        def half():
            self.change(copy, "Assets/Game/View.cs", "    int red = 8;\n", "<<<<<<< HEAD\n    int red = 8;\n=======\n    int red = 7;\n>>>>>>> x\n")
            write(copy, {"docs/more.md": "x\n"})
            lock.write_bytes(b"")
        self.killed(folder, ("read-tree", "-m"), half, command=("update", "T-0002"))
        lock.unlink()
        said = self.yes("save", "T-0002", "-m", "x", role="builder")
        self.assertIn("NOTE a command was cut off while git wrote files in", said)
        self.assertIn("all of them are what they were before", said)
        self.assertIn("There is nothing to save", said)
        self.assertEqual(self.picture(copy), before)
        self.killed(folder, ("read-tree", "-m"), really=True, command=("update", "T-0002"))  # and once git had got to its end
        self.assertIn("all of them are what they were before", self.yes("list"))
        self.assertEqual(self.picture(copy), before)
        self.yes("update", "T-0002")
        self.no("save", "T-0002", "-m", "x", role="builder", says="the marks <<<<<<< and >>>>>>>")

    def test_a_branch_that_git_cannot_move(self):
        """Another git is at work there, or was killed. The event log lies outside the copy, and every landing changes it."""
        self.built("T-0001")
        self.yes("create", "T-0002")
        self.yes("land", "T-0001")
        copy = self.copy_of("T-0002")
        write(copy, {"Assets/Game/Two.cs": "two\n"})
        self.yes("save", "T-0002", "-m", "x", role="builder")
        before, lock = self.picture(copy), self.root / ".git" / "refs" / "heads" / "ticket" / "pong-T-0002.lock"
        lock.write_bytes(b"")
        with mock.patch.object(worktree, "_PAUSES", (0.01,)):
            self.no("update", "T-0002", says=("git could not write the files in", "What it had written was put back as it was", "pong-T-0002.lock"))
        self.assertEqual(self.picture(copy), before)
        self.assertFalse((copy.parent.parent / "log").exists())
        lock.unlink()
        self.yes("update", "T-0002")
        self.assertTrue((copy / "Assets/Game/New.cs").is_file())

    def test_what_a_command_has_said_is_there_when_it_is_killed_a_moment_later(self):
        """It names the commit that keeps what the command then deletes."""
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "new\n"})
        ran = subprocess.run([sys.executable, "-c", "import os, sys\nsys.path.insert(0, sys.argv.pop(1))\nimport worktree\n"
                              "worktree._drop = lambda *_: os._exit(7)\nworktree.main(sys.argv[1:])", str(REPO / "tools"),
                              "remove", "--project-dir", str(self.game), "T-0001", "--force"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env={name: value for name, value in os.environ.items() if name != "PYTHONUNBUFFERED"})
        said = ran.stdout.decode("utf-8")
        self.assertEqual(ran.returncode, 7, said)
        self.assertIn("+new\n", self.typed(re.search(r"What was not saved is kept for some weeks:  (git .* show \w+)", said)[1]))

    def test_a_note_about_it_that_the_disk_never_got(self):
        self.built("T-0001")
        for home in (self.root / ".git", self.git_of(self.copy_of("T-0001"))):
            (home / "studio-forward.json").write_bytes(b"")
        self.yes("land", "T-0001")

    def test_a_full_disk_during_a_landing(self):
        """git leaves files that are cut off, and at first there is no room to take them away either."""
        copy = self.copy_of("T-0001")
        self.yes("create", "T-0001")
        (copy / "Assets" / "ball.png").unlink()
        self.built("T-0001", {"Assets/Pic1.bin": "12345678", "Assets/Pic2.bin": "12345678", "Assets/Sim/World.cs": "class World { }\n"})
        real, before, room = worktree.git, self.picture(), []

        def full(folder, *words, **more):
            if os.path.samefile(folder, self.root) and not room:
                if words[:2] == ("merge", "--ff-only"):
                    write(self.game, {"Assets/Pic1.bin": "1234", "Assets/Pic2.bin": "", "Assets/Sim/World.cs": "class Wor"})
                    (self.game / "Assets" / "ball.png").unlink()
                    return worktree.Said(1, "", "error: unable to write file games/pong/Assets/Sim/World.cs")
                if words[0] == "write-tree":
                    raise worktree.Stop("git write-tree failed: No space left on device")
            return real(folder, *words, **more)
        with mock.patch.object(worktree, "git", full):
            for _ in range(2):
                code, said = self.tool("land", "T-0001")
                self.assertEqual((code, self.git("rev-parse", "HEAD")), (1, before[0]), said)
                self.assertIn("are half written, and that could not be taken back yet. Every command of this tool tries it again", said)
                self.assertIn("No space left on device", said)
            room.append(True)
            self.assertIn("all of them are what they were before", self.yes("list"))
            self.assertEqual(self.picture(), before)
            self.yes("land", "T-0001")

    def test_what_finder_and_explorer_leave_behind(self):
        for name in (".DS_Store", "Assets/Thumbs.db", "Assets/Game/desktop.ini"):
            write(self.game, {name: "x\n"})
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {".DS_Store": "x\n", "Assets/desktop.ini": "x\n", "Assets/Game/New.cs": "x\n"})
        said = self.yes("save", "T-0001", "-m", "x", role="builder")
        self.assertTrue(said.endswith(", 1 file:\n  Assets/Game/New.cs\n"), said)

    def test_an_edit_in_the_very_second_of_a_save_is_kept_too(self):
        """git looks at the times first, and it sees such an edit of the same length only because its index is not newer than the file."""
        self.git("config", "core.trustctime", "false")  # no program can set that time
        self.yes("create", "T-0001")
        copy, then = self.copy_of("T-0001"), time.time_ns() - 9 * 10 ** 9
        file, index = copy / "Assets" / "Game" / "New.cs", worktree.git_home(copy) / "index"
        write(copy, {"Assets/Game/New.cs": "one\n"})
        os.utime(file, ns=(then, then))
        self.yes("save", "T-0001", "-m", "x", role="builder")
        with open(file, "r+b") as f:  # the same file on the disk
            f.write(b"two\n")
        for path in (file, index):
            os.utime(path, ns=(then, then))
        said = self.yes("remove", "T-0001", "--force")
        self.assertIn("+two", self.typed(re.search(r"What was not saved is kept for some weeks:  (git .* show \w+)", said)[1]))

    def test_nothing_is_deleted_that_could_not_be_kept(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/Game/late.cs": "late\n", "Assets/lib/a.cs": "a\n"})
        self.git("init", "-q", at=copy / "Assets" / "lib")
        self.git("commit", "-q", "--allow-empty", "-m", "x", at=copy / "Assets" / "lib")
        self.no("remove", "T-0001", "--force", says=("the copy of T-0001 was left alone, for git would keep no file of a folder", "  games/pong/Assets/lib"))
        self.assertTrue((copy / "Assets" / "Game" / "late.cs").is_file())
        remove_tree(copy / "Assets" / "lib" / ".git")
        said = self.yes("remove", "T-0001", "--force")
        self.assertFalse(copy.exists())
        kept = re.search(r"What was not saved is kept for some weeks:  (git .* show \w+)", said)[1]
        for text in ("+late", "+a"):
            self.assertIn(text, self.typed(kept).splitlines())

    def test_a_lock_that_a_killed_git_has_left(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/Game/New.cs": "x\n"})
        with mock.patch.object(worktree, "_PAUSES", (0.01,)):
            for lock, words in ((self.git_of(copy) / "index.lock", ("save", "T-0001", "-m", "x")), (self.root / ".git" / "config.lock", ("create", "T-0002"))):
                lock.write_bytes(b"")
                self.no(*words, says=("as long as this file is there:\n  %s\n" % lock.as_posix(), "Run this again in a minute", "delete it"))
                lock.unlink()
                self.yes(*words)
            self.built("T-0001", {"Assets/Game/New.cs": "y\n"})
            lock = self.root / ".git" / "index.lock"
            lock.write_bytes(b"")
            self.no("land", "T-0001", says="as long as this file is there:\n  %s\n" % lock.as_posix())
            self.assertEqual(self.seen(), [], "that is said before the checks, for they take minutes")

    def test_two_gits_that_write_the_same_object_in_one_moment(self):
        """Windows refuses it to one of them. A moment later it goes, and nothing was changed: seen when two tickets were looked at side by side."""
        tip = self.git("rev-parse", "HEAD", at=self.built("T-0001", {"Assets/Game/New.cs": "x\n"}))
        real, said = worktree._ran, "error: unable to write file .git/objects/f8/1a53: Permission denied\nfatal: failure to merge"

        def look(times):
            left = iter(range(times))

            def ran(cmd, *more):
                met = "merge-tree" in cmd and next(left, None) is not None
                return subprocess.CompletedProcess(cmd, 128, b"", said.encode()) if met else real(cmd, *more)
            with mock.patch.object(worktree, "_PAUSES", (0.01, 0.01)), mock.patch.object(worktree, "_ran", ran):
                return worktree._by_git(str(self.root), tip, "main")
        self.assertEqual(look(2), look(0))
        with self.assertRaisesRegex(worktree.Stop, "Another program may have the file open"):
            look(3)

    def test_the_studio_was_moved(self):
        for game in (self.game, self.own):
            self.built("T-0001", game=game)
        new = self.tmp / "C" / "grove"
        new.parent.mkdir()
        os.rename(self.root, new)
        os.rename(self.own.parent, self.tmp / "other games")
        os.environ["STUDIO_ROOT"] = str(new)
        self.root, self.game, self.own, self.events = new, new / "games" / "pong", self.tmp / "other games" / "tetris", new / "log" / "events.jsonl"
        for game in (self.game, self.own):
            with self.subTest(game.name):
                self.assertRegex(self.yes("list", game=game), r"T-0001 +qa +not in order ")
                self.assertTrue(self.copy_of("T-0001", game).is_dir())
                said = self.no("land", "T-0001", game=game, says="is no copy that git knows. When the studio's folder was moved")
                self.typed(re.search(r"find it again:  (git .*)", said)[1])
                self.yes("land", "T-0001", game=game)
                self.assertFalse(self.copy_of("T-0001", game).exists())

    @unittest.skipIf(os.name == "nt", "a program cannot send Ctrl+C to another one there")
    def test_ctrl_c_is_said_in_a_sentence(self):
        slow = self.tmp / "slow"
        write(slow, {"git": "#!/bin/sh\n: > '%s'\nexec sleep 60\n" % (self.tmp / "begun")})
        os.chmod(slow / "git", 0o755)
        ran = subprocess.Popen(  # in the background of a shell, where these tests may run, a program begins deaf to Ctrl+C
            [sys.executable, str(REPO / "tools" / "worktree.py"), "list", "--project-dir", str(self.game)], stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, env=dict(os.environ, PATH=str(slow) + os.pathsep + os.environ["PATH"]), start_new_session=True,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        for _ in range(600):
            if (self.tmp / "begun").exists():
                break
            time.sleep(0.1)
        os.killpg(ran.pid, signal.SIGINT)
        said = ran.communicate(timeout=60)[0].decode("utf-8")
        self.assertEqual((ran.returncode, said), (1, "STOP it was ended with Ctrl+C. The same command goes on where this one was.\n"))


class PrintedLineTests(Repos):
    """Whoever reads a message does what it says, letter by letter."""

    def test_a_line_that_no_agent_may_run_says_who_runs_it(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"tests/new.json": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "by hand", at=copy)
        self.move("T-0001", "qa")
        line = re.search(r"The conversation with the person runs it, for a hook refuses it to every agent:  (git .*)", self.no("verify", "T-0001", role="qa"))[1]
        for role in ("builder", "qa", "reviewer", "tech-lead"):
            asked = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s1", "cwd": str(self.root), "agent_id": role,
                     "agent_type": role, "tool_input": {"command": line}}
            self.assertNotEqual(self.hook("shell_guard.py", asked, STUDIO_ROOT=str(self.root)).returncode, 0, role)
        self.typed(line)
        self.assertEqual(self.git("status", "--porcelain", at=copy), "A  games/pong/tests/new.json")

    def test_a_change_that_is_taken_back_by_name(self):
        """A path in the copy and not in the main folder, with blanks and an umlaut in it."""
        self.git("mv", "games/pong/SimTests/Tests.cs", "games/pong/SimTests/Große Tests $1.cs")
        self.git("commit", "-q", "-a", "-m", "Another name")
        self.yes("create", "T-0001")
        copy, name = self.copy_of("T-0001"), "SimTests/Große Tests $1.cs"
        old = (copy / name).read_bytes()
        write(copy, {name: "class Tests { }\n"})
        said = self.yes("save", "T-0001", "-m", "x", role="qa")
        self.typed(re.search(r"Any other, by its name:  (git .*)", said)[1])
        self.assertEqual(((copy / name).read_bytes(), self.git("status", "--porcelain", "--", "games/pong/SimTests")), (old, ""))

    def test_what_is_new_outside_the_copy_is_not_in_a_diff(self):
        self.built("T-0001")
        write(self.root, {"tools/sitecustomize.py": "x\n"})
        for command, role in (("verify", "qa"), ("land", None)):
            said = self.no(command, "T-0001", role=role, says=("  new      tools/sitecustomize.py\n", "To look at a new file, open it: git diff shows nothing of it."))
            self.assertNotIn("git diff HEAD", said)

    def test_nobody_is_told_to_commit_what_they_do_not_know(self):
        """A program that the builder of another ticket has started has taken a test out, in the game's own folder."""
        write(self.game, {"SimTests/Tests.cs": "class Tests { }\n"})
        said = self.no("create", "T-0001", says=(
            "  changed  games/pong/SimTests/Tests.cs\nNobody commits what they do not know, for no hook sees what a program does that a builder starts.\n",
            "The person decides. When the change is right, commit it"))
        self.assertIn("-    // red", self.typed(re.search(r"To look at it:  (git diff .*)", said)[1]).replace("// one", "// red"))
        self.typed(re.search(r"this takes it back and keeps it aside:  (git stash .*)", said)[1])
        self.yes("create", "T-0001")

    def test_an_add_on_with_a_repository_of_its_own(self):
        lib = self.game / "Assets" / "add on"
        write(lib, {"a.cs": "x\n"})
        self.git("init", "-q", at=lib)
        for step in ((), ("add", "-A"), ("commit", "-q", "-m", "x")):
            if step:
                self.git(*step, at=lib)
            self.no("create", "T-0001", says=("so git keeps none of their files, and every copy and every check would lack them.\n  games/pong/Assets/add on\n",
                                              "the folder .git has to go"))
        self.git("-c", "advice.addEmbeddedRepo=false", "add", "-A")
        self.git("commit", "-q", "-m", "With the add-on")
        self.no("create", "T-0001", says="these folders of the game are git repositories of their own")


class WordTests(unittest.TestCase):
    def test_the_last_lines_of_a_commit_are_one_block(self):
        end = "Studio-Ticket: T-0001\nStudio-Role: qa\n"
        for given, made in ((["x"], "x\n\n" + end), (["x", "A-B: c"], "x\n\nA-B: c\n" + end), (["Fix: the ball"], "Fix: the ball\n\n" + end),
                            (["x\r\n\r\ny: z\r\n"], "x\n\ny: z\n" + end), (["x\n\nA: b\nmore words"], "x\n\nA: b\nmore words\n\n" + end)):
            with self.subTest(given):
                self.assertEqual(worktree.commit_text(given, "T-0001", "qa"), made)

    def test_the_marks_of_git_and_what_only_looks_like_them(self):
        for text, found in (("<<<<<<< HEAD\n", True), ("a\n>>>>>>> main", True), ("a <<<<<<< b", False), ("=======\n", False), ("<<<<<<<<\n", False),
                            ("<<<<<<<< HEAD:docs/mine.md\n", True), ("<<<<<<<\n", True), (">>>>>>>>> a mail\n", False)):
            self.assertEqual(bool(worktree._MARKS.search(text)), found, text)


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed, so the checks of the studio cannot run")
class RealCheckTests(Repos):
    def test_a_ticket_lands_with_the_studios_own_checks(self):
        """The template as a game, the checks as they are, and Godot when it is here."""
        remove_tree(self.game)
        shutil.copytree(REPO / "templates" / "godot-game", self.game, ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))
        game = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        write(self.game, {"game.json": json.dumps(dict(game, slug="pong")), "tickets/T-0001.md": TICKET % ("T-0001", "x", "ready", "x")})
        shutil.copy(REPO / "studio.json", self.root / "studio.json")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "The template")
        os.environ["GODOT_BIN"] = GODOT or "none"
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        view = (copy / "Assets" / "Game" / "PongView.cs").read_text(encoding="utf-8")
        without = [] if GODOT else ["--without-godot"]
        with mock.patch.object(worktree, "CHECKS", REPO / "tools" / "checks.py"):
            write(copy, {"Assets/Sim/Wrong.cs": "namespace Game.Sim { public static class Wrong { public static float Half = 0.5f; } }\n"})
            self.yes("save", "T-0001", "-m", "x", role="builder")
            self.move("T-0001", "qa")
            said = self.no("verify", "T-0001", role="qa", says=("RESULT: FAIL", "not all checks pass"))
            self.assertRegex(said, r"C7 .* FAIL ")
            (copy / "Assets" / "Sim" / "Wrong.cs").unlink()
            self.rebuilt("T-0001", {"Assets/Game/PongView.cs": view.replace('WordColor = new Color("f4ead6")', 'WordColor = new Color("ff1a1a")')})
            self.yes("verify", "T-0001", role="qa")
            said = self.yes("land", "T-0001", *without)
        (self.assertNotRegex if GODOT else self.assertRegex)(said, r"(?m)^C[789] ")  # with Godot they have passed at the yes already
        import checks  # here: no other test of this file needs it
        self.assertEqual(set(self.kept()[-1]["data"]["checks"]), set(checks.DEFAULT))
        self.assertIn("ff1a1a", (self.game / "Assets" / "Game" / "PongView.cs").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
