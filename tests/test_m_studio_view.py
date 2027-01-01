"""Tests for tools/studio_view.py: everything GET /api/studio answers (C16, C19, C25, C27, C28).

Each test works on a copy of the game template in a temp dir, listed in a temp studio.json.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_h_request_tool import REALTIME, ToolBase  # noqa: E402
import catalog_schema  # noqa: E402
import checks  # noqa: E402
import experiment  # noqa: E402
import experiment_schema  # noqa: E402
import factory_common  # noqa: E402
import game_map  # noqa: E402
import godot_run  # noqa: E402
import map_schema  # noqa: E402
import new_game  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import request as request_tool  # noqa: E402
import request_schema  # noqa: E402
import running  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import wish  # noqa: E402

HOSTILE = "<script>alert(1)</script> \"q\" 'q' \u202e \ud83d"
DEEP = "[" * 200000 + "]" * 200000  # sound JSON that Python cannot read: RecursionError, not ValueError


class ViewBase(ToolBase):
    def setUp(self):
        super().setUp()
        for key in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):  # here the person decides, whoever runs the tests
            os.environ.pop(key, None)
        self.name_game(self.game, "demo", "Demo Game")
        self.list_games({"slug": "demo", "path": str(self.game)})

    def set_game_json(self, game=None, **changed):
        path = (game or self.game) / "game.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), **changed)), encoding="utf-8")

    def name_game(self, game, slug, title):
        """Its window has the same title, as Godot writes it (tools/godot_run.py setup). No request can be made while the two differ."""
        self.set_game_json(game, slug=slug, title=title)
        path = game / "project.godot"
        text, found = re.subn(r'\nconfig/name=".*"\n', '\nconfig/name="%s"\n' % title, path.read_text(encoding="utf-8"))
        self.assertEqual(found, 1)
        path.write_text(text, encoding="utf-8", newline="\n")

    def list_games(self, *projects, **more):
        path = self.root / "studio.json"
        studio = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(studio, name="Test Studio", projects=list(projects), **more)), encoding="utf-8")

    def copy(self, tid, elsewhere=False):
        """Where tools/worktree.py puts the copy of a ticket: of a game in the studio's own folder, or of one that lies elsewhere."""
        folder = self.game.parent / ".worktrees" / ("demo-" + tid)
        return folder if elsewhere else folder / "games" / "demo"

    def build(self):
        studio = studio_view.build()
        json.dumps(studio, allow_nan=False).encode("ascii")  # what the server does with it
        return studio

    def demo(self):
        return self.build()["game"]["demo"]

    def emit(self, kind, summary="s", project="demo", **more):
        studio_events.emit(kind, summary, project=project, **more)

    def gate(self, gate, decision=None, project="demo", note=""):
        if decision:
            self.emit("gate.decided", project=project, actor="human", data={"gate": gate, "decision": decision, "note": note})
        else:
            self.emit("gate.requested", gate + " please", project=project, data={"gate": gate})

    def asks(self, title="Shall it be built like this?", project="demo", **more):
        """The studio asks on the dashboard. Returns the question's id."""
        fields = [{"id": "plan", "label": "The plan", "choices": [{"id": "yes", "label": "Yes, build it"}, {"id": "no", "label": "No"}],
                   "words": "may"}]
        return question.ask(project, dict({"title": title, "fields": fields, "then": "On yes: build."}, **more), self.game)

    def check(self, control, status, run=None, summary=""):
        self.emit("check.run", summary, control=control, status=status, data={"run": run} if run else {})

    def experiment(self, eid, status, **fields):
        """A record as experiment.py would store it: one variant, two measures."""
        exp = {"id": eid, "status": status, "question": "How fast?", "request_ref": None,
               "baseline": {"ai_dead_zone": 600, "ball_max_speed": 700, "ball_speed_per_hit": 60,
                            "ball_start_speed": 250, "paddle_speed": 1200},
               "counters": ["points", "ticks", "total_hits"],
               "variants": [{"id": "a", "values": {"paddle_speed": 900}, "tests": "t"}],
               "fixed": {"seeds": list(range(1, 21)), "ticks": 3600},
               "measures": [{"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]},
                            {"name": "steps_per_point", "kind": "ratio", "of": ["ticks", "points"]}],
               "results": None, "shortlist": [], "decision": None, "ticket": None, "applied": None}
        exp["approved_plan"] = experiment_schema.plan_digest(exp)
        if status in ("ran", "decided"):
            rows = [{"variant": v, "values": experiment_schema.full_values(exp, v),
                     "measures": {"hits_per_point": hits, "steps_per_point": steps}}
                    for v, hits, steps in (("current", 1.0, 2.0), ("a", 3.0, 4.5))]
            exp["results"] = {"rows": rows, "plan": exp["approved_plan"], "digest": experiment_schema.rows_digest(rows)}
        exp.update(fields)
        path = self.game / "experiments" / (eid + ".json")
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(exp), encoding="utf-8")
        return exp

    def tuning(self, exp, **changed):
        """The game's tuning file as an apply leaves it: every value of this record's baseline, with these changed."""
        path = self.game / experiment_schema.TUNING_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(exp["baseline"], **changed)), encoding="utf-8")


class TestGames(ViewBase):
    def test_a_byte_order_mark_hides_neither_the_games_nor_what_happened_in_one(self):
        """Windows PowerShell 5.1 puts one in front of every file it saves with -Encoding utf8, and C7 lets it through."""
        self.set_game_json(slug="rally")  # not the name of its folder
        self.list_games({"slug": "rally", "path": str(self.game), "title": "The old title"})
        self.emit("project.created", project="rally")
        for path in (self.root / "studio.json", self.game / "game.json"):
            path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        self.call(request_tool.reject, self.game, self.new())
        got = self.build()
        self.assertEqual((got["studio"]["name"], got["studio"]["problems"]), ("Test Studio", []))
        self.assertEqual([(g["slug"], g["title"], g["problem"]) for g in got["games"]], [("rally", "Demo Game", "")])
        self.assertEqual(got["game"]["rally"]["problems"], [])
        self.assertEqual([e["type"] for e in got["game"]["rally"]["recent"]], ["request.rejected", "request.created", "project.created"])
        self.assertEqual([slug(self.game) for slug in (ticket.slug_of, factory_common.game_slug, factory_common.project_slug,
                                                       checks.project_slug)], ["rally"] * 4)

    def test_a_look_that_meets_a_write_shows_what_it_would_have_shown(self):
        """The tools replace a file in one step, and Windows refuses to open it in that instant."""
        self.list_games({"slug": "demo", "path": str(self.game)})
        rid = self.new()
        self.call(ticket.new_ticket, self.game, "Tilt the board")
        self.gate("concept")
        brief = self.game / "docs" / "gates" / "concept-brief.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Read me", encoding="utf-8")
        before, real = self.build(), Path.open
        for name in ("studio.json", rid + ".json", self.game.name + "/tickets/T-0001.md", "game-map.json", "concept-brief.md"):
            refused = []

            def twice_refused(path, *a, **kw):
                if path.as_posix().endswith("/" + name) and len(refused) < 2:
                    refused.append(path)
                    raise PermissionError(13, "Access is denied")
                return real(path, *a, **kw)

            with self.subTest(file=name), mock.patch.object(Path, "open", twice_refused):
                self.assertEqual((self.build(), len(refused)), (before, 2))

    def test_every_game_that_new_game_makes_is_shown(self):
        """In the studio's own folder studio.json names it as seen from there. The longest short name is shown too, and one
        that this page would pass over is refused before anything is made."""
        inside, elsewhere = self.root / "games" / ("a" * 64), self.tmp / "my games" / "elsewhere"
        self.call(new_game.scaffold, inside.name, "A game", root=self.root)
        self.call(new_game.scaffold, elsewhere.name, "Another", elsewhere.parent, root=self.root)
        got = self.build()
        self.assertEqual([(g["slug"], g["title"], g["folder"], g["problem"]) for g in got["games"][1:]],
                         [(inside.name, "A game", str(inside), ""), (elsewhere.name, "Another", str(elsewhere), "")])
        self.assertEqual([got["game"][folder.name]["problems"] for folder in (inside, elsewhere)], [[], []])
        for slug in ("studio", "a" * 65):
            self.assertEqual(studio_view.list_games({"projects": [{"slug": slug, "path": "x"}]})[0], [])
            self.assertRaisesRegex(SystemExit, "slug must", new_game.scaffold, slug, "A game", root=self.root)

    def test_an_empty_studio(self):
        self.list_games()
        got = self.build()
        self.assertEqual((got["games"], got["game"], got["waiting"], got["working"], got["recent"], got["news"]), ([], {}, [], [], [], []))
        self.assertEqual((got["questions"], got["wishes"], got["run"]["state"]), ([], [], "none"))
        # the folder is the one with the commands in it, for Claude Code, and not the one with the games
        self.assertEqual(got["studio"], {"name": "Test Studio", "folder": str(REPO), "problems": [], "unsaved": 0, "taken_out": 0,
                                         "trace_lost": 0, "trace": str(self.events)})
        self.assertTrue((REPO / ".claude" / "skills").is_dir())
        self.assertEqual([s["id"] for s in got["stages"]], list(map_schema.STAGES))

    def test_no_studio_json_is_a_plain_sentence(self):
        # the page knows by the first word that the list of games is lost, and not that there are no games
        path = self.root / "studio.json"
        path.write_text('{"projects": {}}', encoding="utf-8")
        self.assertEqual(self.build()["studio"]["problems"], ["studio.json: 'projects' must be a list, so no game is listed"])
        path.unlink()
        self.assertEqual(self.build()["studio"]["problems"], ["studio.json is missing or cannot be read, so no game is listed"])

    def test_a_new_game(self):
        self.emit("project.created")
        got = self.build()
        self.assertEqual(got["games"], [{"slug": "demo", "title": "Demo Game", "folder": str(self.game), "terminal": str(self.game),
                                         "going_on": "", "problem": "",
                                         "stage_now": "concept", "stopped": False, "unsure": False, "built": True, "picture": "", "film": None, "chosen": None,
                                         "sketch": None, "tried": {"numbers": [], "at": "", "seen": ""}, "talk": "", "album": [], "story": None,
                                         "models": {"made": "", "making": False, "models": []}, "star": None, "styles": {"shown": [], "real": "ask"}, "to_styles": None, "making": [], "took": [], "to_come": None, "waiting": 0}])
        game = got["game"]["demo"]
        self.assertEqual({k: game[k]["problems"] for k in ("gates", "map", "tickets", "requests", "experiments", "checks")},
                         dict.fromkeys(("gates", "map", "tickets", "requests", "experiments", "checks"), []))
        self.assertEqual((game["checks"]["verdict"], game["requests"]["list"], game["experiments"]["list"]), ("", [], []))
        self.assertIs(game["map"]["has_file"], False)  # the page then says that the first mark creates it

    def test_the_picture_of_a_game_comes_with_its_time(self):
        look = self.game / ".studio" / "look.png"
        look.parent.mkdir(exist_ok=True)
        look.write_bytes(b"a picture")
        os.utime(look, (1767225600, 1767225600))
        self.assertEqual(self.build()["games"][0]["picture"], "2026-01-01T00:00:00.000000Z")

    def test_the_small_game_of_the_template_is_neither_shown_nor_played_as_theirs(self):
        """Its picture stood under the name of a new game, with two paddles, and hid the sketch."""
        look = self.game / ".studio" / "look.png"
        look.parent.mkdir(exist_ok=True)
        look.write_bytes(b"a picture")
        shows = lambda: [(bool(g["built"]), bool(g["picture"])) for g in self.build()["games"]][0]  # noqa: E731
        self.assertEqual(shows(), (True, True))  # an older one, made without tickets
        for name in studio_view.IS_PONG:
            for root in (self.game, self.root / "templates" / "godot-game"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes((REPO / "templates" / "godot-game" / name).read_bytes().replace(b"\n", b"\r\n" if root == self.game else b"\n"))
        self.assertEqual(shows(), (False, False))
        for kind, stage, there in (("sketch", "done", False), ("code", "building", False), ("code", "done", True)):
            tid = ticket.new_ticket(self.game, "A piece", kind=kind, acceptance=["- [ ] a"], out_of_scope=["- b"])
            path = self.game / "tickets" / (tid + ".md")
            path.write_text(path.read_text(encoding="utf-8").replace("stage: backlog", "stage: " + stage).replace("stage: ready", "stage: " + stage), encoding="utf-8")
            self.assertEqual(shows(), (there, there), (kind, stage))
            path.unlink()
        rules = self.game / studio_view.IS_PONG[1]
        rules.write_text(rules.read_text(encoding="utf-8") + "// a frog\n", encoding="utf-8")
        self.assertEqual(shows(), (True, True))

    def test_what_is_still_to_come_of_a_new_game_is_known_from_the_answer_to_its_first_form_on(self):
        come = lambda: self.build()["games"][0]["to_come"]  # noqa: E731
        (self.game / "docs" / "concept.md").write_text("# Concept\n\n## Hook\n\n## Core loop\n", encoding="utf-8")
        ask = lambda about, **field: question.ask("demo", {"title": "About " + about, "about": ["demo " + about], "then": "x", "fields": [dict(  # noqa: E731
            {"id": "x", "label": "Say it", "words": "must"}, **field)]}, self.game)
        qid = ask("concept", into="docs/concept.md#Hook")
        self.assertIsNone(come())
        question.answer(qid, {"x": {"words": "A frog."}})
        self.assertEqual(come(), {"since": self.log()[-1]["ts"], "pictures": True, "sketch": True})
        ask("look")
        self.assertEqual((come()["pictures"], come()["sketch"]), (False, True))
        tid = ticket.new_ticket(self.game, "A first sketch to play", kind="sketch", acceptance=["- [ ] a"], out_of_scope=["- b"])
        self.call(ticket.move_ticket, self.game, tid, "building")
        self.assertIs(come()["sketch"], True)
        path = self.game / "tickets" / (tid + ".md")
        path.write_text(path.read_text(encoding="utf-8").replace("stage: building", "stage: blocked"), encoding="utf-8")
        self.assertIsNone(come())

    def test_the_picture_that_they_chose_comes_with_the_game_as_long_as_it_is_sound(self):
        draft = self.game / "docs" / "drafts" / "b.svg"
        draft.parent.mkdir(parents=True)
        (self.game / "docs" / "direction.md").write_text("## Look\nPaper\n\nThe picture: docs/drafts/b.svg\n", encoding="utf-8")
        self.assertIsNone(self.build()["games"][0]["chosen"])
        for inside, there in (("", {"name": "b", "at": "2026-01-01T00:00:00.000000Z"}), ("<script/>", None)):
            draft.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">%s</svg>' % inside, encoding="utf-8")
            os.utime(draft, (1767225600, 1767225600))
            self.assertEqual(self.build()["games"][0]["chosen"], there)

    def test_the_picture_that_they_chose_is_read_again_only_when_it_has_changed(self):
        """The page asks every few seconds. What could not be read for a moment is looked at again."""
        draft = self.game / "docs" / "drafts" / "b.svg"
        draft.parent.mkdir(parents=True)
        (self.game / "docs" / "direction.md").write_text("## Look\nPaper\n\nThe picture: docs/drafts/b.svg\n", encoding="utf-8")
        draft.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540"/>', encoding="utf-8")
        with mock.patch.object(studio_view.drafts, "problems", side_effect=[["it cannot be read"], [], ["it is broken"]]) as looked:
            self.assertEqual([bool(studio_view._chosen(self.game)) for _ in range(4)], [False, True, True, True])
            self.assertEqual(looked.call_count, 2)
            os.utime(draft, (1767225600, 1767225600))
            self.assertIsNone(studio_view._chosen(self.game))

    def test_the_first_sketch_of_a_game_is_being_made_and_then_it_is_there_with_its_own_picture_and_film(self):
        tid = ticket.new_ticket(self.game, "A first sketch to play", kind="sketch", acceptance=["- [ ] a"], out_of_scope=["- b"])
        self.assertIsNone(self.build()["games"][0]["sketch"])  # nobody has begun with it
        since = self.log()[-1]["ts"]
        self.call(ticket.move_ticket, self.game, tid, "building")
        self.assertEqual(self.build()["games"][0]["sketch"], {"ticket": tid, "state": "making", "since": since, "at": "", "film": None, "alone": False, "assumed": [], "numbers": [], "late": []})
        copy = self.game.parent / ".worktrees" / ("demo-" + tid)
        (copy / ".studio").mkdir(parents=True)
        (copy / "game.json").write_text("{}")
        (copy / godot_run.FILM).write_bytes(godot_run.as_film(b"RIFF\0\0\0\0WEBPVP8 \x0a\0\0\0" + b"x" * 10, 9))
        (copy / ".studio" / "look.png").write_bytes(b"a picture")
        os.utime(copy / ".studio" / "look.png", (1767225600, 1767225600))
        path = self.game / "tickets" / (tid + ".md")
        path.write_text(path.read_text(encoding="utf-8").replace("stage: building", "stage: done"), encoding="utf-8")
        self.emit("ticket.moved", ticket=tid, data={"from": "review", "to": "done"})
        got, done = self.build(), self.log()[-1]["ts"]
        its = got["games"][0]["sketch"]
        self.assertEqual((its["ticket"], its["state"], its["since"], its["at"], its["film"]["moments"]), (tid, "there", done, "2026-01-01T00:00:00.000000Z", 9))
        self.assertEqual((got["games"][0]["picture"], got["games"][0]["film"]), ("", None))  # the game itself has none
        self.assertEqual([(n["kind"], n["id"], n["ts"]) for n in got["news"]], [("sketch.there", tid, done)])  # and no piece of it went into the game
        shutil.rmtree(copy)
        got = self.build()
        self.assertEqual((got["games"][0]["sketch"], got["news"]), (None, []))

    def test_the_film_of_a_game_says_itself_how_it_is_shown(self):
        """Nothing but three small numbers comes out of it. This one is from an older studio, and what such a one wrote is still shown."""
        film, png = self.game / ".studio" / "film.png", b"\x89PNG\r\n\x1a\n" + b"x" * 25
        film.parent.mkdir(exist_ok=True)
        good = godot_run.as_film(png + b"the rest", 73)
        its = {"moments": 73, "across": godot_run.FILM_ACROSS, "rate": godot_run.FILM_RATE}
        for raw, said in ((good, its), (png + b"the rest", None), (good[8:], None), (b"", None),
                          (good.replace(b"73 ", b"0 "), None), (good.replace(b"73 ", b"73000 "), None), (good.replace(b"73 ", b"<b> "), None)):
            film.write_bytes(raw)
            self.assertEqual(self.build()["games"][0]["film"], said, raw)

    def test_a_relative_path_is_read_from_the_studio_folder(self):
        shutil.copytree(self.game, self.root / "games" / "demo")
        self.list_games({"slug": "demo", "path": "games/demo"})
        self.assertEqual(self.build()["games"][0]["folder"], str(self.root / "games" / "demo"))

    def test_a_missing_folder_does_not_touch_the_other_game(self):
        self.list_games({"slug": "gone", "path": str(self.tmp / "gone"), "title": "Gone"}, {"slug": "demo", "path": str(self.game)})
        got = self.build()
        self.assertEqual([(g["title"], g["problem"]) for g in got["games"]],
                         [("Gone", "%s is not a game folder (no game.json)" % (self.tmp / "gone")), ("Demo Game", "")])
        self.assertEqual(list(got["game"]), ["demo"])

    def test_a_game_without_a_folder_says_so(self):
        self.list_games({"slug": "none"}, {"slug": "empty", "path": ""}, {"slug": "null", "path": None})
        self.assertEqual([(g["folder"], g["problem"]) for g in self.build()["games"]],
                         [("", "studio.json gives no folder for this game")] * 3)

    def test_entries_that_cannot_be_used_are_named(self):
        good = {"slug": "demo", "path": str(self.game)}
        self.list_games("x", {"slug": "../up", "path": "p"}, {"slug": ["a"], "path": "p"}, {"slug": "studio", "path": "p"},
                        {"slug": "nul", "path": "a\0b"}, {"slug": "num", "path": 7}, good, good)
        got = self.build()
        self.assertEqual([g["slug"] for g in got["games"]], ["nul", "num", "demo"])
        self.assertEqual([bool(g["problem"]) for g in got["games"]], [True, True, False])
        self.assertEqual(len(got["studio"]["problems"]), 5)
        self.assertIn("listed twice", got["studio"]["problems"][-1])

    def test_one_broken_game_json_leaves_the_other_games_alone(self):
        deep = self.tmp / "deep"
        deep.mkdir()
        (deep / "game.json").write_text(DEEP, encoding="utf-8")
        self.list_games({"slug": "deep", "path": str(deep)}, {"slug": "demo", "path": str(self.game)})
        self.emit("project.created")
        got = self.build()
        self.assertEqual([(g["title"], g["problem"]) for g in got["games"]], [("deep", ""), ("Demo Game", "")])
        self.assertIn("nested too deep", got["game"]["deep"]["problems"][0])
        self.assertEqual(got["game"]["demo"]["problems"], [])

    def test_a_game_that_breaks_the_list_in_an_unforeseen_way_is_named(self):
        self.list_games({"slug": "bad", "path": str(self.root)}, {"slug": "demo", "path": str(self.game)})
        (self.root / "game.json").write_text("{}", encoding="utf-8")
        real = ticket.game_info

        def info(path):
            if path == self.root:
                raise RuntimeError("boom")
            return real(path)
        with mock.patch.object(ticket, "game_info", info):
            got = self.build()
            self.assertEqual(studio_view.game_dir("demo"), self.game)
        self.assertEqual([g["problem"] for g in got["games"]], ["this game could not be read: RuntimeError: boom", ""])

    def test_game_dir_is_only_ever_a_listed_game(self):
        self.list_games({"slug": "demo", "path": str(self.game)}, {"slug": "gone", "path": str(self.tmp / "gone")})
        self.assertEqual(studio_view.game_dir("demo"), self.game)
        for slug in ("gone", "other", "..", ""):
            self.assertIsNone(studio_view.game_dir(slug))

    def test_a_folder_that_cannot_stand_in_a_command_is_left_out(self):
        self.assertEqual(studio_view.command_path("C:\\my games\\it's"), "C:\\my games\\it's")
        for bad in ('a"b', "a$b", "a`b", "a%b", "a\nb", "a\u2028b", "a\x85b", "a\u201cb", "a\u201db", "a\u201eb", "C:\\"):
            self.assertEqual(studio_view.command_path(bad), "", ascii(bad))
        odd = self.tmp / "my $game"
        shutil.copytree(self.game, odd)
        self.list_games({"slug": "demo", "path": str(odd)})
        self.assertEqual([(g["folder"], g["problem"]) for g in self.build()["games"]], [("", "")])  # a game, but no command names it

    def test_a_terminal_in_the_studios_folder_gets_the_path_from_there(self):
        """bash and zsh look at "!" between double quotes as well. In a studio folder called "Wow!" the command was refused."""
        studio = self.tmp / "Wow!"
        with mock.patch.object(factory_common, "TOOLS_DIR", studio / "tools"):
            self.assertEqual([studio_view.terminal_path(studio / rel) for rel in ("games/block-drop", "games/hey!", "games/a$b")],
                             ["games/block-drop", "", ""])
            self.assertEqual([studio_view.terminal_path(path) for path in (studio.parent / "Wow!2" / "demo", self.game)], ["", str(self.game)])
        self.assertEqual([(g["folder"], g["terminal"]) for g in self.build()["games"]], [(str(self.game), str(self.game))])

    def test_a_game_whose_history_is_not_in_the_log_says_so(self):
        """A log that was lost, or begun again, reads like a game at its first stage for which nothing waits."""
        self.emit("note", "the first line of a new log")
        got = self.build()
        self.assertIn("The event log does not say when this game was made", got["game"]["demo"]["problems"][0])
        self.assertIn("a project.created line, with a time (ts) before that of all its other lines", got["game"]["demo"]["problems"][0])
        self.assertEqual((got["games"][0]["stage_now"], got["games"][0]["unsure"]), ("concept", True))
        self.emit("project.created")
        got = self.build()
        self.assertEqual((got["game"]["demo"]["problems"], got["games"][0]["unsure"]), ([], False))

    def test_a_created_line_that_is_put_in_by_hand_counts_from_its_time_on(self):
        """The log is read in the order of time, so it does not matter that the line stands behind the others."""
        self.gate("concept", "approve")
        first = self.log()[0]
        for ts, stage in (("2020-01-01T00:00:00Z", "slice"), ("2999-01-01T00:00:00Z", "concept")):
            with open(self.events, "a", encoding="utf-8") as log:
                log.write(json.dumps(dict(first, ts=ts, type="project.created", data={})) + "\n")
            demo = self.demo()
            self.assertEqual((demo["stage_now"], demo["problems"]), (stage, []))

    def test_a_line_of_the_log_that_cannot_be_read_is_said(self):
        self.gate("concept")
        self.gate("concept", "approve")
        asked, decided = self.events.read_bytes().splitlines()
        self.events.write_bytes(asked + b"\n" + decided[:90] + b"\n\n")
        got = self.build()
        self.assertEqual((got["game"]["demo"]["stage_now"], len(got["waiting"])), ("concept", 1))  # asked again: so it is said why
        said = "%d line%s of the event log cannot be read, so what was written there is missing on this page (%s)"
        self.assertEqual(got["studio"]["problems"], [said % (1, "", self.events)])
        self.events.write_bytes(b"\n".join((asked, decided[:90], decided[:80], b"")))
        self.assertEqual(self.build()["studio"]["problems"], [said % (2, "s", self.events)])

    def test_a_line_of_the_trace_that_cannot_be_read_makes_nothing_else_doubtful(self):
        """A power cut can leave zero bytes at its end, and nothing ever takes them out. No decision and nothing that waits stands there."""
        self.emit("project.created")
        trace = self.tmp / "trace.jsonl"
        trace.write_bytes(b"\0" * 512 + b"\n")
        with mock.patch.dict(os.environ, STUDIO_TRACE=str(trace)):
            got = self.build()
            self.assertEqual((got["studio"]["problems"], got["games"][0]["unsure"]), ([], False))
            self.assertEqual((got["studio"]["trace_lost"], got["studio"]["trace"]), (1, str(trace)))
            self.events.write_bytes(self.events.read_bytes() + b'{"ts": "2026')
            got = self.build()["studio"]
            self.assertEqual((len(got["problems"]), str(trace) in got["problems"][0], got["trace_lost"]), (1, False, 1))
        self.assertEqual(self.build()["studio"]["trace_lost"], 0)  # one file for everything: what is lost there may be anything

    def test_a_line_that_was_cut_off_and_stands_whole_in_the_second_copy_is_not_lost(self):
        del os.environ["STUDIO_EVENTS"]  # the studio's own log has a second copy, .studio/kept.jsonl
        self.gate("concept")
        self.gate("concept", "approve")
        kept = self.root / "log" / "events.jsonl"
        asked, decided = kept.read_bytes().splitlines()
        for hurt, problems in ((decided[:90], 0), (decided[:90] + b"\0" * 20, 0), (decided[:30], 1), (b"\0" * 20, 1)):  # of the last two nobody can say
            kept.write_bytes(asked + b"\n" + hurt + b"\n")
            got = self.build()
            self.assertEqual((len(got["studio"]["problems"]), got["game"]["demo"]["stage_now"]), (problems, "slice"), hurt)
        kept.write_bytes(asked + b"\n" + decided[:90] + b"\n")
        (self.root / ".studio" / "kept.jsonl").unlink()
        self.assertEqual(len(self.build()["studio"]["problems"]), 1)

    def test_a_log_in_which_nothing_changed_is_not_read_again(self):
        """The page asks every three seconds, and the trace grows to hundreds of megabytes."""
        self.gate("concept")
        with mock.patch.object(studio_events, "read_log", wraps=studio_events.read_log) as read:
            first = self.build()
            self.assertEqual((self.build(), self.build(), read.call_count), (first, first, 1))
            self.gate("concept", "approve")
            self.assertEqual((self.build()["games"][0]["stage_now"], read.call_count), ("slice", 2))
            other = self.tmp / "other.jsonl"  # as git does it: another file in the place of the old one, here of the same size
            other.write_bytes(self.events.read_bytes().replace(b'"approve"', b'"approXe"'))
            os.utime(other, ns=(self.events.stat().st_atime_ns, self.events.stat().st_mtime_ns))
            os.replace(other, self.events)
            self.assertEqual((self.build()["games"][0]["stage_now"], read.call_count), ("concept", 3))
            with mock.patch.dict(os.environ, STUDIO_EVENTS=str(self.tmp / "none.jsonl")):
                self.assertEqual((self.build()["recent"], read.call_count), ([], 4))

    def test_two_builders_in_two_games_are_told_apart(self):
        self.emit("agent.started", actor="builder", ticket="T-0001")
        self.emit("agent.started", actor="builder", ticket="T-0007", project="other")
        self.emit("agent.stopped", actor="builder", project="other")
        got = self.build()
        self.assertEqual(got["agents"]["builder"]["status"], "idle")  # one entry for each role, over all games
        mine = got["game"]["demo"]["agents"]["builder"]
        self.assertEqual((mine["status"], mine["ticket"]), ("working", "T-0001"))

    def test_an_agent_that_never_said_it_stopped_is_idle_after_some_hours(self):
        """A session that is cut off in the middle writes no stop, and a page that calls it at work hides that its ticket waits."""
        self.emit("agent.started", actor="builder", ticket="T-0001")
        for longest, status in ((studio_view.LONGEST_WORK, "working"), (timedelta(seconds=-5), "idle")):  # as if it began long ago
            with mock.patch.object(studio_view, "LONGEST_WORK", longest):
                got = self.build()
            self.assertEqual([a["builder"]["status"] for a in (got["agents"], got["game"]["demo"]["agents"])], [status] * 2)

    def test_a_game_made_again_under_its_old_name_starts_from_nothing(self):
        self.emit("project.created")
        self.gate("concept", "approve", note="The old game was fine.")
        self.gate("slice")
        self.check("C7", "pass", run="r1")
        self.assertEqual(self.demo()["stage_now"], "slice")
        self.emit("project.created")
        got = self.build()
        demo = got["game"]["demo"]
        self.assertEqual((demo["stage_now"], got["waiting"], demo["checks"]["verdict"], [e["type"] for e in demo["recent"]]),
                         ("concept", [], "", ["project.created"]))
        self.gate("concept")
        stage = self.demo()["gates"]["stages"]["concept"]
        self.assertEqual([stage[k] for k in ("state", "ts", "by", "note")], ["waiting", "", "", ""])

    def test_what_stands_before_the_only_created_line_is_an_older_games_too(self):
        """The log can lack the line of the older game: it was begun anew since, or that game was put into the list by hand."""
        self.check("C7", "fail", run="r1")
        self.emit("map.done", data={"part": "core-loop"})
        self.emit("agent.started", actor="builder", ticket="T-0001")
        self.emit("project.created")
        self.emit("map.created")
        demo = self.demo()
        self.assertEqual((demo["checks"]["verdict"], demo["checks"]["runs"], demo["agents"], [e["type"] for e in demo["recent"]]),
                         ("", [], {}, ["map.created", "project.created"]))

    def test_a_slug_that_differs_from_game_json_is_said(self):
        self.set_game_json(slug="other-name")
        self.assertIn("game.json says the slug is other-name, but studio.json says demo", " ".join(self.demo()["problems"]))


class LineBase(ViewBase):
    """Lines of the log as hooks/emit_event.py writes them."""

    def line(self, kind, actor, summary, project="demo", ticket=None, hours=0.0, **data):
        """A line of the log from so many hours ago."""
        ts = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with open(self.events, "a", encoding="utf-8") as log:
            log.write(json.dumps({"ts": ts, "project": project, "actor": actor, "type": kind, "ticket": ticket, "control": None,
                                  "status": "info", "summary": summary, "data": data}) + "\n")
        return ts

    def starts(self, agent, role="builder", **more):
        """As SubagentStart is written down: the hook runs in the studio's folder, and no ticket is named yet."""
        return self.line("agent.started", role, "SubagentStart", project="studio", hook_event="SubagentStart",
                         session_id="s1", agent_id=agent, agent_type=role, **more)

    def calls(self, agent, summary="Edit World.cs", role="builder", **more):
        return self.line("tool.used", role, summary, session_id="s1", agent_id=agent, agent_type=role, **more)

    def stops(self, agent, role="builder", **more):
        return self.line("agent.stopped", role, "SubagentStop", hook_event="SubagentStop", session_id="s1", agent_id=agent,
                         agent_type=role, **more)

    def told(self, event, agent, kind="builder", **more):
        """The real hook, as Claude Code starts it."""
        said = self.hook("emit_event.py", dict({"hook_event_name": event, "session_id": "s1", "agent_id": agent, "agent_type": kind,
                                                "cwd": str(self.root)}, **more))
        self.assertEqual((said.returncode, said.stdout, said.stderr), (0, "", ""))

    def emit_at(self, hours, kind, agent=None, **data):
        """A line as the tools write it, under a clock that is so many hours ahead of the right one."""
        now = (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        who = dict(session_id="s1", agent_id=agent, agent_type="builder") if agent else {}
        with mock.patch.object(factory_common, "_now", return_value=now):
            self.emit(kind, actor="builder" if agent else "human", data=dict(who, **data))


class TestWorking(LineBase):
    """`working` has one entry for each agent, where `agents` has one for each role."""

    def working(self, *fields):
        got = self.build()["working"]
        self.assertTrue(all(list(w) == ["role", "agent_type", "project", "ticket", "agent_id", "since", "last", "quiet", "summary"] for w in got))
        self.assertTrue(all(isinstance(v, bool if k == "quiet" else str) for w in got for k, v in w.items()))
        return [tuple(w[f] for f in fields) if len(fields) > 1 else w[fields[0]] for w in got]

    def test_two_builders_on_two_tickets_are_two(self):
        began = [self.starts("a1"), self.starts("a2")]
        self.assertEqual(self.working("role", "project", "ticket", "agent_id", "summary"),  # nothing says yet what they work on
                         [("builder", "studio", "", "a1", ""), ("builder", "studio", "", "a2", "")])
        self.calls("a2", ticket="T-0002")
        self.calls("a1", ticket="T-0001")
        self.calls("a2", "Bash", project="studio")  # a call that names neither takes nothing away
        self.assertEqual(self.working("project", "ticket", "agent_id", "since", "summary"),
                         [("demo", "T-0001", "a1", began[0], "Edit World.cs"), ("demo", "T-0002", "a2", began[1], "Bash")])
        self.stops("a2", ticket="T-0002")
        self.assertEqual(self.working("agent_id"), ["a1"])
        self.assertEqual(self.build()["agents"]["builder"]["status"], "working")  # one entry for each role, idle when all of it have stopped
        self.stops("a1")
        self.assertEqual((self.working("agent_id"), self.build()["agents"]["builder"]["status"]), ([], "idle"))

    def test_a_new_agent_is_at_the_game_of_its_conversation(self):
        """Its first call came seconds later, or a minute, and the turn of its conversation was over by then. So "It is your move"
        stood there with a command to build, just after an agent had begun."""
        self.line("tool.used", "human", "Bash", ticket="T-0001", session_id="s1")
        self.line("tool.used", "human", "Bash", project="other", session_id="s2")
        self.starts("a1", role="reviewer")
        self.line("agent.stopped", "human", "Stop", project="studio", hook_event="Stop", session_id="s1")
        self.assertEqual(self.build()["games"][0]["going_on"], "")
        self.assertEqual(self.working("role", "project", "ticket"), [("reviewer", "demo", "")])
        self.calls("a1", role="reviewer", project="studio")  # it still has not named one
        self.assertEqual(self.working("project"), ["demo"])
        self.calls("a1", role="reviewer", project="other", ticket="T-0007")  # what it says itself counts more
        self.assertEqual(self.working("project", "ticket"), [("other", "T-0007")])

    def test_the_hook_itself_tells_two_builders_apart(self):
        """Started as Claude Code starts it: when an agent begins, after each of its calls, and when it ends."""
        for agent, copy in (("a1", self.copy("T-0001")), ("a2", self.copy("T-0002", elsewhere=True))):
            self.told("SubagentStart", agent)
            self.told("PostToolUse", agent, tool_name="Edit", tool_input={"file_path": str(copy / "Assets" / "World.cs")})
        self.assertEqual(self.working("role", "project", "ticket", "agent_id", "summary"),
                         [("builder", "demo", "T-0001", "a1", "Edit World.cs"), ("builder", "demo", "T-0002", "a2", "Edit World.cs")])
        self.told("SubagentStop", "a1")
        self.told("PostToolUse", "a1", tool_name="SubagentHandback", tool_input={})  # it comes just after the end, and was a new sign of life
        self.assertEqual(self.working("agent_id"), ["a2"])
        self.told("PostToolUse", "a1", tool_name="Edit", tool_input={"file_path": str(self.copy("T-0001") / "Assets" / "World.cs")})
        self.assertEqual(self.working("agent_id"), ["a2", "a1"])  # it was sent on with more to do

    def test_an_agent_that_is_none_of_the_studios_is_told_apart_from_a_builder(self):
        """The guards hold it to the builder's rules once it works in a ticket's copy. The page called it a second builder there."""
        copy = self.copy("T-0001")
        self.told("SubagentStart", "a1", kind="Explore")
        self.told("PostToolUse", "a1", kind="Explore", tool_name="Read", tool_input={"file_path": str(copy / "game.json")})
        self.assertEqual(self.working("role"), [])  # it only reads there
        self.told("PostToolUse", "a1", kind="Explore", tool_name="Bash", tool_input={"command": 'cd "%s" && dotnet test' % copy})
        self.told("SubagentStart", "a2", kind="studio:Builder")  # out of a plugin
        self.assertEqual(self.working("role", "agent_type", "ticket"), [("builder", "explore", "T-0001"), ("builder", "builder", "")])

    def test_a_look_at_another_ticket_does_not_take_an_agent_off_its_own(self):
        """QA read the ticket that was built beside its own, once. For a minute its own seemed left alone, and the conversation was woken for nothing."""
        self.starts("a1", role="qa")
        seen = []
        for tid in ("T-0004", "T-0004", "T-0005", None, "T-0004"):
            self.calls("a1", role="qa", ticket=tid)
            seen += self.working("ticket")
        self.assertEqual(seen, ["T-0004"] * 5)

    def test_of_two_tickets_that_are_named_equally_often_the_last_one_counts(self):
        """The tech lead goes from one to the next, and a new agent may look at another one first."""
        self.starts("a1", role="tech-lead")
        for tid in ("T-0001", "T-0002"):
            self.calls("a1", role="tech-lead", ticket=tid)
        self.assertEqual(self.working("role", "ticket"), [("tech-lead", "T-0002")])

    def test_the_number_of_a_ticket_goes_with_its_game(self):
        """A session with a STUDIO_ROLE that looks at another game says no ticket there."""
        def reads(project, ticket=None):
            self.line("tool.used", "builder", "Read spec.md", project=project, ticket=ticket, session_id="s2")
            return self.working("project", "ticket")
        self.assertEqual([reads("demo", "T-0001"), reads("demo"), reads("studio"), reads("other"), reads("demo")],
                         [[("demo", "T-0001")]] * 3 + [[("other", "")], [("demo", "")]])

    def test_a_line_that_no_hook_wrote_is_nobody_at_work(self):
        """`studio_events.py emit --type agent.started` still writes one. It names no agent, so nothing could end it but the hours."""
        self.line("agent.started", "builder", "builder: start T-0001", ticket="T-0001")
        self.assertEqual((self.working("role"), self.build()["agents"]["builder"]["status"]), ([], "working"))

    def test_a_session_with_a_role_of_its_own_works_from_its_first_call_to_the_end_of_its_turn(self):
        """STUDIO_ROLE=builder in a second terminal: the hooks know the session, and there is no agent."""
        mine = dict(session_id="s2")
        first = self.line("tool.used", "builder", "Read World.cs", ticket="T-0003", **mine)
        self.line("tool.used", "builder", "Edit World.cs", ticket="T-0003", **mine)
        self.calls("a1", ticket="T-0001")
        self.line("tool.used", "qa", "Read World.cs", agent_id="a3", **mine)
        self.line("agent.stopped", "qa", "SubagentStop", hook_event="SubagentStop", agent_id="a3", **mine)  # an agent of that session
        self.assertEqual(self.working("ticket", "agent_id", "since")[0], ("T-0003", "", first))
        self.line("agent.stopped", "builder", "Stop", ticket="T-0003", hook_event="Stop", **mine)
        self.assertEqual(self.working("ticket", "agent_id"), [("T-0001", "a1")])
        again = self.line("tool.used", "builder", "Bash", ticket="T-0003", **mine)
        self.assertEqual(self.working("ticket", "agent_id", "since")[1], ("T-0003", "", again))

    def test_the_end_of_a_turn_in_the_conversation_does_not_end_its_agents(self):
        """Stop comes while an agent that the conversation started still works."""
        self.starts("a1")
        self.line("tool.used", "human", "Bash", session_id="s1")
        self.line("agent.stopped", "human", "Stop", project="studio", hook_event="Stop", session_id="s1")
        self.assertEqual(self.working("role", "agent_id"), [("builder", "a1")])  # and the person is no agent

    def test_one_that_goes_on_after_it_stopped_is_at_work_again(self):
        self.starts("a1", hours=2)
        self.calls("a1", ticket="T-0001", hours=1.9)
        self.stops("a1", ticket="T-0001", hours=1)
        again = self.calls("a1", ticket="T-0001", hours=0.5)
        self.assertEqual(self.working("ticket", "agent_id", "since"), [("T-0001", "a1", again)])
        anew = self.starts("a1", hours=0.1)
        self.assertEqual(self.working("ticket", "agent_id", "since"), [("T-0001", "a1", anew)])

    def test_one_that_was_cut_off_is_gone_after_some_hours(self):
        """It never says that it stopped. Each call is a sign of life, so a long piece of work is not cut off."""
        began = self.starts("long", hours=9)
        self.calls("long", ticket="T-0001", hours=0.2)
        self.starts("closed", hours=8)
        self.calls("closed", ticket="T-0002", hours=6.1)
        self.starts("silent", role="qa", hours=5.9)
        self.assertEqual(self.working("agent_id", "ticket"), [("long", "T-0001"), ("silent", "")])
        self.assertEqual(self.working("since")[0], began)

    def test_when_an_agent_was_heard_of_last_is_said(self):
        """A window that is killed ends its agents, and no line says so. "At work since 5:03" was all that there was to see, for six hours."""
        self.starts("closed", hours=1)
        last = self.calls("closed", ticket="T-0001", hours=0.9)
        self.starts("busy", hours=1)
        now = self.calls("busy", ticket="T-0002", hours=0.2)
        self.assertEqual(self.working("agent_id", "last", "quiet"), [("closed", last, True), ("busy", now, False)])
        self.assertGreater(studio_view.QUIET, timedelta(minutes=10))  # so long can one command take, and nothing is heard meanwhile

    def test_a_clock_that_was_put_back_keeps_nobody_at_work(self):
        """The start and a call have the time of a clock that was an hour ahead, and the end comes when it is right again."""
        self.emit_at(1, "agent.started", "a1")
        self.emit_at(1, "tool.used", "a1")
        self.assertEqual(self.working("agent_id"), ["a1"])
        self.emit_at(0, "agent.stopped", "a1")
        got = self.build()
        self.assertEqual((got["working"], got["agents"]["builder"]["status"]), ([], "idle"))

    def test_a_time_that_lies_ahead_is_now(self):
        """One line from a clock a year ahead, as it can come with a pull, and every new line lies ahead too."""
        self.emit_at(24 * 365, "note")
        self.emit_at(0, "agent.started", "a1")
        self.emit_at(0, "tool.used", "a1")
        self.assertGreater(self.log()[-1]["ts"][:4], datetime.now(timezone.utc).strftime("%Y"))
        got = self.build()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        self.assertEqual([w["agent_id"] for w in got["working"] if w["since"] <= w["last"] <= now], ["a1"])  # no "since" of a day to come
        self.emit_at(0, "agent.stopped", "a1")
        self.assertEqual(self.working("agent_id"), [])

    def test_an_agent_that_is_none_of_the_studios_is_not_listed(self):
        """The guards call it "system", and hold it to the builder's rules in the copy of a ticket."""
        self.starts("a1", role="system")
        self.calls("a1", role="system")
        self.assertEqual(self.working("role"), [])
        self.calls("a1", ticket="T-0001")
        self.assertEqual(self.working("role", "ticket"), [("builder", "T-0001")])
        self.stops("a1", role="system", project="studio")  # outside the copy again: the id says who it was
        self.assertEqual(self.working("role"), [])

    def test_nobody_works_on_a_game_that_was_made_again(self):
        self.calls("a1", ticket="T-0001")
        self.calls("a2", project="other", ticket="T-0001")
        self.emit("project.created")
        self.assertEqual(self.working("agent_id", "project"), [("a2", "other")])

    def test_a_line_that_somebody_wrote_by_hand_does_no_harm(self):
        with open(self.events, "a", encoding="utf-8") as log:
            for data in ({"agent_id": 7}, {"agent_id": ["a1"], "session_id": {}}, {"agent_id": None}, {}, "a1", None):
                log.write(json.dumps({"ts": "2999-01-01T00:00:00Z", "project": "demo", "actor": "builder", "type": "tool.used", "data": data}) + "\n")
        self.assertEqual(self.working("agent_id"), [])
        self.calls("a1", ["not", "text"], ticket="T-0001")
        self.calls("a2", ticket=5)  # a ticket that is no text: such a line is passed over
        self.assertEqual(self.working("agent_id", "ticket", "summary"), [("a1", "T-0001", '["not", "text"]')])


    def test_a_line_that_names_no_agent_goes_by_its_session(self):
        """Two of one session without an id cannot be told apart, and the end of its turn ends them. The docstring says so."""
        for tid in ("T-0001", "T-0002"):
            self.line("tool.used", "builder", "Edit World.cs", ticket=tid, session_id="s1", agent_type="builder")
        self.assertEqual(self.working("agent_id", "ticket"), [("", "T-0002")])
        self.assertIn("without it they are one entry here", " ".join(studio_view._working.__doc__.split()))


class TestGoingOn(LineBase):
    """The conversation that runs /build is no agent. While it lands a ticket, minutes go by in which nobody is in `working`,
    and the page offered to start /build a second time."""

    def test_the_time_between_two_agents(self):
        def going_on():
            return self.build()["games"][0]["going_on"]
        self.assertEqual(going_on(), "")
        self.starts("a1", hours=0.4)
        self.assertEqual(going_on(), "")  # it names no game yet
        self.calls("a1", ticket="T-0001", hours=0.3)
        self.assertEqual(going_on(), "")  # longer ago than QUIET
        ended = self.stops("a1", ticket="T-0001", hours=0.2)
        self.assertEqual((self.build()["working"], going_on()), ([], ended))
        self.line("check.run", "system", "C7 static gate pass: x", project="other", hours=0.15)
        self.line("tool.used", "human", "Bash", project="other", ticket="T-0009", hours=0.15, session_id="s2")
        self.assertEqual(going_on(), ended)  # another game, another conversation
        checked = self.line("check.run", "system", "C7 static gate pass: x", hours=0.1)  # as a landing goes on
        self.assertEqual(going_on(), checked)
        said = self.line("tool.used", "human", "Bash", project="studio", hours=0.05, session_id="s1")
        self.assertEqual(going_on(), said)
        self.line("agent.stopped", "human", "Stop", project="studio", hook_event="Stop", session_id="s1")  # it has said its last word
        self.assertEqual(going_on(), "")
        self.line("check.run", "system", "C7 static gate pass: x")  # somebody checks the game by hand
        self.assertEqual(going_on(), "")

    def test_the_end_of_a_session_is_the_end_of_its_work(self):
        """The hook writes down that the conversation has stopped, and then the same for each of its agents that were at work."""
        self.starts("a1", hours=0.1)
        self.calls("a1", ticket="T-0001", hours=0.08)
        self.assertNotEqual(self.build()["games"][0]["going_on"], "")
        self.line("agent.stopped", "human", "SessionEnd", project="studio", hook_event="SessionEnd", session_id="s1", hours=0.05)
        self.line("agent.stopped", "builder", "SessionEnd", ticket="T-0001", hook_event="SessionEnd", session_id="s1", agent_id="a1",
                  agent_type="builder", hours=0.05)
        got = self.build()
        self.assertEqual((got["working"], got["games"][0]["going_on"]), ([], ""))

    def test_a_conversation_that_was_cut_off_does_not_count_again_with_what_somebody_else_does(self):
        """Its window was closed, and no line says so. A check that the person ran made it count for another quarter of an hour."""
        def going_on():
            return self.build()["games"][0]["going_on"]
        self.line("tool.used", "human", "Bash", ticket="T-0001", hours=0.5, session_id="s1")
        self.line("check.run", "system", "C7 static gate pass: x")
        self.assertEqual(going_on(), "")
        step = self.line("tool.used", "human", "Bash", ticket="T-0002", session_id="s2")
        self.assertEqual(going_on(), step)
        self.line("agent.stopped", "human", "Stop", project="studio", hook_event="Stop", session_id="s2")
        self.assertEqual(going_on(), "")

    def test_the_run_goes_on_with_a_game_only_while_it_is_at_work(self):
        """When its last turn ended with an error, no hook says that the turn is over."""
        step = self.line("tool.used", "human", "Bash", ticket="T-0001", session_id="s1")
        for state, going_on in (("working", step), ("resting", ""), ("asking", ""), ("failed", ""), ("ended", step)):
            now = factory_common._now()
            running.note(session="s1", state=state, at=now, bell={"at": now})
            got = self.build()
            self.assertEqual((got["run"]["state"], got["games"][0]["going_on"]), (state, going_on))
        running.note(session="s2", state="resting")  # another conversation runs the studio
        self.assertEqual(self.build()["games"][0]["going_on"], step)

    def test_a_talk_about_no_ticket_is_no_work_on_one(self):
        self.line("tool.used", "human", "Read spec.md", session_id="s1")
        self.line("check.run", "system", "C7 static gate pass: x")
        self.assertEqual(self.build()["games"][0]["going_on"], "")


class TestUnsaved(ViewBase):
    """The log is kept in git, but a click commits nothing."""
    def setUp(self):
        super().setUp()
        for key in [k for k in os.environ if k.startswith("GIT_")]:  # git sets some for its hooks, and they name another repository
            del os.environ[key]
        os.environ["GIT_CEILING_DIRECTORIES"] = str(self.tmp.parent)  # nor does a repository around the temp folder count
        self.clock = 0
        patch = mock.patch.object(studio_view.time, "monotonic", lambda: self.clock)
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        for path in self.tmp.rglob(".git/**/*"):  # git makes some of its files read-only, and Windows removes no such file
            if path.is_file():
                path.chmod(0o666)
        super().tearDown()

    def git(self, *args, at=None):
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *args],
                       cwd=at or self.events.parent, check=True, capture_output=True)

    def unsaved(self, later=61):
        self.clock += later
        return self.build()["studio"]["unsaved"]

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_the_persons_decisions_that_the_last_commit_does_not_hold(self):
        self.gate("concept", "approve")
        self.assertIsNone(self.unsaved())  # no repository
        self.git("init")
        for setting, value in (("color.ui", "always"), ("grep.lineNumber", "true")):  # a person may have these
            self.git("config", setting, value)
        self.assertIsNone(self.unsaved())  # no commit
        self.git("commit", "--allow-empty", "-m", "begin")
        self.assertEqual(self.unsaved(), 1)  # the log is not in it
        for kind, who in (("request.rejected", "human"), ("map.marked", "human"), ("gate.decided", "producer"), ("ticket.created", "human"),
                          ("gate.requested", "producer")):
            self.emit(kind, "\u00e4 human " + kind, actor=who)
        self.assertEqual(self.unsaved(), 3)
        self.git("add", self.events.name)
        self.git("commit", "-m", "the log")
        self.assertEqual(self.unsaved(), 0)
        self.git("reset", "--soft", "HEAD~1")  # that commit is taken back
        self.assertEqual(self.unsaved(), 3)
        self.git("commit", "-m", "the log")
        self.assertEqual(self.unsaved(), 0)
        self.emit("experiment.decided", actor="human")
        self.assertEqual(self.unsaved(later=1), 1)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_a_decision_that_git_took_out_of_the_log_is_told_apart(self):
        """The second copy still has it, so it counts. But the log is as in the last commit, and git says "nothing to commit"."""
        del os.environ["STUDIO_EVENTS"]
        def look():
            self.clock += 61
            return tuple(self.build()["studio"][k] for k in ("unsaved", "taken_out"))
        self.emit("project.created")
        for args in (("init",), ("add", "log"), ("commit", "-m", "begin")):
            self.git(*args, at=self.root)
        self.assertEqual(look(), (0, 0))
        self.gate("concept", "approve")
        self.assertEqual(look(), (1, 0))
        self.git("checkout", "--", ".", at=self.root)
        self.assertEqual((look(), self.demo()["stage_now"]), ((1, 1), "slice"))
        self.emit("note", "Decisions put back")  # the next line of the log brings it back, and then it can be committed
        self.assertEqual(look(), (1, 0))
        self.git("commit", "-am", "the log", at=self.root)
        self.assertEqual(look(), (0, 0))

    def test_a_decision_is_what_the_tools_write_down_as_one(self):
        said = "".join((REPO / name).read_text(encoding="utf-8") for name in (
            "dashboard/server.py", "tools/request.py", "tools/experiment.py", "tools/game_map.py", "tools/question.py", "tools/wish.py", "tools/running.py"))
        self.assertEqual([kind for kind in studio_view.DECISIONS if '"%s"' % kind not in said], [])
        with mock.patch.object(studio_view, "_committed", return_value=set()):  # and none of them is missing
            for n, kind in enumerate(("gate.decided", "request.approved", "request.rejected", "experiment.approved", "experiment.decided",
                                      "experiment.abandoned", "map.marked", "map.done", "map.reopened", "question.answered", "wish.made"), 1):
                self.emit(kind, actor="human")
                self.assertEqual(self.unsaved(), n, kind)

    def test_a_yes_to_the_first_stage_that_was_given_in_an_answer_is_one_decision_with_it(self):
        data = {"gate": "concept", "decision": "approve", "question": "Q-1a2b3c"}
        with mock.patch.object(studio_view, "_committed", return_value=set()):
            self.emit("gate.decided", actor="human", data=data)
            self.assertEqual(self.unsaved(), 1, "the program died before the answer: the decision is not forgotten")
            self.emit("question.answered", actor="human", data={"question": "Q-1a2b3c"})
            self.assertEqual(self.unsaved(), 1)
            self.emit("gate.decided", actor="human", data=dict(data, question="Q-ffffff"))
            self.emit("gate.decided", actor="human", data={"gate": "slice", "decision": "approve"})
            self.assertEqual(self.unsaved(), 3)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_an_answer_and_a_wish_are_told_to_a_conversation_that_knows_nothing_of_them(self):
        for args in (("init",), ("commit", "--allow-empty", "-m", "begin")):
            self.git(*args)
        qid, wid = self.asks(), wish.make("demo", "Make the frog\nfaster")
        question.answer(qid, {"plan": {"choice": "yes", "words": "But small:\n- demo, one river\n\n- one frog"}})
        self.assertEqual(self.unsaved(), 2)  # that one was asked is no decision
        said = ["told the studio something, %s (python tools/wish.py show %s): Make the frog faster" % (wid, wid),
                "answered the question %s (python tools/question.py show %s): Shall it be built like this? "
                "The plan: Yes, build it. But small: - demo, one river - one frog" % (qid, qid)]  # a list of theirs is not four decisions
        self.assertEqual([what for *_, what in studio_view.not_committed(self.events)], said)
        told = self.hook("session_facts.py", {"hook_event_name": "UserPromptSubmit", "prompt": "go on", "session_id": "s1"}).stdout
        for line in said:
            self.assertIn("UTC: %s\n" % line, told)
        self.git("add", self.events.name)
        self.git("commit", "-m", "the log")
        self.assertEqual((self.unsaved(), studio_view.not_committed(self.events)), (0, []))

    def test_giving_a_ticket_up_is_a_decision_and_no_other_move_is(self):
        def moved(**data):
            self.emit("ticket.moved", actor=data.pop("actor", "human"), data=dict({"to": "blocked"}, **data))
        with mock.patch.object(studio_view, "_committed", return_value=set()):
            moved()
            moved(given_up=True, actor="builder")
            moved(given_up=True, reason="E-0001 was abandoned")  # with its experiment: that is one decision, and has a line of its own
            self.assertEqual(self.unsaved(), 0)
            moved(given_up=True)
            self.assertEqual(self.unsaved(), 1)

    def test_git_is_not_asked_every_time(self):
        with mock.patch.object(studio_view, "_committed", return_value=set()) as asked:
            self.assertEqual(([self.unsaved(later=3) for _ in range(5)], asked.call_count), ([0] * 5, 0))  # nothing was decided
            self.gate("concept", "approve")
            self.assertEqual(([self.unsaved(later=3) for _ in range(5)], asked.call_count), ([1] * 5, 1))
            self.assertEqual((self.unsaved(), asked.call_count), (1, 2))
            asked.return_value = studio_view._decisions(self.log())
            self.assertEqual((self.unsaved(), asked.call_count), (0, 3))
            # nothing is missing, and still it is asked once a minute: a commit can be taken back
            self.assertEqual(([self.unsaved(later=20) for _ in range(6)], asked.call_count), ([0] * 6, 4))

    def test_a_computer_without_git_says_nothing(self):
        self.gate("concept", "approve")
        for trouble in (FileNotFoundError(), subprocess.TimeoutExpired("git", 10)):
            with mock.patch.object(studio_view.subprocess, "run", side_effect=trouble):
                self.assertIsNone(self.unsaved())


class TestGates(ViewBase):
    def test_the_stage_now_is_the_first_one_not_approved(self):
        for gate, then in zip(map_schema.STAGES, ["slice", "milestone", "release", None]):
            self.gate(gate)
            self.gate(gate, "approve", note="fine, " + gate)
            game = self.demo()
            self.assertEqual((game["stage_now"], game["stopped"]), (then, False))
        self.assertEqual([g["note"] for g in game["gates"]["stages"].values()], ["fine, " + gate for gate in map_schema.STAGES])
        self.assertTrue(all(g["ts"] for g in game["gates"]["stages"].values()))

    def test_the_note_of_a_decision_comes_whole(self):
        """The page lets the person type that much, and no more. One that a conversation wrote down can be longer: it says so."""
        for length, cut in ((studio_view.MAX_NOTE, ""), (studio_view.MAX_NOTE + 1, " ... (cut here; the whole text is 5001 characters)")):
            self.gate("concept", "reject", note="x" * length)
            self.assertEqual(self.demo()["gates"]["stages"]["concept"]["note"], "x" * 5000 + cut)

    def test_a_rejected_gate_keeps_the_stage_and_a_killed_one_stops_the_game(self):
        self.gate("concept", "reject")
        self.assertEqual((self.demo()["stage_now"], self.demo()["stopped"]), ("concept", False))
        self.gate("concept", "kill")
        self.assertEqual((self.demo()["stage_now"], self.demo()["stopped"]), ("concept", True))
        self.assertTrue(self.build()["games"][0]["stopped"])

    def test_the_decision_that_counts_is_the_one_that_is_told(self):
        """Which one counts is for studio_events.state to say: the person's only, or anybody's. Who it was is passed on (C19)."""
        for name, word in (("human", "approve"), ("producer", "reject")):
            self.emit("gate.decided", actor=name, data={"gate": "concept", "decision": word, "note": "by " + name})
        state = studio_events.state

        def the_persons(events):
            return state([e for e in events if e["type"] != "gate.decided" or e["actor"] == "human"])

        def anybodys(events):
            return state([dict(e, actor="human") for e in events])
        for rule, expected in ((the_persons, ["approved", "human", "by human"]), (anybodys, ["rejected", "producer", "by producer"])):
            with mock.patch.object(studio_events, "state", rule):
                got = self.demo()["gates"]["stages"]["concept"]
            self.assertEqual([got[k] for k in ("state", "by", "note")], expected)

    def test_a_gate_that_is_asked_for_again_keeps_the_time_of_its_last_decision(self):
        # by that time the page knows that a note which was typed and not sent belongs to an earlier round
        self.gate("concept")
        self.assertEqual(self.demo()["gates"]["stages"]["concept"]["ts"], "")
        self.gate("concept", "reject")
        self.gate("concept")
        got = self.demo()["gates"]["stages"]["concept"]
        self.assertEqual((got["state"], got["ts"]), ("waiting", self.events_of("gate.decided")[-1]["ts"]))

    def test_a_decision_that_is_none_of_the_words_changes_nothing(self):
        self.gate("concept", "approve", note="fine")
        before = self.demo()["gates"]
        self.gate("concept", "perhaps", note="what?")
        self.assertEqual(self.demo()["gates"], before)

    def test_the_brief_comes_with_a_gate_that_waits(self):
        brief = self.game / "docs" / "gates" / "concept-brief.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Read me\n", encoding="utf-8")
        self.assertEqual(self.demo()["gates"]["stages"]["concept"]["brief"], "")
        self.gate("concept")
        self.assertEqual(self.demo()["gates"]["stages"]["concept"]["brief"], "# Read me\n")
        brief.write_text("x" * 30000, encoding="utf-8")
        self.assertIn("(cut here; the whole text is 30000 characters)", self.demo()["gates"]["stages"]["concept"]["brief"])
        brief.unlink()
        brief.mkdir()  # it is there and cannot be read: "" would tell the person that there is none
        self.assertIn("The brief cannot be read: ", self.demo()["gates"]["stages"]["concept"]["brief"])


class TestMap(ViewBase):
    def test_it_is_what_game_map_show_says(self):
        self.call(game_map.mark, self.game, "idea", "needed")
        self.call(game_map.mark, self.game, "core-loop", "not-needed", "No loop.")
        got = self.demo()["map"]
        self.assertEqual((got["has_file"], got["next"], got["why"]),
                         (True, "idea", map_schema.WHY_NEXT[map_schema.NOT_STARTED]))
        self.assertTrue(got["what"])
        row = next(r for r in got["rows"] if r["id"] == "core-loop")
        self.assertEqual((row["state"], row["reason"]), (map_schema.NOT_NEEDED, "No loop."))
        out = self.call(game_map.show, self.game)[1]
        self.assertIn("Suggested next: " + next(r["title"] for r in got["rows"] if r["id"] == got["next"]), out)

    def test_the_rows_and_the_suggestion_are_the_ones_the_command_line_has(self):
        for part, word in (("idea", "needed"), ("core-loop", "needed"), ("size-and-platform", "later")):
            self.call(game_map.mark, self.game, part, word)
        self.call(game_map.done, self.game, "idea")
        self.approved(part="core-loop")
        self.call(request_tool.new_request, self.game, "how big is it", "size-and-platform")
        got = self.demo()["map"]
        studio_map = map_schema.read_map()[0]
        rows = map_schema.rows(studio_map, map_schema.read_game_map(self.game, studio_map)[0],
                               request_schema.load_all(self.game)[0], request_schema.read_tickets(self.game))
        self.assertEqual((got["rows"], got["next"]), ([dict(row, has=r["has"], whole=r["whole"]) for row, r in zip(rows, got["rows"])], map_schema.next_part(rows)["id"]))

    def test_what_every_new_game_has_of_a_part_stands_beside_it_once_the_game_has_its_file(self):
        (self.game / "Assets" / "Game" / "Best.cs").unlink()
        rows = {r["id"]: (r["has"], r["whole"]) for r in self.demo()["map"]["rows"]}
        self.assertEqual((rows["saved-progress"], rows["idea"]), (("", False), ("", False)))  # a game from before has no Best.cs
        self.assertRegex(rows["menus"][0], "^Escape pauses.*Nothing has to be built, unless you want more.$")
        self.assertEqual((rows["menus"][1], rows["controls"][1]), (True, False))

    def test_a_broken_map_leaves_the_rest_alone(self):
        self.new()
        (self.game / "game-map.json").write_text("{", encoding="utf-8")
        got = self.demo()
        self.assertIn("not valid JSON", got["map"]["problems"][0])
        self.assertEqual((got["map"]["rows"], got["map"]["next"]), ([], None))
        self.assertEqual(len(got["requests"]["list"]), 1)

    def test_a_broken_studio_map_still_names_the_stages(self):
        with mock.patch.object(map_schema, "read_map", return_value=(None, ["game-map.json: broken"])):
            got = self.build()
        self.assertEqual([s["title"] for s in got["stages"]], ["Concept", "Slice", "Milestone", "Release"])
        self.assertEqual(got["studio"]["problems"], ["game-map.json: broken"])
        self.assertTrue(got["game"]["demo"]["map"]["problems"])


class TestTicketsAndRequests(ViewBase):
    def test_a_ticket_file_with_a_wrong_name_is_said(self):
        (self.game / "tickets").mkdir(exist_ok=True)
        for name in ("T-3.md", "T-0001 copy.md"):
            (self.game / "tickets" / name).write_text("---\nid: T-0003\nstage: building\n---\n", encoding="utf-8")
        got = self.demo()["tickets"]
        self.assertEqual((got["list"], got["problems"]), ([], ["T-0001 copy.md: file name must look like T-0001.md",
                                                              "T-3.md: file name must look like T-0001.md"]))

    def test_tickets_are_counted_by_their_own_stage_line(self):
        for _ in range(2):
            ticket.new_ticket(self.game, "Draw it", acceptance=["- [ ] a"], out_of_scope=["- b"])
        self.call(ticket.move_ticket, self.game, "T-0002", "ready")
        typed = self.ticket_text("T-0002").replace("stage: ready", "stage: Ready")  # by hand
        self.ticket_path("T-0002").write_text(typed, encoding="utf-8")
        (self.game / "tickets" / "T-0003.md").write_text("---\nid: T-0003\nstage: nowhere\n---\n", encoding="utf-8")
        (self.game / "tickets" / "T-0004.md").write_text("Only words.\n", encoding="utf-8")
        (self.game / "tickets" / "T-0005.md").mkdir()  # nothing can read it
        got = self.demo()["tickets"]
        self.assertEqual((got["by_stage"]["backlog"], got["by_stage"]["ready"], len(got["list"])), (2, 1, 4))
        self.assertEqual([(t["title"], t["stage"]) for t in got["list"][:2]], [("Draw it", "backlog"), ("Draw it", "ready")])
        self.assertIn("tickets/T-0005.md cannot be read: ", got["problems"].pop())
        self.assertEqual(got["problems"], ["T-0003: its stage is 'nowhere', which is not a stage", "T-0004: it has no front "
                                           "matter (the lines at its top), so it is counted in the backlog"])

    def test_the_stage_that_a_tickets_copy_has_does_not_count(self):
        """C12: tools/worktree.py keeps the stage in the game's own folder. `update` brings what was committed there into the
        copy, and when QA then sends the ticket back, the copy still says that it is in QA."""
        ticket.new_ticket(self.game, "Draw it", acceptance=["- [ ] a"], out_of_scope=["- b"])
        self.call(ticket.move_ticket, self.game, "T-0001", "qa")
        for elsewhere in (False, True):
            shutil.copytree(self.game, self.copy("T-0001" if elsewhere else "T-0002", elsewhere))
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        got = self.demo()["tickets"]
        self.assertEqual((got["by_stage"]["building"], got["by_stage"]["qa"]), (1, 0))
        self.assertEqual((got["list"][0]["stage"], got["list"][0]["in_copy"]), ("building", ""))

    def test_a_ticket_that_the_person_gave_up_says_so(self):
        """tools/ticket.py writes that line, and a "no" into it when the ticket is moved on again."""
        for n, line in enumerate(("given_up: yes\n", "given_up: no\n", "", "given_up: soon\n"), 1):
            (self.game / "tickets" / ("T-000%d.md" % n)).write_text(
                "---\nid: T-000%d\ntitle: Draw it\nstage: blocked\n%s---\n" % (n, line), encoding="utf-8")
        got = self.demo()["tickets"]
        self.assertEqual((got["problems"], [t["given_up"] for t in got["list"]]), ([], [True, False, False, False]))

    def test_a_ticket_that_lost_its_stage_line_is_said(self):
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "tickets" / "T-0001.md").write_text("---\nid: T-0001\n---\n", encoding="utf-8")
        got = self.demo()["tickets"]
        self.assertEqual((got["by_stage"]["backlog"], got["problems"]),
                         (1, ["T-0001: it has no stage line, so it is counted in the backlog"]))

    def test_a_ticket_with_two_versions_in_it_is_said(self):
        """As git leaves it. The last stage would count, whichever it is; game_map.py and C28 hold such a ticket for open."""
        (self.game / "tickets" / "T-0001.md").write_text(
            "---\nid: T-0001\ntitle: Draw it\n<<<<<<< HEAD\nstage: building\n=======\nstage: done\n>>>>>>> other\n---\n", encoding="utf-8")
        got = self.demo()["tickets"]
        self.assertEqual(len(got["problems"]), 1)
        self.assertIn("T-0001: git could not put two versions of it together", got["problems"][0])

    def test_a_request_in_every_status(self):
        first = self.approved()
        second = self.approved("darker", supersedes=first)
        rejected, unfinished, ready = self.new("no"), self.new("later"), self.new("now")
        self.call(request_tool.reject, self.game, rejected)
        self.fill(ready, supersedes=second)
        self.ticket_path("T-0003").write_text(self.ticket_text("T-0003").replace("stage: backlog", "stage: done"), encoding="utf-8")
        got = {r["id"]: r for r in self.demo()["requests"]["list"]}
        self.assertEqual(list(got), [ready, unfinished, rejected, second, first])  # the newest first
        self.assertEqual([got[r]["status"] for r in (first, second, rejected, unfinished, ready)],
                         ["superseded", "approved", "rejected", "draft", "draft"])
        self.assertEqual((got[first]["superseded_by"], got[second]["supersedes"]), (second, first))
        self.assertEqual((got[ready]["supersedes"], got[second]["superseded_by"]), (second, ""))  # a draft replaces nothing yet
        self.assertEqual((got[second]["tickets"], got[second]["tickets_done"]), (["T-0003", "T-0004"], 1))
        self.assertEqual([got[r]["ready"] for r in (unfinished, ready, second)], [False, True, False])
        self.assertIn("'goal' must be a non-empty string", got[unfinished]["not_ready"])
        self.assertEqual(got[ready]["choice"], dict(REALTIME, name="Realtime lights and shadows"))
        self.assertEqual(got[ready]["ruled_out"], [{"technique": "baked-gi", "reason": "Nothing is in the scene file to bake.",
                                                    "name": "Baked lighting, with light that bounces between surfaces"}])
        self.assertEqual(got[ready]["answers"], [{"question": "During play, do any lights move?", "answer": "No"}])
        self.assertEqual(got[ready]["asked"], self.events_of("request.created")[-1]["ts"])
        self.assertEqual(got[rejected]["decided"], self.events_of("request.rejected")[-1]["ts"])

    def test_whoever_the_log_names_for_a_no_is_passed_on(self):
        mine, other = self.new("no"), self.new("no to this too")
        for rid in (mine, other):
            self.call(request_tool.reject, self.game, rid)
        self.emit("request.rejected", actor="designer", data={"request": other})
        self.assertEqual({r["id"]: r["by"] for r in self.demo()["requests"]["list"]}, {mine: "human", other: "designer"})

    def test_ready_is_what_the_command_line_says(self):
        unfinished, ready, wrong = self.new("later"), self.new("now"), self.new("wrong")
        self.fill(ready)
        self.fill(wrong, topic="no-such-topic")
        got = {r["id"]: r["ready"] for r in self.demo()["requests"]["list"]}
        said = {rid: self.cli("check", "--project-dir", str(self.game), rid)[0] == 0 for rid in got}
        self.assertEqual((got, said), ({unfinished: False, ready: True, wrong: False},) * 2)

    def test_the_page_has_words_for_a_godot_setup_that_changed(self):
        """A newer Godot or another renderer makes a finished draft unready, with nothing left to answer."""
        page = (REPO / "dashboard" / "static" / "index.html").read_text(encoding="utf-8")
        known = page.split("const LACKS = {")[1].split("};")[0]
        for change, fields in ((lambda: self.use_godot("4.9.0"), ["facts", "engine"]), (lambda: self.use_renderer("mobile"), ["facts"])):
            rid = self.new("now")
            self.fill(rid)
            self.assertTrue(self.demo()["requests"]["list"][0]["ready"])
            change()
            got = self.demo()["requests"]["list"][0]
            self.assertEqual((got["ready"], [p.split(" must ")[0] for p in got["not_ready"]]), (False, ["'%s'" % f for f in fields]))
            for field in fields:
                self.assertRegex(known, r"\b%s: \w" % field)

    def test_a_request_file_that_cannot_be_read(self):
        ready = self.new()
        self.put("R-0002", "{")
        got = self.demo()["requests"]
        self.assertEqual([r["id"] for r in got["list"]], [ready])
        self.assertTrue(any("R-0002" in p for p in got["problems"]))

    def test_a_folder_that_is_gone_or_cannot_be_opened_is_not_an_empty_one(self):
        """The page said "No tickets yet", and that nothing waits. What was in it may have waited: a ticket to be built, too.
        A file in its place stands here for a folder that is locked."""
        self.emit("project.created")
        for name in ("tickets", "requests", "experiments"):
            def said():
                got = self.build()
                piece = got["game"]["demo"][name]
                return piece["list"], [re.sub(r"\[(Errno|WinError) \d+\] .+", "why", p) for p in piece["problems"]], got["games"][0]["unsure"]
            with self.subTest(folder=name):
                self.assertEqual(said(), ([], [], False))
                shutil.rmtree(self.game / name)
                self.assertEqual(said(), ([], ["the folder %s of this game cannot be opened: why" % name], True))
                (self.game / name).write_text("", encoding="utf-8")
                self.assertEqual(said(), ([], ["the folder %s of this game cannot be opened: why" % name], True))
                (self.game / name).unlink()
                (self.game / name).mkdir()

    def test_a_folder_that_is_lost_is_not_an_empty_one(self):
        """The checks find it by the tickets that name what was in it. Those are sound: it is the folder that is gone."""
        self.approved()
        self.assertEqual(self.demo()["requests"]["problems"], [])
        shutil.rmtree(self.rdir)
        got = self.demo()["requests"]
        self.assertIn("T-0001: request_ref R-0001 does not exist", request_schema.contract_problems(self.game)[1][0])
        self.assertEqual((got["list"], len(got["problems"])), ([], 1))
        self.assertTrue(got["problems"][0].startswith("the folder requests of this game cannot be opened: "), got["problems"])

    def test_a_broken_catalog_is_named(self):
        """Or each draft that it is judged by looks unfinished, and nothing says why."""
        with mock.patch.object(catalog_schema, "validate_all", return_value=(3, ["godot/lighting.json: not valid JSON"])):
            self.assertEqual(self.build()["studio"]["problems"], ["catalog godot/lighting.json: not valid JSON"])


class TestExperiments(ViewBase):
    def test_the_table_has_what_differs_and_the_numbers(self):
        self.experiment("E-0001", "ran", shortlist=["a"])
        exp = self.demo()["experiments"]["list"][0]
        self.assertEqual((exp["problem"], exp["question"], exp["shortlist"]), ("", "How fast?", ["a"]))
        self.assertEqual(exp["table"], {"values": ["paddle_speed"], "measures": ["hits_per_point", "steps_per_point"],
                                        "rows": [{"variant": "current", "values": [1200], "measures": [1.0, 2.0]},
                                                 {"variant": "a", "values": [900], "measures": [3.0, 4.5]}]})

    def test_each_version_brings_its_sentence(self):
        """The person picks between them, and "paddle_speed 900" says nothing to them."""
        versions = [{"id": "a", "values": {"paddle_speed": 900}, "tests": "A slower paddle: are the rallies longer?"},
                    {"id": "b", "values": {"paddle_speed": 800}, "tests": "x" * 601}, {"id": "c", "values": {"paddle_speed": 700}}, "d"]
        self.experiment("E-0001", "draft", variants=versions)
        exp = self.demo()["experiments"]["list"][0]
        self.assertEqual(exp["variants"], ["a", "b", "c"])
        self.assertEqual(exp["tests"], {"a": "A slower paddle: are the rallies longer?", "c": "",
                                        "b": "x" * 600 + " ... (cut here; the whole text is 601 characters)"})

    def test_a_version_says_what_it_changes_and_the_plan_what_is_measured(self):
        self.experiment("E-0001", "draft", variants=[
            {"id": "b", "values": {"paddle_speed": 900, "ball_start_speed": 300, "ai_dead_zone": 600}, "tests": "A slower paddle."}])
        exp = self.demo()["experiments"]["list"][0]
        self.assertEqual(exp["versions"], [{"id": "b", "tests": "A slower paddle.",
                                            "values": [["ball start speed", 250, 300], ["paddle speed", 1200, 900]]}])
        self.assertEqual(exp["measures"], [{"name": "hits per point", "kind": "ratio", "of": ["total hits", "points"]},
                                           {"name": "steps per point", "kind": "ratio", "of": ["ticks", "points"]}])

    def test_a_plan_with_odd_things_in_it_leaves_the_page_alone(self):
        self.experiment("E-0002", "draft")
        self.experiment("E-0001", "draft", baseline=[1], measures=[5, {"name": 7, "of": "x"}],
                        variants=[{"id": 1, "values": {"speed": float("nan"), "on": True}}, {"values": 3}, 4])
        good, odd = self.demo()["experiments"]["list"]
        self.assertEqual((good["ready"], odd["ready"], bool(odd["not_ready"])), (True, False, True))
        self.assertEqual(odd["versions"], [{"id": "1", "tests": "", "values": [["on", "", "true"], ["speed", "", "NaN"]]},
                                           {"id": "", "tests": "", "values": []}])
        self.assertEqual(odd["measures"], [{"name": "7", "kind": "", "of": []}])

    def test_a_draft_is_ready_when_the_command_line_says_so(self):
        for n, more in enumerate(({}, {"variants": []}, {"measures": []}, {"request_ref": "R-0009"}, {"id": "E-0009"}), 1):
            self.experiment("E-%04d" % n, "draft", **more)
        listed = self.demo()["experiments"]["list"]
        self.assertEqual([e["ready"] for e in reversed(listed)], [True] + [False] * 4)
        for exp in listed:
            code, out, _ = self.call(experiment.check, self.game, exp["id"])
            said = [line.partition(": ")[2] for line in out.splitlines() if line.startswith("PROBLEM ")]
            self.assertEqual((exp["ready"], exp["not_ready"]), (code == 0, said))
        self.assertEqual([w["id"] for w in self.build()["waiting"]], ["E-0001"])

    def test_a_plan_that_the_game_refused_is_not_ready_until_it_is_another_one(self):
        def refuse(exp, **more):
            self.emit("experiment.refused", data=dict({"experiment": "E-0001", "plan": records.fingerprint(exp), "reason": "a: too slow", "changed": False}, **more))

        def seen():
            got = self.build()
            exp = got["game"]["demo"]["experiments"]["list"][0]
            return exp["ready"], exp["changed"], bool(exp["not_ready"]), (exp["refused"] or {}).get("why"), len(got["waiting"])
        refuse(self.experiment("E-0001", "draft"))
        self.assertEqual(seen(), (False, False, True, "a: too slow", 0))
        other = self.experiment("E-0001", "draft", question="How slow?")
        self.assertEqual(seen(), (True, False, False, None, 1))
        refuse(other, changed=True)  # only the person can give it up, so it waits for them
        self.assertEqual(seen(), (True, True, False, "a: too slow", 1))

    def test_a_plan_from_before_the_games_numbers_changed_still_waits_for_the_person(self):
        """The tool refuses the yes, and only the person can give the plan up. If it did not wait, the studio would be sent back to it
        again and again, and could do nothing about it."""
        exp = self.experiment("E-0001", "draft")
        self.assertEqual(self.demo()["experiments"]["list"][0]["seen"], records.fingerprint(exp))
        self.tuning(exp, paddle_speed=1000)
        got = self.build()
        exp = got["game"]["demo"]["experiments"]["list"][0]
        self.assertEqual(([(w["kind"], w["id"]) for w in got["waiting"]], exp["ready"], exp["changed"]), ([("trial", "E-0001")], True, True))
        self.assertEqual(exp["versions"][0]["values"], [["paddle speed", 1000, 900]])  # what the game has now, and not what it had
        self.experiment("E-0001", "ran")
        exp = self.demo()["experiments"]["list"][0]
        self.assertEqual((exp["ready"], exp["not_ready"]), (False, []))  # both are about drafts

    def test_a_ratio_that_no_run_has_is_no_number(self):
        """Nobody scored in any run of that version. A 0 would call the longest rallies the shortest."""
        exp = self.experiment("E-0001", "ran", shortlist=["a"])
        rows = exp["results"]["rows"]
        rows[0]["left_out"], rows[1]["left_out"] = {"hits_per_point": 19}, {"hits_per_point": 20}
        self.experiment("E-0001", "ran", shortlist=["a"], results=dict(exp["results"], digest=experiment_schema.rows_digest(rows)))
        exp = self.demo()["experiments"]["list"][0]
        self.assertEqual((exp["problem"], [row["measures"] for row in exp["table"]["rows"]]), ("", [[1.0, 2.0], [None, 4.5]]))

    def test_a_changed_result_is_a_problem_and_does_not_wait(self):
        self.experiment("E-0001", "ran", shortlist=["zz"])
        exp = self.demo()["experiments"]["list"][0]
        self.assertTrue(exp["problem"])
        self.assertIsNone(exp["table"])
        self.assertEqual(self.build()["waiting"], [])

    def test_a_record_the_command_line_refuses_is_not_shown_as_sound(self):
        self.experiment("E-0001", "ran", shortlist=["a"])
        self.experiment("E-0002", "ran", shortlist=["a"], id="E-0009")
        path = self.game / "experiments" / "E-0001.json"
        exp = json.loads(path.read_text(encoding="utf-8"))
        exp["results"]["rows"][1]["measures"]["hits_per_point"] = 99.0
        path.write_text(json.dumps(exp), encoding="utf-8")
        got = self.build()
        self.assertEqual([(e["id"], e["problem"], e["table"]) for e in got["game"]["demo"]["experiments"]["list"]],
                         [("E-0002", "'id' must match the file name", None),
                          ("E-0001", "the results table was edited by hand", None)])
        self.assertEqual(got["waiting"], [])

    def test_an_unreadable_record(self):
        (self.game / "experiments").mkdir(exist_ok=True)
        (self.game / "experiments" / "E-0001.json").write_text("[]", encoding="utf-8")
        self.assertIn("E-0001.json: ", self.demo()["experiments"]["problems"][0])

    def test_a_file_with_a_wrong_name_is_said(self):
        self.experiment("E-3", "ran", shortlist=["a"])
        self.experiment("E-0001 copy", "ran", shortlist=["a"])
        self.assertEqual(self.demo()["experiments"], {"list": [], "problems": [
            "E-0001 copy.json: file name must look like E-0001.json", "E-3.json: file name must look like E-0001.json"]})

    def test_an_experiment_from_before_the_games_numbers_changed(self):
        """experiment.py lets none of its versions in any more, so it does not wait, and the page is told."""
        exp = self.experiment("E-0001", "ran", shortlist=["a"])
        self.experiment("E-0002", "abandoned", abandon_reason="No time.", baseline=None)  # nothing in it is judged
        self.tuning(exp)
        got = self.build()
        self.assertEqual(([w["id"] for w in got["waiting"]], [e["changed"] for e in got["game"]["demo"]["experiments"]["list"]]),
                         (["E-0001"], [False, False]))
        self.tuning(exp, ball_speed_per_hit=30)  # the pick of another experiment went into the game
        got = self.build()
        self.assertEqual((got["waiting"], [e["changed"] for e in got["game"]["demo"]["experiments"]["list"]]), ([], [False, True]))
        said = json.dumps({"defaults": exp["baseline"], "counters": exp["counters"]})
        with mock.patch.object(experiment, "runner", lambda game, *args: subprocess.CompletedProcess([], 0, said, "")):
            rc, _, err = self.call(experiment.decide, self.game, "E-0001", "a", "It feels calm.")
        self.assertEqual(rc, 1)
        self.assertIn("E-0001 cannot be decided: the game's values changed after it was opened", err)

    def test_a_pick_is_not_called_too_late_while_it_goes_into_the_game(self):
        """`apply` writes the tuning file first and the record last. Between the two the game runs twice: some seconds."""
        pick = {"shortlist": ["a"], "decision": {"choice": "a", "reason": "It feels calm."}, "ticket": "T-0001"}
        exp = self.experiment("E-0001", "decided", **pick)
        self.call(ticket.new_ticket, self.game, "Apply it", kind="tuning", experiment_ref="E-0001",
                  acceptance=experiment_schema.criteria(exp, "a"), out_of_scope=["More."])
        real = experiment_schema.load_all

        def and_now_it_goes_in(folder):  # the first pick of a game makes the file, here right after the reader looked for it
            self.tuning(exp, paddle_speed=900)
            return real(folder)
        for load_all in (and_now_it_goes_in, real):
            with mock.patch.object(experiment_schema, "load_all", load_all):
                got = self.demo()["experiments"]
            self.assertEqual((got["problems"], got["list"][0]["changed"], got["list"][0]["lost"]), ([], False, False))
        applied = {"ticket": "T-0001", "seq": 1, "values": dict(exp["baseline"], paddle_speed=900)}
        self.experiment("E-0001", "decided", applied=applied, **pick)
        self.assertTrue(self.demo()["experiments"]["list"][0]["changed"])  # its table is of the game before the pick
        self.experiment("E-0001", "decided", **pick)
        self.tuning(exp, paddle_speed=900, ball_speed_per_hit=30)  # not by this pick, or not only
        self.assertTrue(self.demo()["experiments"]["list"][0]["changed"])

    def test_a_pick_whose_numbers_are_gone_from_the_game_is_said(self):
        pick = {"shortlist": ["a"], "decision": {"choice": "a", "reason": "It feels calm."}, "ticket": "T-0001"}
        exp = self.experiment("E-0001", "decided", **pick)
        self.call(ticket.new_ticket, self.game, "Apply it", kind="tuning", experiment_ref="E-0001",
                  acceptance=experiment_schema.criteria(exp, "a"), out_of_scope=["More."])
        self.assertEqual(self.demo()["experiments"]["problems"], [])  # it is not in the game yet, so there is rightly no file
        self.experiment("E-0001", "decided", applied={"ticket": "T-0001", "seq": 1, "values": dict(exp["baseline"], paddle_speed=900)}, **pick)
        self.tuning(exp, paddle_speed=900)
        path = self.game / experiment_schema.TUNING_FILE

        def said():
            got = self.demo()["experiments"]
            return got["problems"], got["list"][0]["applied"], got["list"][0]["lost"]
        self.assertEqual(said(), ([], True, False))
        path.write_text('{"paddle_speed": ', encoding="utf-8")
        self.assertIn("tuning.json: not valid JSON", said()[0][0])
        self.assertEqual(said()[1:], (True, True))
        path.unlink()
        self.assertEqual((len(said()[0]), said()[1:]), (1, (True, True)))
        self.assertIn("tuning.json is missing, but E-0001 is applied", said()[0][0])

    def test_what_the_check_says_about_a_pick_is_said_once(self):
        exp = self.experiment("E-0001", "decided", shortlist=["a"], decision={"choice": "a", "reason": "It feels calm."},
                              ticket="T-0001")
        said = self.demo()["experiments"]["problems"]
        self.assertEqual(len(said), 1)
        self.assertIn("E-0001: its ticket T-0001 does not exist", said[0])  # the tool also says how to go on
        self.call(ticket.new_ticket, self.game, "Apply it", kind="tuning", experiment_ref="E-0001",
                  acceptance=experiment_schema.criteria(exp, "a"), out_of_scope=["More."])
        self.assertEqual(self.demo()["experiments"]["problems"], [])
        path = self.ticket_path("T-0001")
        path.write_text(path.read_text(encoding="utf-8").replace("stage: backlog", "stage: done"), encoding="utf-8")
        self.experiment("E-0002", "ran", shortlist=["zz"])  # what is wrong with a record stands with that record
        got = self.demo()["experiments"]
        self.assertEqual(len(got["problems"]), 1)
        self.assertIn("T-0001: is done, but E-0001 was never applied", got["problems"][0])
        self.assertEqual([bool(e["problem"]) for e in got["list"]], [True, False])

    def test_what_was_decided_and_whether_it_is_in_the_game(self):
        pick = {"shortlist": ["a"], "decision": {"choice": "a", "reason": "It feels calm."}, "ticket": "T-0001"}
        self.experiment("E-0001", "decided", **pick)
        values = {"ai_dead_zone": 600, "ball_max_speed": 700, "ball_speed_per_hit": 60, "ball_start_speed": 250, "paddle_speed": 900}
        self.experiment("E-0002", "decided", applied={"ticket": "T-0001", "values": values, "seq": 1}, **pick)
        self.experiment("E-0003", "abandoned", abandon_reason="No time.")
        self.assertEqual([(e["problem"], e["decision"]["choice"], e["decision"]["reason"], e["ticket"], e["applied"], e["abandon_reason"])
                          for e in self.demo()["experiments"]["list"]],
                         [("", "", "", "", False, "No time."), ("", "a", "It feels calm.", "T-0001", True, ""),
                          ("", "a", "It feels calm.", "T-0001", False, "")])

    def test_an_experiment_in_every_status(self):
        more = {"decided": {"shortlist": ["a"], "decision": {"choice": "none", "reason": "r"}}, "abandoned": {"abandon_reason": "r"}}
        for n, status in enumerate(experiment_schema.STATUSES, 1):
            self.experiment("E-%04d" % n, status, **more.get(status, {}))
        got = self.build()
        self.assertEqual([(e["status"], e["problem"], e["table"] is not None) for e in reversed(got["game"]["demo"]["experiments"]["list"])],
                         [("draft", "", False), ("approved", "", False), ("ran", "", True), ("decided", "", True), ("abandoned", "", False)])
        self.assertEqual([(w["kind"], w["id"]) for w in got["waiting"]], [("trial", "E-0001"), ("experiment", "E-0003")])

    def test_an_experiment_that_has_its_yes_and_was_left_is_told_from_one_that_runs(self):
        """The conversation that got the yes runs it at once, in some minutes. When its window was closed, nobody does."""
        def stalled():
            return [e["stalled"] for e in self.demo()["experiments"]["list"]]
        self.experiment("E-0001", "draft")
        self.assertEqual(stalled(), [False])
        self.experiment("E-0001", "approved")
        self.assertEqual(stalled(), [True])  # the log does not know when
        self.emit("experiment.approved", actor="human", data={"experiment": "E-0001"})
        self.assertEqual(stalled(), [False])
        with mock.patch.object(studio_view, "QUIET", timedelta(seconds=-5)):  # as if it were long ago
            self.assertEqual(stalled(), [True])
            self.experiment("E-0001", "ran")
            self.assertEqual(stalled(), [False])

    def test_whoever_the_log_names_for_a_pick_is_passed_on(self):
        for eid in ("E-0001", "E-0002"):
            self.experiment(eid, "decided", shortlist=["a"], decision={"choice": "none", "reason": "Both felt the same."})
        self.emit("experiment.decided", actor="designer", data={"experiment": "E-0002", "choice": "none"})
        self.assertEqual([e["by"] for e in self.demo()["experiments"]["list"]], ["designer", "human"])  # no line in the log: the person's

    def test_the_studios_own_limits_count(self):
        self.list_games({"slug": "demo", "path": str(self.game)}, budgets={"experiment_variants": 1})
        self.experiment("E-0001", "draft", variants=[{"id": v, "values": {"paddle_speed": 900}, "tests": "t"} for v in "ab"])
        self.assertIn("1 variants at most; this has 2", self.demo()["experiments"]["list"][0]["problem"])


class TestChecks(ViewBase):
    def test_pass_needs_every_control(self):
        for control in ("C7", "C8", "C9", "C25", "C27"):
            self.check(control, "pass")
        self.assertEqual(self.demo()["checks"]["line"], "RESULT: INCOMPLETE (skipped: C28)")
        self.check("C28", "pass")
        self.assertEqual(self.demo()["checks"]["verdict"], "PASS")
        self.check("C9", "skipped", summary="no dotnet")
        got = self.demo()["checks"]
        self.assertEqual((got["verdict"], got["controls"][2]["status"], got["controls"][2]["summary"]),
                         ("INCOMPLETE", "skipped", "no dotnet"))
        self.check("C7", "fail")
        self.assertEqual(self.demo()["checks"]["line"], "RESULT: FAIL (C7)")

    def test_runs_are_told_apart_by_their_id(self):
        self.check("C7", "pass")  # from before runs had an id: counts above, not in the strip
        for run, status in (("one", "pass"), ("two", "fail")):
            self.check("C7", status, run)
            self.check("C8", "pass", run)
        self.assertEqual([r["line"] for r in self.demo()["checks"]["runs"]], ["RESULT: PASS", "RESULT: FAIL (C7)"])

    def test_a_check_of_a_builders_worktree_says_nothing_about_the_game(self):
        """C12: a builder checks its ticket's worktree, under the slug of the game."""
        def run(name, folder, status):
            for control in checks.NAMES:
                self.emit("check.run", control=control, status=status, data={"run": name, "game_dir": str(folder.resolve())})
            return self.demo()
        run("one", self.game, "pass")
        for copy in (self.copy("T-0001"), self.copy("T-0002", elsewhere=True)):
            got = run("two " + copy.name, copy, "fail")
            self.assertEqual((got["checks"]["verdict"], [r["line"] for r in got["checks"]["runs"]]), ("PASS", ["RESULT: PASS"]))
            self.assertEqual(got["recent"][0]["facts"]["game_dir"], str(copy.resolve()))  # it stays there, and the page says which copy
        run("three", self.game, "fail")
        for copy in (self.copy("T-0001"), self.copy("T-0002", elsewhere=True)):
            self.assertEqual(run("four " + copy.name, copy, "pass")["checks"]["verdict"], "FAIL")

    def test_what_a_landing_checked_is_the_game_from_then_on(self):
        """tools/worktree.py checks the ticket together with the game in a folder of the copy, and lands it when all pass. The
        page said "Not checked on this computer" after that, or it stayed red."""
        landing = self.copy("T-0001") / ".studio" / "landing" / "games" / "demo"
        def run(name, folder, status):
            for control in checks.NAMES:
                self.emit("check.run", control=control, status=status, data={"run": name, "game_dir": str(folder.resolve())})
            return self.demo()["checks"]
        self.assertEqual(run("one", self.game, "fail")["verdict"], "FAIL")
        self.assertEqual(run("two", landing, "pass")["verdict"], "FAIL")  # it has not landed yet
        self.emit("ticket.landed", "T-0001: it is in the game now (abc1234)", ticket="T-0001",
                  data={"commit": "abc1234", "checks": {control: "found in " + control for control in checks.NAMES}, "godot": True})
        landed, got = self.log()[-1]["ts"], self.demo()["checks"]
        self.assertEqual((got["verdict"], [r["verdict"] for r in got["runs"]], got["runs"][-1]["ts"]), ("PASS", ["FAIL", "PASS"], landed))
        self.assertEqual({(c["status"], c["ts"]) for c in got["controls"]}, {("pass", landed)})
        self.assertEqual(got["controls"][0]["summary"], "C7 static gate pass: found in C7")  # as checks.py writes it down
        self.assertEqual(run("three", self.game, "fail")["verdict"], "FAIL")
        for nothing in (None, {}, ["C7"], {"C7": 1, "C99": "x"}):  # the work was in the game already, or somebody wrote it by hand
            self.emit("ticket.landed", ticket="T-0002", data={"commit": "abc1234", "checks": nothing})
            self.assertEqual(self.demo()["checks"]["verdict"], "FAIL")
        tool = (REPO / "tools" / "worktree.py").read_text(encoding="utf-8")
        self.assertRegex(tool, r'"ticket\.landed"[^#]{0,300}\bchecks=checks\b')

    def test_a_check_that_the_last_run_left_out_can_be_told(self):
        for control in ("C7", "C25"):
            self.check(control, "pass", "one")
        time.sleep(0.02)  # as in TestWaiting
        self.check("C25", "pass", "two")
        got = self.demo()["checks"]
        self.assertEqual([c["id"] for c in got["controls"] if c["ts"] and c["ts"] < got["runs"][-1]["began"]], ["C7"])

    def test_only_the_last_runs_are_shown(self):
        for n in range(studio_view.RUNS + 1):
            self.check("C7", "pass" if n else "fail", "run %d" % n)
        self.assertEqual([r["verdict"] for r in self.demo()["checks"]["runs"]], ["PASS"] * studio_view.RUNS)

    def test_a_run_that_is_not_over_is_no_pass(self):
        def one(control):
            self.emit("check.run", control=control, status="pass", data={"run": "one", "controls": ["C7", "C8"]})
            return self.demo()["checks"]["runs"][0]["line"]
        self.assertEqual((one("C7"), one("C8")), ("RESULT: INCOMPLETE (skipped: C8)", "RESULT: PASS"))


class TestWaiting(ViewBase):
    def test_what_waits_and_in_which_order(self):
        self.experiment("E-0001", "ran")  # nobody has said yet which versions to play
        self.experiment("E-0002", "draft")
        self.experiment("E-0003", "ran")
        self.emit("experiment.ran", data={"experiment": "E-0003"})  # the log does not say when E-0001 ran, so it comes last
        self.fill(self.new("first"))
        self.new("not finished")
        self.fill(self.new("second"))
        self.gate("concept", project="not-listed")
        time.sleep(0.02)  # the clock of an older Python moves in steps on Windows, and two equal times would turn these round
        self.gate("concept")
        qid = self.asks()
        got = self.build()
        self.assertEqual([(w["kind"], w["game"], w["id"]) for w in got["waiting"]],
                         [("gate", "not-listed", "concept"), ("gate", "demo", "concept"), ("question", "demo", qid), ("request", "demo", "R-0001"),
                          ("request", "demo", "R-0003"), ("trial", "demo", "E-0002"), ("experiment", "demo", "E-0003"),
                          ("experiment", "demo", "E-0001")])
        self.assertEqual((got["games"][0]["waiting"], got["waiting"][1]["title"]), (7, "Demo Game"))

    def test_nothing_waits_after_the_decision(self):
        self.gate("concept")
        self.gate("concept", "approve")
        self.approved()
        self.assertEqual(self.build()["waiting"], [])

    def test_a_game_that_was_stopped_asks_for_nothing_but_a_gate_that_was_asked_for_again(self):
        """The page counted what lay there unfinished, and offered its buttons. It stays in the lists of the game."""
        def waits():
            got = self.build()
            demo = got["game"]["demo"]
            self.assertEqual([len(demo["requests"]["list"]), len(demo["experiments"]["list"])], [1, 1])
            self.assertEqual(got["games"][0]["waiting"], len(got["waiting"]))
            return [w["id"] for w in got["waiting"]]
        self.fill(self.new())
        self.experiment("E-0001", "ran", shortlist=["a"])
        self.gate("concept", "kill")
        self.assertEqual(waits(), [])
        self.gate("slice")  # another stage's: the game stays stopped
        self.assertEqual(waits(), ["slice"])
        self.gate("concept")  # the one that stopped it
        self.assertEqual(waits(), ["slice", "concept", "R-0001", "E-0001"])

    def test_a_gate_is_told_apart_by_all_that_its_panel_shows(self):
        """`seen` is what the server holds a click against: other words, a brief or a part that moved, and it differs."""
        self.gate("concept")
        part = next(r["id"] for r in self.demo()["map"]["rows"] if r["stage"] == "concept")
        briefs = self.game / "docs" / "gates"
        briefs.mkdir(parents=True, exist_ok=True)
        made = []

        def seen():
            (w,) = [w for w in self.build()["waiting"] if w["kind"] == "gate"]
            made.append(w["seen"])
            return w["seen"]
        self.assertRegex(seen(), r"^[0-9a-f]{64}$")
        self.assertEqual(seen(), made[0])
        self.new("something else")  # not on that panel
        self.emit("check.run", control="C8", status="pass")
        self.assertEqual(seen(), made[0])
        for change in (lambda: (briefs / "concept-brief.md").write_text("Read me.", encoding="utf-8"),
                       lambda: (briefs / "concept-brief.md").write_text("Read me!", encoding="utf-8"),
                       lambda: self.call(game_map.mark, self.game, part, "needed"),
                       lambda: self.gate("concept")):
            before = seen()
            time.sleep(0.02)  # as above: asked again, it has another time
            change()
            self.assertNotEqual(seen(), before)

    def test_a_request_is_told_apart_the_way_the_tool_does_it(self):
        rid = self.new()
        for goal in ("One thing.", "Another."):
            req = self.fill(rid, goal=goal)
            self.assertEqual(self.demo()["requests"]["list"][0]["seen"], records.fingerprint(req))

    def test_a_damaged_ticket_that_is_still_listed_leaves_no_doubt(self):
        """It is named as damaged. Nothing that needs a yes or no hangs on it, so the page does not say that something may be waiting."""
        self.emit("project.created")
        self.call(ticket.new_ticket, self.game, "Move the piece")
        (self.game / "tickets" / "T-0001.md").write_text("Only words.\n", encoding="utf-8")
        got = self.build()
        self.assertEqual((len(got["game"]["demo"]["tickets"]["problems"]), got["games"][0]["unsure"]), (1, False))

    def test_a_game_that_may_hold_more_is_marked(self):
        """What cannot be read may be the very thing that waits. The page then does not say that nothing does."""
        def marked():
            return [(g["waiting"], g["unsure"]) for g in self.build()["games"]]
        self.emit("project.created")
        self.fill(self.new())
        self.assertEqual(marked(), [(1, False)])
        for path in (self.path("R-0001"), self.game / "game.json"):
            text = path.read_text(encoding="utf-8")
            path.write_text("{", encoding="utf-8")
            self.assertEqual(marked(), [(0, True)], path.name)
            path.write_text(text, encoding="utf-8")
        self.experiment("E-0001", "ran", shortlist=["zz"])
        self.assertEqual(marked(), [(1, True)])
        self.path("R-0001").write_text("{", encoding="utf-8")
        shutil.rmtree(self.game / "tickets")
        self.gate("concept", "kill")  # a stopped game asks for none of them
        self.assertEqual(marked(), [(0, False)])
        self.events.write_bytes(self.events.read_bytes().partition(b"\n")[2])  # without the line that says when the game was made
        self.assertEqual(marked(), [(0, True)])  # a gate that was asked for again may be missing too
        self.list_games({"slug": "demo", "path": str(self.tmp / "gone")})
        self.assertEqual(marked(), [(0, True)])

    def test_two_games_with_the_same_ids_are_told_apart(self):
        other = self.tmp / "other"
        shutil.copytree(self.game, other)
        self.name_game(other, "other", "Other Game")
        self.list_games({"slug": "demo", "path": str(self.game)}, {"slug": "other", "path": str(other)},
                        {"slug": "gone", "path": str(self.tmp / "gone"), "title": "Gone Game"})
        self.gate("slice", project="gone")
        self.gate("concept", project="other")
        self.fill(self.new("in the demo"), goal="It is brighter.")
        self.call(request_tool.new_request, other, "in the other")
        got = self.build()
        self.assertEqual([(w["title"], w["id"], w["text"]) for w in got["waiting"]],
                         [("Gone Game", "slice", "slice please"), ("Other Game", "concept", "concept please"),
                          ("Demo Game", "R-0001", "It is brighter.")])  # and not their words: two requests can come from the same
        for slug in ("demo", "other"):
            game = got["game"][slug]
            self.assertEqual([r["ask"] for r in game["requests"]["list"]], ["in the " + slug])
            self.assertEqual({e["project"] for e in game["recent"]}, {slug})


class TestQuestionsAndWishes(ViewBase):
    """What the studio asks on the dashboard, and what the person tells it there."""

    def test_a_question_from_its_asking_to_its_end(self):
        qid = self.asks(text="x" * 8000, about=["demo plan"], play="game")
        asked = self.log()[-1]["ts"]
        got = self.build()
        (q,), (w,) = got["questions"], got["waiting"]
        self.assertEqual(set(q), {"id", "project", "title", "state", "text", "fields", "play", "about", "asked", "answers", "said", "answered",
                                  "outcome", "closed", "seen", "changed", "shown"})
        self.assertEqual((q["id"], q["project"], q["state"], q["text"], q["play"], q["about"], q["asked"]),
                         (qid, "demo", "open", "x" * 8000, "game", ["demo plan"], asked))
        self.assertEqual(w, {"kind": "question", "game": "demo", "title": "Demo Game", "id": qid, "text": "Shall it be built like this?", "ts": asked,
                             "seen": q["seen"]})
        question.answer(qid, {"plan": {"choice": "yes", "words": "But small."}}, q["seen"])  # the fingerprint is the one that the tool takes
        got = self.build()
        (q,) = got["questions"]
        self.assertEqual((got["waiting"], q["state"], q["said"]), ([], "answered", [["The plan", "Yes, build it. But small."]]))
        question.close(qid, "It is being built.")
        (q,) = self.build()["questions"]
        self.assertEqual((q["state"], q["outcome"], q["closed"]), ("closed", "It is being built.", self.log()[-1]["ts"]))

    def test_the_oldest_question_and_the_newest_wish_come_first_and_old_ones_go(self):
        questions = [self.asks(title) for title in ("One?", "Two?", "Three?")]
        wishes = [wish.make("demo", text) for text in ("One.", "Two.", "Three.")]
        question.close(questions[0], "Not needed.", take_back=True)
        wish.take(wishes[0], "It is done.")
        got = self.build()
        self.assertEqual(([q["id"] for q in got["questions"]], [w["id"] for w in got["wishes"]]), (questions, wishes[::-1]))
        with mock.patch.object(studio_view, "WEEK", timedelta(seconds=-5)):  # as if it were long ago
            got = self.build()
        self.assertEqual(([q["id"] for q in got["questions"]], [w["id"] for w in got["wishes"]]), (questions[1:], wishes[:0:-1]))

    def test_a_question_brings_the_texts_that_it_shows_while_it_is_open(self):
        docs = self.game / "docs"
        (docs / "spec.md").write_text("# The rules\n" + HOSTILE.replace("\ud83d", ""), encoding="utf-8")
        (docs / "long.txt").write_text("x" * 30000, encoding="utf-8")
        (docs / "gone.md").write_text("Soon gone.", encoding="utf-8")
        self.call(ticket.new_ticket, self.game, "Move the piece")
        qid = self.asks(show=["docs/spec.md", "docs/long.txt", "docs/gone.md", "tickets/T-0001.md"])
        (docs / "gone.md").unlink()
        spec, long, gone, one = self.build()["questions"][0]["shown"]
        self.assertEqual(spec, {"name": "docs/spec.md", "text": "# The rules\n" + HOSTILE.replace("\ud83d", "")})
        self.assertEqual(long["text"], "x" * studio_view.MAX_BRIEF + " ... (cut here; the whole text is 30000 characters)")
        self.assertEqual(gone["text"], "This text is not there any more.")
        self.assertTrue(one["text"].startswith("# T-0001: Move the piece\n"), one["text"][:80])
        question.close(qid, "Not needed.", take_back=True)
        self.assertEqual(self.build()["questions"][0]["shown"], [])

    def test_a_text_of_a_game_that_cannot_be_read_is_not_called_gone(self):
        self.asks(show=["README.md"])
        (self.game / "game.json").unlink()
        self.assertEqual(self.build()["questions"][0]["shown"], [{"name": "README.md", "text": "This text cannot be read, because its game cannot be read."}])

    def test_an_open_question_says_when_a_text_that_it_shows_has_changed(self):
        page = self.game / "docs" / "spec.md"
        page.parent.mkdir(exist_ok=True)
        page.write_text("Three rivers.\n", encoding="utf-8")
        qid = self.asks(show=["docs/spec.md"])
        self.assertIs(self.build()["questions"][0]["changed"], False)
        page.write_text("Four rivers.\n", encoding="utf-8")
        self.assertIs(self.build()["questions"][0]["changed"], True)
        question.close(qid, "asked anew", take_back=True)
        self.assertIs(self.build()["questions"][0]["changed"], False)

    def test_a_question_shows_nothing_from_outside_of_its_game(self):
        (self.game.parent / "secret.md").write_text("secret", encoding="utf-8")
        qid = self.asks(show=["README.md"])
        self.events.write_text(self.events.read_text(encoding="utf-8").replace("README.md", "../secret.md"), encoding="utf-8")
        (q,) = self.build()["questions"]
        self.assertEqual((q["id"], q["shown"]), (qid, [{"name": "../secret.md", "text": "This text is not there any more."}]))

    def test_a_wish_from_its_making_to_its_answer(self):
        wid = wish.make("studio", "A frog that crosses a road", "new-game", "Frog")
        made = self.log()[-1]["ts"]
        self.assertEqual(self.build()["wishes"], [{"id": wid, "project": "studio", "kind": "new-game", "text": "A frog that crosses a road",
                                                   "title": "Frog", "about": "", "shows": "", "state": "waits", "made": made, "answer": "", "answered": "", "taken": "", "before": [], "seen": False}])
        wish.take(wid, "The game is made.")
        (w,) = self.build()["wishes"]
        self.assertEqual((w["state"], w["answer"], w["taken"]), ("taken", "The game is made.", self.log()[-1]["ts"]))

    def test_a_wish_with_a_newer_answer_comes_before_one_that_was_made_later(self):
        old, new = wish.make("demo", "More of the evening"), wish.make("demo", "Louder")
        for wid, answer in ((old, "It is in the plan."), (new, "It is louder."), (old, "It is in the game now.")):
            wish.take(wid, answer)
        self.assertEqual([(w["id"], w["answer"]) for w in self.build()["wishes"]], [(old, "It is in the game now."), (new, "It is louder.")])
        self.assertEqual([n["text"] for n in self.build()["news"] if n["kind"] == "wish.taken"][0], "It is in the game now.")

    def test_a_question_about_a_stopped_game_or_about_none_waits_too(self):
        """The person may have told the studio something about a game that they stopped, and the studio asks back."""
        self.gate("concept", "kill")
        qid, other = self.asks(), self.asks("Which one first?", project="studio")
        self.assertEqual([(w["id"], w["game"], w["title"]) for w in self.build()["waiting"]],
                         [(qid, "demo", "Demo Game"), (other, "studio", "The studio")])

    def test_what_belongs_to_an_older_game_with_the_same_name_is_left_out(self):
        self.asks()
        wish.make("demo", "Faster")
        kept = wish.make("studio", "Another game")
        self.emit("project.created")
        got = self.build()
        self.assertEqual((got["questions"], got["waiting"], [w["id"] for w in got["wishes"]]), ([], [], [kept]))

    def test_when_the_questions_cannot_be_read_the_rest_stays_and_it_is_said(self):
        self.gate("concept")
        wish.make("demo", "Faster")
        with mock.patch.object(question, "read", side_effect=RuntimeError("boom")):
            got = self.build()
        self.assertEqual((len(got["waiting"]), len(got["wishes"]), got["questions"]), (1, 1, []))
        self.assertEqual(got["studio"]["problems"], ["the questions to you: this could not be read: RuntimeError: boom"])

    def test_the_page_is_told_how_the_run_stands(self):
        now = factory_common._now()
        running.note(session="s1", since=now, at=now, state="asking", asked=[{"agent": "", "why": "May I run this? " + "x" * 9000}])
        running.pause()
        run = self.build()["run"]
        self.assertEqual(sorted(run), ["at", "gone", "kind", "paused", "said", "since", "state", "stuck", "tool", "until", "why"])
        self.assertEqual((run["state"], run["since"], bool(run["paused"]), run["why"][:15], len(run["why"]) < 4100),
                         ("asking", now, True, "May I run this?", True))


class TestNews(ViewBase):
    """`news` is for somebody who comes back: what has happened, as long as it is so. The log's last lines told of a ticket
    that was blocked an hour before it was done, and after a long evening they did not reach back to the last visit."""

    def news(self, *fields):
        got = self.build()["news"]
        self.assertTrue(all(list(n) == ["ts", "project", "kind", "id", "text"] for n in got))
        self.assertTrue(all(isinstance(v, str) for n in got for v in n.values()))
        self.assertEqual(got, sorted(got, key=lambda n: n["ts"], reverse=True))
        return [tuple(n[f] for f in fields) if len(fields) > 1 else n[fields[0]] for n in got]

    def moved(self, tid, *stages):
        """The time of the last of these moves."""
        for stage in stages:
            self.assertEqual(self.call(ticket.move_ticket, self.game, tid, stage)[0], 0)
        return self.log()[-1]["ts"]

    def ticket(self, title, *stages, **refs):
        made = ticket.new_ticket(self.game, title, acceptance=["- [ ] a"], out_of_scope=["- b"], **refs)
        self.moved(made, *stages)
        return made

    def test_everything_that_is_news_the_newest_first(self):
        pick = {"shortlist": ["a"], "decision": {"choice": "a", "reason": "It feels calm."}, "ticket": "T-0001"}
        self.emit("project.created")
        self.ticket("Draw the frog", "done")
        self.ticket("Draw the river, and the logs", "blocked")
        self.emit("bug.reported", "20261225T112334Z: The frog falls in", data={"bundle": "20261225T112334Z"}, actor="qa")
        exp = self.experiment("E-0001", "decided", **pick)
        self.tuning(exp, paddle_speed=900)
        self.experiment("E-0001", "decided", applied={"ticket": "T-0001", "values": dict(exp["baseline"], paddle_speed=900), "seq": 1}, **pick)
        for kind in ("experiment.ran", "experiment.decided", "experiment.applied"):
            self.emit(kind, data={"experiment": "E-0001", "variant": "a"})
        self.ticket("Draw the sky", "building")
        self.check("C7", "fail")  # the page has that from `checks`
        at = {e["type"] + (e["ticket"] or ""): e["ts"] for e in self.log()}
        self.assertEqual(self.build()["news"], [
            {"ts": at["experiment.applied"], "project": "demo", "kind": "experiment.applied", "id": "E-0001", "text": "How fast?"},
            {"ts": at["experiment.ran"], "project": "demo", "kind": "experiment.ran", "id": "E-0001", "text": "How fast?"},
            {"ts": at["bug.reported"], "project": "demo", "kind": "bug", "id": "", "text": "The frog falls in"},
            {"ts": at["ticket.movedT-0002"], "project": "demo", "kind": "ticket.blocked", "id": "T-0002", "text": "Draw the river, and the logs"},
            {"ts": at["ticket.movedT-0001"], "project": "demo", "kind": "ticket.done", "id": "T-0001", "text": "Draw the frog"}])

    def test_what_became_of_a_question_and_of_a_wish_is_news(self):
        """That a question was asked, or answered, is none: the first waits on a card, and the second the person did themselves."""
        qid, other = self.asks(), self.asks("Another?")
        question.answer(qid, {"plan": {"choice": "yes"}})
        wid = wish.make("studio", "A frog", "new-game")
        self.assertEqual(self.news("id"), [])
        question.close(qid, "It is being built.")
        wish.take(wid, "The game is made.")
        question.close(other, "Not needed any more.", take_back=True)
        self.assertEqual(self.news("project", "kind", "id", "text"), [
            ("demo", "question.taken-back", other, "Not needed any more."), ("studio", "wish.taken", wid, "The game is made."),
            ("demo", "question.closed", qid, "It is being built.")])

    def test_a_ticket_is_news_with_its_last_move_and_while_its_file_says_the_same(self):
        tid = self.ticket("Draw it", "building", "blocked")
        self.assertEqual(self.news("kind", "ts"), [("ticket.blocked", self.log()[-1]["ts"])])
        self.moved(tid, "building")
        self.assertEqual(self.news("kind"), [])
        self.moved(tid, "blocked", "done", "building")  # it was done, and the person wanted more
        self.assertEqual(self.news("kind"), [])
        done = self.moved(tid, "done")
        self.assertEqual(self.news("kind", "ts"), [("ticket.done", done)])
        text = self.ticket_text(tid)
        for stage in ("review", "blocked"):  # git brought another version of the file, and no line says when it was moved
            self.ticket_path(tid).write_text(text.replace("stage: done", "stage: " + stage), encoding="utf-8")
            self.assertEqual(self.news("kind"), [], stage)
        self.ticket_path(tid).unlink()
        self.assertEqual(self.news("kind"), [])

    def test_a_blocked_ticket_that_was_put_aside_is_no_news(self):
        """Nobody waits for it, and "3 tickets blocked" is no alarm then. One that was done before that stays done."""
        first = self.approved()
        self.moved("T-0001", "done")
        second = self.approved("darker", supersedes=first)  # request.py blocks what was left of the first one
        self.assertIn("stage: blocked", self.ticket_text("T-0002"))
        given_up = self.ticket("Draw it", "blocked")
        self.experiment("E-0001", "abandoned", abandon_reason="No time.")
        self.ticket("Put it in", "blocked", experiment_ref="E-0001")
        self.assertEqual(self.news("kind", "id"), [("ticket.blocked", given_up), ("ticket.done", "T-0001")])
        text = self.ticket_text(given_up)
        for word, news in (("yes", ["T-0001"]), ("no", [given_up, "T-0001"])):
            self.ticket_path(given_up).write_text(text.replace("stage: blocked", "stage: blocked\ngiven_up: " + word), encoding="utf-8")
            self.assertEqual(self.news("id"), news)
        self.moved("T-0003", "blocked")
        self.assertEqual(self.news("id")[0], "T-0003")
        self.put(second, dict(self.read(second), status="rejected"))
        self.assertEqual(self.news("id"), [given_up, "T-0001"])

    def test_a_ticket_of_a_replaced_request_stays_put_aside_when_that_file_is_damaged(self):
        """The newer request names the older one too. The page knew that, and its news said "1 ticket blocked" beside it."""
        first = self.approved()
        self.approved("darker", supersedes=first)
        self.assertEqual(self.news("id"), [])
        (self.game / "requests" / (first + ".json")).write_text("{", encoding="utf-8")
        self.assertEqual(self.news("id"), [])

    def test_a_bug_that_is_fixed_is_no_news(self):
        def report(bundle, **more):
            self.emit("bug.reported", bundle + ": it sticks in " + bundle[8:], data={"bundle": bundle}, **more)
        for bundle in ("20261225T1", "20261225T10", "20261225T3"):
            report(bundle)
        self.emit("bug.fixed", "20261225T10 fixed", ticket="T-0001")  # as /build writes it: in the summary
        self.assertEqual(self.news("text"), ["it sticks in T3", "it sticks in T1"])  # the name of the bundle says nothing to the person
        report("20261225T10")  # the same bundle again: it was not
        self.assertEqual(len(self.news("text")), 3)
        self.emit("bug.fixed", "the frog stands on the log now")  # this one does not say which
        self.assertEqual(self.news("text"), ["it sticks in T10", "it sticks in T3"])
        self.assertEqual(self.demo()["checks"]["bugs"], 2)
        report("20261225T4", actor="human")  # /bug: they were there. It is open all the same, and the count goes by it
        self.assertEqual((self.news("text"), self.demo()["checks"]["bugs"]), (["it sticks in T10", "it sticks in T3"], 3))
        for _ in range(3):
            self.emit("bug.fixed", "all of them")
        self.assertEqual(self.news("text"), [])

    def test_a_fixed_bug_is_known_by_its_bundle_whatever_stands_beside_it(self):
        """An agent writes that line. With a colon behind the bundle, the fixed bug was told and not the open one."""
        self.emit("bug.reported", "an open one", data={"bundle": "20261225T1"})
        for n, said in enumerate(("%s: fixed", "Fixed %s.", "bugs/%s is fixed"), 2):
            self.emit("bug.reported", "a later one", data={"bundle": "20261225T%d" % n})
            self.emit("bug.fixed", said % ("20261225T%d" % n))
            self.assertEqual(self.news("text"), ["an open one"], said)

    def test_an_experiment_is_news_while_its_record_says_so(self):
        def record(status, **fields):
            exp = self.experiment("E-0001", status, **fields)
            return self.news("kind", "ts"), exp
        for kind in ("experiment.approved", "experiment.ran"):
            self.emit(kind, data={"experiment": "E-0001"})
        ran = ("experiment.ran", self.log()[-1]["ts"])
        self.assertEqual(record("ran", shortlist=["a"])[0], [ran])
        pick = {"shortlist": ["a"], "decision": {"choice": "a", "reason": "It feels calm."}, "ticket": "T-0001"}
        self.emit("experiment.applied", data={"experiment": "E-0001"})
        applied = ("experiment.applied", self.log()[-1]["ts"])
        got, exp = record("decided", **pick)
        self.assertEqual(got, [ran])  # the record does not have it: git took it back
        goes_in = {"ticket": "T-0001", "values": dict(exp["baseline"], paddle_speed=900), "seq": 1}
        self.assertEqual(record("decided", applied=goes_in, **pick)[0], [applied, ran])
        self.emit("experiment.applied", data={"experiment": "E-0001", "dropped": ["ball_speed_per_hit"]})  # no version goes in with that
        self.assertEqual(record("decided", applied=goes_in, **pick)[0], [applied, ran])
        self.assertEqual(record("ran", shortlist=["zz"])[0], [])  # experiment.py would refuse it, and the page shows no table of it
        self.assertEqual(record("abandoned", abandon_reason="No time.")[0], [])
        record("ran", shortlist=["a"])
        (self.game / "experiments" / "E-0001.json").unlink()
        self.assertEqual(self.news("kind"), [])

    def test_only_listed_games_that_can_be_read_and_nothing_from_before_a_game_was_made(self):
        other = self.tmp / "other"
        shutil.copytree(self.game, other)
        self.name_game(other, "other", "Other Game")
        self.list_games({"slug": "demo", "path": str(self.game)}, {"slug": "other", "path": str(other)})
        tid = self.ticket("Draw it", "done")
        for project in ("demo", "other", "not-listed", "studio"):
            self.emit("bug.reported", "a bug in " + project, project=project)
        self.assertEqual(self.news("project", "text"), [("other", "a bug in other"), ("demo", "a bug in demo"), ("demo", "Draw it")])
        self.emit("project.created")  # a new game under the same short name, with the files of the older one still there
        self.assertEqual(self.news("text"), ["a bug in other"])
        again = self.moved(tid, "building", "done")
        self.assertEqual(self.news("ts", "text")[0], (again, "Draw it"))
        (other / "game.json").unlink()
        self.assertEqual(self.news("text"), ["Draw it"])

    def test_the_whole_log_is_read_for_it_and_the_newest_are_told(self):
        done = self.moved(self.ticket("Draw it"), "done")
        for n in range(studio_view.RECENT + 1):
            self.emit("note", str(n))
        self.assertNotIn("ticket.moved", [e["type"] for e in self.build()["recent"]])
        self.assertEqual(self.news("ts", "text"), [(done, "Draw it")])
        with mock.patch.object(studio_view, "NEWS", 3):
            for n in range(3):
                self.assertEqual(self.news("text")[-1], "Draw it")
                self.emit("bug.reported", "bug %d" % n)
            self.assertEqual(self.news("text"), ["bug 2", "bug 1", "bug 0"])
        self.assertEqual(studio_view.NEWS, 200)

    def test_a_long_text_is_cut_and_says_so(self):
        self.emit("bug.reported", "x" * 5000)
        self.assertEqual(self.news("text"), ["x" * 600 + " ... (cut here; the whole text is 5000 characters)"])


class TestHarmless(ViewBase):
    def test_reading_writes_nothing_and_logs_nothing(self):
        self.approved()
        self.experiment("E-0001", "ran", shortlist=["a"])
        self.gate("concept")
        self.asks(show=["README.md"])
        wish.make("demo", "Faster")
        running.note(session="s1", state="resting")

        def everything():
            return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(self.tmp.rglob("*")) if p.is_file()}
        before = everything()
        self.build()
        self.assertEqual(everything(), before)

    def test_a_piece_that_breaks_says_so_and_the_others_stay(self):
        for piece, empty in (("gates", {"stages": {}}), ("tickets", {"by_stage": {}, "list": []}), ("requests", {"list": []}),
                             ("map", studio_view.NO_MAP), ("experiments", {"list": []}), ("checks", studio_view.NO_CHECKS)):
            with self.subTest(piece=piece), mock.patch.object(studio_view, "_" + piece, side_effect=RuntimeError("boom")):
                got = self.demo()
                self.assertEqual(got[piece], dict(empty, problems=["this could not be read: RuntimeError: boom"]))
                self.assertEqual([k for k, v in got.items() if isinstance(v, dict) and v.get("problems")], [piece])

    def test_strange_events_do_not_stop_the_page(self):
        good = {"ts": "2026-12-21T00:00:00Z", "project": "demo", "type": "note", "actor": "human", "summary": "kept"}
        bad = [dict(good, project=["demo"]), dict(good, type="gate.requested", ts=5, data={"gate": "slice"}),
               dict(good, type="ticket.created", ticket=["x"]), dict(good, type="agent.started", actor=["x"]),
               dict(good, type="check.run", control=["x"]), dict(good, type="gate.decided", data={"gate": ["x"], "decision": "approve"}),
               dict(good, type="gate.decided", data={"gate": "slice", "decision": {}}), dict(good, type="note", data=[1]),
               dict(good, type="ticket.moved", data={"to": "done"}), dict(good, type="ticket.moved", ticket="R-0001", data=None),
               dict(good, type="experiment.ran", data={"experiment": ["E-0001"]}), dict(good, type="experiment.applied", data={"experiment": {}}),
               dict(good, type="bug.reported", summary=None, actor="qa"),
               dict(good, type="bug.reported", ts=None, summary={"a": 1}, data={"bundle": ["x"]}, actor="qa"),
               dict(good, type="bug.fixed", summary=5), dict(good, type="bug.fixed", project=None, summary=["x"]),
               dict(good, type="question.asked", data={"question": "Q-000001", "title": ["x"], "fields": {}}),
               dict(good, type="question.closed", data={"question": ["Q-000001"]}), dict(good, type="wish.taken", project=None, data={"wish": {}}),
               dict(good, type="wish.made", data={"wish": "W-000001", "text": 5}),
               dict(good, type="gate.requested", data={"gate": "concept"})]  # a sound one, for the odd ones to stand beside
        self.experiment("E-0001", "ran")  # an odd line could be about it
        lines = [json.dumps(e) for e in bad] + ["not json", '{"type": "note", "data": %s}' % DEEP, json.dumps(good)]
        self.events.write_text("\n".join(lines) + "\n", encoding="utf-8")
        got = self.build()
        self.assertIn("kept", [e["summary"] for e in got["recent"]])
        self.assertEqual(got["game"]["demo"]["gates"]["problems"], [])
        self.assertEqual([(n["ts"], n["kind"], n["text"]) for n in got["news"]], [("", "bug", '{"a": 1}')])

    def test_the_other_reader_of_the_log_passes_over_a_line_nested_too_deep(self):
        self.events.write_text('{"type": "note", "data": %s}\n{"type": "note", "summary": "kept"}\n' % DEEP, encoding="utf-8")
        self.assertEqual([e["summary"] for e in factory_common.read_events_raw()], ["kept"])

    def test_tool_calls_and_ends_of_turns_are_left_out_of_the_activity(self):
        self.emit("note", "kept")
        for _ in range(60):
            self.emit("tool.used", "Read")
            self.emit("agent.stopped", "SubagentStop", data={"hook_event": "SubagentStop"})
        self.emit("agent.stopped", "builder done", actor="builder")  # an agent's own words stay
        self.assertEqual([e["summary"] for e in self.demo()["recent"]], ["builder done", "kept"])

    def test_the_line_of_an_old_tool_call_is_passed_over_without_being_parsed(self):
        """The hook writes one for each call: nearly the whole trace, which is read again whenever a line is added.
        Only a call of the last hours says something: that its agent is still at work."""
        def look():
            studio_view._read.clear()
            with mock.patch.object(json, "loads", wraps=json.loads) as parsed:
                return self.build(), parsed.call_count
        self.gate("concept")
        before, parsed = look()
        self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "tool_name": "Read",
                                    "tool_input": {"file_path": str(self.game / "game.json")}})
        self.assertEqual([e["type"] for e in self.log()], ["gate.requested", "tool.used"])
        self.assertEqual(look(), (before, parsed + 1))  # the person's own call: it is read, and tells nothing
        with mock.patch.object(studio_view, "KNOWN_WORK", timedelta(seconds=-5)):  # as if it were long ago
            self.assertEqual(look(), (before, parsed))
            with open(self.events, "a", encoding="utf-8") as log:  # one in another form is parsed, and still not told
                log.write('{"type": "tool.used", "project": "demo", "summary": "Read"}\n')
            self.assertEqual(look(), (before, parsed + 1))

    def test_it_says_when_the_studio_was_at_work(self):
        """Two at once count once, a short breath is no rest, and whoever says nothing for long is not at work."""
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        at = lambda ago: studio_view._log_time(now - timedelta(minutes=ago))  # noqa: E731
        line = lambda ago, kind, agent="", session="s1": {"ts": at(ago), "type": kind, "data": {"session_id": session, "agent_id": agent}}  # noqa: E731
        turn = [line(300, "tool.used"), line(290, "agent.stopped")]  # one turn of the conversation, and then it rests
        two = [line(200, "agent.started", "a"), line(195, "agent.started", "b"), line(190, "tool.used", "a"), line(185, "agent.stopped", "b"),
               line(180, "agent.stopped", "a"), line(179, "tool.used"), line(170, "agent.stopped")]
        cut = [line(100, "agent.started", "c"), line(95, "tool.used", "c"), line(60, "tool.used", "c"), line(50, "agent.stopped", "c")]
        others = [dict(line(40, "ticket.moved")), dict(line(30, "tool.used"), data={}), dict(line(20, "tool.used"), ts="soon")]
        self.assertEqual(studio_view._worked(turn + two + cut + others), [[at(300), at(290)], [at(200), at(170)], [at(100), at(95)], [at(60), at(50)]])
        self.assertEqual(studio_view._worked([line(3000, "agent.started", "a"), line(2990, "agent.stopped", "a")]), [], "longer ago than it is known for every call")
        self.assertEqual(self.build()["worked"], [])

    def test_the_calls_of_a_whole_night_are_gone_through_once_and_not_at_each_question_of_the_page(self):
        """The page asks every three seconds. Those of 36 hours tell when somebody was at work, and nothing else needs more than the last six."""
        now, calls = datetime.now(timezone.utc), (20, 19.9, 2, 1.9)
        with open(self.events, "a", encoding="utf-8") as log:
            for hours in calls:
                log.write(json.dumps({"ts": studio_view._log_time(now - timedelta(hours=hours)), "type": "tool.used", "actor": "builder",
                                      "project": "demo", "data": {"session_id": "s1", "agent_id": "a"}}) + "\n")
        with mock.patch.object(studio_view, "_worked", wraps=studio_view._worked) as gone_through:
            self.assertEqual([len(self.build()["worked"]) for _ in range(3)], [2, 2, 2])
        self.assertEqual(gone_through.call_count, 1)
        self.assertEqual(len([e for e in studio_view.sound_events() if e["type"] == "tool.used"]), 2)

    def test_the_activity_begins_with_the_newest_and_says_who_did_it(self):
        for n in range(studio_view.RECENT + 1):
            self.emit("note", str(n), actor="builder")
        self.assertEqual([(e["summary"], e["actor"]) for e in self.demo()["recent"]],
                         [(str(n), "builder") for n in range(studio_view.RECENT, 0, -1)])

    def test_an_event_brings_the_facts_the_page_tells_in_its_own_words(self):
        """And nothing else of its data, which can be any size. What the person wrote at a gate comes whole."""
        self.call(ticket.new_ticket, self.game, "Move the piece")
        self.call(ticket.move_ticket, self.game, "T-0001", "blocked", reason="it waits")
        self.emit("gate.decided", "slice: approve", actor="human",
                  data={"gate": "slice", "decision": "approve", "note": "x" * 5000, "part": ["no text"], "reason": "z" * 5000, "more": "y" * 5000})
        decided, moved = self.demo()["recent"][:2]
        self.assertEqual(moved["facts"], {"to": "blocked", "title": "Move the piece", "reason": "it waits"})
        self.assertEqual(decided["facts"].pop("note"), "x" * 5000)
        self.assertEqual((decided["facts"]["gate"], decided["facts"]["decision"]), ("slice", "approve"))
        self.assertEqual(sorted(decided["facts"]), ["decision", "gate", "reason"])
        self.assertLess(len(json.dumps(decided)), 1500)

    def test_hostile_text_is_passed_on_as_text(self):
        rid = self.new(HOSTILE.replace("\ud83d", ""))
        req = self.fill(rid)
        self.set_game_json(title=HOSTILE)
        self.put(rid, dict(req, goal={"a": [1]}, answers="no list", done_when=[7, {"outcome": 5}], tickets=[7, "T-0001", "../T-0001"]))
        got = self.build()
        self.assertEqual(got["games"][0]["title"], HOSTILE)
        request = got["game"]["demo"]["requests"]["list"][0]
        self.assertEqual((request["goal"], request["answers"], request["done_when"], request["tickets"]),
                         ('{"a": [1]}', [], [{"outcome": "5", "check": "", "evidence": ""}], ["T-0001"]))
        self.assertFalse(request["ready"])

    def test_hostile_text_comes_back_unchanged_wherever_somebody_writes(self):
        text = HOSTILE + "\r\n<img src=x onerror=\"alert(1)\">\n"
        self.call(game_map.mark, self.game, "idea", "not-needed", "why")
        path = self.game / "game-map.json"
        path.write_text(path.read_text(encoding="utf-8").replace('"why"', json.dumps(text)), encoding="utf-8")
        rid = self.new()
        self.put(rid, dict(self.read(rid), ask=text))
        self.experiment("E-0001", "ran", question=text)
        self.events.write_text(json.dumps({"project": "demo", "type": "note", "actor": "human", "summary": text}) + "\n", encoding="utf-8")
        got = self.demo()
        self.assertEqual([next(r["reason"] for r in got["map"]["rows"] if r["id"] == "idea"), got["requests"]["list"][0]["ask"],
                          got["experiments"]["list"][0]["question"], got["recent"][0]["summary"]], [text] * 4)

    def test_a_very_long_text_is_cut_and_says_so(self):
        self.fill(self.new(), goal="x" * 100000)
        goal = self.demo()["requests"]["list"][0]["goal"]
        self.assertTrue(goal.endswith("... (cut here; the whole text is 100000 characters)"))
        self.assertLess(len(goal), 4100)
        self.emit("gate.requested", "x" * 100000, data={"gate": "concept"})
        self.assertLess(len(self.build()["waiting"][0]["text"]), 4100)


if __name__ == "__main__":
    unittest.main()
