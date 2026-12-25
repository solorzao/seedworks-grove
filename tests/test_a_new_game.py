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
from unittest import mock

from studio_case import REPO, Base

GODOT = os.environ.get("GODOT_BIN")


class NewGameTests(Base):
    def test_scaffold_without_template_warns_and_creates_skeleton(self):
        import new_game
        dest = self.tmp / "out"
        target = new_game.scaffold("pong-test", "Pong Test", dest, root=self.root)
        for d in ("Assets/Sim", "Assets/Game", "Assets/Editor", "SimTests", "tickets", "bugs", "requests", "docs"):
            self.assertTrue((target / d).is_dir(), d)
        self.assertTrue((target / "tickets" / ".gdignore").is_file())
        for f in ("concept.md", "design.md", "spec.md", "ticket.md", "gate-brief.md", "kill-criteria.md"):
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
        target = new_game.scaffold("g1", "G1", self.tmp / "out2", root=self.root)
        self.assertTrue((target / "Assets" / "Sim" / "World.cs").is_file())
        self.assertEqual([d for d in made if (target / d).exists()], [])
        game = json.loads((target / "game.json").read_text(encoding="utf-8"))
        self.assertEqual(game["slug"], "g1")
        import game_schema
        self.assertEqual(game_schema.validate(game), [])
        named = new_game.scaffold("g2", "G2", self.tmp / "out2", root=self.root, company="Acme Games")
        self.assertEqual(json.loads((named / "game.json").read_text(encoding="utf-8"))["company"], "Acme Games")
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

    def test_a_studio_json_that_cannot_be_read_stops_it_and_stays_as_it_is(self):
        import new_game
        path = self.root / "studio.json"
        for name, raw in (("cut off", b'{"name": "S", "projects": [{"slug": "old", "title": "Old", "path": "x"}'),
                          ("not UTF-8", b'{"name": "\xff"}'), ("empty", b""), ("a list", b"[]"),
                          ("projects is no list", b'{"projects": {"slug": "old"}}'),
                          ("a project is no object", b'{"projects": ["old"]}'), ("nested too deep", b"[" * 200000)):
            with self.subTest(studio_json=name):
                path.write_bytes(raw)
                with self.assertRaises(SystemExit) as stop:
                    new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)
                self.assertIn("studio.json", str(stop.exception))
                self.assertIn("nothing was made", str(stop.exception))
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
            make("g1", "out")
            made = said.pop(("g1", "out"))
            for other in others:
                other.join()
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual((made, [p["slug"] for p in studio["projects"]]), ("g1", ["g1", "g2"]))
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
        new_game.fc.emit("gate.decided", "yes", project="g1", data={"gate": "concept", "decision": "approve"})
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
        import studio_events
        for how in ("the log is held", "and the emitter is not there"):
            with self.subTest(how), mock.patch.object(studio_events, "append_line", side_effect=OSError("held")), \
                    mock.patch.object(new_game.fc, "_append_line", side_effect=OSError("held")):
                with mock.patch.dict(sys.modules, {} if how == "the log is held" else {"studio_events": None}):
                    with self.assertRaises(SystemExit) as stop:
                        self.scaffold_quietly("g1")
                self.assertIn("the event log, %s, could not be written, so nothing was made" % new_game.fc.events_path(), str(stop.exception))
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
        import new_game
        import ticket
        with open(self.tmp / "window", "w", encoding="ascii") as window, contextlib.redirect_stdout(window), \
                contextlib.redirect_stderr(io.StringIO()):  # this studio has no template, and says so
            self.assertEqual(new_game.main(["g1", "--title", "Up \u2192 down", "--dest", str(self.tmp / "\u65e5")]), 0)
            game = str(self.tmp / "\u65e5" / "g1")
            self.assertEqual(ticket.main(["new", "--project-dir", game, "--title", "Left \u2192 right"]), 0)
            self.assertEqual(ticket.main(["list", "--project-dir", game]), 0)
        said = (self.tmp / "window").read_text(encoding="ascii")
        self.assertIn("Then write the game's docs/concept.md yourself and run /gate concept.", said)
        self.assertIn("Left \\u2192 right", said)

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
        import new_game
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


class CommandBase(Base):
    """The command as an agent or the person runs it, in a studio that has a template."""

    def setUp(self):
        super().setUp()
        os.environ.pop("GODOT_BIN", None)  # tearDown puts it back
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

    def follow(self, said):
        """Run each printed line about git in the studio's folder. Returns the lines."""
        lines = re.findall(r"(?m)^  (git .*)$", said)
        for command in "; ".join(lines).split("; "):  # as PowerShell and bash both take it apart
            p = subprocess.run(shlex.split(command), cwd=str(self.root), capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p.returncode, 0, "%s: %s" % (command, p.stderr))
        return lines

    def test_two_lines_save_a_game_in_the_studio_and_leave_nothing_out(self):
        import new_game
        said = self.command("g1", "--title", 'It\'s "G1", $HOME and `x`')
        self.assertIn("These two lines do it, in the studio's folder, %s:\n" % new_game.fc.studio_root(), said)
        self.assertNotEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.follow(said), ["git add games/g1 studio.json log", 'git commit -m "New game: g1"'])
        self.assertEqual(self.git("status", "--porcelain", "--ignored"), "")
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
        (self.root / "studio.json").write_text("{}", encoding="utf-8")
        self.command("g1", "--title", "G1", "--dest", str(self.tmp / "out"))  # there its tickets get branches of another repository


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
        still, line = said.splitlines()[-2:]
        self.assertTrue(still.startswith('STILL TO DO, better before the files are saved in git: Godot has not written the title "G1" '), still)
        self.assertIn("and check C7 fails until it has. The reason: GODOT_BIN is not set. Set it to the path of Godot's .NET build. ", still)
        self.assertEqual(line, "  python tools/godot_run.py setup games/g1")
        elsewhere = self.command("g2", "--title", "G2", "--dest", str(self.tmp / "out of here"))
        self.assertTrue(elsewhere.endswith('  python tools/godot_run.py setup "%s"\n' % ((self.tmp / "out of here").resolve() / "g2")))

    def test_whatever_goes_wrong_in_godot_the_game_is_made(self):
        import new_game
        os.environ["GODOT_BIN"] = "a godot"
        for n, (problem, why) in enumerate((
                (new_game.godot_run.Problem("the game does not build: x"), "The reason: the game does not build: x. "),
                (PermissionError(13, "not a program"), "PermissionError: [Errno 13] not a program"),
                (KeyError("tests"), "KeyError: 'tests'"), (KeyboardInterrupt(), "The reason: it was stopped. "))):
            with self.subTest(why), mock.patch.object(new_game.godot_run, "setup", side_effect=problem):
                try:
                    still, line = self.command("g%d" % n, "--title", "G").splitlines()[-2:]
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


class WordsTests(CommandBase):
    """/new-game tells an agent nothing that the tool does not do."""

    def test_its_command_line_its_words_and_its_files_are_the_tools(self):
        text = (REPO / ".claude" / "commands" / "new-game.md").read_text(encoding="utf-8")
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
                self.assertIn("\nSTILL TO DO", said)  # without Godot, as here
                self.assertEqual(len(re.findall(r"(?m)^  git ", said)), 2 if there.parent == self.root else 3)
        self.assertIn("`STILL TO DO`", text)
        written = set(re.findall(r"`(docs/[a-z-]+\.md)`", text)) - {"docs/engine-seams.md"}  # that one is the studio's
        self.assertGreater(len(written), 2)
        self.assertEqual([name for name in written if not (REPO / "templates" / name).is_file()], [])


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "GODOT_BIN is not set or dotnet is not installed")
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
