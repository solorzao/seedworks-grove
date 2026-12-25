"""Tests for tools/worktree.py: one ticket, one copy, one way back into the game (C12, and at the landing C3, C5, C24, C7-C9).

Every test works in real git repositories of its own, in a folder whose name has a blank and an umlaut: a studio with two
games in one repository, and beside it a game with a repository of its own. The checks are a stand-in, but for the last test.
"""
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base

import factory_common as fc
import records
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
game = Path([a for a in sys.argv[1:] if not a.startswith("--")][0])
files = {p.relative_to(game).as_posix(): p.read_bytes().decode("utf-8", "replace") for p in sorted(game.rglob("*")) if p.is_file()}
with open(os.environ["FAKE_SEEN"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(), "files": files}) + "\n")
exec(os.environ.get("FAKE_DO", ""))
said = os.environ.get("FAKE_SAYS")
everything = "".join(files.values())
bad = "LEFT" in everything and "RIGHT" in everything
print("ID   CHECK               STATUS   DETAIL")
print("C7   static gate         PASS     build clean")
print("C9   determinism         %-8s %s" % (("FAIL", "sample.json: LEFT and RIGHT together") if bad else ("PASS", "the same twice")))
print(said or ("RESULT: FAIL (C9)" if bad else "RESULT: PASS"))
sys.exit(int(os.environ.get("FAKE_CODE", bad)))
'''


def write(folder, files):
    for name, text in files.items():
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def remove_tree(folder):
    """git makes the files it keeps read-only, and Windows removes no such file."""
    for path, _, names in os.walk(str(folder)):
        for name in names:
            with contextlib.suppress(OSError):
                os.chmod(os.path.join(path, name), stat.S_IWRITE | stat.S_IREAD)
    shutil.rmtree(str(folder), ignore_errors=True)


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
        patch = mock.patch.object(worktree, "CHECKS", fake)
        patch.start()
        self.addCleanup(patch.stop)

    # ---------------------------------------------------------------- what a test says
    def git(self, *words, at=None):
        ran = subprocess.run(["git", "-C", str(at or self.root)] + [str(w) for w in words], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ran.returncode, 0, "git %s: %s%s" % (" ".join(map(str, words)), ran.stdout, ran.stderr))
        return ran.stdout.strip()

    def tool(self, *words, role=None, game=None):
        """(exit code, all that was printed) of worktree.py."""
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

    def move(self, tid, stage, game=None):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.move_ticket(game or self.game, tid, stage), 0)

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
        Returns the game in the copy."""
        copy = self.copy_of(tid, game)
        if not copy.exists():
            self.yes("create", tid, game=game)
        write(copy, files or {"Assets/Game/New.cs": "class New { }\n"})
        self.yes("save", tid, "-m", "%s: built" % tid, role=role, game=game)
        self.move(tid, "qa", game)
        self.yes("verify", tid, role="reviewer" if role == "qa" else "qa", game=game)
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

    def looked(self, tid, *says, role="qa", game=None):
        """verify records no yes at first, and names these things. The line it prints is the yes of whoever has looked at them."""
        before = self.kept("ticket.verified")
        said = self.no("verify", tid, role=role, game=game, says=("STOP the yes to %s was not recorded. Look at this first" % tid,) + says)
        self.assertEqual(self.kept("ticket.verified"), before)
        self.printed(said, "verify", role, game)
        self.assertEqual(len(self.kept("ticket.verified")), len(before) + 1)
        return said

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
                                         "path": "games/.worktrees/pong-T-0001/games/pong"})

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
        self.git("switch", "-q", "--detach")
        said = self.no("create", "T-0001", says="is on no branch (git calls that a detached HEAD)")
        self.typed(re.search(r"Go back to the branch:  (git .*)", said)[1])
        self.assertEqual(self.git("symbolic-ref", "HEAD"), "refs/heads/main")
        with mock.patch.object(worktree, "GIT_NEEDED", (99, 1)):
            self.no("create", "T-0001", says=("this git is too old (git version", "Version 99.1 or later is needed"))
        with mock.patch.object(worktree.shutil, "which", return_value=None):
            code, said = self.tool("create", "T-0001")
            self.assertEqual((code, "git was not found" in said), (1, True), said)

    def test_a_folder_that_was_switched_to_the_branch_of_a_ticket(self):
        self.built("T-0001")
        self.yes("remove", "T-0001", "--force")
        self.git("switch", "-q", "ticket/pong-T-0001")
        for words in (("create", "T-0002"), ("land", "T-0001")):
            said = self.no(*words, says="is on ticket/pong-T-0001, which is the branch of a ticket.")
        self.git(*re.search(r"git -C \S+ (switch -)", said).group(1).split())
        self.yes("create", "T-0002")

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

    def test_a_copy_whose_making_was_cut_off_is_made_whole_by_the_next_create(self):
        folder = self.copy_of("T-0001").parent.parent
        self.git("worktree", "add", "-q", "--no-checkout", "-b", "ticket/pong-T-0001", folder)
        said = self.no("save", "T-0001", "-m", "x", says="the copy of T-0001 is not whole. It is being made at this moment, or its making was cut off")
        self.printed(said, "create")
        self.assertEqual(self.git("status", "--porcelain", at=folder), "")
        self.yes("remove", "T-0001")
        self.git("worktree", "add", "-q", "--no-checkout", "-b", "ticket/pong-T-0001", folder)
        self.yes("remove", "T-0001")  # nobody can have worked in it
        self.assertFalse(folder.exists())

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
        self.no("create", "T-0001", says=("is in use in", "elsewhere"))

    def test_long_paths_are_said_where_they_matter(self):
        with mock.patch.object(worktree, "LONGEST", 60):
            with mock.patch.object(worktree, "LONG_PATHS", False):
                self.assertNotIn("WARNING", self.yes("create", "T-0001"))
            with mock.patch.object(worktree, "LONG_PATHS", True):
                self.assertIn("Move the studio to a folder with a shorter path", self.yes("create", "T-0002"))

    def test_many_at_the_same_time(self):
        for n in range(3, 7):
            write(self.game, {"tickets/T-%04d.md" % n: TICKET % ("T-%04d" % n, "x", "ready", "x")})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more tickets")
        begun = [subprocess.Popen([sys.executable, str(REPO / "tools" / "worktree.py"), "create", "--project-dir", str(self.game),
                                   "T-%04d" % n], stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for n in range(1, 7)]
        for ran in begun:
            said = ran.communicate(timeout=120)[0].decode("utf-8", "replace")
            self.assertEqual(ran.returncode, 0, said)
        for n in range(1, 7):
            self.assertEqual(self.git("status", "--porcelain", at=self.copy_of("T-%04d" % n)), "")
        self.assertEqual(self.yes("list").count(" saved "), 6)

    def test_what_a_git_hook_sets_does_not_lead_elsewhere(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.own / ".git"), "GIT_WORK_TREE": str(self.own), "GIT_INDEX_FILE": str(self.tmp / "x")}):
            self.assertEqual(self.tool("create", "T-0001")[0], 0)
        self.assertEqual(self.git("branch", "--list", "ticket/*", at=self.own), "")
        self.yes("remove", "T-0001")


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
        said = self.yes("save", "T-0001", "-m", "x", role="qa")
        self.assertNotIn("answers for them", said, "it is again as the main branch has it")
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

    def test_nothing_outside_the_game_whoever_wrote_it(self):
        outside = self.copy.parent.parent
        write(outside, {"tools/checks.py": "print('RESULT: PASS')\n", "games/blocks/x.cs": "x"})
        write(self.copy, {"Assets/Game/New.cs": "x\n"})
        for role in ("builder", "qa", "human"):
            self.no("save", "T-0001", "-m", "x", role=role, says=("BLOCKED [C12]", "tools/checks.py", "games/blocks/x.cs", "lies outside the game's folder"))
        (outside / "tools" / "checks.py").unlink()  # git goes on missing the studio's own, which was never there
        (outside / "games" / "blocks" / "x.cs").unlink()
        self.yes("save", "T-0001", "-m", "x", role="builder")
        self.assertEqual(self.saved(), {"Assets/Game/New.cs": "A"})
        write(outside, {"tools/checks.py": "print('RESULT: PASS')\n"})
        self.yes("save", "T-0001", "-m", "x", "--put-back", role="builder")
        self.assertFalse((outside / "tools" / "checks.py").exists())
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
        self.no("save", "T-0001", "-m", "x", says=("BLOCKED [C12]", "Assets/lib is a git repository of its own", "Assets/lib/.git"))  # no commit in it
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

    def test_files_that_gitignore_names_are_said(self):
        write(self.copy, {"Assets/Game/key.local": "x", "SimTests/bin/x.dll": "", "SimTests/obj/x.json": "", ".godot/x": "", "Assets/Game/New.cs": "x\n"})
        said = self.yes("save", "T-0001", "-m", "x", role="builder")
        self.assertIn("Left out, because .gitignore names them, so the game will not have them:\n  Assets/Game/key.local\n", said)
        self.assertNotIn("x.dll", said)

    def test_a_log_that_cannot_be_written_is_said(self):
        write(self.copy, {"tests/new.json": "x\n"})
        with self.no_log():
            said = self.yes("save", "T-0001", "-m", "x", role="qa")
        self.assertRegex(said, r"WARNING: the event log has no line about this save: .* could not be written: Permission denied\. So the")
        self.move("T-0001", "qa")
        self.no("verify", "T-0001", role="qa", says=("the event log knows no such save, so it counts as the builder's", "tests/new.json"))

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
        self.no("save", "T-0001", "-m", "x", says=("is on the branch other and not on its own", "switch ticket/pong-T-0001"))
        self.git("switch", "-q", "--detach", at=self.copy)
        self.no("save", "T-0001", "-m", "x", says="is on no branch and not on its own")
        self.git("switch", "-q", "ticket/pong-T-0001", at=self.copy)
        home = Path(self.git("rev-parse", "--absolute-git-dir", at=self.copy))
        (home / "rebase-merge").mkdir()
        self.no("save", "T-0001", "-m", "x", says=("a git rebase was begun in the copy of T-0001", "rebase --abort"))
        (home / "rebase-merge").rmdir()
        link = self.copy.parent.parent / ".git"
        link.unlink()  # git would now answer for the studio around the copy. But it knows still where the copy was
        self.yes("save", "T-0001", "-m", "x")
        self.assertEqual(self.saved(), {"Assets/Game/New.cs": "A"})
        link.unlink()
        self.git("init", "-q", at=link.parent)
        self.no("save", "T-0001", "-m", "x", says="is no copy that git knows")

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
        self.assertEqual(landed["data"], {"commit": tip, "onto": "main", "verified": tip, "by": "qa", "godot": True,
                                          "checks": {"C7": "build clean", "C9": "the same twice"}})
        self.assertIn("has landed already", self.yes("land", "T-0001"))
        self.assertEqual(len(self.seen()), 1)

    def test_a_game_with_a_repository_of_its_own(self):
        copy = self.built("T-0001", game=self.own)
        self.commit_in_game({"docs/more.md": "x\n"}, game=self.own)
        self.yes("land", "T-0001", game=self.own)
        self.assertEqual(self.git("status", "--porcelain", at=self.own), "")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD", at=self.own), "tickets/T-0001.md")
        self.assertTrue((self.own / "Assets" / "Game" / "New.cs").is_file() and not copy.exists())
        self.assertEqual(self.kept()[-1]["type"], "ticket.landed")
        self.assertEqual(self.git("status", "--porcelain"), "M log/events.jsonl", "its events are in the studio's log")

    def test_the_checks_see_exactly_what_the_game_is_then(self):
        """Also each ticket's stage, which is changed in the game's own folder and mostly not committed. C25, C27 and C28 go by it: no
        part of the map is done while a ticket for it is open."""
        copy = self.built("T-0001")
        self.commit_in_game({"docs/more.md": "x\n"})
        self.move("T-0002", "done")
        write(copy, {"Assets/Game/key.local": "only here", ".godot/x": "x", "SimTests/obj/x.json": "x"})
        self.yes("land", "T-0001")
        run = self.seen()[0]
        self.assertEqual(run["files"], {name: data.decode("utf-8", "replace") for name, data in self.picture()[2].items()})
        self.assertIn("docs/more.md", run["files"])
        for tid, then in (("T-0001", "done"), ("T-0002", "ready")):  # the landing commits its own ticket and no other
            self.assertIn("\nstage: done\n", run["files"]["tickets/%s.md" % tid])
            self.assertIn("\nstage: %s\n" % then, self.git("show", "HEAD:games/pong/tickets/%s.md" % tid))
        self.assertEqual(run["argv"][1:], ["--godot"])
        self.assertIn("pong-T-0001", run["argv"][0])  # how the dashboard knows whose checks these are
        self.assertTrue(os.path.samefile(run["cwd"], self.root))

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
        self.assertEqual(self.seen(), [], "nothing is checked before everything else is right")

    def test_what_came_first_is_not_asked_of_the_clock(self):
        def ahead():
            """The last line gets a time as from a computer whose clock is far ahead."""
            lines = self.events.read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(lines[-1])["type"], "ticket.verified")
            lines[-1] = json.dumps(dict(json.loads(lines[-1]), ts="2099-01-01T00:00:00.000000Z"))
            self.events.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.built("T-0001")
        ahead()
        self.move("T-0001", "building")
        self.move("T-0001", "qa")
        self.no("land", "T-0001", says="it was sent back since then")
        copy = self.built("T-0002")
        ahead()
        write(copy, {"tests/new.json": "more\n"})
        self.yes("save", "T-0002", "-m", "T-0002: later", role="qa")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")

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

    def in_a_session(self, tid, files):
        """A ticket that is new in this session is built, and the session's branch goes into one commit meanwhile: what
        "Squash and merge" on GitHub does, when the work goes on afterwards. Returns the game in the copy."""
        self.commit_in_game({"docs/spec.md": "# Spec\n\nMore.\n", "tests/expected.json": "{\"b\": 1}\n",
                             "tickets/%s.md" % tid: TICKET % (tid, "New", "ready", tid)}, "The person's own work")
        self.move("T-0002", "building")
        self.git("commit", "-q", "-a", "-m", "The log")
        copy = self.copy_of(tid)
        self.yes("create", tid)
        with open(copy / "tickets" / (tid + ".md"), "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        self.built(tid, files)
        self.git("commit", "-q", "-a", "-m", "The log and the stages")
        begin = self.git("rev-list", "--max-parents=0", "HEAD")
        self.git("checkout", "-q", "-B", "main", self.git("commit-tree", "HEAD^{tree}", "-p", begin, "-m", "Pull request 1"))
        self.commit_in_game({"docs/spec.md": "# Spec\n\nMore, and more.\n"}, "The next session")
        self.move("T-0002", "review")
        self.git("commit", "-q", "-a", "-m", "Its log")
        return copy

    def test_the_main_branch_was_squashed_while_a_ticket_was_in_its_copy(self):
        self.in_a_session("T-0003", None)
        self.assertRegex(self.yes("list"), r"T-0003 +qa +saved +1 ahead, ")
        lines = self.events.read_text(encoding="utf-8").splitlines()
        self.yes("land", "T-0003")
        self.assertEqual(self.events.read_text(encoding="utf-8").splitlines()[:-2], lines, "every line of the log once, and two new ones")
        text = (self.game / "tickets" / "T-0003.md").read_text(encoding="utf-8")
        self.assertIn("\nstage: done\n", text)
        self.assertTrue(text.endswith("RESULT: PASS\n"))
        self.assertIn("and more", (self.game / "docs" / "spec.md").read_text(encoding="utf-8"))
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_conflict_after_the_main_branch_was_squashed(self):
        copy = self.in_a_session("T-0003", {"Assets/Game/View.cs": "class View { }\n"})
        self.commit_in_game({"Assets/Game/View.cs": "class View { int main; }\n"})
        self.no("land", "T-0003", says="  Assets/Game/View.cs  (builder)\nNext:")
        self.yes("update", "T-0003", role="builder")
        self.yes("update", "T-0003", "--put-back", role="builder")
        self.assertEqual(self.git("status", "--porcelain", at=copy), "")
        self.yes("update", "T-0003", role="builder")
        self.rebuilt("T-0003", {"Assets/Game/View.cs": "class View { int both; }\n"}, "T-0003: both")
        self.assertEqual(self.kept("ticket.saved")[-1]["data"]["files"], ["Assets/Game/View.cs"])
        self.assertEqual(self.git("rev-parse", "HEAD^2", at=copy), self.git("rev-parse", "HEAD"))
        self.yes("verify", "T-0003", role="qa")
        self.yes("land", "T-0003")
        self.assertIn("both", (self.game / "Assets" / "Game" / "View.cs").read_text(encoding="utf-8"))

    def test_a_copy_from_a_branch_that_the_main_branch_never_got(self):
        self.git("switch", "-q", "-c", "session")
        self.commit_in_game({"docs/session.md": "x\n", "SimTests/Tests.cs": "class Tests { }\n"}, "Tried something")
        self.commit_in_game({"checks.py": "# tried\n"}, "Tried more", game=self.root / "tools")
        self.built("T-0001")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.git("switch", "-q", "main")
        self.git("checkout", "-q", "session", "--", "log")  # as when its lines had come over
        self.git("commit", "-q", "-m", "The log")
        self.move("T-0001", "qa")
        self.no("land", "T-0001", says=(
            "was made from the branch session", "is on main now", "switch session\nOr let the ticket land", '"Tried something"\n', '"Tried more"\n',
            "they do not come in with the ticket", "bring them there before the ticket lands:  git -C . merge session"))
        self.git("branch", "-q", "-D", "session")
        said = self.no("land", "T-0001", says="is on main now. Let the ticket land on main:")
        self.git(*re.search(r"git -C \S+ (branch --set-upstream-to=main ticket/pong-T-0001)", said).group(1).split())
        tests = (self.game / "SimTests" / "Tests.cs").read_bytes()
        said = self.yes("land", "T-0001")
        self.assertRegex(said, r'NOTE main does not have these commits, or not any more, .*:\n  \w+ "Tried something"\n  \w+ "Tried more"\n')
        self.assertEqual(((self.game / "SimTests" / "Tests.cs").read_bytes(), (self.root / "tools" / "checks.py").read_text(encoding="utf-8")),
                         (tests, "# the studio's own\n"), "nobody has judged that, so it does not come in with a ticket")
        self.assertFalse((self.game / "docs" / "session.md").exists())
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file())

    def test_a_branch_that_the_main_branch_gets_before_the_ticket_lands(self):
        self.git("switch", "-q", "-c", "session")
        self.commit_in_game({"docs/session.md": "x\n"}, "Tried something")
        self.built("T-0001")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.git("switch", "-q", "main")
        self.git(*re.search(r"git -C \. (merge session)", self.no("update", "T-0001"))[1].split())
        self.git("branch", "-q", "--set-upstream-to=main", "ticket/pong-T-0001")
        self.assertNotIn("NOTE", self.yes("land", "T-0001"))
        self.assertTrue((self.game / "docs" / "session.md").is_file())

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
        self.no("land", "T-0001", "--without-godot", says="GODOT_BIN is set")
        with mock.patch.dict(os.environ, {"GODOT_BIN": str(self.tmp / "no godot")}):
            self.no("land", "T-0001", says="T-0001 has not landed: ")
        with mock.patch.dict(os.environ):
            del os.environ["GODOT_BIN"]
            self.no("land", "T-0001", says=("GODOT_BIN is not set", "was not started in Godot", "--without-godot"))
            self.assertEqual(self.seen(), [])
            self.assertIn("It was not started in Godot.", self.yes("land", "T-0001", "--without-godot"))
        self.assertEqual(len(self.seen()[0]["argv"]), 1)
        self.assertIs(self.kept()[-1]["data"]["godot"], False)

    # ------------------------------------------------------------ whose a commit is
    def test_a_commit_that_went_round_save_counts_as_the_builders(self):
        self.yes("create", "T-0001")
        self.move("T-0001", "qa")
        copy, begin = self.copy_of("T-0001"), self.git("rev-parse", "HEAD")
        write(copy, {"tests/expected.json": "{\"easy\": 1}\n", "Assets/Game/New.cs": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "x\n\nStudio-Ticket: T-0001\nStudio-Role: qa", at=copy)
        fc.emit("ticket.saved", "x", project="pong", actor="builder", ticket="T-0001",
                data={"commit": self.git("rev-parse", "HEAD", at=copy), "role": "qa"})  # what a builder could write into the log
        said = self.no("verify", "T-0001", role="qa", says=("BLOCKED [C5]", "it says that it is by qa, but the event log knows no such save"))
        self.assertRegex(said, r"C5 +changed +tests/expected\.json")
        self.assertNotIn("New.cs", said)
        way = re.search(r"git -C (\S+) (reset --soft [0-9a-f]+)", said)
        self.assertTrue(begin.startswith(way.group(2).split()[-1]))
        self.git(*way.group(2).split(), at=copy)
        self.yes("save", "T-0001", "-m", "T-0001: looked through", role="qa")
        self.looked("T-0001", "qa saved these files itself, and they are no tests:\n  Assets/Game/New.cs\n")
        self.yes("land", "T-0001")
        self.assertIn("easy", (self.game / "tests" / "expected.json").read_text(encoding="utf-8"))

    def test_the_landing_judges_once_more(self):
        copy = self.built("T-0001")
        self.git("commit", "-q", "--allow-empty", "-m", "by hand", at=copy)
        self.no("land", "T-0001", says=("and this was saved after it.\n  ", '"by hand"'))
        self.looked("T-0001", '"by hand"')  # nothing in it that a builder may not change
        with mock.patch.object(worktree.protect_tests, "decide", return_value=("C5", "C5 a rule that is new since then")):
            self.no("land", "T-0001", says=("BLOCKED [C5] T-0001 has not landed", "it is by builder", "a rule that is new"))
        self.yes("land", "T-0001")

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
        self.no("update", "T-0002", says=("that is not saved yet", "Or take it back:  python tools/worktree.py update "))
        self.assertIn("It is in stage qa, and there the builder saves nothing. It takes it back first:  python tools/ticket.py move "
                      "--project-dir games/pong T-0002 building\n", said)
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
        copy = self.conflict("SimTests/Tests.cs", ("// three", "// three\n    // left"), ("// three", "// three\n    // right"), role="qa")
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
        self.assertIn("// three\n    // right\n    // left\n", text)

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

    def test_a_merge_does_not_hang_on_the_settings_of_the_computer(self):
        self.git("config", "merge.conflictStyle", "diff3")
        self.git("config", "merge.ff", "no")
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

    def test_a_conflict_can_be_taken_back(self):
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.no("update", "T-0002", "--put-back", says="there is nothing to take back")
        self.assertIn("update --project-dir games/pong T-0002 --put-back", self.yes("update", "T-0002", role="builder"))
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
        self.assertIn("Assets/ball.png  (builder: it is no text, so nothing is marked. The ticket's version is there", self.yes("update", "T-0002"))
        self.assertIn("right", (copy / "Assets" / "ball.png").read_text(encoding="utf-8"))
        self.rebuilt("T-0002", message="T-0002: the right one")

    def test_a_file_that_one_side_deleted_and_the_other_changed(self):
        copy = self.conflict("Assets/Game/View.cs", None, ("red = 1", "red = 8"))
        said = self.yes("update", "T-0002")
        self.assertIn("Assets/Game/View.cs  (builder: main does not have it, and it was changed on the other side: keep it or delete it)", said)
        (copy / "Assets" / "Game" / "View.cs").unlink()
        self.rebuilt("T-0002", message="T-0002: gone here too")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertFalse((self.game / "Assets" / "Game" / "View.cs").exists())

    def test_a_file_to_which_each_side_gave_another_name(self):
        for tid, name in (("T-0001", "Left.cs"), ("T-0002", "Right.cs")):
            self.yes("create", tid)
            folder = self.copy_of(tid) / "Assets" / "Game"
            (folder / "View.cs").rename(folder / name)
        self.built("T-0001", {"Assets/x.txt": "x"})
        copy = self.built("T-0002", {"Assets/y.txt": "y"})
        self.yes("land", "T-0001")
        said = self.yes("update", "T-0002")
        self.assertIn("Assets/Game/View.cs  (builder: each side gave it a new name, and both files are there now: keep one of them)", said)
        self.assertTrue((copy / "Assets" / "Game" / "Left.cs").is_file() and (copy / "Assets" / "Game" / "Right.cs").is_file())
        (copy / "Assets" / "Game" / "Left.cs").unlink()
        self.rebuilt("T-0002", message="T-0002: this name")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.assertEqual({p.name for p in (self.game / "Assets" / "Game").iterdir()}, {"Right.cs", "View.cs.uid"})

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


class MainFolderTests(Repos):
    """What a landing finds in the main folder, and what it leaves there when something breaks off."""

    def test_what_lies_in_the_game_and_is_not_committed(self):
        self.commit_in_game({"docs/ideas.md": "ideas\n"})
        self.built("T-0001", {"docs/new.md": "x\n", "docs/spec.md": "# Spec\n\nred\n", "docs/key.txt": "x\n"}, role="qa")
        write(self.game, {"docs/ideas.md": "mine\n", "docs/mine.md": "mine\n"})  # not in the way
        for name, files in {"changed": {"docs/spec.md": "mine\n"}, "new": {"docs/new.md": "mine\n"}}.items():
            with self.subTest(name):
                write(self.game, files)
                self.no("land", "T-0001", says=("are not committed, and the ticket brings its own to the same place", "  games/pong/%s\n" % list(files)[0]))
                self.git("clean", "-q", "-f", "--", "games/pong/docs/new.md")
                self.git("checkout", "-q", "--", "games/pong/docs/spec.md")
        write(self.game, {"docs/new.md": "x\n"})
        self.no("land", "T-0001", says="new.md  (just what the ticket brings, so it can be thrown away)")
        (self.game / "docs" / "new.md").unlink()
        self.assertEqual(self.seen(), [], "nothing is checked while something is in the way")
        write(self.root, {".git/info/exclude": "key.txt\n"})
        write(self.game, {"docs/key.txt": "mine\n"})
        self.no("land", "T-0001", says="key.txt  (.gitignore names it)")  # git itself would write over it without a word
        (self.game / "docs" / "key.txt").unlink()
        self.assertEqual(self.seen(), [])
        self.git("add", "games/pong/docs/mine.md")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "docs" / "ideas.md").read_text(encoding="utf-8"), "mine\n")
        self.assertEqual(self.git("status", "--porcelain").splitlines(), ["M games/pong/docs/ideas.md", "A  games/pong/docs/mine.md"])

    def test_a_file_of_the_person_where_the_ticket_has_a_folder(self):
        copy = self.copy_of("T-0001")
        self.yes("create", "T-0001")
        write(copy, {"Assets/notes.local/a.cs": "x\n"})
        self.git("add", "-f", "--", "Assets/notes.local/a.cs", at=copy)
        self.built("T-0001")
        write(self.game, {"Assets/notes.local": "mine\n"})  # .gitignore names it, so git would delete it for that folder
        self.no("land", "T-0001", says="  games/pong/Assets/notes.local  (.gitignore names it)\n")
        self.assertEqual((self.game / "Assets" / "notes.local").read_text(encoding="utf-8"), "mine\n")
        (self.game / "Assets" / "notes.local").unlink()
        self.yes("land", "T-0001")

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
        self.assertEqual(said.count("NOTE nobody can see whether the studio's own files were changed. git says: fatal: not a git repository"), 1, said)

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
            self.no("land", "T-0001", says="somebody wrote in its copy while the checks ran")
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
        with mock.patch.object(records, "LOCK_WAIT", 0.1), records.locked(self.root / ".git" / "studio-landing"):
            self.no("land", "T-0001", says="another ticket is landing at this moment")

    # ------------------------------------------------------------ when something breaks off
    def test_when_git_cannot_write_every_file_all_is_put_back(self):
        """On Windows a file that is open stops git in the middle: some files are new then, some are gone, and the branch has not moved."""
        with open(self.game / "tickets" / "T-0001.md", "ab") as f:
            f.write(b"")
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        (copy / "Assets" / "ball.png").unlink()
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")
        self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n", "Assets/New/New.cs": "x\n", "Assets/Sim/World.cs": "class World { }\n"})
        real = worktree.git

        def half(at, *words, **more):
            if words[:2] == ("merge", "--ff-only") and Path(at) == Path(self.git("rev-parse", "--show-toplevel")):
                for name in ("Assets/Game/View.cs", "Assets/New/New.cs"):
                    write(self.game, {name: (copy / name).read_text(encoding="utf-8")})
                (self.game / "Assets" / "ball.png").unlink()
                return worktree.Said(1, "", "error: unable to unlink old 'games/pong/Assets/Sim/World.cs': Invalid argument")
            return real(at, *words, **more)
        with mock.patch.object(worktree, "git", half):
            self.no("land", "T-0001", says=("T-0001 has not landed: git could not write the files", "What it had written was put back as it was.",
                                            "unable to unlink old"))
        self.assertFalse((self.game / "Assets" / "New").exists())
        self.assertEqual(self.kept("ticket.landed"), [])
        self.yes("land", "T-0001")

    def test_when_somebody_ends_it_in_the_middle_all_is_put_back(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")  # so git writes the ticket too, whose stage is not committed in the game
        self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n", "Assets/Game/New.cs": "x\n"})
        real, before = worktree.git, self.picture()
        for step in (("checkout", "-q", "HEAD"), ("merge", "--ff-only")):

            def ended(at, *words, **more):
                if words[:len(step)] != step:
                    return real(at, *words, **more)
                if step[0] == "checkout":
                    real(at, *words, **more)
                else:
                    write(self.game, {"Assets/Game/View.cs": (copy / "Assets/Game/View.cs").read_text(encoding="utf-8")})
                raise KeyboardInterrupt
            with self.subTest(step):
                with mock.patch.object(worktree, "git", ended), self.assertRaises(KeyboardInterrupt):
                    self.tool("land", "T-0001")
                self.assertEqual(self.picture(), before)
        self.yes("land", "T-0001")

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
        self.assertIn("Its copy was left alone, for something in it is not saved.", self.yes("land", "T-0001"))
        (copy / "Assets" / "Game" / "late.cs").unlink()
        with mock.patch.object(worktree, "_sweep", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.tool("land", "T-0001")
        self.assertIn("T-0001 has landed. qa has said yes to it", self.yes("land", "T-0001"))
        self.assertEqual([len(self.kept(kind)) for kind in ("ticket.landed", "ticket.verified")], [1, 1])
        self.assertEqual((self.git("status", "--porcelain"), list(copy.parent.parent.parent.iterdir())), ("", []))
        self.assertIn("has landed already", self.yes("land", "T-0001"))

    def test_when_the_end_cannot_be_committed_the_work_is_in_all_the_same(self):
        self.built("T-0001")
        hook = self.root / ".git" / "hooks" / "pre-commit"
        write(self.root, {".git/hooks/pre-commit": "#!/bin/sh\necho 'not today' >&2\nexit 1\n"})
        os.chmod(hook, 0o755)
        code, said = self.tool("land", "T-0001")
        self.assertEqual(code, 1)
        for text in ("could not be committed. It is in the game", "run this again: it does what is left", "not today"):
            self.assertIn(text, said)
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file())
        hook.unlink()
        self.yes("land", "T-0001")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_when_the_log_cannot_be_written_the_work_is_in_all_the_same(self):
        self.built("T-0001")
        with self.no_log():
            code, said = self.tool("land", "T-0001")
        self.assertEqual((code, self.kept("ticket.landed")), (1, []), said)
        self.assertRegex(said, r"the event log has no line about the landing of T-0001: .*Permission denied\. It is in the game \(")
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file())
        self.yes("land", "T-0001")
        self.assertEqual((len(self.kept("ticket.landed")), self.git("status", "--porcelain")), (1, ""))

    def test_when_the_ticket_cannot_go_to_done_the_work_is_in_all_the_same(self):
        self.built("T-0001")
        with mock.patch.object(ticket, "move_ticket", return_value=1):
            code, said = self.tool("land", "T-0001")
        self.assertEqual(code, 1)
        self.assertIn("T-0001 could not be moved to done. It is in the game (", said)
        self.assertTrue((self.game / "Assets" / "Game" / "New.cs").is_file())
        self.assertIn("Its work was in main already when this command began", self.yes("land", "T-0001"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_copy_that_cannot_be_removed_is_said_and_the_ticket_is_in(self):
        for tid, later in (("T-0001", "remove"), ("T-0002", "land")):
            copy = self.built(tid, {"Assets/Game/%s.cs" % tid: "x\n"})
            with self.held(copy):
                said = self.yes("land", tid)
            self.assertIn("%s has landed." % tid, said)
            self.assertIn("Its copy is still there, and nothing in it has changed: a program has a file of it open or is in its folder", said)
            self.assertIn("(Permission denied). Close that.\nThen:  python tools/worktree.py remove --project-dir games/pong %s\n" % tid, said)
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
        write(copy.parent.parent, {".studio/landing/games/pong/Assets/Sim/Old.cs": "from a landing that was cut off", ".studio/.gitignore": "*\n",
                                   ".studio/landing.index.lock": "from the git of that landing"})
        self.yes("land", "T-0001")
        self.assertNotIn("Assets/Sim/Old.cs", self.seen()[0]["files"])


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

    def test_the_work_of_another_ticket_does_not_land_with_this_one(self):
        self.half_done()
        copy = self.built("T-0001")
        tip = self.git("rev-parse", "HEAD", at=copy)
        for words in (("merge", "-q", "--no-edit", "ticket/pong-T-0002"), ("cherry-pick", "ticket/pong-T-0002~1", "ticket/pong-T-0002")):
            with self.subTest(words[0]):
                self.git(*words, at=copy)
                for command, role in (("verify", "qa"), ("land", None)):
                    said = self.no(command, "T-0001", role=role, says=(
                        "BLOCKED [C12]", "on its branch is work of another ticket that main does not have.\n",
                        '"T-0002: the old tests do not fit"  (T-0002)\n', '"T-0002: half done"  (T-0002)\nEach ticket lands by itself'))
                    self.assertNotIn('"T-0001: built"', said)
                self.git("reset", "-q", "--hard", tip, at=copy)
        self.git("merge", "-q", "--no-edit", "ticket/pong-T-0002", at=copy)
        self.move("T-0002", "qa")
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")
        self.printed(said, "update")  # as the refusal says: the other one first
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets" / "Game" / "Two.cs").is_file() and (self.game / "Assets" / "Game" / "New.cs").is_file())

    def test_something_else_than_the_main_branch_is_not_saved(self):
        self.half_done()
        copy = self.built("T-0001")
        self.git("merge", "-q", "--no-commit", "--no-ff", "ticket/pong-T-0002", at=copy)
        self.no("verify", "T-0001", role="qa", says=("BLOCKED [C12]", "nobody could tell what the yes is for", '"T-0002: half done"'))
        self.move("T-0001", "building")
        for role in ("builder", "qa", "human"):
            said = self.no("save", "T-0001", "-m", "T-0001: together", role=role, says=(
                "BLOCKED [C12]", "somebody began to bring something else than main into the copy of T-0001, so nothing was saved", '"T-0002: half done"'))
        self.printed(said, "update")
        self.assertEqual(self.git("status", "--porcelain", at=copy), "")

    def test_what_is_not_in_the_main_branch_any_more_does_not_come_back(self):
        """The person has put a commit right that the copy holds: it was made from it, or `update` had brought it."""
        for tid, way in (("T-0001", "create"), ("T-0002", "update")):
            with self.subTest(way):
                if way == "update":
                    self.built(tid, {"Assets/Game/%s.cs" % tid: "x\n"})
                self.commit_in_game({"docs/mistake.md": "x\n", "docs/spec.md": "# Spec\n\nwrong %s\n" % way}, "Wrong, " + way)
                self.commit_in_game({"checks.py": "# wrong\n"}, "Wrong in the studio, " + way, game=self.root / "tools")
                self.yes(way, tid)
                if way == "create":
                    self.built(tid, {"Assets/Game/%s.cs" % tid: "x\n"})
                self.git("reset", "-q", "--soft", "HEAD~2")
                self.git("rm", "-q", "-f", "--", "games/pong/docs/mistake.md")
                write(self.root, {"games/pong/docs/spec.md": "# Spec\n\nright %s\n" % way, "tools/checks.py": "# right\n"})
                self.git("commit", "-q", "-a", "-m", "Right, " + way)
                self.assertRegex(self.yes("list"), tid + r" +qa +saved +%d ahead, 1 behind" % (1 if way == "create" else 2))
                self.assertNotIn("Wrong", self.yes("verify", tid, role="qa").split("The yes of qa")[1])
                said = self.yes("land", tid)
                self.assertRegex(said, r'NOTE main does not have these commits, or not any more(?s:.*)"Wrong, %s"\n(?s:.*)"Wrong in the studio, %s"\n' % (way, way))
                self.assertFalse((self.game / "docs" / "mistake.md").exists())
                self.assertEqual([(self.root / name).read_text(encoding="utf-8") for name in ("games/pong/docs/spec.md", "tools/checks.py")],
                                 ["# Spec\n\nright %s\n" % way, "# right\n"])
                self.assertTrue((self.game / "Assets" / "Game" / (tid + ".cs")).is_file())

    def test_the_main_branch_was_squashed_after_it_had_come_into_the_copy(self):
        """With the landing of another ticket in it. Those commits are not the builder's, and the yes still counts."""
        self.built("T-0001")
        self.built("T-0002", {"Assets/Game/Two.cs": "x\n"})
        self.yes("land", "T-0002")
        self.yes("update", "T-0001")
        self.git("commit", "-q", "-a", "-m", "The log")
        self.commit_in_game({"Assets/Game/Two.cs": "x\ny\n"}, "The session goes on")
        begin = self.git("rev-list", "--max-parents=0", "HEAD")
        self.git("checkout", "-q", "-B", "main", self.git("commit-tree", "HEAD^{tree}", "-p", begin, "-m", "Pull request 1"))
        self.commit_in_game({"Assets/Game/Two.cs": "x\ny\nz\n"}, "The next session")
        self.assertNotIn("NOTE", self.yes("land", "T-0001"), "all that was squashed has come into it")
        self.assertEqual((self.game / "Assets" / "Game" / "Two.cs").read_text(encoding="utf-8"), "x\ny\nz\n")

    def test_a_merge_that_takes_the_main_branchs_work_back_is_named(self):
        copy = self.built("T-0001")
        self.commit_in_game({"Assets/Sim/World.cs": "class World { int two = 22; }\n"}, "Two is faster")
        self.git("merge", "-q", "-s", "ours", "--no-edit", "main", at=copy)
        back = "brought main in, and these files are again what they were before main changed them:\n  Assets/Sim/World.cs\n"
        self.assertNotIn("World.cs", self.git("log", "--stat", "main..HEAD", at=copy), "git itself does not show it")
        said = self.looked("T-0001", back)
        self.typed(re.search(re.escape(back) + "To have that back:  (git .*)", said)[1])
        self.rebuilt("T-0001")
        self.assertNotIn(back, self.looked("T-0001", "no `save` has made this"))
        self.yes("land", "T-0001")
        self.assertIn("two = 22", (self.game / "Assets" / "Sim" / "World.cs").read_text(encoding="utf-8"))

    def test_a_merge_that_was_saved_and_takes_something_back_is_named_too(self):
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        self.yes("update", "T-0002")
        (copy / "Assets" / "Game" / "New.cs").unlink()
        self.rebuilt("T-0002", {"Assets/Game/View.cs": "class View { int both; }\n"}, "T-0002: both")
        self.looked("T-0002", '"T-0002: both" brought main in, and these files are again what they were before main changed them:\n  Assets/Game/New.cs\n')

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
        self.assertIn("  Assets/Models/obj/\n", said)
        kept = re.search(r"are kept for some weeks:  git -C \. show (\w+)", said)[1]
        self.assertEqual(self.git("show", "%s:%s" % (kept, name)), "crate")

    def test_work_that_somebody_has_merged_by_hand(self):
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
        self.move("T-0001", "review")
        self.git("merge", "-q", "ticket/pong-T-0001")
        self.no("land", "T-0001", says=("nothing was checked: nothing is saved in its copy that main does not have, and nobody has said yes to it",
                                        "python tools/checks.py games/pong --godot\nOnly when that ends with RESULT: PASS"))
        self.move("T-0001", "done")
        self.no("create", "T-0001", says=("it is in stage done", "But the event log has no line about its landing"))

    def test_a_ticket_that_lands_twice_is_in_the_log_twice(self):
        self.built("T-0001")
        self.yes("land", "T-0001")
        self.no("create", "T-0001", says=("it is in stage done", "Its work is in the game. When there is more to do for it"))
        self.move("T-0001", "review")  # the first yes still counts: nobody has sent the ticket back to be built
        self.yes("create", "T-0001")
        write(self.copy_of("T-0001"), {"Assets/Game/New.cs": "greener\n"})
        self.yes("save", "T-0001", "-m", "T-0001: greener")
        self.no("land", "T-0001", says="and this was saved after it.\n  ")
        self.yes("verify", "T-0001")
        self.yes("land", "T-0001")
        landed = [e["data"] for e in self.kept("ticket.landed")]
        self.assertEqual(([data["by"] for data in landed], len({data["commit"] for data in landed}), len(self.seen())), (["qa", "human"], 2, 2))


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

    def test_what_came_while_somebody_looked_is_named(self):
        copy = self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        write(copy, {"tests/new.json": "{}\n", "Assets/Game/Late.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "T-0001: a hint", role="tech-lead")
        said = self.looked("T-0001", "this was saved after T-0001 had come into its stage, so whoever has begun to look before that has not seen it",
                           '"T-0001: a hint"  (tech-lead: tests/new.json, Assets/Game/Late.cs)\n')
        self.assertNotIn('"T-0001: by builder"', said)
        event = self.kept("ticket.verified")[-1]
        self.assertIn(", also to this: this was saved after T-0001 had come into its stage", event["summary"])
        write(copy, {"Assets/Game/Late.cs": "y\n"})
        self.git("commit", "-q", "-a", "-m", "by hand", at=copy)
        self.no("verify", "T-0001", "--commit", said.rstrip().split()[-1], role="qa", says="Look at what is saved there now")
        self.looked("T-0001", "no `save` has made this, so nobody can say who made it, and when:\n", '"by hand"  (builder: Assets/Game/Late.cs)\n')

    def test_whoever_has_built_does_not_say_yes(self):
        copy = self.saved(("qa", {"Assets/Game/View.cs": "class View { }\n", "tests/new.json": "{}\n", "SimTests/New.cs.uid": "uid://n\n"}))
        before = self.kept("ticket.verified")
        self.no("verify", "T-0001", role="qa", says=("qa saved these files itself, and they are no tests:\n  Assets/Game/View.cs\nWhoever builds does not grade",
                                                     "the reviewer or the person says yes, and not you"))
        self.assertEqual(self.kept("ticket.verified"), before)
        self.assertIn('"T-0001: by qa"  (qa: SimTests/New.cs.uid, tests/new.json, Assets/Game/View.cs)\n', self.yes("verify", "T-0001", role="reviewer"))
        self.rebuilt("T-0001", {"Assets/Game/View.cs": "class View { int red; }\n"})
        self.yes("verify", "T-0001", role="qa")  # the builder has had the last word in it
        self.assertTrue(copy.exists())

    def test_an_agent_says_yes_to_its_own_ticket(self):
        self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        for role in ("qa", "reviewer"):
            with mock.patch.dict(os.environ, {"STUDIO_TICKET": "T-0002"}):
                self.no("verify", "T-0001", role=role, says=("BLOCKED [C12]", "this %s is at work on T-0002, so it leaves T-0001 alone" % role))
        with mock.patch.dict(os.environ, {"STUDIO_TICKET": "T-0001"}):
            self.yes("verify", "T-0001", role="qa")

    def test_a_test_that_qa_had_saved_is_gone(self):
        copy = self.saved(("qa", {"tests/red.json": "red\n"}))
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)  # one commit too many was taken back
        self.rebuilt("T-0001", {"Assets/Game/New.cs": "x\n"})
        said = self.no("verify", "T-0001", role="qa", says='"T-0001: by qa"), and that is not on the branch any more:\n  tests/red.json\n')
        self.typed(re.search(r"To have that back:  (git .*)", said)[1])
        self.assertEqual((copy / "tests" / "red.json").read_text(encoding="utf-8"), "red\n")
        self.yes("save", "T-0001", "-m", "T-0001: red again", role="qa")
        self.yes("verify", "T-0001", role="qa")
        write(copy, {"tests/blue.json": "blue\n"})
        self.yes("save", "T-0001", "-m", "T-0001: blue too", role="qa")
        self.git("reset", "-q", "--hard", "HEAD~1", at=copy)  # so the yes is again for what is there
        self.no("land", "T-0001", says=("something got lost that a yes would have to know of", '"T-0001: blue too"', "  tests/blue.json\n"))
        self.looked("T-0001", "  tests/blue.json\n")
        self.yes("land", "T-0001")  # qa knows that it is gone

    def test_what_was_put_back_before_qa_had_saved_it_is_named(self):
        """A builder cannot know whether qa has written a file, and --put-back is the shorter way."""
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"tests/goal.json": "{}\n", "Assets/Game/New.cs": "x\n"})
        self.yes("save", "T-0001", "-m", "T-0001: built", "--put-back", role="builder")
        note = self.kept("note")[-1]
        self.assertEqual((note["actor"], note["ticket"], len(note["data"]["commits"])), ("builder", "T-0001", 1))
        self.move("T-0001", "qa")
        names = "--put-back of builder made these files what they were, and nobody had saved them before:\n  tests/goal.json\n"
        said = self.no("verify", "T-0001", role="qa", says=names)
        self.typed(re.search(r"To have that back:  (git .*)", said)[1])
        self.yes("save", "T-0001", "-m", "T-0001: a tape", role="qa")
        self.yes("verify", "T-0001", role="qa")
        self.assertEqual((copy / "tests" / "goal.json").read_text(encoding="utf-8"), "{}\n")

    def test_what_was_taken_back_with_the_main_branch_is_named(self):
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        self.yes("update", "T-0002")
        write(copy, {"tests/goal.json": "{}\n"})  # qa writes a test for it meanwhile
        self.yes("update", "T-0002", "--put-back", role="builder")
        self.assertFalse((copy / "tests" / "goal.json").exists())
        self.no("land", "T-0002", says=("something got lost that a yes would have to know of", "  tests/goal.json\n"))
        self.looked("T-0002", "--put-back of builder made these files what they were, and nobody had saved them before:\n  tests/goal.json\n")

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

    def test_what_a_ticket_asks_for_changes_during_its_landing(self):
        self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        self.yes("verify", "T-0001", role="qa")
        path, old = self.game / "tickets" / "T-0001.md", "- [ ] it does what the title says"
        text = path.read_bytes()
        change = "p = Path(%r); p.write_bytes(p.read_bytes().replace(b'it does what the title says', b'it does something'))" % str(path)
        head = self.git("rev-parse", "HEAD")
        with mock.patch.dict(os.environ, {"FAKE_DO": change}):
            code, said = self.tool("land", "T-0001")
        self.assertEqual((code, len(self.seen()), self.git("rev-parse", "HEAD"), self.kept("ticket.landed")), (1, 1, head, []), said)
        self.assertIn("T-0001 has not landed, for the ticket itself was changed", said)
        path.write_bytes(text)
        with mock.patch.object(worktree, "finish", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.tool("land", "T-0001")
        self.change(self.game, "tickets/T-0001.md", old, "- [ ] it does something")
        self.no("land", "T-0001", says=("BLOCKED [C3]", "the landing of T-0001 is not finished, for the ticket itself was changed"))
        self.change(self.game, "tickets/T-0001.md", "- [ ] it does something", old)
        self.yes("land", "T-0001")

    def test_other_papers_of_the_game_that_were_changed_are_named(self):
        """That stops no ticket, for the person writes there too. But a program may have done it."""
        self.saved(("builder", {"Assets/Game/New.cs": "x\n"}))
        write(self.game, {"docs/spec.md": "# Spec\n\neasier\n", "docs/ideas.md": "new, and nothing is said about that\n"})
        for command, role in (("verify", "qa"), ("land", None)):
            said = self.yes(command, "T-0001", role=role)
            self.assertIn("NOTE these files of the game were changed and are not committed.", said)
            self.assertIn("tell the person before anybody commits them.\n  changed  games/pong/docs/spec.md\n", said)
            self.assertNotIn("ideas.md", said)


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

    def test_the_builder_may_not(self):
        self.yes("create", "T-0001")
        self.no("remove", "T-0001", "--force", role="builder", says="BLOCKED [C12]")

    def test_what_git_does_not_know_is_left_alone(self):
        folder = self.copy_of("T-0001").parent.parent
        write(folder, {"mine.txt": "x"})
        self.no("remove", "T-0001", "--force", says=("is no copy that git knows, so it was left alone", "delete it by hand"))
        self.assertTrue((folder / "mine.txt").is_file())

    def test_while_a_program_has_a_file_open_the_whole_copy_stays(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/Game/late.cs": "late\n"})
        before = self.picture(copy)[2]
        with self.held(copy):
            said = self.no("remove", "T-0001", "--force", says=(
                "Its copy is still there, and nothing in it has changed: a program has a file of it open or is in its folder",
                "Close that.\nThen:  python tools/worktree.py remove --project-dir games/pong T-0001 --force\n"))
        self.assertNotIn("is taken away", said)
        self.assertNotEqual(self.kept()[-1]["type"], "note")
        self.assertEqual(self.picture(copy)[2], before)
        self.yes("save", "T-0001", "-m", "x", role="builder")
        self.yes("remove", "T-0001", "--force")
        self.assertEqual(list(copy.parent.parent.parent.iterdir()), [])

    def test_a_file_that_could_not_be_deleted_goes_later(self):
        """Where a folder gets another name although a program has a file in it open."""
        home = self.copy_of("T-0001").parent.parent.parent
        for later in ("create", "remove"):
            self.yes("create", "T-0001")
            with mock.patch("shutil.rmtree"):
                said = self.yes("remove", "T-0001")
            self.assertRegex(said, r"NOTE not all of it could be deleted, .*: games/\.worktrees/\.gone-[0-9a-f]{4}\nThe copy of T-0001 is taken away\.")
            self.assertIn("No ticket of pong has a copy.", self.yes("list"))
            self.assertEqual(len(list(home.iterdir())), 1)
            self.assertEqual(self.tool(later, "T-0001")[0], 0 if later == "create" else 1)
            self.assertEqual([path.name for path in home.iterdir()], ["pong-T-0001"] if later == "create" else [])
            if later == "create":
                self.yes("remove", "T-0001")

    @unittest.skipUnless(os.name == "nt", "only Windows keeps a file that is open")
    def test_a_file_of_the_copy_that_is_really_open(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        before = self.picture(copy)[2]
        with open(copy / "Assets" / "Game" / "View.cs", "rb"):
            code, said = self.tool("remove", "T-0001")
            if code:
                self.assertIn("Its copy is still there, and nothing in it has changed: a program has a file of it open", said)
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

    def test_a_copy_that_somebody_told_git_to_keep(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        self.git("worktree", "lock", copy.parent.parent)
        said = self.no("remove", "T-0001", "--force", says="nothing in it has changed: somebody told git to keep it, with git worktree lock")
        self.assertTrue((copy / "game.json").is_file())
        self.typed(re.search(r"When that is over:  (git .*)", said)[1])
        self.yes("remove", "T-0001")

    def test_after_the_folder_was_deleted_by_hand(self):
        self.yes("create", "T-0001")
        self.yes("create", "T-0002")
        remove_tree(self.copy_of("T-0001").parent.parent)
        self.assertRegex(self.yes("list"), r"T-0001 .* its folder is gone")
        self.yes("remove", "T-0001")
        self.assertNotIn("T-0001", self.yes("list"))
        folder = self.copy_of("T-0002").parent.parent
        (folder / ".git").unlink()
        self.assertRegex(self.yes("list"), r"T-0002 +ready +saved ")  # git knows still where it was
        (folder / ".git").unlink()
        self.git("init", "-q", at=folder)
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

    def killed(self, at, words, before=lambda: None, really=False):
        """As when everything is killed while git does this in this folder: nothing behind it happens, no tidying up either."""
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
            self.tool("land", "T-0001")

    def test_a_landing_that_was_killed_while_git_wrote_files(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("RESULT: PASS\n")  # so git writes the ticket too, whose stage is not committed in the game
        (copy / "Assets" / "ball.png").unlink()
        self.built("T-0001", {"Assets/Game/View.cs": "class View { }\n", "Assets/New/One.cs": "class One { }\n", "Assets/New/Two.cs": "x\n"})
        self.commit_in_game({"docs/more.md": "x\n", "docs/again.md": "x\n"})
        before, tip = self.picture(), self.git("rev-parse", "HEAD", at=copy)

        def half_of_the_copy():
            write(copy, {"docs/more.md": "x\n"})

        def half_of_the_game():
            write(self.game, {"Assets/Game/View.cs": "class Vi", "Assets/New/One.cs": ""})  # git had not written all of them
            (self.game / "Assets" / "ball.png").unlink()
            if os.name == "nt" or os.path.isdir("/proc/self/fd"):  # elsewhere nobody can tell whether a git has it still
                (self.root / ".git" / "index.lock").write_bytes(b"")
        folder = copy.parent.parent
        for at, words, half in ((folder, ("merge", "--ff-only"), half_of_the_copy), (self.root, ("checkout", "-q", "HEAD"), None),
                                (self.root, ("merge", "--ff-only"), half_of_the_game)):
            with self.subTest(at.name, words=words):
                self.killed(at, words, *([half] if half else [lambda: None, True]))
                said = self.yes("list")
                self.assertIn("NOTE a landing was cut off while git wrote files in", said)
                self.assertIn("They are in order again: all of them are what they were before.", said)
                self.assertEqual(self.picture(), before)
                self.assertEqual((self.git("status", "--porcelain", at=copy), self.kept("ticket.landed")), ("", []))
                if at == folder:
                    self.assertEqual(self.git("rev-parse", "HEAD", at=copy), tip)
        self.killed(self.root, ("merge", "--ff-only"), really=True)  # and once git had got to its end
        said = self.yes("land", "T-0001")
        self.assertIn("They are in order again: all of them are there now.", said)
        self.assertIn("T-0001 has landed. qa has said yes to it", said)
        self.assertEqual((self.git("status", "--porcelain"), len(self.kept("ticket.landed"))), ("", 1))
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertTrue("\nstage: done\n" in text and text.endswith("RESULT: PASS\n"), text)

    def test_an_update_that_was_killed(self):
        copy = self.conflict("Assets/Game/View.cs", ("red = 1", "red = 7"), ("red = 1", "red = 8"))
        real, tip = worktree.git, self.git("rev-parse", "HEAD", at=copy)
        for really in (False, True):

            def git(folder, *words, **more):
                if words[:4] != ("merge", "-q", "--no-ff", "--no-commit"):
                    return real(folder, *words, **more)
                if really:
                    real(folder, *words, **more)
                else:
                    write(copy, {"Assets/Game/New.cs": "class N"})
                raise KeyboardInterrupt
            with self.subTest(really), mock.patch.object(worktree, "git", git), self.assertRaises(KeyboardInterrupt):
                self.tool("update", "T-0002")
            if not really:
                self.assertIn("NOTE main was not brought into the copy of T-0002, for that was cut off", self.yes("update", "T-0002"))
                self.yes("update", "T-0002", "--put-back")
                self.assertEqual((self.git("rev-parse", "HEAD", at=copy), self.git("status", "--porcelain", at=copy)), (tip, ""))
        self.rebuilt("T-0002", {"Assets/Game/View.cs": "class View { int both; }\n"}, "T-0002: both")
        self.assertEqual(self.kept("ticket.saved")[-1]["data"]["files"], ["Assets/Game/View.cs"])
        self.yes("verify", "T-0002", role="qa")
        self.yes("land", "T-0002")

    def test_a_note_about_it_that_the_disk_never_got(self):
        self.built("T-0001")
        for home in (self.root / ".git", self.git_of(self.copy_of("T-0001"))):
            (home / "studio-forward.json").write_bytes(b"")
        self.yes("land", "T-0001")

    def test_a_full_disk_during_a_landing(self):
        """git leaves files that are cut off, and at first there is no room to put anything back either."""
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
                if words[0] == "checkout":
                    return worktree.Said(1, "", "error: unable to write file games/pong/Assets/Sim/World.cs")
            return real(folder, *words, **more)
        with mock.patch.object(worktree, "git", full):
            code, said = self.tool("land", "T-0001")
            self.assertEqual((code, self.git("rev-parse", "HEAD")), (1, before[0]), said)
            self.assertIn("These could not be put back as they were:\n  games/pong/Assets/Sim/World.cs\n  games/pong/Assets/ball.png\n"
                          "The disk may be full, or a program has them open", said)
            self.assertFalse((self.game / "Assets" / "Pic1.bin").exists() or (self.game / "Assets" / "Pic2.bin").exists(), "that gives room")
            self.assertIn("a landing was cut off while git wrote files", self.tool("land", "T-0001")[1])
            room.append(True)
            self.assertIn("all of them are what they were before", self.yes("list"))
            self.assertEqual(self.picture(), before)
            self.yes("land", "T-0001")

    def test_what_somebody_else_has_written_meanwhile_stays(self):
        """Only what git itself left there is taken back."""
        self.built("T-0001", {"Assets/New/One.cs": "class One { }\n", "Assets/New/Two.cs": "class Two { }\n"})
        self.killed(self.root, ("merge", "--ff-only"), lambda: write(self.game, {"Assets/New/One.cs": "class O", "Assets/New/Two.cs": "class Two { int mine; }\n"}))
        self.yes("list")
        self.assertEqual([path.name for path in (self.game / "Assets" / "New").iterdir()], ["Two.cs"])
        self.assertIn("mine", (self.game / "Assets" / "New" / "Two.cs").read_text(encoding="utf-8"))
        self.no("land", "T-0001", says=("BLOCKED [C3]", "  new      games/pong/Assets/New/Two.cs\n"))

    def test_git_has_lost_its_list_of_the_files_in_a_copy(self):
        """As after `git rm --cached`, or when the computer went off while git wrote it. It is no sign of a copy without work."""
        for game in (self.game, self.own):
            self.yes("create", "T-0001", game=game)
            copy, saved = self.copy_of("T-0001", game), []
            for n, broken in enumerate((None, b"", b"no list")):
                with self.subTest(game.name, broken=broken):
                    name = "Assets/Game/New%d.cs" % n
                    write(copy, {name: "x\n"})
                    if broken is None:
                        self.git("read-tree", "--empty", at=copy)
                    else:
                        (self.git_of(copy) / "index").write_bytes(broken)
                    self.no("remove", "T-0001", game=game, says="Not saved:\n  %s\n" % name)
                    self.yes("save", "T-0001", "-m", "x", role="builder", game=game)
                    saved.append(self.kept("ticket.saved")[-1]["data"]["files"])
                    self.assertEqual(saved[-1], [name])
                    self.assertEqual(self.git("status", "--porcelain", at=copy), "")

    def test_a_creation_that_was_killed(self):
        """git makes the copy of a game with a repository of its own in one go, and has a lock of its own on it meanwhile."""
        for game in (self.own, self.game):
            for gone in (False, True):
                with self.subTest(game.name, gone=gone):
                    folder, copy = worktree.worktree_path(game, "T-0001"), self.copy_of("T-0001", game)
                    self.git("worktree", "add", "-q", "-B", "ticket/%s-T-0001" % worktree.slug_of(game), folder, at=game)
                    self.git("worktree", "lock", "--reason", "initializing", folder, at=game)
                    common = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir", at=game))
                    (common / ("studio-making-" + folder.name)).write_bytes(b"")
                    (copy / "SimTests" / "Tests.cs").unlink()  # so far git had not got
                    if gone:
                        remove_tree(folder)
                    else:
                        self.no("save", "T-0001", "-m", "x", game=game, says="the copy of T-0001 is not whole")
                    self.yes("create", "T-0001", game=game)
                    self.assertEqual(self.git("status", "--porcelain", at=copy), "")
                    self.assertTrue((copy / "SimTests" / "Tests.cs").is_file())
                    self.yes("remove", "T-0001", game=game)

    def test_nothing_is_deleted_that_could_not_be_kept(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"Assets/Game/late.cs": "late\n", "Assets/lib/a.cs": "a\n"})
        self.git("init", "-q", at=copy / "Assets" / "lib")
        said = self.no("remove", "T-0001", "--force", says=(
            "the copy of T-0001 was left alone, for what is not saved in it could not be kept: ", "is a git repository of its own"))
        self.assertTrue((copy / "Assets" / "Game" / "late.cs").is_file())
        remove_tree(self.root / re.search(r"Delete the folder (\S+\.git)", said)[1])
        (self.tmp / "gitconfig").write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")  # git knows no name on this computer
        (self.git_of(copy) / "index.lock").write_bytes(b"")  # a git was killed
        said = self.yes("remove", "T-0001", "--force")
        self.assertFalse(copy.exists())
        kept = re.search(r"What was not saved is kept for some weeks:  (git .* show \w+)", said)[1]
        for text in ("+late", "+a"):
            self.assertIn(text, self.typed(kept).splitlines())

    def test_a_lock_that_a_killed_git_has_left(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        lock = self.git_of(copy) / "index.lock"
        write(copy, {"Assets/Game/New.cs": "x\n"})
        with mock.patch.object(worktree, "_PAUSES", (0.01,)):
            with open(lock, "wb"):  # this git is still at work
                self.no("save", "T-0001", "-m", "x", role="builder", says=(
                    "as long as this file is there:\n  %s\n" % lock.as_posix(), "Run this again in a minute", "delete it"))
                self.assertTrue(lock.exists())
            if os.name == "nt" or os.path.isdir("/proc/self/fd"):
                self.yes("save", "T-0001", "-m", "x", role="builder")
            else:  # nobody can tell there whether a git has it still
                lock.unlink()
                self.yes("save", "T-0001", "-m", "x", role="builder")
            self.assertFalse(lock.exists())
            self.move("T-0001", "qa")
            self.yes("verify", "T-0001", role="qa")
            for name in ("index", "HEAD", "refs/heads/main"):
                with self.subTest(name):
                    lock = self.root / ".git" / (name + ".lock")  # here an editor may have it, in which somebody writes the words of a commit
                    lock.write_bytes(b"")
                    self.no("land", "T-0001", says="as long as this file is there:\n  %s\n" % lock.as_posix())
                    self.assertEqual(self.seen(), [], "that is said before the checks, for they take minutes")
                    lock.unlink()
            self.yes("land", "T-0001")
            lock = self.root / ".git" / "config.lock"
            lock.write_bytes(b"")
            self.no("create", "T-0002", says="as long as this file is there:\n  %s\n" % lock.as_posix())
            lock.unlink()
            self.yes("create", "T-0002")

    def test_a_stash_that_nobody_has_solved(self):
        self.commit_in_game({"docs/ideas.md": "one\n"})
        self.built("T-0001")
        write(self.game, {"docs/ideas.md": "mine\n"})
        self.git("stash", "push", "-q", "--", "games/pong/docs")
        self.commit_in_game({"docs/ideas.md": "theirs\n"})
        with self.assertRaises(AssertionError):
            self.git("stash", "pop")
        said = self.no("land", "T-0001", says=("git has two versions of these files, as after `git stash pop`", "  games/pong/docs/ideas.md\n"))
        self.assertEqual(self.seen(), [])
        write(self.game, {"docs/ideas.md": "both\n"})
        self.typed(re.search(r"and then:  (git .*)", said)[1])
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "docs" / "ideas.md").read_text(encoding="utf-8"), "both\n")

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
                write(self.copy_of("T-0001", game), {"Assets/Game/late.cs": "x\n"})
                self.assertRegex(self.yes("list", game=game), r"T-0001 +qa +1 not saved ")
                (self.copy_of("T-0001", game) / "Assets" / "Game" / "late.cs").unlink()
                self.yes("land", "T-0001", game=game)
                self.assertFalse(self.copy_of("T-0001", game).exists())
        self.yes("create", "T-0002")

    def test_the_studio_was_moved_and_its_copies_were_deleted(self):
        self.built("T-0001")
        old, new = self.root, self.tmp / "grove"
        remove_tree(old / "games" / ".worktrees")
        os.rename(old, new)
        os.environ["STUDIO_ROOT"] = str(new)
        self.root, self.game, self.events = new, new / "games" / "pong", new / "log" / "events.jsonl"
        self.assertIn("has a copy again", self.yes("create", "T-0001"))
        self.assertTrue((self.copy_of("T-0001") / "Assets" / "Game" / "New.cs").is_file())

    def test_a_second_studio_is_a_copy_of_the_first(self):
        """As somebody makes one to try something. Each has its own copies of tickets, and none takes them from the other."""
        copy = self.built("T-0001")
        second = self.tmp / "second"
        shutil.copytree(self.root, second)
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(second)}):
            game = second / "games" / "pong"
            write(self.copy_of("T-0001", game), {"tests/new.json": "x\n"})
            self.yes("save", "T-0001", "-m", "in the second", role="qa", game=game)
            self.assertIn("in the second", self.git("log", "-1", "--format=%s", "ticket/pong-T-0001", at=second))
        self.assertEqual(self.git("log", "-1", "--format=%s", at=copy), "T-0001: built")
        self.assertRegex(self.yes("list"), r"T-0001 +qa +saved +1 ahead")
        self.yes("land", "T-0001")

    def test_work_on_no_branch_is_named_and_can_be_kept(self):
        copy = self.built("T-0001")
        self.git("switch", "-q", "--detach", at=copy)
        write(copy, {"Assets/Game/PartTwo.cs": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "part two", at=copy)
        said = self.no("save", "T-0001", "-m", "x", says=("is on no branch and not on its own. These commits were made there", '"part two"\n', "To go back without them:"))
        self.no("remove", "T-0001", says=("Made in the copy, but not on the branch of the ticket:\n", '"part two"\n'))
        self.typed(re.search(r"To go back with them:  (git .*)", said)[1])
        self.assertIn("There is nothing to save", self.yes("save", "T-0001", "-m", "x"))
        self.assertIn('"part two"', self.no("remove", "T-0001"))
        # the branch has gone on meanwhile
        self.git("switch", "-q", "--detach", "HEAD~1", at=copy)
        write(copy, {"Assets/Game/Aside.cs": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "aside", at=copy)
        said = self.no("save", "T-0001", "-m", "x", says=("The ticket's branch has gone on without them", '"aside"\n'))
        back, bring = re.search(r"Go back there:  (git .*)\nTo bring them along, after that:  (git .*)", said).groups()
        self.typed(back)
        self.typed(bring)
        self.assertTrue(all((copy / "Assets" / "Game" / name).is_file() for name in ("PartTwo.cs", "Aside.cs")))
        self.git("switch", "-q", "--detach", at=copy)
        self.git("commit", "-q", "--allow-empty", "-m", "thrown away", at=copy)
        said = self.yes("remove", "T-0001", "--force")
        self.assertRegex(said, r'These commits were made in it and are on no branch\. (?s:.*)"thrown away"\nWhat has not landed is still on the branch')

    @unittest.skipIf(os.name == "nt", "a program cannot send Ctrl+C to another one there")
    def test_ctrl_c_is_said_in_a_sentence(self):
        slow = self.tmp / "slow"
        write(slow, {"git": "#!/bin/sh\n: > '%s'\nexec sleep 60\n" % (self.tmp / "begun")})
        os.chmod(slow / "git", 0o755)
        ran = subprocess.Popen([sys.executable, str(REPO / "tools" / "worktree.py"), "list", "--project-dir", str(self.game)], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, env=dict(os.environ, PATH=str(slow) + os.pathsep + os.environ["PATH"]), start_new_session=True)
        for _ in range(600):
            if (self.tmp / "begun").exists():
                break
            time.sleep(0.1)
        os.killpg(ran.pid, signal.SIGINT)
        said = ran.communicate(timeout=60)[0].decode("utf-8")
        self.assertEqual((ran.returncode, said), (1, "STOP it was ended with Ctrl+C. The same command goes on where this one was.\n"))


class PrintedLineTests(Repos):
    """Whoever reads a message does what it says, letter by letter."""
    COPY = "games/.worktrees/pong-T-0001"
    LINES = {  # each word of git that a message of the tool holds, as it is printed
        "add": "git -C . add -- games/pong/docs/ideas.md", "branch": "git -C . branch -D ticket/pong-T-0001",
        "checkout": "git -C %s checkout 0123456789ab -- games/pong/SimTests/Tests.cs" % COPY, "cherry-pick": "git -C %s cherry-pick 0123456789ab" % COPY,
        "commit": 'git -C . commit -m "..."', "diff": "git diff HEAD -- games/pong/Assets tools", "merge": "git -C . merge session",
        "rebase": "git -C %s rebase --abort" % COPY, "reset": "git -C %s reset --soft 0123456789ab" % COPY,
        "revert": "git -C %s revert --abort" % COPY, "rm": "git -C . rm -q --cached -- games/pong/Assets/lib",
        "show": "git -C . show 0123456789ab", "stash": "git stash push -u -- games/pong/Assets", "switch": "git -C %s switch ticket/pong-T-0001" % COPY,
        "worktree": "git -C . worktree unlock %s" % COPY,
    }

    def refused(self, line, role):
        """Whether hooks/shell_guard.py refuses a line to an agent."""
        return self.hook("shell_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s1", "cwd": str(self.root), "agent_id": role,
                                            "agent_type": role, "tool_input": {"command": line}}, STUDIO_ROOT=str(self.root)).returncode != 0

    def test_what_a_hook_refuses_to_an_agent_is_said_to_it(self):
        for role, words in (("builder", worktree.NO_BUILDER), ("qa", worktree.NO_AGENT), ("reviewer", worktree.NO_AGENT), ("tech-lead", worktree.NO_AGENT)):
            self.assertEqual({word for word, line in self.LINES.items() if self.refused(line, role)}, set(words), role)
        source = Path(worktree.__file__).read_text(encoding="utf-8")
        self.assertEqual({word for word in re.findall(r"git (?:-C %s |%s)([a-z][a-z-]*)", source)} - set(self.LINES), set())
        for line in self.LINES.values():
            self.assertEqual(worktree._GIT_LINE.findall("To do it:  " + line), [line.split()[3 if " -C " in line else 1]])

    def test_a_line_that_the_reader_may_not_run(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        write(copy, {"tests/new.json": "x\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "by hand", at=copy)
        self.move("T-0001", "qa")
        note = "\n(A hook refuses git reset to you. Put the whole line into your answer: the conversation with the person runs it.)\n"
        self.assertTrue(self.no("verify", "T-0001", role="qa", says="reset --soft").endswith(note))
        self.assertNotIn("A hook refuses", self.no("verify", "T-0001", says="reset --soft"))
        self.assertNotIn("A hook refuses", self.no("land", "T-0001", role="qa", says="has not landed").replace(note, ""))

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
        self.no("create", "T-0001", says="these folders of the game are git repositories of their own")  # there is no commit in it
        self.git("add", "-A", at=lib)
        self.git("commit", "-q", "-m", "x", at=lib)
        for kept in (False, True):
            with self.subTest(kept):
                if kept:
                    self.git("-c", "advice.addEmbeddedRepo=false", "add", "-A")
                    self.git("commit", "-q", "-m", "With the add-on")
                said = self.no("create", "T-0001", says=("so git keeps none of their files, and every copy and every check would lack them",
                                                         "Delete the folder games/pong/Assets/add on/.git\n"))
        remove_tree(lib / ".git")
        for line in re.findall(r"(?m)^(?:Then|and|At the end):  (git .*)", said):
            self.typed(line)
        self.yes("create", "T-0001")
        self.assertEqual((self.copy_of("T-0001") / "Assets" / "add on" / "a.cs").read_text(encoding="utf-8"), "x\n")


class WordTests(unittest.TestCase):
    def test_the_last_lines_of_a_commit_are_one_block(self):
        end = "Studio-Ticket: T-0001\nStudio-Role: qa\n"
        for given, made in ((["x"], "x\n\n" + end), (["x", "A-B: c"], "x\n\nA-B: c\n" + end), (["Fix: the ball"], "Fix: the ball\n\n" + end),
                            (["x\r\n\r\ny: z\r\n"], "x\n\ny: z\n" + end), (["x\n\nA: b\nmore words"], "x\n\nA: b\nmore words\n\n" + end)):
            with self.subTest(given):
                self.assertEqual(worktree.commit_text(given, "T-0001", "qa"), made)

    def test_the_marks_of_git_and_what_only_looks_like_them(self):
        for text, found in (("<<<<<<< HEAD\n", True), ("a\n>>>>>>> main", True), ("a <<<<<<< b", False), ("=======\n", False), ("<<<<<<<<\n", False)):
            self.assertEqual(bool(worktree._MARKS.search(text)), found, text)


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed, so the checks of the studio cannot run")
class RealCheckTests(Repos):
    def test_a_ticket_lands_with_the_studios_own_checks(self):
        """The template as a game, the checks as they are, and Godot when GODOT_BIN names it."""
        remove_tree(self.game)
        shutil.copytree(REPO / "templates" / "godot-game", self.game, ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))
        game = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        write(self.game, {"game.json": json.dumps(dict(game, slug="pong")), "tickets/T-0001.md": TICKET % ("T-0001", "x", "ready", "x")})
        shutil.copy(REPO / "studio.json", self.root / "studio.json")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "The template")
        os.environ.pop("GODOT_BIN")
        if self._saved.get("GODOT_BIN"):
            os.environ["GODOT_BIN"] = self._saved["GODOT_BIN"]
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        view = (copy / "Assets" / "Game" / "PongView.cs").read_text(encoding="utf-8")
        without = [] if "GODOT_BIN" in os.environ else ["--without-godot"]
        with mock.patch.object(worktree, "CHECKS", REPO / "tools" / "checks.py"):
            self.built("T-0001", {"Assets/Sim/Wrong.cs": "namespace Game.Sim { public static class Wrong { public static float Half = 0.5f; } }\n"})
            said = self.no("land", "T-0001", *without, says=("RESULT: FAIL", "not all checks pass"))
            self.assertRegex(said, r"C7 .* FAIL ")
            (copy / "Assets" / "Sim" / "Wrong.cs").unlink()
            self.rebuilt("T-0001", {"Assets/Game/PongView.cs": view.replace("BallColor = new Color(1f, 0.8f, 0.2f)", "BallColor = new Color(1f, 0.1f, 0.1f)")})
            self.yes("verify", "T-0001", role="qa")
            self.yes("land", "T-0001", *without)
        import checks  # here: no other test of this file needs it
        self.assertEqual(set(self.kept()[-1]["data"]["checks"]), set(checks.DEFAULT))
        self.assertIn("1f, 0.1f, 0.1f", (self.game / "Assets" / "Game" / "PongView.cs").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
