"""Tests for tools/new_game.py: a new game is made whole, once, and under a name of its own.

Everything but the last class runs without Godot.
"""
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from studio_case import GODOT, REPO, Base

SHELL = ["powershell", "-NoProfile", "-Command"] if os.name == "nt" else ["bash", "-c"]  # that the printed lines are for
FULL = OSError(28, "No space left on device")


class NoOtherGit(Base):
    """No repository but one that a test makes: a git hook that runs the tests sets GIT_DIR, and the folder for temporary files
    may lie in a repository."""

    def setUp(self):
        super().setUp()
        for name in [name for name in os.environ if name.startswith("GIT_")]:  # tearDown puts them back
            del os.environ[name]
        os.environ["GIT_CEILING_DIRECTORIES"] = str(self.tmp.parent)


class NewGameTests(NoOtherGit):
    def test_scaffold_without_template_warns_and_creates_skeleton(self):
        import new_game
        dest, err = self.tmp / "out", io.StringIO()
        with contextlib.redirect_stderr(err):
            target = new_game.scaffold("pong-test", "Pong Test", dest, root=self.root)
        self.assertIn("WARNING: %s is missing or empty; creating skeleton directories only.\n" % (self.root / "templates" / "godot-game"),
                      err.getvalue())
        for d in ("Assets/Sim", "Assets/Game", "Assets/Editor", "SimTests", "tickets", "bugs", "requests", "docs"):
            self.assertTrue((target / d).is_dir(), d)
        self.assertTrue((target / "tickets" / ".gdignore").is_file())
        for f in ("concept.md", "design.md", "spec.md", "kill-criteria.md"):
            self.assertTrue((target / "docs" / f).is_file(), f)
        game = json.loads((target / "game.json").read_text(encoding="utf-8"))
        self.assertEqual((game["slug"], game["title"], game["engine"]), ("pong-test", "Pong Test", "godot"))
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual(studio["projects"][0]["slug"], "pong-test")
        self.assertEqual(self.log()[-1]["type"], "project.created")

    def test_scaffold_copies_template_and_refuses_nonempty(self):
        import new_game
        tpl = self.root / "templates" / "godot-game"
        (tpl / "Assets" / "Sim").mkdir(parents=True)
        (tpl / "Assets" / "Sim" / "World.cs").write_text("// x", encoding="utf-8")
        (tpl / "game.json").write_text(json.dumps({"slug": "x", "title": "x"}), encoding="utf-8")
        made = ("SimTests/bin", "SimTests/obj", ".godot", ".studio")  # what .NET, Godot and the studio made of the template
        for d in made:
            (tpl / d).mkdir(parents=True)
            (tpl / d / "junk.dll").write_text("", encoding="utf-8")
        (tpl / "bugs" / "20261225-101112").mkdir(parents=True)  # somebody played the template and pressed F9
        for name in ("bugs/.gdignore", "bugs/20261225-101112/tape.json"):
            (tpl / name).write_text("", encoding="utf-8")
        target = new_game.scaffold("g1", "G1", self.tmp / "out2", root=self.root)
        self.assertTrue((target / "Assets" / "Sim" / "World.cs").is_file())
        self.assertEqual([d for d in made if (target / d).exists()], [])
        self.assertEqual([f.name for f in (target / "bugs").iterdir()], [".gdignore"], "a bug of the template's is none of the new game's")
        game = json.loads((target / "game.json").read_text(encoding="utf-8"))
        self.assertEqual(game["slug"], "g1")
        import game_schema
        self.assertEqual(game_schema.validate(game), [])
        with self.assertRaises(SystemExit):
            new_game.scaffold("g3", "  ", self.tmp / "out2", root=self.root)
        with self.assertRaises(SystemExit):
            new_game.scaffold("g1", "G1", self.tmp / "out2", root=self.root)
        with self.assertRaises(SystemExit):
            new_game.scaffold("Bad Slug", "x", self.tmp / "out3", root=self.root)

    def test_a_name_the_dashboard_cannot_show_is_refused_before_anything_is_made(self):
        import new_game
        import studio_events
        for slug in ("studio", "a" * 65):
            with self.subTest(slug=slug):
                with self.assertRaises(SystemExit) as stop:
                    new_game.scaffold(slug, "G", self.tmp / "out", root=self.root)
                self.assertIn("slug must", str(stop.exception))
                self.assertFalse((self.tmp / "out" / slug).exists(), "nothing may be left behind")
        self.assertEqual(self.log(), [])
        self.scaffold_quietly("a" * 64)
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual([g["slug"] for g in studio["projects"] if studio_events.SLUG_RE.match(g["slug"])], ["a" * 64])

    def test_a_name_that_no_folder_can_have_is_refused_on_every_system_before_anything_is_made(self):
        """Windows keeps names for itself, git leaves out bin and obj, and nobody sees a line break at the end."""
        import new_game
        for slug in ("con", "prn", "aux", "nul", "com0", "com9", "lpt0", "lpt9", "bin", "obj", "g1\n"):
            with self.subTest(slug=slug):
                with self.assertRaises(SystemExit) as stop:
                    new_game.scaffold(slug, "G", self.tmp / "out", root=self.root)
                self.assertIn("slug must", str(stop.exception))
        self.assertEqual((self.log(), (self.tmp / "out").exists()), ([], False), "nothing may be left behind")
        for slug in ("console", "com10", "lpt", "obj1"):
            self.scaffold_quietly(slug)

    def test_a_folder_that_cannot_be_written_is_refused_before_the_log_says_a_word(self):
        import new_game
        (self.tmp / "out").mkdir()
        for path in (self.tmp / "a file", self.tmp / "out" / "g1"):
            path.write_text("mine", encoding="utf-8")
        before = (self.root / "studio.json").read_bytes()

        def refused(dest, *why):
            with self.assertRaises(SystemExit) as stop:
                new_game.scaffold("g1", "G1", dest, root=self.root)
            for words in why:
                self.assertIn(words, str(stop.exception))
            self.assertEqual((self.log(), (self.root / "studio.json").read_bytes()), ([], before))
        refused(self.tmp / "a file", "nothing was made. The game's folder cannot be written: %s: " % ((self.tmp / "a file").resolve() / "g1"))
        refused(self.tmp / "out", "target exists and is no folder: %s" % ((self.tmp / "out").resolve() / "g1"))
        with mock.patch.object(Path, "touch", side_effect=FULL):  # there a folder can be made, and no file
            refused(self.tmp / "new" / "and deeper", "The game's folder cannot be written: ", "No space left on device")
        self.assertFalse((self.tmp / "new").exists(), "what was made to try it is taken away again")
        (self.tmp / "not mine" / "g1").mkdir(parents=True)
        with mock.patch.object(Path, "iterdir", side_effect=PermissionError(13, "Permission denied")):
            refused(self.tmp / "not mine", "nothing was made. The game's folder cannot be looked at: ", "Permission denied")
        self.assertEqual((self.tmp / "out" / "g1").read_text(encoding="utf-8"), "mine")

    def test_what_was_copied_of_a_game_that_cannot_be_made_is_taken_away_again(self):
        """Half a game would be in no list, and the same command would call its folder not empty."""
        import new_game
        tpl, target = self.root / "templates" / "godot-game", (self.tmp / "out").resolve() / "g1"
        tpl.mkdir()
        (tpl / "Game.csproj").write_text("<Project />", encoding="utf-8")
        copytree = shutil.copytree

        def in_part(src, dst, **kw):
            copytree(src, dst, **kw)
            raise shutil.Error([(str(src), str(dst / name), "[Errno 28] No space left on device") for name in ("a.cs", "b.cs", "c.cs")])

        def stopped(tool, what, how, error=SystemExit):
            with mock.patch.object(tool, what, how), self.assertRaises(error) as stop:
                self.scaffold_quietly("g1")
            self.assertEqual(json.loads((self.root / "studio.json").read_text(encoding="utf-8"))["projects"], [])
            return str(stop.exception)
        self.assertEqual(stopped(new_game.shutil, "copytree", in_part),
                         "STOP the game could not be made in %s: %s: [Errno 28] No space left on device (and 2 more files). Mend that and run "
                         "the same command again." % (target, target / "a.cs"))
        self.assertFalse(target.exists())
        for problem, error in ((FULL, SystemExit), (KeyboardInterrupt(), KeyboardInterrupt), (ValueError("a fault"), ValueError)):
            stopped(new_game.project_facts, "renderer", mock.Mock(side_effect=problem), error)
            self.assertFalse(target.exists(), error)
        with mock.patch.object(new_game.shutil, "rmtree"):  # another program has a file of it open
            self.assertIn("No space left on device. Mend that, delete that folder and run the same command again.",
                          stopped(new_game.project_facts, "renderer", mock.Mock(side_effect=FULL)))
        with self.assertRaises(SystemExit) as stop:
            self.scaffold_quietly("g1")
        self.assertIn("target exists and is not empty: %s. It is not in the list of this studio's games. A command that was stopped halfway "
                      "leaves such a folder" % target, str(stop.exception))
        shutil.rmtree(target)
        self.scaffold_quietly("g1")
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        studio["projects"].insert(0, {"slug": "old", "path": "no\0folder"})  # whatever else stands in the list
        (self.root / "studio.json").write_text(json.dumps(studio), encoding="utf-8")
        with self.assertRaises(SystemExit) as stop:
            self.scaffold_quietly("g1")
        self.assertEqual(str(stop.exception), "target exists and is not empty: %s" % target)

    def test_a_refusal_says_where_a_wrong_value_comes_from(self):
        """There is no game.json yet into which somebody could look."""
        import new_game
        path, tpl = self.root / "studio.json", self.root / "templates" / "godot-game" / "game.json"
        tpl.parent.mkdir()
        good = json.loads(path.read_text(encoding="utf-8"))
        for studio, template, title, said in (
                ({"version": 0.1}, {}, "G", "'studio_version' must be a non-empty string. It comes from version in %s and is 0.1" % path),
                ({"engine": "unity"}, {}, "G", "'engine' must be one of: godot. It comes from engine in %s and is 'unity'" % path),
                ({"godot_version": "4"}, {}, "G", ". It comes from godot_version in %s and is '4'" % path),
                ({}, {"godot_version": "4"}, "G", ". It comes from godot_version in %s and is '4'" % tpl),
                ({}, {}, " ", "'title' must be a non-empty string. It comes from --title and is ' '"),
                ({}, {}, "K\udcf6ln", ". It comes from --title and is 'K\\udcf6ln'")):  # typed in an old code page
            with self.subTest(said):
                path.write_text(json.dumps(dict(good, **studio)), encoding="utf-8")
                tpl.write_text(json.dumps(template), encoding="utf-8")
                with self.assertRaises(SystemExit) as stop:
                    new_game.scaffold("g1", title, self.tmp / "out", root=self.root)
                self.assertIn("so nothing was made: ", str(stop.exception))
                self.assertIn(said, str(stop.exception))
                self.assertEqual((self.log(), (self.tmp / "out").exists()), ([], False))

    def test_the_log_says_who_made_the_game(self):
        os.environ["STUDIO_ROLE"] = "producer"
        self.scaffold_quietly("g1")
        self.assertEqual([(e["type"], e["actor"]) for e in self.log()], [("project.created", "producer")])

    def test_a_studio_json_that_cannot_be_read_stops_it_and_stays_as_it_is(self):
        import new_game
        path = self.root / "studio.json"
        for name, raw in (("cut off", b'{"name": "S", "projects": [{"slug": "old", "title": "Old", "path": "x"}'),
                          ("not UTF-8", b'{"name": "\xff"}'), ("empty", b""), ("a list", b"[]"),
                          ("projects is no list", b'{"projects": {"slug": "old"}}'),
                          ("a project is no object", b'{"projects": ["old"]}'), ("nested too deep", b"[" * 200000),
                          ("two computers", b'{"projects": [\n<<<<<<< HEAD\n{"slug": "a"}\n=======\n{"slug": "b"}\n>>>>>>> x\n]}')):
            with self.subTest(studio_json=name):
                path.write_bytes(raw)
                with self.assertRaises(SystemExit) as stop:
                    new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)
                self.assertIn("studio.json", str(stop.exception))
                self.assertIn("nothing was made", str(stop.exception))
                self.assertEqual("keep the games of both, each in its own { }" in str(stop.exception), name == "two computers")
                self.assertEqual(path.read_bytes(), raw, "the list of the games may not be written anew")
                self.assertFalse((self.tmp / "out" / "g1").exists(), "nothing may be left behind")
                self.assertEqual(self.log(), [])

    def test_a_byte_order_mark_in_studio_json_does_not_stop_it(self):
        """Windows PowerShell 5.1 puts one in front of what it writes as utf8."""
        import new_game
        path = self.root / "studio.json"
        path.write_bytes(b'\xef\xbb\xbf{"projects": [{"slug": "old", "path": "x"}]}')
        new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)
        self.assertEqual([p["slug"] for p in json.loads(path.read_text(encoding="utf-8"))["projects"]], ["old", "g1"])

    def test_a_studio_without_studio_json_still_gets_one(self):
        import new_game
        (self.root / "studio.json").unlink()
        new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual([p["slug"] for p in studio["projects"]], ["g1"])
        self.assertEqual((studio["engine"], studio["godot_version"]), ("godot", new_game.GODOT_VERSION))

    def test_new_games_at_the_same_moment_take_turns(self):
        import new_game
        real, others, said = new_game.project_facts.renderer, [], {}

        def make(slug, folder):
            try:
                said[slug, folder] = new_game.scaffold(slug, slug.upper(), self.tmp / folder, root=self.root).name
            except SystemExit as e:
                said[slug, folder] = str(e)

        def meanwhile(target):  # g1 is copied and not listed yet, when three more are asked for
            if not others:
                others.extend(threading.Thread(target=make, args=a) for a in (("g2", "out"), ("g1", "elsewhere"), ("g1", "out")))
                for other in others:
                    other.start()
                time.sleep(0.3)
            return real(target)

        with mock.patch.object(new_game.project_facts, "renderer", meanwhile), \
                contextlib.redirect_stderr(io.StringIO()):
            made = new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)  # not through `said`: another one is asked for the same
            for other in others:
                other.join()
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual((made.name, [p["slug"] for p in studio["projects"]]), ("g1", ["g1", "g2"]))
        self.assertEqual(said["g2", "out"], "g2")
        self.assertIn("already has a game with the short name g1", said["g1", "elsewhere"])
        self.assertIn("target exists and is not empty", said["g1", "out"])
        self.assertFalse((self.tmp / "elsewhere").exists())
        self.assertEqual(studio["budgets"], {"tool_calls_per_ticket": 3})
        self.assertEqual([p.name for p in self.root.iterdir() if p.is_file()], ["studio.json"])

    def test_a_short_name_that_is_in_use_is_refused_before_anything_is_made(self):
        """The list, the page and the event log know a game by it alone: the new one took the place of the other, approvals and all."""
        import new_game
        first, path = self.scaffold_quietly("g1")[0], self.root / "studio.json"
        before, events = path.read_bytes(), self.log()
        for case in ("another folder", "and the first game was moved"):
            with self.subTest(case):
                with self.assertRaises(SystemExit) as stop:
                    new_game.scaffold("g1", "Another", self.tmp / "elsewhere", root=self.root)
                self.assertIn("already has a game with the short name g1, in %s, so nothing was made" % first, str(stop.exception))
                self.assertFalse((self.tmp / "elsewhere").exists(), "nothing may be left behind")
                self.assertEqual((path.read_bytes(), self.log()), (before, events))
            if first.exists():
                first.rename(first.with_name("moved"))
        self.scaffold_quietly("g1")  # in its own folder, which is not there any more, it is the same line of the list
        self.assertEqual([p["slug"] for p in json.loads(path.read_text(encoding="utf-8"))["projects"]], ["g1"])
        if os.name == "nt":  # and so it is when that folder leads to another one
            import _winapi
            (self.tmp / "real").mkdir()
            (self.tmp / "out" / "g1").rename(self.tmp / "out" / "g1-old")
            _winapi.CreateJunction(str(self.tmp / "real"), str(self.tmp / "out" / "g1"))
            self.scaffold_quietly("g1")
            self.assertTrue((self.tmp / "real" / "game.json").is_file())
            self.assertEqual([p["slug"] for p in json.loads(path.read_text(encoding="utf-8"))["projects"]], ["g1"])
        path.write_text('{"projects": [{"slug": "g2", "path": "games/g2"}, {"slug": "g3"}]}', encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            new_game.scaffold("g2", "G2", self.root / "games", root=self.root)  # a path in the list may begin at the studio's folder
        with self.assertRaises(SystemExit) as stop:
            new_game.scaffold("g3", "G3", self.tmp / "out", root=self.root)
        self.assertIn("short name g3, in a folder that studio.json does not name", str(stop.exception))

    def test_a_studio_json_that_cannot_be_written_keeps_every_game(self):
        import new_game
        self.scaffold_quietly("g1")
        path = self.root / "studio.json"
        before, events = path.read_bytes(), self.log()

        def stopped(slug, *why, logged=()):
            with self.assertRaises(SystemExit) as stop:
                self.scaffold_quietly(slug)
            for words in why:
                self.assertIn(words, str(stop.exception))
            self.assertEqual((path.read_bytes(), self.log()[:len(events)]), (before, events))
            self.assertEqual([(e["type"], e["project"]) for e in self.log()[len(events):]], list(logged))

        with mock.patch("os.replace", side_effect=OSError("disk full")):
            stopped("g2", "STOP the game was made in %s, but the list of this studio's games, %s, could not be changed: disk full." % (
                (self.tmp / "out" / "g2").resolve(), path), logged=[("project.created", "g2")])
        events = self.log()
        with new_game.records.locked(path), mock.patch.object(new_game.records, "LOCK_WAIT", 0.1):
            stopped("g3", "nothing was made: another command is changing studio.json")
        self.assertFalse((self.tmp / "out" / "g3").exists())
        self.assertEqual([p.name for p in self.root.iterdir() if p.is_file()], ["studio.json"])

    def test_a_game_made_again_is_begun_anew_before_its_first_file_is_there(self):
        """Stopped at any moment, the new game must not stand there with what was approved for the old one."""
        import new_game
        import studio_events
        target = self.scaffold_quietly("g1")[0]
        new_game.fc.emit("gate.decided", "yes", project="g1", actor="human", data={"gate": "concept", "decision": "approve"})
        shutil.rmtree(target)

        def stage():
            return studio_events.state(self.log())["projects"]["g1"]["gates"]["concept"]
        for broken in ("the template's game.json", "the title", "copies of tickets"):  # refused before anything is made, so nothing is begun anew
            kept, tpl = target.parent / ".worktrees" / "g1-T-0007", self.root / "templates" / "godot-game"
            if broken == "the template's game.json":
                tpl.mkdir(parents=True)
                (tpl / "game.json").write_text("[]", encoding="utf-8")
            elif broken == "copies of tickets":
                kept.mkdir(parents=True)
            with self.subTest(broken), self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                new_game.scaffold("g1", " " if broken == "the title" else "G1", self.tmp / "out", root=self.root)
            self.assertFalse(target.exists(), broken)
            self.assertEqual(stage(), "approved", broken)
            if broken == "the template's game.json":
                shutil.rmtree(tpl)
        self.assertIn("builders' copies of tickets of an older game with this short name: %s." % kept, str(stop.exception))
        self.assertTrue(str(stop.exception).endswith("when nobody needs that work any more, move those folders away or delete them."))
        for other in ("g1-T-0007-old", "g1-x-T-0007", "g1-T-x"):  # none of these is one
            (kept.parent / other).mkdir()
        kept.rmdir()

        def stop_here(*a, **kw):
            self.assertEqual((stage(), target.exists()), ("none", False))
            raise KeyboardInterrupt
        tpl.mkdir()
        (tpl / "README.md").write_text("# __TITLE__", encoding="utf-8")
        with mock.patch.object(new_game.shutil, "copytree", stop_here), self.assertRaises(KeyboardInterrupt):
            self.scaffold_quietly("g1")
        self.scaffold_quietly("g1")
        self.assertEqual(stage(), "none")

    def test_nothing_is_made_when_the_log_cannot_be_written(self):
        """The page would show the new game with what the log says of an older one with this name."""
        import new_game
        with mock.patch.object(new_game.fc, "_append_line", side_effect=OSError("held")), self.assertRaises(SystemExit) as stop:
            self.scaffold_quietly("g1")
        self.assertIn("the event log, %s, could not be written, so nothing was made" % new_game.fc.events_path(), str(stop.exception))
        self.assertIn("could not be written: held)", str(stop.exception))
        self.assertFalse((self.tmp / "out").exists())
        self.assertFalse((self.root / "studio.json").exists() and json.loads((self.root / "studio.json").read_text(encoding="utf-8"))["projects"])

    def test_a_name_that_the_log_knows_is_said(self):
        import new_game
        target, said = self.scaffold_quietly("g1")
        self.assertNotIn("the event log", said)
        shutil.rmtree(target)
        self.assertNotIn("the event log", self.scaffold_quietly("g1")[1])  # the first one had no history that could be lost
        shutil.rmtree(target)
        new_game.fc.emit("gate.requested", "please", project="g1", data={"gate": "concept"})
        target, said = self.scaffold_quietly("g1")
        self.assertIn("WARNING: the event log already tells of a game with the short name g1. Nothing of that counts any more", said)
        self.assertIn("also not if that game's folder is put back", said)

    def test_a_name_the_window_cannot_show_does_not_stop_the_tools(self):
        """An agent reads them through a pipe, and Windows gives a pipe one of its old code pages."""
        out, demo = self.tmp / "\u65e5", self.tmp / "\u65e5 demo"
        for tool, words, said in (("new_game.py", ("g1", "--title", "Up \u2192 down", "--dest", out), out / "g1"),
                                  ("ticket.py", ("new", "--project-dir", out / "g1", "--title", "Left \u2192 right"), "T-0001"),
                                  ("ticket.py", ("list", "--project-dir", out / "g1"), "Left \u2192 right"),
                                  ("demo_studio.py", ("--empty", "--out", demo), demo)):
            with self.subTest(tool):
                ran = subprocess.run([sys.executable, str(REPO / "tools" / tool), *map(str, words)], capture_output=True,
                                     env=dict(os.environ, PYTHONIOENCODING="cp1252"))
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertIn(str(said), ran.stdout.decode("utf-8"))

    def scaffold_quietly(self, slug, **kw):
        """scaffold() with its stderr kept: returns (target, what it warned)."""
        import new_game
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            target = new_game.scaffold(slug, slug.upper(), self.tmp / "out", root=self.root, **kw)
        return target, err.getvalue()

    def studio_map(self, text=None):
        """Put a studio map in the temp studio: the real one, or this text. Returns its path."""
        (self.root / "catalog").mkdir(exist_ok=True)
        dest = self.root / "catalog" / "game-map.json"
        if text is None:
            shutil.copyfile(REPO / "catalog" / "game-map.json", dest)
        else:
            dest.write_text(text, encoding="utf-8")
        return dest

    def test_scaffold_writes_the_game_map_with_every_part_decide_later(self):
        studio = json.loads(self.studio_map().read_text(encoding="utf-8"))
        target, err = self.scaffold_quietly("g1")
        self.assertNotIn("game-map.json", err)
        text = (target / "game-map.json").read_text(encoding="utf-8")
        own = json.loads(text)
        self.assertEqual(own["map_version"], studio["version"])
        self.assertEqual(list(own["parts"]), [p["id"] for p in studio["parts"]])
        self.assertEqual(set(json.dumps(e, sort_keys=True) for e in own["parts"].values()),
                         {json.dumps({"needed": "later", "reason": "", "done": None}, sort_keys=True)})
        self.assertTrue(text.endswith("}\n"))
        self.assertNotIn("\r", text)
        import map_schema
        self.assertEqual(map_schema.read_game_map(target, studio), (own, []))

    def test_map_created_comes_just_after_project_created(self):
        studio = json.loads(self.studio_map().read_text(encoding="utf-8"))
        self.scaffold_quietly("g1")
        events = self.log()
        self.assertEqual([e["type"] for e in events[-2:]], ["project.created", "map.created"])
        count = len(studio["parts"])
        self.assertEqual((events[-1]["project"], events[-1]["actor"], events[-1]["summary"], events[-1]["data"]),
                         ("g1", "human", "game map created for g1 (%d parts, version %s)" % (count, studio["version"]),
                          {"map_version": studio["version"], "parts": count}))

    def test_no_studio_map_still_scaffolds_and_warns(self):
        target, err = self.scaffold_quietly("g1")
        self.assertIn("WARNING: %s cannot be used, so no game-map.json was written: " % (
            self.root / "catalog" / "game-map.json"), err)
        self.assertFalse((target / "game-map.json").exists())
        self.assertTrue((target / "game.json").is_file())
        self.assertEqual([e["type"] for e in self.log()], ["project.created"])

    def test_a_studio_map_that_is_not_valid_still_scaffolds_and_warns(self):
        for n, text in enumerate(("{not json", "[]", "{}")):
            with self.subTest(text=text):
                self.studio_map(text)
                target, err = self.scaffold_quietly("bad%d" % n)
                self.assertIn("so no game-map.json was written: ", err)
                self.assertFalse((target / "game-map.json").exists())
                self.assertEqual(self.log()[-1]["type"], "project.created")
        self.assertEqual([e for e in self.log() if e["type"] == "map.created"], [])

    def test_a_game_map_the_template_carried_is_never_kept(self):
        tpl = self.root / "templates" / "godot-game"
        tpl.mkdir(parents=True)
        (tpl / "game.json").write_text(json.dumps({"slug": "x", "title": "x"}), encoding="utf-8")
        stale = {"map_version": 0, "parts": {"old": {"needed": "yes", "reason": "", "done": None}}}
        (tpl / "game-map.json").write_text(json.dumps(stale), encoding="utf-8")
        target, _ = self.scaffold_quietly("g1")
        self.assertFalse((target / "game-map.json").exists())
        studio = json.loads(self.studio_map().read_text(encoding="utf-8"))
        target, _ = self.scaffold_quietly("g2")
        self.assertEqual(list(json.loads((target / "game-map.json").read_text(encoding="utf-8"))["parts"]),
                         [p["id"] for p in studio["parts"]])

    def template_with(self, name, folder=False, read_only=False):
        """A template that carries `name` at its top: a file, or a folder with a file in it."""
        tpl = self.root / "templates" / "godot-game"
        tpl.mkdir(parents=True, exist_ok=True)
        (tpl / "game.json").write_text(json.dumps({"slug": "x", "title": "x"}), encoding="utf-8")
        carried = tpl / name
        if folder:
            carried.mkdir()
            (carried / "inside.txt").write_text("x", encoding="utf-8")
        else:
            stale = {"map_version": 0, "parts": {"old": {"needed": "yes", "reason": "", "done": None}}}
            carried.write_text(json.dumps(stale), encoding="utf-8")
        if read_only:
            carried.chmod(0o444)
            self.addCleanup(self.make_writable, carried, self.tmp / "out")
        return carried

    @staticmethod
    def make_writable(*places):
        """So tearDown can delete what a test made read-only, and its copies."""
        for place in places:
            for path in [place] + (sorted(place.rglob("*")) if place.is_dir() else []):
                try:
                    path.chmod(0o777 if path.is_dir() else 0o666)
                except OSError:
                    pass

    def test_a_read_only_game_map_in_the_template_is_not_kept_and_the_game_is_made(self):
        self.template_with("game-map.json", read_only=True)
        target, err = self.scaffold_quietly("g1")
        self.assertIn("so no game-map.json was written: ", err)
        self.assertFalse((target / "game-map.json").exists())
        self.assertEqual([e["type"] for e in self.log()], ["project.created"])
        self.assertEqual(json.loads((self.root / "studio.json").read_text(encoding="utf-8"))["projects"][0]["slug"],
                         "g1")
        studio = json.loads(self.studio_map().read_text(encoding="utf-8"))
        target, err = self.scaffold_quietly("g2")
        self.assertNotIn("game-map.json", err)
        self.assertEqual(list(json.loads((target / "game-map.json").read_text(encoding="utf-8"))["parts"]),
                         [p["id"] for p in studio["parts"]])
        self.assertEqual([e["type"] for e in self.log()[-2:]], ["project.created", "map.created"])

    def test_a_folder_named_game_map_json_in_the_template_is_not_kept(self):
        self.template_with("game-map.json", folder=True)
        target, _ = self.scaffold_quietly("g1")
        self.assertFalse((target / "game-map.json").exists())
        self.assertEqual(self.log()[-1]["type"], "project.created")
        self.studio_map()
        target, err = self.scaffold_quietly("g2")
        self.assertNotIn("game-map.json", err)
        self.assertTrue((target / "game-map.json").is_file())
        self.assertEqual([e["type"] for e in self.log()[-2:]], ["project.created", "map.created"])

    def test_a_folder_named_like_the_temp_file_in_the_template_does_not_stop_the_game_map(self):
        self.template_with("game-map.json.tmp", folder=True)
        self.studio_map()
        target, err = self.scaffold_quietly("g1")
        self.assertNotIn("game-map.json", err)
        self.assertTrue((target / "game-map.json").is_file())
        self.assertFalse((target / "game-map.json.tmp").exists())
        self.assertEqual([e["type"] for e in self.log()[-2:]], ["project.created", "map.created"])

    def test_a_lock_file_or_a_temp_file_of_the_game_map_in_the_template_is_not_copied(self):
        tpl = self.template_with("game-map.json").parent
        for name in ("game-map.json.lock", "game-map.json.1234.tmp", "game-map.json.tmp", "Game-Map.json.LOCK2.tmp"):
            (tpl / name).write_text("{half", encoding="utf-8")
        (tpl / "game-map.json.md").write_text("kept", encoding="utf-8")  # neither a temp nor a lock file
        self.studio_map()
        target, err = self.scaffold_quietly("g1")
        self.assertNotIn("game-map.json", err)
        self.assertEqual(sorted(p.name for p in target.iterdir() if p.name.lower().startswith("game-map")),
                         ["game-map.json", "game-map.json.md"])
        self.assertNotIn("old", json.loads((target / "game-map.json").read_text(encoding="utf-8"))["parts"])

    def test_a_file_named_game_map_json_deeper_in_the_template_is_copied(self):
        tpl = self.template_with("README.md").parent
        (tpl / "Assets").mkdir()
        (tpl / "Assets" / "game-map.json").write_text("{}", encoding="utf-8")
        target, _ = self.scaffold_quietly("g1")
        self.assertEqual((target / "Assets" / "game-map.json").read_text(encoding="utf-8"), "{}")

    def test_a_game_map_that_cannot_be_written_warns_and_the_game_is_still_made(self):
        import map_schema
        self.studio_map()

        def refuse(game_dir, game_file):
            raise OSError("disk says no")
        saved = map_schema.write_game_map
        map_schema.write_game_map = refuse
        try:
            target, err = self.scaffold_quietly("g1")
        finally:
            map_schema.write_game_map = saved
        self.assertIn("WARNING: game-map.json could not be written in %s: disk says no\n" % target, err)
        self.assertFalse((target / "game-map.json").exists())
        self.assertTrue((target / "tickets" / ".gdignore").is_file())
        self.assertEqual([e["type"] for e in self.log()], ["project.created"])

    def test_the_warning_names_at_most_three_problems_of_the_studio_map(self):
        import map_schema
        text = json.dumps({"version": 1, "words": {}, "stages": [], "parts": [1, 2, 3, 4, 5]})
        self.studio_map(text)
        self.assertGreater(len(map_schema.read_map(self.root / "catalog")[1]), 3)
        target, err = self.scaffold_quietly("many")
        self.assertEqual(err.count("catalog/game-map.json: "), 3)
        self.assertFalse((target / "game-map.json").exists())

    def test_main_names_map_only_when_the_game_has_one(self):
        import new_game
        for slug, with_map in (("g1", False), ("g2", True)):
            if with_map:
                self.studio_map()
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(new_game.main([slug, "--title", "G", "--dest", str(self.tmp / "out")]), 0)
            self.assertEqual("  /map shows the parts a small game needs and suggests the next one.\n" in out.getvalue(),
                             with_map)


class CommandBase(NoOtherGit):
    """The command as an agent or the person runs it, in a studio that has a template."""

    def setUp(self):
        super().setUp()
        os.environ["GODOT_BIN"] = "none"  # tearDown puts it back
        self.template = self.root / "templates" / "godot-game"
        self.template.mkdir()
        self.put("game.json", json.dumps({"slug": "x", "title": "x", "godot_version": "4.8.0"}))
        self.put("Game.csproj", "<Project />")

    def put(self, name, text):
        """Put a file into the template."""
        path = self.template / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def command(self, *argv):
        """Run new_game.py, which must succeed. Returns what it printed."""
        import new_game
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(new_game.main(list(argv)), 0)
        return out.getvalue()

    def projects(self):
        return json.loads((self.root / "studio.json").read_text(encoding="utf-8"))["projects"]


class PlaceTests(CommandBase):
    def test_a_game_lies_in_the_studio_and_is_listed_as_seen_from_there(self):
        """A whole path is right on one computer only, and git keeps both the list and the log."""
        said = self.command("g1", "--title", "G1")
        target = (self.root / "games" / "g1").resolve()
        self.assertTrue((target / "game.json").is_file())
        self.assertEqual(self.projects(), [{"slug": "g1", "title": "G1", "path": "games/g1"}])
        self.assertEqual(self.log()[0]["data"], {"title": "G1", "path": "games/g1"})
        self.assertIn("Created %s\n" % target, said)
        self.assertIn("  python tools/checks.py games/g1\n", said)
        with self.assertRaises(SystemExit) as stop:  # and that is the folder in which the list has it
            self.command("g1", "--title", "Another", "--dest", str(self.tmp / "out"))
        self.assertIn("already has a game with the short name g1, in games/g1, so nothing was made", str(stop.exception))

    def test_a_folder_in_the_studio_is_named_from_there_and_any_other_one_whole(self):
        elsewhere, beside = self.tmp / "out", self.root.with_name(self.root.name + " two")  # its name only begins like the studio's
        for slug, dest, path in (("g1", "games", "games/g1"), ("g2", self.root / "games", "games/g2"), ("g3", "", "games/g3"),
                                 ("g4", self.root / "more" / "of them", "more/of them/g4"),
                                 ("g5", elsewhere, str(elsewhere.resolve() / "g5")), ("g6", beside, str(beside.resolve() / "g6"))):
            with self.subTest(dest=str(dest)), contextlib.chdir(self.root):
                self.command(slug, "--title", "G", "--dest", str(dest))
                self.assertEqual(self.projects()[-1], {"slug": slug, "title": "G", "path": path})
                self.assertEqual(self.log()[-1]["data"]["path"], path)
                self.assertTrue((self.root / path / "game.json").is_file())  # as every reader of the list finds it

    def test_a_tilde_stands_for_the_folder_of_the_person(self):
        """A shell puts that in itself, but not between quotes, and /new-game puts quotes around the folder."""
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.tmp / "home")
        with contextlib.chdir(self.root):
            self.command("g1", "--title", "G1", "--dest", "~/Games")
        self.assertTrue((self.tmp / "home" / "Games" / "g1" / "game.json").is_file())
        self.assertFalse((self.root / "~").exists())

    def test_an_empty_folder_in_its_place_is_filled(self):
        (self.root / "games" / "g1").mkdir(parents=True)
        self.command("g1", "--title", "G1")
        self.assertTrue((self.root / "games" / "g1" / "Game.csproj").is_file())

    def test_without_git_the_game_is_made_all_the_same(self):
        import new_game
        with mock.patch.object(new_game.shutil, "which", return_value=None):
            said = self.command("g1", "--title", "G1")
        self.assertIn("not saved in git yet. git was not found on this computer, so install it first. These two lines do it, ", said)
        self.assertEqual([p["slug"] for p in self.projects()], ["g1"])

    def test_a_game_made_again_in_its_place_is_the_same_line_of_the_list(self):
        for _ in range(2):
            self.command("g1", "--title", "G1")
            shutil.rmtree(self.root / "games" / "g1")
        self.assertEqual([p["path"] for p in self.projects()], ["games/g1"])


@unittest.skipIf(shutil.which("git") is None, "git not found")
class GitTests(CommandBase):
    """The lines about git, run as they are printed, in a studio that is a repository and keeps its log in log/."""

    def setUp(self):
        super().setUp()
        os.environ.pop("STUDIO_EVENTS")
        (self.tmp / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@example.invalid\n", encoding="utf-8")
        os.environ["GIT_CONFIG_GLOBAL"] = str(self.tmp / "gitconfig")
        shutil.copyfile(REPO / ".gitignore", self.root / ".gitignore")
        for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "The studio")):
            self.git(*args)

    def git(self, *args, at=None):
        p = subprocess.run(["git", "-C", str(at or self.root)] + list(args), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, "git %s: %s" % (" ".join(args), p.stderr))
        return p.stdout

    def follow(self, said, shell=None):
        """Run each line about git that is printed above "Next:", in the studio's folder. Returns the lines."""
        lines = re.findall(r"(?m)^  (git .*)$", said.partition("\nNext:\n")[0])
        for command in lines if shell else "; ".join(lines).split("; "):  # as PowerShell and bash both take it apart
            p = subprocess.run(shell + [command] if shell else shlex.split(command), cwd=str(self.root), capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(p.returncode, 0, "%s: %s%s" % (command, p.stdout, p.stderr))
        return lines

    def refused(self, *argv):
        """Run new_game.py, which must refuse and leave nothing behind. Returns what it said."""
        before = self.git("status", "--porcelain", "--ignored", "--untracked-files=all")
        with self.assertRaises(SystemExit) as stop:
            self.command(*argv)
        self.assertIn("nothing was made", str(stop.exception))
        self.assertEqual(self.git("status", "--porcelain", "--ignored", "--untracked-files=all"), before)
        return str(stop.exception)

    def test_two_lines_save_a_game_in_the_studio_and_leave_nothing_out(self):
        import new_game
        said = self.command("g1", "--title", 'It\'s "G1", $HOME and `x`')
        self.assertIn("These two lines do it, in the studio's folder, %s:\n" % new_game.fc.studio_root(), said)
        self.assertNotEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.follow(said), ["git add games/g1 studio.json log", 'git commit -m "New game: g1"'])
        self.assertEqual(self.git("status", "--porcelain", "--ignored"), "!! .studio/\n")  # the second copy of the log
        saved = self.git("show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertEqual([n for n in saved if not n.startswith("games/g1/")], ["log/events.jsonl", "studio.json"])
        self.assertEqual({n.split("/")[2] for n in saved if n.endswith("/.gdignore")},
                         {"bugs", "docs", "experiments", "requests", "SimTests", "tests", "tickets"}, "git keeps no empty folder")
        self.assertFalse((self.root / "games" / "g1" / ".git").exists(), "it belongs to the studio's repository")

    def test_the_lines_fit_a_folder_with_a_blank_and_a_log_that_is_elsewhere(self):
        self.assertEqual(self.follow(self.command("g1", "--title", "G1", "--dest", str(self.root / "of mine")))[0],
                         'git add "of mine/g1" studio.json log')
        os.environ["STUDIO_EVENTS"] = str(self.events)
        self.assertEqual(self.follow(self.command("g2", "--title", "G2"))[0], "git add games/g2 studio.json")

    def test_one_line_more_gives_a_game_elsewhere_a_repository_of_its_own(self):
        target = (self.tmp / "out of here").resolve() / "g1"
        lines = self.follow(self.command("g1", "--title", "G1", "--dest", str(target.parent)))
        self.assertEqual((lines[1:], (target / ".git").exists()), (["git add studio.json log", 'git commit -m "New game: g1"'], True))
        self.assertIn("game.json\n", self.git("ls-files", at=target))
        self.assertEqual((self.git("status", "--porcelain", at=target), self.git("status", "--porcelain")), ("", ""))

    def test_the_lines_of_two_games_that_are_made_at_once_save_both(self):
        """What the studio wrote down about the second is saved with the first then, and git has nothing left to commit."""
        first, second = self.command("g1", "--title", "G1"), self.command("g2", "--title", "G2", "--dest", str(self.tmp / "out"))
        self.follow(first)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("These two save what the studio wrote down about it, in the studio's folder, %s. (When git says that there is nothing to "
                      "commit, it is saved already.)\n" % self.root, second)

    def test_the_branches_of_an_older_games_tickets_are_not_taken_up_by_the_new_one(self):
        """In a repository of its own they went with the game. In the studio's they stay, and its first ticket is T-0001 again."""
        for other in ("ticket/g1-x-T-0001", "ticket/g10-T-0001", "ticket/T-0001", "ticket/g1-T-0001-old", "g1-T-0001"):
            self.git("branch", other)
        self.command("g1", "--title", "G1")
        shutil.rmtree(self.root / "games" / "g1")
        before = (self.root / "studio.json").read_bytes(), (self.root / "log" / "events.jsonl").read_bytes()
        for n in range(1, 6):
            self.git("branch", "ticket/g1-T-000%d" % n)
        with self.assertRaises(SystemExit) as stop:
            self.command("g1", "--title", "G1")
        self.assertIn("nothing was made. These branches hold the work on tickets of an older game with this short name: "
                      "ticket/g1-T-0001, ticket/g1-T-0002, ticket/g1-T-0003 and 2 more. ", str(stop.exception))
        self.assertFalse((self.root / "games" / "g1").exists())
        self.assertEqual(((self.root / "studio.json").read_bytes(), (self.root / "log" / "events.jsonl").read_bytes()), before)
        self.command("g2", "--title", "G2")
        self.git("tag", "ticket/g1-T-0001")  # git's short form of the branch is heads/ticket/g1-T-0001 then
        self.git("init", "-q", str(self.tmp / "theirs"))
        os.environ["GIT_DIR"] = str(self.tmp / "theirs" / ".git")  # as in a git hook of another repository
        with self.assertRaises(SystemExit) as stop:
            self.command("g1", "--title", "G1")
        self.assertIn("short name: ticket/g1-T-0001, ticket/g1-T-0002, ticket/g1-T-0003 and 2 more. ", str(stop.exception))
        del os.environ["GIT_DIR"]
        (self.root / "studio.json").write_text("{}", encoding="utf-8")
        self.command("g1", "--title", "G1", "--dest", str(self.tmp / "out"))  # there its tickets get branches of another repository

    def test_the_lines_about_an_older_games_copies_and_branches_do_what_they_say(self):
        """git deletes no branch of a copy that it knows of, also when that copy was moved away."""
        self.follow(self.command("g1", "--title", "G1"))
        copies = (self.root / "games").resolve() / ".worktrees"
        for name in ("g1-T-0001", "g1-T-0002"):
            self.git("worktree", "add", "-q", "-b", "ticket/" + name, str(copies / name))
        shutil.rmtree(self.root / "games" / "g1")
        said = self.refused("g1", "--title", "G1")
        self.assertIn("builders' copies of tickets of an older game with this short name: %s, %s. These branches hold the work on tickets of an "
                      "older game with this short name: ticket/g1-T-0001, ticket/g1-T-0002. " % (copies / "g1-T-0001", copies / "g1-T-0002"), said)
        self.assertIn("move those folders away or delete them, and then run these lines in the studio's folder, ", said)
        for folder in list(copies.iterdir()):
            folder.rename(self.tmp / folder.name)
        self.assertEqual(self.follow(said), ["git worktree prune", "git branch -D ticket/g1-T-0001 ticket/g1-T-0002"])
        self.command("g1", "--title", "G1")

    def test_the_branches_of_an_older_games_tickets_on_github(self):
        """tools/carry.py would bring them here again, for the tickets of the new game."""
        hub = self.tmp / "hub"
        self.git("init", "-q", "--bare", str(hub))
        self.git("remote", "add", "origin", hub.as_uri())
        self.git("push", "-q", "origin", "HEAD:refs/heads/ticket/g1-T-0001", "HEAD:refs/heads/ticket/g2-T-0001")
        self.git("fetch", "-q", "origin")
        self.assertEqual(self.follow(self.refused("g1", "--title", "G1")), ["git push origin --delete ticket/g1-T-0001"])
        self.command("g1", "--title", "G1")

    def test_a_folder_that_git_leaves_out_is_refused(self):
        """git would call everything saved, and nothing of the game would be."""
        import new_game
        (self.root / ".git" / "info").mkdir(exist_ok=True)
        (self.root / ".git" / "info" / "exclude").write_text("/games/secret*/\n", encoding="utf-8")
        for words, folder, rule in ((("g1", "--dest", str(self.root / ".studio" / "y")), ".studio/y/g1", r"\.gitignore:\d+:\.studio/"),
                                    (("secret1",), "games/secret1", r"\.git/info/exclude:1:/games/secret\*/")):
            with self.subTest(folder):
                self.assertRegex(self.refused(*words, "--title", "G"),
                                 r"git leaves out %s, so the game would never be saved\. The line that says so: %s\. " % (re.escape(folder), rule))
        # A whole studio in such a folder, as the dashboard shows one, is in no repository. The one around it has its own branches.
        self.git("branch", "ticket/g1-T-0001")
        demo = self.root / ".studio" / "demo"
        demo.mkdir(parents=True)
        shutil.copyfile(self.root / "studio.json", demo / "studio.json")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue((new_game.scaffold("g1", "G1", root=demo) / "game.json").is_file())

    def test_a_git_that_does_not_answer_is_no_yes(self):
        """It refuses for example in a folder that belongs to another user. Then nobody knows what branches there are."""
        import new_game
        with open(self.root / ".git" / "config", "a", encoding="utf-8") as fh:
            fh.write("[broken\n")
        with self.assertRaises(SystemExit) as stop:
            self.command("g1", "--title", "G1")
        self.assertRegex(str(stop.exception), r"nothing was made\. git does not answer for the studio's folder, .* git says: fatal: .*config")
        self.assertEqual([p.name for p in self.root.iterdir() if p.name in ("games", "log")], [])
        self.command("g1", "--title", "G1", "--dest", str(self.tmp / "out"))  # there nobody needs its answer
        with mock.patch.object(new_game.subprocess, "run", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaises(SystemExit) as stop:
                self.command("g2", "--title", "G2")
        self.assertIn("git says: [Errno 13] Permission denied", str(stop.exception))

    def test_in_a_studio_that_is_no_repository_the_lines_make_it_one(self):
        """So it is when it was unpacked from a ZIP file."""
        (self.root / ".git").rename(self.tmp / "away")
        said = self.command("g1", "--title", "G1")
        self.assertIn("The studio's folder, %s, is in no git repository, so nothing in there can be saved, " % self.root, said)
        self.assertEqual(self.follow(said), ["git init", "git add -A", 'git commit -m "New game: g1"'])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("games/g1/game.json\n", self.git("ls-files"))

    def test_every_line_from_the_first_to_the_last_leaves_everything_saved(self):
        """Also when Godot could not write the title at first: the lines above saved the template's."""
        self.put("project.godot", 'config/name="Godot Game Template"\n')
        self.git("add", "templates")
        elsewhere = (self.tmp / "out of here").resolve()
        for slug, words, at, name in (("g1", (), self.root, "games/g1/project.godot"),
                                      ("g2", ("--dest", str(elsewhere)), elsewhere / "g2", "project.godot")):
            with self.subTest(slug):
                now, _, later = self.command(slug, "--title", "The Title", *words).partition("\nSTILL TO DO")
                self.follow(now)
                self.assertTrue(later.splitlines()[1].startswith("  python tools/godot_run.py setup "), later)
                (at / name).write_bytes(b'config/name="The Title"\n')  # what that line does
                self.assertEqual(len(self.follow(later)), 2)
                self.assertEqual((self.git("status", "--porcelain"), self.git("status", "--porcelain", at=at)), ("", ""))
                self.assertEqual(self.git("show", "HEAD:" + name, at=at), 'config/name="The Title"\n')

    @unittest.skipUnless(shutil.which(SHELL[0]), "%s not found" % SHELL[0])
    def test_the_lines_fit_a_folder_whatever_its_name_is(self):
        """Between double quotes a shell puts something else for $HOME and for what stands between backquotes."""
        import new_game
        for n, name in enumerate(("Oma's games", "a $HOME b", "a `x` b", "Oma's $HOME", "-x") + (() if os.name == "nt" else (":x",))):
            with self.subTest(name):
                slug = "g%d" % n
                self.follow(self.command(slug, "--title", "G", "--dest", str(self.tmp / name)), SHELL)
                self.assertIn("game.json\n", self.git("ls-files", at=self.tmp / name / slug))
                self.follow(self.command("in-" + slug, "--title", "G", "--dest", str(self.root / name)), SHELL)
                self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(new_game.fc._quoted("wow!g"), "'wow!g'")  # a bash that a person types into looks for an older command there
        with mock.patch.object(new_game.os, "name", "nt"):
            self.assertEqual(new_game.fc._quoted("C:\\Oma's $HOME"), "'C:\\Oma''s $HOME'")

    def test_a_ticket_of_a_game_elsewhere_is_not_full_of_changes_on_windows(self):
        """Git for Windows gives text files the line ends of Windows when the repository does not say otherwise. Godot writes plain ones."""
        with open(self.tmp / "gitconfig", "a", encoding="utf-8") as fh:
            fh.write("[core]\n\tautocrlf = true\n")
        self.put("project.godot", "config_version=5\n")
        self.follow(self.command("g1", "--title", "G1", "--dest", str(self.tmp / "out")))
        copy = self.tmp / "copy"
        self.git("worktree", "add", "-q", str(copy), at=self.tmp / "out" / "g1")
        self.assertEqual((copy / "project.godot").read_bytes(), b"config_version=5\n")

    def test_a_git_hook_that_runs_these_tests_keeps_its_repository(self):
        """It sets GIT_DIR, and these tests once committed into that repository."""
        self.git("init", "-q", str(self.tmp / "theirs"))
        one = "test_a_new_game.GitTests.test_two_lines_save_a_game_in_the_studio_and_leave_nothing_out"
        ran = subprocess.run([sys.executable, "-m", "unittest", one], cwd=str(REPO / "tests"), capture_output=True, text=True,
                             env=dict(os.environ, GIT_DIR=str(self.tmp / "theirs" / ".git")), encoding="utf-8", errors="replace")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.git("rev-list", "--all", "--count", at=self.tmp / "theirs"), "0\n")


class TitleTests(CommandBase):
    """The title of the window stands in project.godot, and only Godot writes that file (C24)."""

    def test_godot_writes_it_once_the_game_is_there_and_listed(self):
        import new_game
        asked = []

        def setup(target):
            asked.append(target)
            self.assertEqual(json.loads((target / "game.json").read_text(encoding="utf-8"))["title"], "The \"G\"")
            self.assertEqual([p["slug"] for p in self.projects()], ["g1"])
            with new_game.records.locked(self.root / "studio.json", 0):  # nobody else has to wait for Godot
                return ["project.godot"]
        os.environ["GODOT_BIN"] = "a godot"
        with mock.patch.object(new_game.godot_run, "setup", setup):
            said = self.command("g1", "--title", "The \"G\"")
        self.assertEqual(asked, [(self.root / "games" / "g1").resolve()])
        self.assertIn('Godot is writing the title "The "G"" into project.godot.', said)
        self.assertNotIn("STILL TO DO", said)

    def test_without_godot_the_game_is_made_and_the_last_lines_say_what_is_still_to_do(self):
        said = self.command("g1", "--title", "G1")
        self.assertNotIn("Godot is writing", said)
        still, *lines = said.splitlines()[-4:]
        self.assertTrue(still.startswith('STILL TO DO: Godot has not written the title "G1" into project.godot, '), still)
        self.assertRegex(still, "and check C7 fails until it has. The reason: there is no Godot on this computer yet"
                                ".*`python tools/setup_computer.py`")
        self.assertEqual(lines, ["  python tools/godot_run.py setup games/g1", "  git add games/g1", '  git commit -m "The title of g1"'])
        said = self.command("g2", "--title", "G2", "--dest", str(self.tmp / "out of here"))
        there = '"%s"' % ((self.tmp / "out of here").resolve() / "g2").as_posix()
        self.assertEqual(said.splitlines()[-3:], ["  python tools/godot_run.py setup " + there, "  git -C %s add -A" % there,
                                                  '  git -C %s commit -m "The title of g2"' % there])

    def test_whatever_goes_wrong_in_godot_the_game_is_made(self):
        import new_game
        os.environ["GODOT_BIN"] = "a godot"
        for n, (problem, why) in enumerate((
                (new_game.godot_run.Problem("the game does not build: x"), "The reason: the game does not build: x. "),
                (PermissionError(13, "not a program"), "PermissionError: [Errno 13] not a program"),
                (KeyError("tests"), "KeyError: 'tests'"), (KeyboardInterrupt(), "The reason: it was stopped. "))):
            with self.subTest(why), mock.patch.object(new_game.godot_run, "setup", side_effect=problem):
                try:
                    still, line = self.command("g%d" % n, "--title", "G").splitlines()[-4:-2]
                except KeyboardInterrupt:  # it would end the whole run of tests
                    self.fail("Ctrl+C while Godot was at work took the last lines away")
                self.assertTrue(still.startswith("STILL TO DO"), still)
                self.assertIn(why, still)
                self.assertEqual(line, "  python tools/godot_run.py setup games/g%d" % n)
        self.assertEqual([p["slug"] for p in self.projects()], ["g0", "g1", "g2", "g3"])


class FilesTests(CommandBase):
    def test_godot_is_kept_out_of_every_folder_that_is_not_the_game(self):
        """It would import the pictures in them, and write a file beside each."""
        self.put("tests/.gdignore", "")
        self.put("docs/picture.png", "")
        self.command("g1", "--title", "G1")
        game = self.root / "games" / "g1"
        for folder in ("bugs", "docs", "experiments", "requests", "SimTests", "tests", "tickets"):
            self.assertEqual((game / folder / ".gdignore").read_bytes(), b"", folder)
        self.assertEqual([p.name for p in game.rglob(".gitkeep")] + [p.name for p in (game / "Assets").rglob(".gdignore")], [])

    def test_the_version_of_godot_is_the_one_the_template_is_made_for(self):
        import new_game
        own = json.loads((REPO / "studio.json").read_text(encoding="utf-8"))["godot_version"]
        self.assertEqual(new_game.GODOT_VERSION, own, "the studio has moved to another Godot; this one has to move with it")
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        for slug, template, listed, version in (("g1", {"godot_version": "4.9.1"}, {"godot_version": "4.8.0"}, "4.9.1"),
                                                ("g2", {}, {"godot_version": "4.7.2"}, "4.7.2"), ("g3", {}, {}, own)):
            with self.subTest(slug):
                self.put("game.json", json.dumps(template))
                studio.pop("godot_version", None)
                (self.root / "studio.json").write_text(json.dumps(dict(studio, **listed)), encoding="utf-8")
                self.command(slug, "--title", "G")
                game = json.loads((self.root / "games" / slug / "game.json").read_text(encoding="utf-8"))
                self.assertEqual((game["engine"], game["godot_version"]), ("godot", version))

    def test_the_renderer_is_read_from_the_project_and_not_taken_over_from_the_template(self):
        import new_game
        self.put("game.json", json.dumps({"godot_version": "4.8.0", "renderer": "mobile"}))
        for slug, found, stated in (("g1", "gl_compatibility", {"renderer": "gl_compatibility"}), ("g2", None, {})):
            with self.subTest(slug), mock.patch.object(new_game.project_facts, "renderer", return_value=found) as renderer:
                self.command(slug, "--title", "G")
                target = (self.root / "games" / slug).resolve()
                renderer.assert_called_once_with(target)
                game = json.loads((target / "game.json").read_text(encoding="utf-8"))
                self.assertEqual({key: game[key] for key in game if key == "renderer"}, stated)

    def test_the_readme_names_the_game(self):
        self.put("README.md", "# __TITLE__\nStudio `__STUDIO_VERSION__`, slug `__SLUG__`.\n")
        self.command("g1", "--title", "Gr\u00fc\u00dfe \U0001F680")
        self.assertEqual((self.root / "games" / "g1" / "README.md").read_bytes(),
                         "# Gr\u00fc\u00dfe \U0001F680\nStudio `0.1.0`, slug `g1`.\n".encode("utf-8"))

    def test_the_documents_name_the_game_and_the_blank_forms_stay_with_the_studio(self):
        """The person's own, and the spec. The forms of a ticket and of a brief are filled in from the studio's folder each time."""
        title = "Gr\u00fc\u00dfe {x} & \U0001F680"
        self.command("g1", "--title", title)
        docs = self.root / "games" / "g1" / "docs"
        for name, what in (("concept.md", "Concept"), ("design.md", "Design"), ("kill-criteria.md", "Kill criteria"), ("spec.md", "Spec")):
            self.assertEqual((docs / name).read_text(encoding="utf-8").splitlines()[0], "# %s: %s" % (what, title))
        self.assertEqual({path.name for path in (REPO / "templates" / "docs").glob("*.md")} - {path.name for path in docs.glob("*.md")},
                         {"gate-brief.md", "ticket.md"})
        for path in docs.glob("*.md"):
            blank, text = (REPO / "templates" / "docs" / path.name).read_bytes(), path.read_bytes()
            self.assertEqual((b"{{" in text, text == blank or b"{{" in blank), (False, True), path.name)

    def test_the_builder_may_not_begin_a_game(self):
        """Its own work lies in the copy of its ticket. A game is studio.json, game.json and docs/, which C3 keeps from it."""
        import new_game
        for slug in ("g1", "verify-tmp"):
            said = io.StringIO()
            with mock.patch.dict(os.environ, STUDIO_ROLE="builder"), mock.patch.object(sys, "stderr", said):
                self.assertEqual(new_game.main([slug, "--title", "G"]), 1)
            self.assertTrue(said.getvalue().startswith("BLOCKED [C3] "), said.getvalue())
        self.assertFalse((self.root / "games").exists())
        self.assertEqual([(e["type"], e["actor"], e["control"]) for e in self.log()], [("control.blocked", "builder", "C3")] * 2)

    def test_where_the_guards_do_not_run_no_game_is_begun(self):
        """The first evening would go into a game about which nothing can be decided there (C12). /verify-template tries verify-tmp in a clone
        of the studio, where the guards leave no mark, and deletes it again: that one is made. With no agent at all is every other test here."""
        import factory_common
        import new_game
        claude, before = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s1"}, (self.root / "studio.json").read_bytes()
        for who, why in ((claude, "the studio's guards have left no mark in this session yet."),
                         ({"CODEX_CI": "1"}, "an agent asks here that is not Claude Code (CODEX_CI is set), ")):
            said = io.StringIO()
            with self.subTest(why), mock.patch.dict(os.environ, who), contextlib.redirect_stderr(said):
                self.assertEqual(new_game.main(["g1", "--title", "G"]), 1)
                self.assertTrue(said.getvalue().startswith("BLOCKED [C12] C12 worktree isolation (P4): no game was made: " + why), said.getvalue())
                self.assertIn(" Start Claude Code in the studio's own folder", said.getvalue())
                self.assertIn(str(self.root), said.getvalue())
                self.assertNotIn("verify", said.getvalue())  # it is no way out for a game that somebody wants to keep
        self.assertEqual(((self.root / "games").exists(), (self.root / "studio.json").read_bytes()), (False, before))
        self.assertEqual([(e["type"], e["control"], e["status"], e["project"]) for e in self.log()], [("control.blocked", "C12", "blocked", "g1")] * 2)
        said = io.StringIO()
        with mock.patch.dict(os.environ, claude):
            self.command("verify-tmp", "--title", "G")
            factory_common.note_guards("s1")
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                self.assertEqual(new_game.main(["g1", "--title", "G"]), 0)
        self.assertNotIn("already tells of a game", said.getvalue())  # the log tells of g1 only that it was refused
        self.assertEqual([p["slug"] for p in self.projects()], ["verify-tmp", "g1"])

    def test_in_a_second_folder_of_claude_codes_no_game_is_begun(self):
        """The app works in one when its switch Worktree is on. The game would lie in there, and the next session would not find it (C12)."""
        import new_game
        second, said = self.root / ".claude" / "worktrees" / "calm-otter", io.StringIO()
        second.mkdir(parents=True)
        (second / "studio.json").write_bytes((self.root / "studio.json").read_bytes())
        with mock.patch.dict(os.environ, STUDIO_ROOT=str(second)), contextlib.redirect_stderr(said):
            self.assertEqual(new_game.main(["g1", "--title", "G"]), 1)
        self.assertRegex(said.getvalue(), r"^BLOCKED \[C12\] .*: no game was made: this is a second working folder of Claude Code's, .* Worktree off ")
        self.assertFalse((second / "games").exists())

    def test_a_game_with_a_repository_of_its_own_has_the_studios_rules_for_line_ends(self):
        rules = b"".join((REPO / ".gitattributes").read_bytes().splitlines(keepends=True)[:2])
        self.assertIn(b"eol=lf", rules)
        self.command("g1", "--title", "G")
        self.assertFalse((self.root / "games" / "g1" / ".gitattributes").exists())
        self.command("g2", "--title", "G", "--dest", str(self.tmp / "out"))
        self.assertEqual((self.tmp / "out" / "g2" / ".gitattributes").read_bytes(), rules)
        self.put(".gitattributes", "*.x -text\n")
        self.command("g3", "--title", "G", "--dest", str(self.tmp / "out"))
        self.assertEqual((self.tmp / "out" / "g3" / ".gitattributes").read_text(encoding="utf-8"), "*.x -text\n")

    def test_a_title_that_begins_with_a_dash_is_a_title(self):
        for n, title in enumerate(("-Zero-", "--Zero", "-5", "--dest is no title")):
            with self.subTest(title):
                self.command("g%d" % n, "--title", title)
                self.assertEqual(json.loads((self.root / "games" / ("g%d" % n) / "game.json").read_text(encoding="utf-8"))["title"], title)
        with self.assertRaises(SystemExit) as stop:  # here it was forgotten
            self.command("g9", "--title", "--dest", "x")
        self.assertEqual((stop.exception.code, (self.root / "games" / "g9").exists()), (2, False))


class WordsTests(CommandBase):
    """/new-game tells an agent nothing that the tool does not do."""

    def test_its_command_line_its_words_and_its_files_are_the_tools(self):
        text = (REPO / ".claude" / "skills" / "new-game" / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(text.split("\n")[1], r"^description: [^:]+ \((C\d+, )*C\d+; P\d\)$")  # a second colon is not YAML
        self.assertIn("$ARGUMENTS", text)
        line = re.search(r"`python tools/new_game\.py ([^`]*)`", text)[1]
        dest = re.search(r"` (--dest [^`]*)`", text)[1]
        for words, there in ((line, self.root / "games"), (line + " " + dest, self.tmp / "out of here")):
            slug = "g%d" % len(self.projects())
            for name, value in (("slug", slug), ("title", "The Game"), ("folder", self.tmp / "out of here")):
                words = words.replace("<%s>" % name, str(value).replace("\\", "/"))  # shlex reads it as bash does
            with self.subTest(words):
                self.assertNotIn("<", words)
                said = self.command(*shlex.split(words))
                self.assertTrue((there / slug / "game.json").is_file())
                now, _, later = said.partition("\nNext:\n")
                self.assertEqual("init;" in re.search(r"(?m)^  git .*$", now)[0], there.parent != self.root)
                self.assertIn("is in no git repository", now)  # as this studio is
                self.assertRegex(later, r"\nSTILL TO DO.*\n  python .*\n  git .*\n  git .*\n\Z")  # without Godot, as here
        for words in ("`STILL TO DO`", "`Next:`", "is in no git repository", "`git init`"):
            self.assertIn(words, text)
        self.assertIn("under `## Hook` in the game's `docs/concept.md`", text)
        self.assertIn("\n## Hook\n", (REPO / "templates" / "docs" / "concept.md").read_text(encoding="utf-8"))


class RealTemplateTests(NoOtherGit):
    """What a new game states about its renderer: read by the real reader from the project that the real template is. Without Godot."""

    def setUp(self):
        super().setUp()
        import new_game
        self.template = self.root / "templates" / "godot-game"
        shutil.copytree(REPO / "templates" / "godot-game", self.template, ignore=new_game.IGNORE)

    def scaffold(self):
        """Make a game. Returns its folder and what its game.json states."""
        import new_game
        with contextlib.redirect_stderr(io.StringIO()):
            target = new_game.scaffold("g1", "G", self.tmp / "out", root=self.root)
        return target, json.loads((target / "game.json").read_text(encoding="utf-8"))

    def test_scaffold_records_the_renderer_the_project_uses(self):
        import project_facts
        target, game = self.scaffold()
        self.assertEqual(game["renderer"], "forward_plus")
        self.assertEqual([p for p in project_facts.gather(target)[1] if "title" not in p], [])  # only Godot writes the title

    def test_scaffold_corrects_a_stale_template_statement(self):
        import project_facts
        path = self.template / "game.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), renderer="mobile")), encoding="utf-8")
        target, game = self.scaffold()
        self.assertEqual(game["renderer"], "forward_plus")
        self.assertEqual([p for p in project_facts.drift(target) if "title" not in p], [])

    def test_scaffold_drops_the_field_when_the_renderer_cannot_be_read(self):
        with open(self.template / "project.godot", "a", encoding="utf-8") as fh:
            fh.write('\n[rendering]\n\nrenderer/rendering_method="something_else"\n')
        self.assertNotIn("renderer", self.scaffold()[1])


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "there is no Godot here, or dotnet is not installed")
class RealGodotTests(CommandBase):
    """The real template and the real engine; about 15 seconds."""

    SAYS_ITS_TITLE = """extends SceneTree
func _initialize() -> void:
\tFileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE).store_string(ProjectSettings.get_setting("application/config/name"))
\tquit()
"""

    def test_godot_reads_back_the_title_that_was_asked_for(self):
        import new_game
        import project_facts
        shutil.rmtree(self.template)
        shutil.copytree(REPO / "templates" / "godot-game", self.template, ignore=new_game.IGNORE)
        # Godot names the folder of a player's data after the title; that one shall not stay behind on this computer
        os.environ.update(GODOT_BIN=GODOT, XDG_DATA_HOME=str(self.tmp / "data"), APPDATA=str(self.tmp / "data"))
        title = 'Gr\u00fc\u00dfe, "K\u00f6ln"! \U0001F680 C:\\x $HOME `y` 100% \'z\' ' + "x" * 80
        said = self.command("g1", "--title", title)
        self.assertNotIn("STILL TO DO", said)
        target, script, found = self.root / "games" / "g1", self.tmp / "says.gd", self.tmp / "title"
        script.write_text(self.SAYS_ITS_TITLE, encoding="utf-8")
        ran = new_game.godot_run.windowless(GODOT, target, "--script", str(script), "--", str(found), timeout=60, log=self.tmp / "godot.log")
        self.assertIsNone(new_game.godot_run.verdict(ran, "reading the title"))
        self.assertEqual(found.read_text(encoding="utf-8"), title)
        self.assertEqual(project_facts.drift(target), [])


if __name__ == "__main__":
    unittest.main()
