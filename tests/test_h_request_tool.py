"""Tests for tools/request.py (C25): new, check, approve, reject, list, topics, facts, and
the tickets an approval creates; plus the C25 refusal event in tools/ticket.py.

Each test works on a copy of templates/godot-game in a temp dir, with STUDIO_ROOT and
STUDIO_EVENTS pointed there (the Base from studio_case), so the real log is never touched.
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
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "templates" / "godot-game"
SKILL = REPO / ".claude" / "skills" / "refine-request" / "SKILL.md"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base, a_run, answered  # noqa: E402
import catalog_schema  # noqa: E402
import checks  # noqa: E402
import factory_common  # noqa: E402
import project_facts  # noqa: E402
import records  # noqa: E402
import request as request_tool  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

DONE_WHEN = [
    {"outcome": "The play area has visible depth.", "check": "human", "evidence": "Playtest note with screenshots."},
    {"outcome": "At most two realtime lights exist.", "check": "godot-test",
     "evidence": "LightBudgetTests.AtMostTwoRealtimeLights"},
]
REALTIME = {"technique": "realtime-lights", "engine_name": "OmniLight3D with ShadowEnabled",
            "reason": "The level is created by code, so there is nothing to bake.", "cost": "medium"}
BAKED = {"technique": "baked-gi", "engine_name": "LightmapGI", "reason": "Looks best.", "cost": "medium"}


class ToolBase(Base):
    def setUp(self):
        super().setUp()
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):  # the person works alone here, whoever runs the tests (P6)
            os.environ.pop(name, None)
            self.env.pop(name, None)
        shutil.rmtree(self.game)
        shutil.copytree(TEMPLATE, self.game, ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))
        self.rdir = self.game / "requests"
        for folder in (self.rdir, self.game / "tickets"):
            folder.mkdir(exist_ok=True)

    # Fixture writers. These write files that belong to Godot, inside a temp dir only.
    def sub(self, rel, old, new):
        path = self.game / rel
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, (rel, old))
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

    def set_game_json(self, **fields):
        path = self.game / "game.json"
        game = dict(json.loads(path.read_text(encoding="utf-8")), **fields)
        path.write_text(json.dumps(game, indent=2) + "\n", encoding="utf-8", newline="\n")

    def use_renderer(self, name):
        """The game is drawn by another renderer: Godot's file and game.json both say so."""
        path = self.game / "project.godot"
        text = re.sub(r'\n\[rendering\]\n\nrenderer/rendering_method="[^"]*"\n', "", path.read_text(encoding="utf-8"))
        path.write_text(text + '\n[rendering]\n\nrenderer/rendering_method="%s"\n' % name, encoding="utf-8", newline="\n")
        self.set_game_json(renderer=name)

    def use_godot(self, version):
        """The game is moved to another version of Godot, in the three places that name it."""
        self.sub("Game.csproj", 'Sdk="Godot.NET.Sdk/4.8.0"', 'Sdk="Godot.NET.Sdk/%s"' % version)
        self.sub("project.godot", 'PackedStringArray("4.8",', 'PackedStringArray("%s",' % version.rpartition(".")[0])
        self.set_game_json(godot_version=version)

    def start_over(self):
        """The game before its first request: no request, no ticket, and nothing of either in the log."""
        for folder in (self.rdir, self.game / "tickets"):
            shutil.rmtree(folder, ignore_errors=True)
        self.events.unlink(missing_ok=True)

    def call(self, fn, *args, **kw):
        """Run fn, returning (result, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = fn(*args, **kw)
        return result, out.getvalue(), err.getvalue()

    def cli(self, *argv):
        return self.call(request_tool.main, list(argv))

    def events_of(self, kind):
        return [e for e in self.log() if e["type"] == kind]

    def path(self, rid):
        return self.rdir / (rid + ".json")

    def read(self, rid):
        return json.loads(self.path(rid).read_text(encoding="utf-8"))

    def put(self, rid, req):
        self.rdir.mkdir(exist_ok=True)
        text = req if isinstance(req, str) else json.dumps(req)
        self.path(rid).write_text(text, encoding="utf-8")

    def new(self, ask="better lighting"):
        rid, _, err = self.call(request_tool.new_request, self.game, ask)
        self.assertIsNotNone(rid, err)
        return rid

    def fill(self, rid, **over):
        """Complete a draft the way the skill would: id, ask, engine, facts and tickets stay."""
        req = self.read(rid)
        req.update(goal="The play area is easy to read and has some depth.", topic="lighting",
                   answers=[{"question": "During play, do any lights move?", "answer": "No"}],
                   choice=dict(REALTIME),
                   ruled_out=[{"technique": "baked-gi", "reason": "Nothing is in the scene file to bake."}],
                   done_when=[dict(d) for d in DONE_WHEN], needs_yes="nothing")
        req.update(over)
        self.put(rid, req)
        return req

    def approved(self, ask="better lighting", **over):
        rid = self.new(ask)
        self.fill(rid, **over)
        rc, _, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual(rc, 0, err)
        return rid

    def ticket_files(self):
        return sorted(p.name for p in (self.game / "tickets").glob("T-*.md"))

    def ticket_path(self, tid):
        return self.game / "tickets" / (tid + ".md")

    def ticket_text(self, tid):
        return self.ticket_path(tid).read_text(encoding="utf-8")

    def meta(self, tid):
        return ticket.split_front_matter(self.ticket_text(tid))[0]

    def stages(self):
        return {name[:-3]: self.meta(name[:-3]).get("stage") for name in self.ticket_files()}

    def failing_on(self, nth, error):
        """ticket.new_ticket, except that call number nth raises error after doing its work."""
        real, calls = ticket.new_ticket, []

        def new_ticket(*args, **kw):
            calls.append(1)
            tid = real(*args, **kw)
            if len(calls) == nth:
                raise error
            return tid
        return mock.patch.object(ticket, "new_ticket", new_ticket)

    def c25(self):
        return checks.check_c25(checks.Runner(self.game))

    def snapshot(self):
        """Every file under requests/ and tickets/, with its bytes."""
        return {str(p.relative_to(self.game)): p.read_bytes()
                for d in ("requests", "tickets") for p in sorted((self.game / d).rglob("*")) if p.is_file()}

    def assert_blocked(self, fn, rid, *needles):
        """fn(game, rid) is refused under C25: exit 1, the message, one event, nothing written."""
        before, blocked = self.snapshot(), len(self.events_of("control.blocked"))
        rc, out, err = self.call(fn, self.game, rid)
        self.assertEqual(rc, 1, err)
        self.assertIn("BLOCKED [C25]", err)
        for needle in needles:
            self.assertIn(needle, err)
        self.assertEqual(self.snapshot(), before, "a refusal wrote something")
        events = self.events_of("control.blocked")
        self.assertEqual(len(events), blocked + 1)
        last = events[-1]
        self.assertEqual((last["control"], last["status"], last["project"], last["data"]["request"]),
                         ("C25", "blocked", "godot-game", rid))
        for needle in needles:
            self.assertIn(needle, last["summary"])
        self.assertNotIn("Traceback", err)
        return last

    def assert_stopped(self, fn, rid, *needles):
        """fn(game, rid) fails without a control: exit 1, the message, no event, nothing written."""
        before, events = self.snapshot(), self.log()
        rc, out, err = self.call(fn, self.game, rid)
        self.assertEqual(rc, 1, err)
        for needle in needles:
            self.assertIn(needle, err)
        self.assertEqual(self.snapshot(), before, "a refusal wrote something")
        self.assertEqual(self.log(), events)
        self.assertEqual(out, "")


class NewTests(ToolBase):
    def test_new_creates_a_numbered_draft_with_facts(self):
        self.assertEqual(self.new("better lighting"), "R-0001")
        self.assertEqual(self.new("nicer camera"), "R-0002")
        req = self.read("R-0001")
        self.assertEqual((req["id"], req["status"], req["ask"], req["tickets"]),
                         ("R-0001", "draft", "better lighting", []))
        self.assertEqual(req["facts"]["renderer"], "forward_plus")
        self.assertIs(req["facts"]["has_scene_objects"], False)
        self.assertEqual(req["engine"]["name"], "godot")
        self.assertRegex(req["engine"]["editor_version"], r"^4\.8\.")
        self.assertEqual(req["engine"]["editor_version"], req["facts"]["editor_version"])
        self.assertEqual(request_schema.validate_game(self.game), [])
        created = self.events_of("request.created")
        self.assertEqual([(e["data"]["request"], e["data"]["ask"], e["project"], e["actor"]) for e in created],
                         [("R-0001", "better lighting", "godot-game", "human"),
                          ("R-0002", "nicer camera", "godot-game", "human")])

    def test_new_keeps_the_words_exactly_and_writes_plain_utf8(self):
        """But for the blank in front, which keeps a shell from reading them as an option or a path (CLAUDE.md)."""
        ask = "-b\u00e4ttre  \"ljus\", $5 `x`, \u5149 \U0001f4a1"
        rid = self.new(" " + ask)
        raw = self.path(rid).read_bytes()
        self.assertEqual(json.loads(raw.decode("utf-8"))["ask"], ask)
        self.assertIn("b\u00e4ttre".encode("utf-8"), raw)
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"}\n"))
        self.assertEqual([p.name for p in self.rdir.iterdir() if p.name != ".gdignore"], [rid + ".json"])

    def test_new_records_the_role_that_ran_it(self):
        os.environ["STUDIO_ROLE"] = "tech-lead"
        self.new()
        self.assertEqual(self.events_of("request.created")[0]["actor"], "tech-lead")

    def test_new_refuses_when_a_fact_cannot_be_read(self):
        (self.game / "project.godot").unlink()
        shutil.rmtree(self.game / "Assets" / "Scenes")
        rid, out, err = self.call(request_tool.new_request, self.game, "better lighting")
        self.assertIsNone(rid)
        self.assertIn("STOP cannot determine 'renderer'", err)
        self.assertIn("STOP cannot determine 'has_scene_objects'", err)
        self.assertEqual(list(self.rdir.glob("*.json")), [])
        self.assertEqual(self.log(), [])
        rc, out, err = self.cli("new", "--project-dir", str(self.game), "--ask", "better lighting")
        self.assertEqual((rc, out), (1, ""))

    def test_new_refuses_an_empty_ask(self):
        for ask in ("", "  \n\t", None, 7):
            rid, out, err = self.call(request_tool.new_request, self.game, ask)
            self.assertIsNone(rid, repr(ask))
            self.assertIn("STOP --ask must hold the person's words", err)
        self.assertEqual(list(self.rdir.glob("*.json")), [])
        self.assertEqual(self.log(), [])

    def test_new_numbers_after_the_highest_and_never_overwrites(self):
        self.put("R-0007", {"id": "R-0007", "status": "rejected", "ask": "x"})
        for name in ("R-12345.json", "R-9.json", "R-0009.json.bak", "R-0011.json.json", "notes.json", "R-\u0660\u0660\u0661\u0662.json"):
            (self.rdir / name).write_text("{}", encoding="utf-8")
        before = self.path("R-0007").read_bytes()
        self.assertEqual(self.new(), "R-0008")
        self.assertEqual(self.path("R-0007").read_bytes(), before)

    def test_new_retries_when_the_id_is_taken_meanwhile(self):
        self.put("R-0001", {"id": "R-0001", "status": "rejected", "ask": "x"})
        before = self.path("R-0001").read_bytes()
        real = request_tool.next_id
        answers = iter(["R-0001"])
        with mock.patch.object(request_tool, "next_id", lambda d: next(answers, None) or real(d)):
            self.assertEqual(self.new(), "R-0002")
        self.assertEqual(self.path("R-0001").read_bytes(), before)

    def test_new_with_half_a_character_writes_nothing(self):
        rid, out, err = self.call(request_tool.new_request, self.game, "brighter \ud83d please")
        self.assertEqual((rid, out, len(err.splitlines())), (None, "", 1))
        self.assertTrue(err.startswith("STOP cannot write "), err)
        self.assertEqual((list(self.rdir.glob("R-*")), self.log()), ([], []))
        self.assertEqual(self.new(), "R-0001")

    def test_new_stops_when_ids_run_out(self):
        self.put("R-9999", {"id": "R-9999", "status": "rejected", "ask": "x"})
        rid, out, err = self.call(request_tool.new_request, self.game, "more")
        self.assertIsNone(rid)
        self.assertIn("STOP R-9999 is taken, so there is no request id left", err)
        self.assertEqual(sorted(p.name for p in self.rdir.glob("*.json")), ["R-9999.json"])
        self.assertEqual(self.log(), [])

    def test_new_when_requests_is_not_a_directory(self):
        shutil.rmtree(self.rdir)
        self.rdir.write_text("not a directory", encoding="utf-8")
        rid, out, err = self.call(request_tool.new_request, self.game, "better lighting")
        self.assertIsNone(rid)
        self.assertIn("is not a directory, so the request cannot be written", err)
        self.assertEqual(self.rdir.read_text(encoding="utf-8"), "not a directory")
        self.assertEqual(self.log(), [])

    def test_new_creates_requests_dir_when_missing(self):
        shutil.rmtree(self.rdir)
        self.assertEqual(self.new(), "R-0001")
        self.assertEqual((self.rdir / ".gdignore").read_bytes(), b"")  # so that Godot leaves the folder alone

    def test_new_says_which_tickets_it_waits_for(self):
        """Such a draft lay on the list of what comes next all the time, although nothing could be done about it yet."""
        args = ("new", "--project-dir", str(self.game), "--ask", "a faster beam")
        code, _, err = self.cli(*args, "--waits-for", "T-0001", "../T-0002")
        self.assertEqual(code, 1)
        self.assertIn("--waits-for: this game has no ticket T-0001, ../T-0002", err)
        self.assertFalse(list(self.rdir.glob("*.json")))
        for tid in ("T-0001", "T-0002"):
            (self.game / "tickets").mkdir(exist_ok=True)
            (self.game / "tickets" / (tid + ".md")).write_text("---\nid: %s\nstage: ready\n---\n" % tid, encoding="utf-8")
        self.assertEqual(self.cli(*args, "--waits-for", "T-0001", "T-0002")[0], 0)
        self.assertEqual(self.read("R-0001")["waits_for"], ["T-0001", "T-0002"])
        self.assertEqual(self.cli(*args)[0], 0)
        self.assertNotIn("waits_for", self.read("R-0002"))
        self.assertIn("'waits_for' must be a list of ticket ids like T-0001", request_schema.validate(dict(self.read("R-0002"), waits_for="T-0001")))

    def test_new_cli_prints_only_the_id(self):
        rc, out, err = self.cli("new", "--project-dir", str(self.game), "--ask", "better lighting")
        self.assertEqual((rc, out, err), (0, "R-0001\n", ""))


class ApproveRefusalTests(ToolBase):
    def test_incomplete_draft(self):
        rid = self.new()
        last = self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved",
                                   "'goal' must be a non-empty string", "'choice' must be")
        self.assertIn("'goal' must be a non-empty string", last["data"]["problems"])
        self.assertEqual(self.read(rid)["status"], "draft")
        self.assertEqual(self.events_of("request.approved"), [])

    def test_technique_that_does_not_fit_the_project(self):
        rid = self.new()
        self.fill(rid, choice=dict(BAKED), ruled_out=[])
        self.assert_blocked(request_tool.approve, rid, "technique 'baked-gi' does not fit this project",
                            "has_scene_objects")

    def test_technique_or_topic_not_in_the_catalog(self):
        rid = self.new()
        self.fill(rid, choice=dict(REALTIME, technique="ray-tracing"))
        self.assert_blocked(request_tool.approve, rid, "technique 'ray-tracing' is not in catalog topic 'lighting'")
        self.fill(rid, topic="weather")
        self.assert_blocked(request_tool.approve, rid, "topic 'weather' is not in the godot catalog")

    def test_cost_must_be_the_catalogs(self):
        rid = self.new()
        self.fill(rid, choice=dict(REALTIME, cost="low"))
        self.assert_blocked(request_tool.approve, rid, "'choice.cost' must be 'medium'")

    def test_facts_changed_to_make_a_technique_fit(self):
        rid = self.new()
        facts = dict(self.read(rid)["facts"], has_scene_objects=True)
        self.fill(rid, choice=dict(BAKED), ruled_out=[], facts=facts)
        self.assert_blocked(request_tool.approve, rid, "'facts' must be what `request.py facts` prints",
                            "has_scene_objects is recorded as true but the project says false")

    def test_facts_must_match_exactly(self):
        rid = self.new()
        good = self.read(rid)["facts"]
        for facts, needle in ((dict(good, has_scene_objects=0), "has_scene_objects is recorded as 0"),
                              (dict(good, extra="x"), 'extra is recorded as "x" but the project says null'),
                              ({k: v for k, v in good.items() if k != "renderer"}, "renderer is recorded as null")):
            self.fill(rid, facts=facts)
            self.assert_blocked(request_tool.approve, rid, needle)

    def test_engine_must_be_what_the_project_says(self):
        rid = self.new()
        for engine in ({"name": "godot", "editor_version": "4.3.0"},
                       {"name": "unity", "editor_version": self.read(rid)["engine"]["editor_version"]}):
            self.fill(rid, engine=engine, topic="uncatalogued")
            self.assert_blocked(request_tool.approve, rid, "'engine' must be {", "as the project says")

    def test_project_facts_unreadable_at_approval(self):
        rid = self.new()
        self.fill(rid)
        (self.game / "project.godot").unlink()
        self.assert_blocked(request_tool.approve, rid, "the project facts cannot be read",
                            "cannot determine 'renderer'")

    def test_draft_that_already_lists_tickets(self):
        rid = self.new()
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "tickets" / "T-0001.md").write_text("---\nid: T-0001\n---\n", encoding="utf-8")
        self.fill(rid, tickets=["T-0001"])
        self.assert_blocked(request_tool.approve, rid, "'tickets' must be empty before approval")

    def test_id_that_differs_from_the_file_name(self):
        rid = self.new()
        self.fill(rid, id="R-0007")
        self.assert_blocked(request_tool.approve, rid, "'id' must match the file name R-0001.json")

    def test_approving_twice(self):
        rid = self.approved()
        self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved: it is already approved")
        self.assertEqual(len(self.events_of("request.approved")), 1)

    def test_only_a_draft_can_be_approved(self):
        rid = self.new()
        for status in ("rejected", "superseded", "Draft", None, ["draft"]):
            self.fill(rid, status=status)
            self.assert_blocked(request_tool.approve, rid,
                                "its status is %s and only a draft can be approved" % json.dumps(status))
        self.assertEqual(self.events_of("request.approved"), [])

    def test_supersedes_must_name_an_approved_request(self):
        self.put("R-0001", {"id": "R-0001", "status": "draft", "ask": "x"})
        self.put("R-0002", "{broken")
        rid = self.new()
        self.assertEqual(rid, "R-0003")
        self.fill(rid, supersedes="R-0001")
        self.assert_blocked(request_tool.approve, rid, "supersedes R-0001, which is not an approved request")
        for sup in ("R-0002", "R-0009"):
            self.fill(rid, supersedes=sup)
            self.assert_blocked(request_tool.approve, rid,
                                "supersedes %s, which does not exist or cannot be read" % sup)
        for sup in (rid, "../R-0001", 7):
            self.fill(rid, supersedes=sup)
            self.assert_blocked(request_tool.approve, rid, "'supersedes' must be the id of a different request")

    def test_unknown_id(self):
        self.new()
        self.assert_stopped(request_tool.approve, "R-0099", "STOP No such request:", "R-0099.json")

    def test_id_that_is_not_shaped_like_an_id(self):
        # A complete draft sits exactly where each bad id would resolve, so only the id
        # rule stands between the value and an approval.
        rid = self.new()
        good = self.fill(rid)
        (self.rdir / "sub").mkdir()
        outside = self.tmp / "elsewhere" / "R-0001"
        outside.parent.mkdir()
        bad = ("../R-0001", "sub/R-0001", "./R-0001", str(outside), "r-0001", "R-1", "R-00001",
               "R-0001.json", " R-0001", "R-0001\n", "T-0001", "R-000a", "")
        for ref in bad:
            try:
                (self.rdir / (ref + ".json")).write_text(json.dumps(dict(good, id=ref)), encoding="utf-8")
            except (OSError, ValueError):
                pass
        for ref in bad:
            for fn in (request_tool.approve, request_tool.reject):
                self.assert_stopped(fn, ref, "STOP %r is not a request id. Use the form R-0001." % ref)

    def test_broken_request_file(self):
        self.put("R-0001", "{not json")
        self.put("R-0002", json.dumps(["approved"]))
        self.rdir.joinpath("R-0003.json").write_bytes(b"\xff\xfe\x00bad")
        self.put("R-0004", "[" * 100000)
        for fn in (request_tool.approve, request_tool.reject):
            self.assert_stopped(fn, "R-0001", "STOP R-0001.json is not valid JSON")
            self.assert_stopped(fn, "R-0002", "STOP R-0002.json must hold a JSON object")
            self.assert_stopped(fn, "R-0003", "STOP R-0003.json is not valid JSON")
            self.assert_stopped(fn, "R-0004", "STOP R-0004.json is not valid JSON")

    def test_game_dir_that_does_not_exist(self):
        missing = self.tmp / "nope"
        for argv in (["approve", "R-0001"], ["reject", "R-0001"], ["check"], ["list"], ["topics"], ["facts"],
                     ["new", "--ask", "x"]):
            rc, out, err = self.cli(argv[0], "--project-dir", str(missing), *argv[1:])
            self.assertEqual((rc, out), (1, ""), argv)
            self.assertIn("holds no game.json, so it is no game's folder", err, argv)
        self.assertFalse(missing.exists())
        self.assertEqual(self.log(), [])


class OutcomeWordingTests(ToolBase):
    """Defect 1: an outcome that cannot be found again in a ticket is refused before any ticket exists."""

    COMMENTS = [{"outcome": "fps <!-- above 60", "check": "human", "evidence": "e"},
                {"outcome": "no tearing --> ever", "check": "measure", "evidence": "e"},
                {"outcome": "sim ok", "check": "sim-test", "evidence": "e"}]
    MESSAGE = "done_when[%d]: 'outcome' must not contain '<!--' or '-->'; say it without those characters"

    def test_check_and_approve_refuse_comment_syntax_in_an_outcome(self):
        rid = self.new()
        self.fill(rid, done_when=self.COMMENTS)
        rc, out, err = self.cli("check", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, out, err), (1, "PROBLEM R-0001: %s\nPROBLEM R-0001: %s\n"
                                          % (self.MESSAGE % 0, self.MESSAGE % 1), ""))
        self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved", self.MESSAGE % 0, self.MESSAGE % 1)
        self.assertEqual(self.ticket_files(), [])
        self.assertEqual(self.read(rid)["status"], "draft")

    def test_an_outcome_that_is_only_a_comment_is_refused(self):
        rid = self.new()
        self.fill(rid, done_when=[{"outcome": "<!-- hidden -->", "check": "sim-test", "evidence": "e"},
                                  {"outcome": "sim ok", "check": "sim-test", "evidence": "e"}])
        self.assert_blocked(request_tool.approve, rid, self.MESSAGE % 0)

    def test_two_outcomes_that_read_the_same_are_refused(self):
        rid = self.new()
        self.fill(rid, done_when=[dict(DONE_WHEN[1]), dict(DONE_WHEN[1], check="sim-test")])
        self.assert_blocked(request_tool.approve, rid, "done_when[1]: 'outcome' cannot be told apart from "
                                                       "done_when[0]'s in a ticket; word one of them differently")

    def test_an_approved_request_that_already_holds_one_is_not_given_more_tickets(self):
        rid = self.approved()
        req = self.read(rid)
        req["done_when"][0]["outcome"] = "depth <!-- visible"
        self.put(rid, req)
        self.assert_blocked(request_tool.make_tickets, rid, "R-0001 cannot have tickets made", self.MESSAGE % 0)
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])

    def test_what_approve_writes_is_what_the_contract_looks_for(self):
        done = [{"outcome": "  Odd   spacing\tkept (really) ", "check": "sim-test", "evidence": "a\nb (c)"},
                {"outcome": "- starts like a list item", "check": "measure", "evidence": "x"},
                {"outcome": "ends in a bracket (human: no)", "check": "human", "evidence": "y"}]
        rid = self.approved(done_when=done)
        self.assertIn("- [ ] Odd spacing kept (really) (sim-test: a b (c))\n", self.ticket_text("T-0001"))
        self.assertIn("- [ ] - starts like a list item (measure: x)\n", self.ticket_text("T-0002"))
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(self.call(request_tool.make_tickets, self.game, rid),
                         (0, "R-0001 already has tickets: T-0001, T-0002\n", ""))


class ApproveTests(ToolBase):
    def test_approve(self):
        rid = self.new()
        filled = self.fill(rid)
        rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: approved\n", out)
        req = self.read(rid)
        self.assertEqual(req["status"], "approved")
        self.assertEqual({k: v for k, v in req.items() if k not in ("status", "tickets", "approved_content")},
                         {k: v for k, v in filled.items() if k not in ("status", "tickets")})
        self.assertEqual(req["approved_content"], request_schema.content_digest(filled))
        raw = self.path(rid).read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"}\n"))
        self.assertEqual([p.name for p in self.rdir.iterdir() if p.suffix == ".tmp"], [])
        self.assertEqual(request_schema.validate_game(self.game), [])
        (event,) = self.events_of("request.approved")
        self.assertEqual((event["actor"], event["project"], event["data"]["request"], event["data"]["topic"],
                          event["data"]["technique"]),
                         ("human", "godot-game", rid, "lighting", "realtime-lights"))
        self.assertEqual(self.events_of("control.blocked"), [])

    def test_a_wish_that_nobody_would_build_is_not_approved(self):
        """All that came of it would be a playtest, which is the person's own to play. It is said before the yes, whatever it costs."""
        human = {"outcome": "It looks right.", "check": "human", "evidence": "Playtest note."}
        measured = {"outcome": "It stays fast.", "check": "measure", "evidence": "Recorded at the playtest."}
        seen = {"outcome": "The light is on.", "check": "godot-test", "evidence": "A test in Godot that reads it."}
        why = ("'done_when' needs at least one outcome that a test can see (sim-test or godot-test): "
               "only these become work for a builder")
        for choice in (REALTIME, dict(REALTIME, technique="ambient-and-skybox", cost="none")):
            for done in ([human], [measured], [human, measured]):
                rid = self.new()
                self.fill(rid, choice=choice, done_when=done)
                self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid), (1, "PROBLEM %s: %s\n" % (rid, why), ""))
                self.assert_blocked(request_tool.approve, rid, rid + " cannot be approved: " + why)
            self.fill(rid, choice=choice, done_when=[human, measured, seen])
            self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
            self.assertIn("godot-test", [self.meta(t)["kind"] for t in self.read(rid)["tickets"]])

    def test_the_persons_yes_and_no_are_recorded_as_the_persons(self):
        for role in (None, "", "human", " Human "):
            os.environ.pop("STUDIO_ROLE", None)
            if role is not None:
                os.environ["STUDIO_ROLE"] = role
            self.approved("better lighting for %s" % role)
            self.assertEqual(self.events_of("request.approved")[-1]["actor"], "human")
            other = self.new("more juice")
            self.assertEqual(self.call(request_tool.reject, self.game, other)[0], 0)
            self.assertEqual(self.events_of("request.rejected")[-1]["actor"], "human")

    def test_no_agent_says_yes_or_no(self):
        """P6: whoever the agent is, the decision is refused, nothing is written, and the log says who tried."""
        rid = self.new()
        self.fill(rid)
        for role in ("designer", "tech-lead", "qa", "producer", "reviewer", " QA "):
            os.environ["STUDIO_ROLE"] = role
            for fn, what in ((request_tool.approve, "The approval of R-0001"), (request_tool.reject, "The rejection of R-0001")):
                last = self.assert_blocked(fn, rid, what + " is for the person alone", role.strip().lower())
                self.assertEqual(last["actor"], role.strip().lower())
        self.assertEqual(self.events_of("request.approved") + self.events_of("request.rejected"), [])

    def test_where_the_guards_do_not_run_nobody_can_tell_an_agent_from_the_person(self):
        """Inside Claude Code a command counts as the person's only when the studio's hooks run in that session."""
        rid = self.new()
        self.fill(rid)
        os.environ["CLAUDECODE"] = "1"  # and no mark of this session's hooks
        for fn in (request_tool.approve, request_tool.reject):
            self.assert_blocked(fn, rid, "of R-0001 is for the person alone", "guards")
        with mock.patch.object(factory_common, "guards_seen", return_value=None):
            self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)

    def test_an_agents_own_command_is_refused_as_a_script(self):
        rid = self.new()
        self.fill(rid)
        before = self.snapshot()
        for cmd in ("approve", "reject"):  # --as is what the hook puts into an agent's command
            done = subprocess.run([sys.executable, str(REPO / "tools" / "request.py"), "--as", "qa/T-0001", cmd,
                                   "--project-dir", str(self.game), rid], capture_output=True, text=True, env=self.env)
            self.assertEqual((done.returncode, done.stdout), (1, ""), done.stderr)
            self.assertIn("BLOCKED [C25]", done.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([e["actor"] for e in self.events_of("control.blocked")], ["qa", "qa"])

    def test_a_role_that_names_no_role_is_refused_as_the_builder(self):
        """A misspelt STUDIO_ROLE must not lift a rule: it is held to the builder's (factory_common.current_role)."""
        for role in ("nobody-known", "bu ilder"):
            os.environ["STUDIO_ROLE"] = role
            rid, out, err = self.call(request_tool.new_request, self.game, "better lighting")
            self.assertIsNone(rid)
            self.assertTrue(err.startswith("BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit "
                                           "requests/ (request.py new)"), err)
            event = self.events_of("control.blocked")[-1]
            self.assertEqual((event["actor"], event["control"], event["data"]["studio_role"]), ("builder", "C3", role))
        self.assertEqual(list(self.rdir.glob("R-*.json")), [])

    def test_braces_in_the_ask_and_outcomes_reach_the_tickets_unchanged(self):
        done = [{"outcome": "Shows {kind} and {{stage}}.", "check": "godot-test", "evidence": "{id}Tests.{title}"},
                {"outcome": "Feels {request_ref}.", "check": "human", "evidence": "Note {spec_ref}."}]
        rid = self.approved("make {kind} {{stage}} better", goal="It is a better {kind} {{stage}}.", done_when=done,
                            ruled_out=[{"technique": "baked-gi", "reason": "{title} {id}"}])
        first, second = self.read(rid)["tickets"]
        texts = [(self.game / "tickets" / (t + ".md")).read_text(encoding="utf-8") for t in (first, second)]
        metas = [ticket.split_front_matter(t)[0] for t in texts]
        self.assertEqual([m["title"] for m in metas],
                         ["Shows {kind} and {{stage}}.", "Playtest: It is a better {kind} {{stage}}."])
        self.assertEqual([(m["stage"], m["kind"], m["request_ref"]) for m in metas],
                         [("backlog", "godot-test", rid), ("backlog", "playtest", rid)])
        self.assertIn("- [ ] Shows {kind} and {{stage}}. (godot-test: {id}Tests.{title})\n", texts[0])
        self.assertIn("- [ ] Feels {request_ref}. (human: Note {spec_ref}.)\n", texts[1])
        self.assertIn("- Do not use baked-gi: {title} {id}\n", texts[0])
        self.assertIn("\n# %s: Playtest: It is a better {kind} {{stage}}.\n" % second, texts[1])

    def test_uncatalogued_topic_can_be_approved(self):
        self.approved("weather", topic="uncatalogued", choice=dict(REALTIME, technique="rain-particles"))

    def test_approve_and_supersede(self):
        first = self.approved()
        second = self.approved("even better lighting", supersedes=first)
        old = self.read(first)
        self.assertEqual((old["status"], old["ask"], old["choice"]), ("superseded", "better lighting", REALTIME))
        self.assertEqual(self.read(second)["status"], "approved")
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(len(self.events_of("request.approved")), 2)

    def test_failed_write_leaves_both_requests_as_they_were(self):
        first = self.approved()
        second = self.new("even better lighting")
        self.fill(second, supersedes=first)
        before, approved = self.snapshot(), len(self.events_of("request.approved"))
        real = request_tool._replace
        state = {"failed": False}

        def fail_once_on_new(path, data):
            if path.name == second + ".json" and not state["failed"]:
                state["failed"] = True
                raise OSError("disk full")
            real(path, data)

        with mock.patch.object(request_tool, "_replace", fail_once_on_new):
            rc, out, err = self.call(request_tool.approve, self.game, second)
        self.assertEqual(rc, 1)
        self.assertTrue(state["failed"])
        self.assertIn("STOP R-0002 was not approved:", err)
        self.assertIn("disk full", err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.events_of("request.approved")), approved)


class RejectTests(ToolBase):
    def test_reject_a_draft(self):
        rid = self.new("more juice")
        rc, out, err = self.call(request_tool.reject, self.game, rid)
        self.assertEqual((rc, out, err), (0, "R-0001: rejected\n", ""))
        req = self.read(rid)
        self.assertEqual((req["status"], req["ask"]), ("rejected", "more juice"))
        self.assertEqual(request_schema.validate_game(self.game), [])
        (event,) = self.events_of("request.rejected")
        self.assertEqual((event["data"], event["project"]), ({"request": rid}, "godot-game"))
        self.assertEqual((event["summary"], "reject_reason" in req, self.events_of("wish.made")), ("R-0001 rejected", False, []))  # nothing to take up

    def test_what_the_person_says_with_a_no_is_kept_and_becomes_a_wish(self):
        rid = self.new("a parrot")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(request_tool.main(["reject", "--project-dir", str(self.game), rid, "--reason", " Not so,\nbut smaller "]), 0)
        self.assertEqual(self.read(rid)["reject_reason"], "Not so,\nbut smaller")
        self.assertEqual(request_schema.validate_game(self.game), [])
        (no,), (said,) = self.events_of("request.rejected"), self.events_of("wish.made")
        self.assertEqual((no["summary"], no["data"]), ("R-0001 rejected: Not so, but smaller", {"request": rid, "reason": "Not so,\nbut smaller"}))
        self.assertEqual((said["actor"], said["project"], said["data"]["text"], said["data"]["about"]), ("human", "godot-game", "Not so,\nbut smaller", rid))
        self.assertEqual(out.getvalue(), "R-0001: rejected\nR-0001: what was said with it is the wish %s: Not so, but smaller\n" % said["data"]["wish"])

    def test_blank_words_with_a_no_are_none(self):
        rid = self.new()
        self.assertEqual(self.call(request_tool.reject, self.game, rid, None, None, " \n")[:2], (0, "R-0001: rejected\n"))
        self.assertEqual(("reject_reason" in self.read(rid), self.events_of("wish.made")), (False, []))

    def test_what_stood_in_the_draft_does_not_pass_for_the_persons_words(self):
        rid = self.new()
        self.put(rid, dict(self.read(rid), reject_reason="add a shop"))
        self.assertEqual(self.call(request_tool.reject, self.game, rid)[0], 0)
        self.assertNotIn("reject_reason", self.read(rid))

    def test_words_that_no_wish_can_hold_leave_the_request_open(self):
        rid = self.new()
        for reason in ("x" * 5001, "\ud83d"):
            rc, _, err = self.call(request_tool.reject, self.game, rid, None, None, reason)
            self.assertEqual((rc, err.startswith("STOP R-0001 was not rejected: "), self.read(rid)["status"]), (1, True, "draft"))
        self.assertEqual(self.events_of("request.rejected"), [])

    def test_a_no_stands_when_its_words_cannot_become_a_wish(self):
        rid = self.new()
        for error in (request_tool.wish.Refused("no room"), records.Busy("no room"), OSError("no room")):
            self.put(rid, dict(self.read(rid), status="draft"))
            with mock.patch.object(request_tool.wish, "make", side_effect=error):
                rc, out, _ = self.call(request_tool.reject, self.game, rid, None, None, "smaller")
            self.assertEqual((rc, self.read(rid)["status"], self.read(rid)["reject_reason"]), (0, "rejected", "smaller"))
            self.assertIn("it did not become a wish: no room", out)

    def test_an_approved_request_cannot_be_rejected(self):
        rid = self.approved()
        self.assert_blocked(request_tool.reject, rid, "R-0001 cannot be rejected: it is approved",
                            "approve a new request that supersedes it")
        self.assertEqual(self.read(rid)["status"], "approved")
        self.assertEqual(self.events_of("request.rejected"), [])

    def test_only_a_draft_can_be_rejected(self):
        rid = self.new()
        self.assertEqual(self.call(request_tool.reject, self.game, rid)[0], 0)
        self.assert_blocked(request_tool.reject, rid,
                            'R-0001 cannot be rejected: its status is "rejected" and only a draft can be rejected')
        self.put(rid, dict(self.read(rid), status="superseded"))
        self.assert_blocked(request_tool.reject, rid, 'its status is "superseded"')
        self.assertEqual(len(self.events_of("request.rejected")), 1)

    def test_unknown_id(self):
        self.assert_stopped(request_tool.reject, "R-0099", "STOP No such request:", "R-0099.json")

    def test_failed_write_changes_nothing(self):
        rid = self.new()
        before = self.snapshot()
        with mock.patch.object(request_tool, "_replace", side_effect=OSError("disk full")):
            rc, out, err = self.call(request_tool.reject, self.game, rid)
        self.assertEqual(rc, 1)
        self.assertIn("STOP R-0001 was not rejected: cannot write the request: disk full", err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("request.rejected"), [])


    def test_a_write_that_fails_part_way_leaves_the_old_file_whole(self):
        rid = self.new()
        before = self.snapshot()
        for fn in (request_tool.reject, request_tool.approve):
            self.fill(rid)
            before = self.snapshot()
            with mock.patch("os.replace", side_effect=OSError("disk full")):
                rc, out, err = self.call(fn, self.game, rid)
            self.assertEqual(rc, 1, fn.__name__)
            self.assertIn("disk full", err)
            self.assertEqual(self.snapshot(), before)  # the old bytes, and no temp file left behind
        self.assertEqual(self.events_of("request.rejected") + self.events_of("request.approved"), [])


class GivenUpOnTheDashboardTests(ToolBase):
    def test_in_a_run_a_draft_is_rejected_with_the_persons_answer_about_it(self):
        """Else the studio asks about a draft that nobody wants any more for ever."""
        slug, rid = ticket.slug_of(self.game), self.new("more juice")
        with a_run():
            other, right = answered(slug, "%s R-0099" % slug), answered(slug, "%s %s" % (slug, rid))
            for more, code in ([], 1), (["--answer", other], 1), (["--answer", right], 0):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(request_tool.main(["reject", "--project-dir", str(self.game), rid, *more]), code, more)
        event = [e for e in self.log() if e["type"] == "request.rejected"][-1]
        self.assertEqual((event["actor"], event["data"]), ("human", {"request": rid, "answer": right}))

    def test_in_a_run_nobody_puts_words_into_the_persons_mouth(self):
        slug, rid = ticket.slug_of(self.game), self.new("more juice")
        with a_run(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            right, no = answered(slug, "%s %s" % (slug, rid)), ["reject", "--project-dir", str(self.game), rid, "--reason", "smaller"]
            self.assertEqual(request_tool.main(no), 1)
            with self.assertRaises(SystemExit):
                request_tool.main(no + ["--answer", right])
        self.assertEqual((self.read(rid)["status"], self.events_of("wish.made")), ("draft", []))


class WhatWasReadTests(ToolBase):
    """`--expect` (C25, P6): a yes or a no counts for the record that was read, and for no other."""

    def test_the_record_that_was_read_is_decided(self):
        for decision, status in (("approve", "approved"), ("reject", "rejected")):
            rid = self.new()
            seen = records.fingerprint(self.fill(rid))
            rc, _, err = self.cli(decision, "--project-dir", str(self.game), rid, "--expect", seen)
            self.assertEqual((rc, self.read(rid)["status"]), (0, status), err)

    def test_one_that_changed_since_is_refused_and_left_as_it_is(self):
        rid = self.new()
        seen = records.fingerprint(self.fill(rid))
        for changed in ({"goal": "Something else."}, {"done_when": list(reversed(DONE_WHEN))}, {"part": "core-loop"}, {"extra": 1}):
            self.fill(rid, **changed)
            for fn, word in ((request_tool.approve, "approved"), (request_tool.reject, "rejected")):
                self.assert_blocked(lambda game, r: fn(game, r, expect=seen), rid,
                                    "%s cannot be %s: it changed after it was read" % (rid, word))
        self.assertEqual(self.read(rid)["status"], "draft")

    def test_only_what_it_says_counts_and_not_how_it_is_laid_out(self):
        rid = self.new()
        req = self.fill(rid)
        self.path(rid).write_text(json.dumps(req, indent=7, sort_keys=True), encoding="utf-8-sig")
        self.assertEqual(self.call(request_tool.approve, self.game, rid, expect=records.fingerprint(req))[0], 0)

    def test_a_fingerprint_is_made_of_anything_json_can_hold(self):
        for value in (None, {}, [1.5, True, "half \ud83d", "\u65e5"], {"b": {"d": 1, "c": [2]}, "a": ""}):
            self.assertRegex(records.fingerprint(value), r"^[0-9a-f]{64}$")
        self.assertEqual(len({records.fingerprint(v) for v in (1, "1", [1], {"1": 1}, True, None)}), 6)


class WhatWasApprovedTests(ToolBase):
    """The yes counts for what it was given to: `approve` keeps the digest of the record's content, and tickets are made
    for nothing else."""

    def test_a_status_written_by_hand_makes_no_tickets(self):
        rid = self.new()
        self.put(rid, dict(self.fill(rid), status="approved"))
        for role in (None, "qa"):
            if role:
                os.environ["STUDIO_ROLE"] = role
            self.assert_blocked(request_tool.make_tickets, rid, "R-0001 cannot have tickets made: it says that it is approved, "
                                                                "but `request.py approve` did not write that")
        os.environ.pop("STUDIO_ROLE")
        rc, out, err = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual((rc, err), (1, ""))
        self.assertNotIn("request.py tickets", out)  # nothing on the screen may make the tickets that nobody wanted
        self.put(rid, dict(self.read(rid), status="draft"))  # what the message says
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))

    def test_an_outcome_written_in_after_the_yes_gets_no_ticket(self):
        rid = self.approved()
        shop = {"outcome": "The game has a shop.", "check": "human", "evidence": "Playtest note."}
        self.put(rid, dict(self.read(rid), done_when=DONE_WHEN + [shop]))
        self.assert_blocked(request_tool.make_tickets, rid, "R-0001 cannot have tickets made: it was changed after the person "
                                                            "approved it")
        rc, out, err = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual((rc, out, err), (1, "PROBLEM R-0001: was changed after the person approved it: put it back as it was, or "
                                             "let the person approve a new request that supersedes it\n", ""))
        self.put(rid, dict(self.read(rid), done_when=DONE_WHEN))
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))

    def test_check_names_the_version_that_approve_can_be_held_to(self):
        rid, check = self.new(), ("check", "--project-dir", str(self.game), "R-0001", "--fingerprint")
        self.assertNotIn("fingerprint", self.cli(*check)[1])  # not ready: there is nothing to decide yet
        seen = records.fingerprint(self.fill(rid))
        self.assertEqual(self.cli(*check), (0, "R-0001: ready to approve\nR-0001: fingerprint %s\n" % seen, ""))
        self.fill(rid, goal="Everything glows.")
        self.assert_blocked(lambda game, r: self.cli_rc("approve", "--project-dir", str(game), r, "--expect", seen), rid,
                            "it changed after it was read")
        self.fill(rid)
        self.assertEqual(self.cli("approve", "--project-dir", str(self.game), rid, "--expect", seen)[0], 0)

    def cli_rc(self, *argv):
        return request_tool.main(list(argv))

    def test_a_draft_written_over_an_approval_is_not_approved_a_second_time(self):
        rid = self.new()
        draft = self.fill(rid)
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
        whole = self.path(rid).read_bytes()
        for tickets in ([], ["T-0001"]):  # an agent that still had the draft open writes it once more
            self.put(rid, dict(draft, goal="Softer light.", tickets=tickets))
            self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved: tickets were made for it already "
                                                           "(T-0001, T-0002), so it was approved once and then written over")
            rc, out, err = self.cli("check", "--project-dir", str(self.game))
            self.assertEqual((rc, err), (1, ""))
            self.assertIn("PROBLEM R-0001: is a draft, but tickets were made for it already (T-0001, T-0002)", out)
            self.assertIn("DRAFT R-0001: not ready to approve (1 thing missing)", out)
        self.path(rid).write_bytes(whole)  # the first way out
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))
        self.put(rid, draft)  # and the second one
        self.assertEqual(self.call(request_tool.reject, self.game, rid)[0], 0)
        for tid in ("T-0001", "T-0002"):
            self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "blocked")[0], 0)
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))


class Gone(BaseException):
    """Stands for a program that is ended from outside: nothing that would tidy up gets to run."""


class CutOffTests(ToolBase):
    """An approval that is stopped half way. Ended from outside, it leaves something that `check` sees and one command
    finishes; with Ctrl-C it is undone like after any other failure."""

    @contextlib.contextmanager
    def stopped_after(self, nth, error):
        """Raise error right after change number nth on the disk: a file put in its place, a file made, an event written."""
        seen = []

        def after(real):
            def go(*args, **kw):
                result = real(*args, **kw)
                seen.append(1)
                if len(seen) == nth:
                    raise error
                return result
            return go
        with mock.patch("os.replace", after(os.replace)), mock.patch.object(records, "write_new", after(records.write_new)), \
                mock.patch.object(factory_common, "emit", after(factory_common.emit)):
            yield

    def test_one_command_finishes_a_replacing_approval_wherever_it_ended(self):
        finish = ("tickets", "--project-dir", str(self.game), "R-0002")
        for nth in range(1, 40):
            self.start_over()
            first = self.approved()
            second = self.new("even better lighting")
            self.fill(second, supersedes=first)
            try:
                with self.stopped_after(nth, Gone()):
                    self.assertEqual(self.call(request_tool.approve, self.game, second)[0], 0)
                break  # it was through before change nth
            except Gone:
                pass
            with self.subTest(ended_after_change=nth):
                over = self.read(first)["status"] == "superseded"  # the last file that is written
                rc, out, _ = self.cli("check", "--project-dir", str(self.game))
                self.assertEqual(rc, 0 if over else 1, out)
                self.assertEqual([line for line in out.splitlines() if "`request.py tickets R-0002`" not in line],
                                 ["requests ok"] if over else [])
                self.assertEqual(self.cli(*finish)[0], 0)
                self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))
                self.assertEqual([self.read(r)["status"] for r in (first, second)], ["superseded", "approved"])
                self.assertEqual(self.stages(), {"T-0001": "blocked", "T-0002": "blocked", "T-0003": "backlog", "T-0004": "backlog"})
                self.assertEqual(self.cli(*finish), (0, "R-0002 already has tickets: T-0003, T-0004\n", ""))
        self.assertGreater(nth, 12)

    def test_ctrl_c_is_undone(self):
        for nth in range(1, 40):
            self.start_over()
            rid = self.new()
            self.fill(rid)
            before = self.snapshot()
            try:
                with self.stopped_after(nth, KeyboardInterrupt()):
                    rc, out, err = self.cli("approve", "--project-dir", str(self.game), rid)
            except KeyboardInterrupt:
                self.fail("nothing caught the Ctrl-C after change %d" % nth)
            if rc == 0:
                break
            with self.subTest(stopped_after_change=nth):
                self.assertEqual(rc, 1)
                self.assertNotIn("Traceback", err)
                if self.events_of("request.approved"):  # done and logged: nothing is left to undo
                    self.assertIn("STOP R-0001: stopped with Ctrl-C; `request.py check` says whether something is left to do", err)
                    self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))
                    continue
                self.assertIn("STOP R-0001 was not approved: ", err)
                self.assertIn("stopped with Ctrl-C", err)
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
        self.assertGreater(nth, 7)

    def test_a_replaced_request_that_cannot_be_written_is_reported_with_the_way_on(self):
        first = self.approved()
        second = self.new("even better lighting")
        self.fill(second, supersedes=first)
        real = request_tool._replace

        def held(path, data):
            if path.name == first + ".json":
                raise PermissionError(13, "another program holds it")
            real(path, data)
        with mock.patch.object(request_tool, "_replace", held):
            rc, out, err = self.call(request_tool.approve, self.game, second)
        self.assertEqual((rc, err), (0, ""))  # the person's yes stands
        self.assertIn("R-0002: approved\n", out)
        self.assertIn("run `request.py tickets R-0002` when it can\n", out)
        self.assertEqual(self.events_of("request.superseded"), [])
        rc, out, err = self.call(request_tool.make_tickets, self.game, second)
        self.assertEqual((rc, out, err), (0, "R-0002 already has tickets: T-0003, T-0004\nR-0001: superseded by R-0002\n"
                                             "R-0001: T-0001 was already blocked\nR-0001: T-0002 was already blocked\n", ""))
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))

    def test_tickets_of_a_replaced_request_that_were_opened_again_are_blocked_again(self):
        first = self.approved()
        second = self.approved("even better lighting", supersedes=first)
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0002", "backlog")[0], 0)
        rc, out, _ = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual((rc, out), (1, "PROBLEM R-0001: is superseded, but still has open tickets (T-0002); run `request.py "
                                        "tickets R-0002` to block them\n"))
        self.assertEqual(self.call(request_tool.make_tickets, self.game, second)[0], 0)
        self.assertEqual(self.stages()["T-0002"], "blocked")


class NotInTheLogTests(ToolBase):
    """What was done and did not get into the event log is said, on the way that reaches the person: the page shows them
    what a command that went well wrote on stdout."""

    def held(self):
        self.events.unlink(missing_ok=True)
        self.events.mkdir()  # stands for a log that another program holds, or a disk that is full

    def test_every_decision_says_that_it_is_not_in_the_log(self):
        said = "%s: this counts, but it is not in the event log: "
        first, other = self.approved(), self.new("more juice")
        self.held()
        rid, out, err = self.call(request_tool.new_request, self.game, "even better lighting")
        self.assertEqual((rid, out), ("R-0003", ""))
        self.assertTrue(err.startswith(said % rid), err)  # `new` prints the id alone on stdout
        rc, out, err = self.call(request_tool.reject, self.game, other)
        self.assertEqual((rc, err, out.splitlines()[0]), (0, "", "R-0002: rejected"))
        self.assertTrue(out.splitlines()[1].startswith(said % other), out)
        self.fill(rid, supersedes=first)
        rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, [line[:24] for line in err.splitlines()]), (0, ["NOTE T-0003 was created,", "NOTE T-0004 was created,"]))
        self.assertEqual([line for line in out.splitlines() if " not in the event log" not in line],
                         ["R-0003: approved", "R-0003: created T-0003, T-0004", "R-0001: superseded by R-0003",
                          "R-0001: blocked T-0001, T-0002"])
        self.assertEqual(len([line for line in out.splitlines() if line.startswith((said % rid, said % first))]), 2)
        self.ticket_path("T-0003").unlink()
        self.assertIn(said % rid, self.call(request_tool.make_tickets, self.game, rid)[1])
        draft = self.new("less light")
        self.use_renderer("mobile")
        self.assertIn(said % draft, self.call(request_tool.refresh_facts, self.game, draft)[1])

    def test_nothing_is_said_when_it_is_there(self):
        rid = self.new()
        self.fill(rid)
        rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, out, err), (0, "R-0001: approved\nR-0001: created T-0001, T-0002\n", ""))


class NumberTests(ToolBase):
    """A number is given out once, also when the file of its request is gone."""

    def test_a_deleted_request_keeps_its_number(self):
        self.approved()
        self.path("R-0001").unlink()
        self.assertEqual(self.new("a menu"), "R-0002")  # the log knows R-0001, and two tickets name it
        self.path("R-0002").unlink()
        self.assertEqual(self.new("a menu"), "R-0003")  # only the log
        self.start_over()
        (self.game / "tickets").mkdir()
        self.ticket_path("T-0001").write_text("---\nid: T-0001\nrequest_ref: R-0007\n---\n", encoding="utf-8")
        self.assertEqual(self.new("a menu"), "R-0008")  # only the ticket

    def test_only_this_game_counts_and_only_since_it_was_begun(self):
        for project, kind, rid in (("godot-game", "request.created", "R-0009"), ("godot-game", "project.created", None),
                                   ("godot-game", "request.created", "R-0002"), ("another", "request.created", "R-0050"),
                                   ("godot-game", "request.created", ["R-0051"]), ("godot-game", "ticket.created", "R-0052")):
            factory_common.emit(kind, "x", project=project, data={"request": rid})
        self.assertEqual(self.new(), "R-0003")

    def test_a_number_that_two_computers_gave_out_is_named_until_both_wishes_are_there(self):
        """Git stops at the file, and one of the two is kept. The other one was in no list any more."""
        def listed(game=self.game):
            return self.cli("list", "--project-dir", str(game))

        self.set_game_json(slug="demo")
        factory_common.emit("request.created", "an older game with this name", project="demo", data={"request": "R-0001", "ask": "x"})
        factory_common.emit("project.created", "made again", project="demo")
        self.path("R-0001").write_text(json.dumps({"id": "R-0001", "status": "draft", "ask": "louder hits"}), encoding="utf-8")
        for ask in ("louder hits", "sparks\nwhen it scores"):
            factory_common.emit("request.created", "R-0001: " + ask, project="demo", data={"request": "R-0001", "ask": ask})
        row = "R-0001  draft      -            louder hits\n"
        self.assertEqual(listed(), (0, row + 'NOTE R-0001 was made 2 times, on different computers or after its file was deleted: '
                                             '"louder hits" and "sparks when it scores". No request here is called "sparks when it '
                                             'scores". If that work is still wanted, make a new request for it.\n', ""))
        copy = self.game.parent / ".worktrees" / "demo-T-0001"  # it has the requests of the day on which it was made
        shutil.copytree(self.game, copy)
        self.assertEqual(listed(copy), (0, row, ""))
        whole = self.path("R-0001").read_text(encoding="utf-8")
        self.put("R-0001", "<<<<<<< HEAD\n%s\n=======\n%s\n>>>>>>> origin/main\n" % (whole, whole.replace("louder hits", "sparks")))
        self.assertEqual(listed()[:2], (1, ""))  # both are in the file yet, and its line says what to do
        self.put("R-0001", whole)
        self.assertEqual(self.new("sparks\nwhen it scores"), "R-0002")
        self.assertEqual(listed(), (0, row + "R-0002  draft      -            sparks when it scores\n", ""))


class WhichFolderTests(ToolBase):
    """A request belongs to a game's own folder: a folder that is none is refused, and so is a ticket's copy when
    something would be written."""

    WRITING = (["new", "--ask", "x"], ["approve", "R-0001"], ["reject", "R-0001"], ["refresh-facts", "R-0001"], ["tickets", "R-0001"])
    READING = (["facts"], ["topics"], ["check"], ["check", "R-0001"], ["list"])

    def games(self, *paths):
        for p in paths:
            (self.root / p).mkdir(parents=True, exist_ok=True)
            if not (self.root / p / "game.json").exists():
                (self.root / p / "game.json").write_text("{}", encoding="utf-8")
        path = self.root / "studio.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")),
                                        projects=[{"slug": Path(p).name, "path": p} for p in paths])), encoding="utf-8")

    def test_a_folder_that_is_no_game(self):
        self.games("games/pong", "games/tetris")
        here = os.getcwd()
        os.chdir(self.root)
        try:
            for argv in self.WRITING + self.READING:
                for folder in ("", ".", "games", "games/pnog"):
                    rc, out, err = self.cli(argv[0], "--project-dir", folder, *argv[1:])
                    self.assertEqual((rc, out), (1, ""), argv)
                    self.assertTrue(err.startswith("STOP %s holds no game.json" % (folder or ".")), err)
                    self.assertTrue(err.endswith(" The games of this studio are: games/pong, games/tetris.\n"), err)
                rc, out, err = self.cli(argv[0], "--project-dir", str(self.game / "Assets"), *argv[1:])
                self.assertEqual((rc, out), (1, ""), argv)
                self.assertIn(" holds no game.json. The game's own folder is ", err)
        finally:
            os.chdir(here)
        self.assertEqual((self.log(), list(self.root.rglob("requests"))), ([], []))

    def test_a_tickets_copy_is_read_and_never_written(self):
        rid = self.new()
        self.fill(rid)
        pong = self.root / "games" / "pong"
        self.set_game_json(slug="pong")
        shutil.copytree(self.game, pong)
        self.set_game_json(slug="demo")  # a game in a repository of its own, which the studio does not list
        self.games("games/pong")
        for game, copy in ((pong, self.root / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong"),
                           (self.game, self.game.parent / ".worktrees" / "demo-T-0001")):
            shutil.copytree(game, copy)
            before = {p: p.read_bytes() for p in copy.rglob("*") if p.is_file()}
            events = self.log()
            for argv in self.WRITING:
                rc, out, err = self.cli(argv[0], "--project-dir", str(copy), *argv[1:])
                self.assertEqual((rc, out), (1, ""), argv)
                self.assertRegex(err, r"^STOP .+ lies in the copy of T-0001, and a request is kept in the game's own folder: "
                                      r'"?[^"]*/%s"?\.\n$' % game.name)
            here = os.getcwd()
            os.chdir(copy)  # an agent stands in its copy, and says that this is the game
            try:
                self.assertEqual(self.cli("new", "--project-dir", ".", "--ask", "x")[0], 1)
            finally:
                os.chdir(here)
            self.assertEqual(({p: p.read_bytes() for p in copy.rglob("*") if p.is_file()}, self.log()), (before, events))
            for argv in self.READING:
                self.assertEqual(self.cli(argv[0], "--project-dir", str(copy), *argv[1:])[0], 0, argv)


class DriftTests(ToolBase):
    """game.json says something else than the project. The facts can be read all the same: a request goes by what the
    project says, and check C7 fails until the two agree."""

    def all_go(self, rid):
        for argv in (["check", rid], ["refresh-facts", rid], ["approve", rid], ["new", "--ask", "more light"]):
            rc, _, err = self.cli(argv[0], "--project-dir", str(self.game), *argv[1:])
            self.assertEqual((rc, err), (0, ""), argv)

    def test_the_title_has_nothing_to_do_with_a_request(self):
        rid = self.new()
        self.fill(rid)
        self.set_game_json(title="Pong for Dad")
        self.assertIn("PROBLEM game.json says title", self.cli("facts", "--project-dir", str(self.game))[2])
        self.all_go(rid)

    def test_refresh_facts_is_the_way_out_when_only_godots_own_files_changed(self):
        renderer = self.sub, "project.godot", "[rendering]", "[rendering]\n\nrenderer/rendering_method=\"mobile\""
        version = self.sub, "Game.csproj", 'Sdk="Godot.NET.Sdk/4.8.0"', 'Sdk="Godot.NET.Sdk/4.8.1"'
        for change, *args in (renderer, version):
            rid = self.new()
            self.fill(rid)
            if args[0] == "project.godot" and "[rendering]" not in (self.game / args[0]).read_text(encoding="utf-8"):
                with open(self.game / args[0], "a", encoding="utf-8", newline="\n") as f:
                    f.write("\n[rendering]\n")
            change(*args)
            self.assert_blocked(request_tool.approve, rid, "'facts' must be", "; run `request.py refresh-facts %s`" % rid)
            self.assertEqual(self.call(request_tool.refresh_facts, self.game, rid)[0], 0)
            self.all_go(rid)


class WayOnTests(ToolBase):
    """A refusal names the tool's own way on where there is one, and the cause when it is known (C25)."""

    def refused(self, rid, **over):
        self.fill(rid, **over)
        rc, out, err = self.cli("check", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, err), (1, ""))
        return out

    def test_facts_that_differ(self):
        out = self.refused(self.new(), facts={"renderer": "mobile"}, engine={"name": "godot", "editor_version": "4.7.0"})
        self.assertEqual(out.count("; run `request.py refresh-facts R-0001`\n"), 1, out)

    def test_a_request_that_was_replaced_already_is_not_replaced_again(self):
        first = self.approved()
        second = self.approved("even better lighting", supersedes=first)
        rid = self.new("best lighting")
        said = "PROBLEM R-0003: supersedes R-0001, which is not an approved request: %s took its place, so name that one\n"
        self.assertEqual(self.refused(rid, supersedes=first), said % second)
        self.assert_blocked(request_tool.approve, rid, "R-0002 took its place")
        last = self.approved("lighting again", supersedes=second)
        self.assertEqual(self.refused(rid, supersedes=first), said % last)

    def test_the_catalogs_own_file_is_damaged(self):
        rid = self.new()
        catalog = self.tmp / "catalog"
        shutil.copytree(REPO / "catalog", catalog)
        (catalog / "godot" / "lighting.json").write_text("{nope", encoding="utf-8")
        with mock.patch.object(catalog_schema, "CATALOG_ROOT", catalog):
            self.assertEqual(self.refused(rid), "PROBLEM R-0001: catalog/godot/lighting.json cannot be read, and has to be mended "
                                                "before anything can be chosen from it\n")

    def test_a_request_with_gits_marks_in_it(self):
        rid = self.new()
        text = self.path(rid).read_text(encoding="utf-8")
        self.put(rid, "<<<<<<< HEAD\n%s=======\n%s>>>>>>> ticket/pong-T-0001\n" % (text, text))
        self.assert_stopped(request_tool.approve, rid, "STOP R-0001.json is not valid JSON: git could not put two versions of it "
                                                       "together")

    def test_a_request_that_does_not_exist(self):
        self.assert_stopped(request_tool.approve, "R-0099", "`request.py list` names those there are")

    def test_a_lock_that_cannot_be_had(self):
        rid = self.new()
        (self.rdir / (rid + ".json.lock")).mkdir()
        rc, out, err = self.cli("reject", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("STOP R-0001 was not changed: cannot lock R-0001.json: ", err)
        self.assertTrue(err.endswith("Another program may have the file open: close it there and run this again\n"), err)


class OneLineTests(ToolBase):
    """The person's words are printed as one line, whatever is in them and whatever the console can show."""

    def test_an_ask_makes_one_row_and_changes_no_colour(self):
        self.new("make the ball glow\nR-0007  approved   lighting     and make it louder")
        self.put("R-0002", {"id": "R-0002", "status": "draft", "ask": "red \x1b[31mlight\x07"})
        rc, out, err = self.cli("list", "--project-dir", str(self.game))
        self.assertEqual((rc, out, err), (0, "R-0001  draft      -            make the ball glow R-0007 approved lighting and make "
                                             "it louder\nR-0002  draft      -            red \\x1b[31mlight\\x07\n", ""))
        for ask in ("red \x1b[31mlight", "a\0b"):
            before = self.snapshot()
            self.assertEqual(self.cli("new", "--project-dir", str(self.game), "--ask", ask),
                             (1, "", "STOP --ask must be plain text: it holds a character that cannot be shown\n"))
            self.assertEqual(self.snapshot(), before)

    def test_a_console_that_cannot_show_a_character(self):
        self.new("b\u00e4ttre ljus \U0001f4a1")
        for encoding in ("ascii", "cp1252"):
            done = subprocess.run([sys.executable, str(REPO / "tools" / "request.py"), "list", "--project-dir", str(self.game)],
                                  capture_output=True, env=dict(self.env, PYTHONIOENCODING=encoding))
            self.assertEqual((done.returncode, done.stderr), (0, b""), encoding)
            self.assertRegex(done.stdout.decode("utf-8"), "^R-0001  draft .*b\u00e4ttre ljus \U0001f4a1")


class ReadOnlyCommandTests(ToolBase):
    def test_check(self):
        rc, out, err = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual((rc, out, err), (0, "requests ok\n", ""))
        rid = self.new()
        self.fill(rid)
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)),
                         (0, "DRAFT R-0001: ready to approve\nrequests ok\n", ""))
        self.put("R-0002", "{broken")
        self.put("R-0003", {"id": "R-0003", "status": "done", "ask": "x"})
        before = self.snapshot()
        rc, out, err = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM R-0002.json: not valid JSON", out)
        self.assertIn("PROBLEM R-0003.json: 'status' must be one of", out)
        self.assertNotIn("requests ok", out)
        self.assertEqual(self.snapshot(), before)

    def test_check_says_what_stands_between_a_draft_and_approval(self):
        # Since finding I: an unfinished draft no longer fails the whole game; `check <id>` says
        # what stands between that draft and approval.
        rid = self.new()
        rc, out, err = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual(rc, 0)
        self.assertNotIn("PROBLEM", out)
        rc, out, err = self.cli("check", "--project-dir", str(self.game), rid)
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM R-0001: 'goal' must be a non-empty string", out)
        self.fill(rid, choice=dict(BAKED), ruled_out=[])
        rc, out, err = self.cli("check", "--project-dir", str(self.game), rid)
        self.assertEqual(rc, 1)
        self.assertEqual(out.count("PROBLEM"), 1)
        self.assertIn("PROBLEM R-0001: technique 'baked-gi' does not fit this project", out)
        self.fill(rid, supersedes="R-0009")
        rc, out, err = self.cli("check", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, out), (1, "PROBLEM R-0001: supersedes R-0009, which does not exist or cannot be read\n"))
        self.assertEqual(self.log(), [e for e in self.log() if e["type"] == "request.created"])

    def test_check_passes_over_requests_that_are_not_drafts(self):
        rid = self.approved()
        other = self.new("more juice")
        self.assertEqual(self.call(request_tool.reject, self.game, other)[0], 0)
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))
        self.assertEqual(self.read(rid)["status"], "approved")

    def test_list(self):
        rc, out, err = self.cli("list", "--project-dir", str(self.game))
        self.assertEqual((rc, out, err), (0, "no requests yet\n", ""))
        first = self.new("better lighting")
        self.fill(first)
        self.new("nicer camera")
        rc, out, err = self.cli("list", "--project-dir", str(self.game))
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines(), ["R-0001  draft      lighting     better lighting",
                                            "R-0002  draft      -            nicer camera"])

    def test_list_reports_a_broken_file_and_still_lists_the_rest(self):
        self.new("better lighting")
        self.put("R-0002", "{broken")
        self.put("R-0003", {"id": "R-0003", "status": ["x"], "ask": 5, "topic": {"a": 1}})
        rc, out, err = self.cli("list", "--project-dir", str(self.game))
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM R-0002.json: not valid JSON", err)
        self.assertEqual(len(out.splitlines()), 2)
        self.assertTrue(out.startswith("R-0001  draft      -            better lighting\n"))

    def test_topics(self):
        rc, out, err = self.cli("topics", "--project-dir", str(self.game))
        self.assertEqual((rc, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual([l.split(":")[0] for l in lines], ["camera", "game-feel", "lighting"])
        self.assertIn("too dark", lines[2])
        self.assertTrue(lines[2].startswith("lighting: lighting, "))

    def test_topics_when_the_engine_is_unknown(self):
        game = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        for engine, needle in ((None, "cannot tell which engine"), ("../catalog/godot", "cannot tell which engine"),
                               ("unity", "the catalog has no topics for engine 'unity'")):
            (self.game / "game.json").write_text(json.dumps(dict(game, engine=engine)), encoding="utf-8")
            rc, out, err = self.cli("topics", "--project-dir", str(self.game))
            self.assertEqual((rc, out), (1, ""), engine)
            self.assertIn("STOP " + needle, err)
            if engine is None:  # what is wrong with game.json is for the facts to say, once
                self.assertIn(self.call(request_tool._facts, self.game)[0][1][0], err)
        (self.game / "game.json").write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(self.cli("topics", "--project-dir", str(self.game))[0], 1)

    def test_topics_reports_a_catalog_file_that_cannot_be_read(self):
        root = self.tmp / "catalog"
        shutil.copytree(REPO / "catalog", root)
        (root / "godot" / "camera.json").write_text("{broken", encoding="utf-8")
        real = catalog_schema.load_topic
        with mock.patch.object(catalog_schema, "CATALOG_ROOT", root), \
                mock.patch.object(catalog_schema, "load_topic", lambda e, t, r=None: real(e, t, root)):
            rc, out, err = self.cli("topics", "--project-dir", str(self.game))
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM catalog topic godot/camera.json cannot be read", err)
        self.assertEqual([l.split(":")[0] for l in out.splitlines()], ["game-feel", "lighting"])

    def test_facts(self):
        rc, out, err = self.cli("facts", "--project-dir", str(self.game))
        self.assertEqual((rc, err), (0, ""))
        facts = json.loads(out)
        self.assertEqual((facts["engine"], facts["renderer"]), ("godot", "forward_plus"))
        self.assertEqual(facts, self.read(self.new())["facts"])
        (self.game / "project.godot").unlink()
        rc, out, err = self.cli("facts", "--project-dir", str(self.game))
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM cannot determine 'renderer'", err)
        self.assertIsNone(json.loads(out)["renderer"])

    def test_read_only_commands_write_nothing_and_emit_nothing(self):
        rid = self.new()
        self.fill(rid)
        before, events = self.snapshot(), self.log()
        for cmd in ("facts", "topics", "check", "list"):
            self.assertEqual(self.cli(cmd, "--project-dir", str(self.game))[0], 0, cmd)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)


class CommandLineTests(ToolBase):
    def run_tool(self, *argv):
        return subprocess.run([sys.executable, str(REPO / "tools" / "request.py")] + list(argv),
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=self.env)

    def test_whole_flow_as_a_script(self):
        r = self.run_tool("new", "--project-dir", str(self.game), "--ask", "better lighting \U0001f4a1")
        self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (0, "R-0001", ""))
        r = self.run_tool("list", "--project-dir", str(self.game))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("R-0001  draft", r.stdout)
        r = self.run_tool("approve", "--project-dir", str(self.game), "R-0001")
        self.assertEqual(r.returncode, 1)
        self.assertIn("BLOCKED [C25]", r.stderr)
        self.fill("R-0001")
        r = self.run_tool("approve", "--project-dir", str(self.game), "R-0001")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("R-0001: approved", r.stdout)
        r = self.run_tool("check", "--project-dir", str(self.game))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "requests ok"))

    def test_no_traceback_on_bad_input(self):
        self.put("R-0001", "{broken")
        for argv in (["approve", "R-0001"], ["reject", "R-0001"], ["approve", "../x"], ["approve", "R-0099"],
                     ["list"], ["check"]):
            r = self.run_tool(argv[0], "--project-dir", str(self.game), *argv[1:])
            self.assertEqual(r.returncode, 1, argv)
            self.assertNotIn("Traceback", r.stderr, argv)
            self.assertTrue((r.stderr + r.stdout).strip(), argv)
        r = self.run_tool("approve", "--project-dir", str(self.game))
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_reject_and_cli(self):
        rid = self.new("more juice")
        self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid)[0], 0)
        self.assertEqual(self.read(rid)["status"], "rejected")
        self.assertEqual(self.cli("check", "--project-dir", str(self.game))[0], 0)
        self.assertEqual(self.cli("approve", "--project-dir", str(self.game), "R-0099")[0], 1)


class TicketRequestRefusalEventTests(ToolBase):
    """C25 in tools/ticket.py: a refused link is recorded the way a C1 refusal is."""

    def test_refused_link_emits_control_blocked(self):
        rid = self.new()
        self.put("R-0002", {"id": "R-0007", "status": "approved", "ask": "x", "tickets": []})
        self.put("R-0003", {"id": "R-0003", "status": "approved", "ask": "x", "tickets": "T-0001"})
        self.put("R-0004", {"id": "R-0004", "status": "approved", "ask": "x", "tickets": []})  # typed into the file by hand
        cases = ((rid, "is not an approved request"), ("../R-0001", "is not a request id"),
                 ("R-0002", "holds request id"), ("R-0003", "is not"), ("R-0004", "`request.py approve` did not write that"),
                 ("R-0099", "is not an approved request"))
        for n, (ref, needle) in enumerate(cases, 1):
            before = self.snapshot()
            with self.assertRaises(SystemExit) as cm:
                ticket.new_ticket(self.game, "x", request_ref=ref)
            self.assertIn("BLOCKED [C25]", str(cm.exception))
            self.assertIn(needle, str(cm.exception))
            self.assertEqual(self.snapshot(), before)
            events = self.events_of("control.blocked")
            self.assertEqual(len(events), n, ref)
            last = events[-1]
            self.assertEqual((last["control"], last["status"], last["project"], last["actor"],
                              last["data"]["request_ref"]), ("C25", "blocked", "godot-game", "human", ref))
            self.assertIn(needle, last["summary"])
            self.assertTrue(last["summary"].startswith("C25 request contract (P1): "))
        self.assertEqual(self.events_of("ticket.created"), [])

    def test_allowed_link_emits_no_block(self):
        agreed = {"id": "R-0001", "status": "approved", "ask": "x", "tickets": []}
        self.put("R-0001", dict(agreed, approved_content=request_schema.content_digest(agreed)))
        ticket.new_ticket(self.game, "Add two lights", request_ref="R-0001")
        ticket.new_ticket(self.game, "No request")
        self.assertEqual(self.events_of("control.blocked"), [])

    def test_game_json_that_is_not_an_object(self):
        """A game without a name gets no ticket, for a request or not: the log would tell of it under another name."""
        (self.game / "game.json").write_text("[1, 2]", encoding="utf-8")
        for ref in (None, "R-0099"):
            with self.assertRaisesRegex(SystemExit, "game.json of .* cannot be read"):
                ticket.new_ticket(self.game, "x", request_ref=ref)
        self.assertFalse(list(self.game.glob("tickets/T-*.md")))


class TicketsFromApprovalTests(ToolBase):
    def test_approval_creates_tickets(self):
        rid = self.new()
        self.fill(rid)
        rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: approved\nR-0001: created T-0001, T-0002\n")
        tickets = self.read(rid)["tickets"]
        self.assertEqual(tickets, ["T-0001", "T-0002"])  # the godot-test outcome, then one playtest ticket
        machine, playtest = self.ticket_text(tickets[0]), self.ticket_text(tickets[1])
        self.assertIn("kind: godot-test", machine)
        self.assertIn("request_ref: %s" % rid, machine)
        self.assertIn("- [ ] At most two realtime lights exist. "
                      "(godot-test: LightBudgetTests.AtMostTwoRealtimeLights)\n", machine)
        self.assertNotIn("The play area has visible depth.", machine)
        self.assertIn("- Do not use baked-gi: Nothing is in the scene file to bake.\n", machine)
        self.assertIn("- Anything R-0001 does not ask for.\n", machine)
        self.assertIn("kind: playtest", playtest)
        self.assertIn("- [ ] The play area has visible depth. (human: Playtest note with screenshots.)\n", playtest)
        self.assertNotIn("At most two realtime lights exist.", playtest)
        self.assertIn("- Do not use baked-gi", playtest)
        self.assertEqual([(self.meta(t)["title"], self.meta(t)["stage"], self.meta(t)["kind"]) for t in tickets],
                         [("At most two realtime lights exist.", "backlog", "godot-test"),
                          ("Playtest: The play area is easy to read and has some depth.", "backlog", "playtest")])
        self.assertNotIn("{", machine + playtest)
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual([(e["ticket"], e["data"]["kind"], e["data"]["request_ref"])
                          for e in self.events_of("ticket.created")],
                         [("T-0001", "godot-test", rid), ("T-0002", "playtest", rid)])
        (event,) = self.events_of("request.approved")
        self.assertEqual(event["data"]["tickets"], tickets)
        self.assertEqual(self.read(rid)["status"], "approved")

    def test_generated_tickets_meet_the_ticket_contract(self):
        rid = self.approved()
        for tid in self.read(rid)["tickets"]:
            self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "ready")[0], 0, tid)
        self.assertEqual(self.events_of("control.blocked"), [])

    def test_ticket_creation_is_idempotent(self):
        rid = self.approved()
        before, events = self.snapshot(), self.log()
        rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
        self.assertEqual((rc, out, err), (0, "R-0001 already has tickets: T-0001, T-0002\n", ""))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)
        self.assertEqual(self.cli("tickets", "--project-dir", str(self.game), rid)[0], 0)
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])

    def test_approving_twice_makes_no_more_tickets(self):
        rid = self.approved()
        self.assert_blocked(request_tool.approve, rid, "it is already approved")
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])
        self.assertEqual(len(self.events_of("ticket.created")), 2)

    def test_no_tickets_for_a_request_that_is_not_approved(self):
        rid = self.new("nicer camera")
        self.fill(rid)
        self.assert_blocked(request_tool.make_tickets, rid, "R-0001 is not an approved request; no tickets created.")
        for status in ("rejected", "superseded", "Approved", None):
            self.fill(rid, status=status)
            self.assert_blocked(request_tool.make_tickets, rid, "is not an approved request; no tickets created.")
        self.assertEqual(self.ticket_files(), [])
        rc, out, err = self.cli("tickets", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("BLOCKED [C25]", err)

    def test_no_tickets_for_an_approved_record_that_is_not_complete(self):
        rid = self.new()
        for over, needle in (({"done_when": "soon"}, "'done_when' must be a non-empty list"),
                             ({"ruled_out": [7]}, "'ruled_out' must be a list of {technique, reason}"),
                             ({"id": "R-0007"}, "'id' must match the file name R-0001.json")):
            self.fill(rid, status="approved", **over)
            self.assert_blocked(request_tool.make_tickets, rid, "R-0001 cannot have tickets made", needle)
        self.assertEqual(self.ticket_files(), [])

    def test_a_request_file_that_exists_but_cannot_be_read_says_so(self):
        self.rdir.mkdir(exist_ok=True)
        self.path("R-0007").mkdir()  # reading a folder raises an OSError that is not "no such file"
        for fn in (request_tool.make_tickets, request_tool.approve, request_tool.reject, request_tool.refresh_facts,
                   request_tool.check):
            rc, out, err = self.call(fn, self.game, "R-0007")
            self.assertEqual((rc, out), (1, ""), fn.__name__)
            self.assertTrue(err.startswith("STOP R-0007 cannot be read: "), err)
            self.assertEqual(err.count("\n"), 1)
            self.assertNotIn("No such request", err)
            self.assertGreater(len(err), len("STOP R-0007 cannot be read: \n"))

    def test_tickets_for_an_id_that_cannot_be_used(self):
        self.put("R-0002", "{broken")
        self.assert_stopped(request_tool.make_tickets, "R-0099", "STOP No such request:")
        self.assert_stopped(request_tool.make_tickets, "../R-0001", "is not a request id. Use the form R-0001.")
        self.assert_stopped(request_tool.make_tickets, "R-0002", "STOP R-0002.json is not valid JSON")
        rc, out, err = self.cli("tickets", "--project-dir", str(self.tmp / "nope"), "R-0001")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("holds no game.json, so it is no game's folder", err)

    def test_measure_outcomes_go_to_the_playtest_ticket(self):
        done = [{"outcome": "Frame time stays under 16 ms.", "check": "measure", "evidence": "Recorded at playtest."},
                {"outcome": "Score never goes below zero.", "check": "sim-test", "evidence": "ScoreTests.Floor"},
                {"outcome": "It looks right.", "check": "human", "evidence": "Playtest note."}]
        rid = self.approved(done_when=done)
        tickets = self.read(rid)["tickets"]
        self.assertEqual([self.meta(t)["kind"] for t in tickets], ["sim-test", "playtest"])
        text = self.ticket_text(tickets[1])
        self.assertIn("- [ ] Frame time stays under 16 ms. (measure: Recorded at playtest.)\n"
                      "- [ ] It looks right. (human: Playtest note.)\n", text)

    @staticmethod
    def outcomes(*kinds):
        return [{"outcome": "Outcome %d holds." % n, "check": kind, "evidence": "Tests.N%d" % n} for n, kind in enumerate(kinds, 1)]

    def test_what_a_machine_can_test_is_one_ticket_with_a_line_for_each_outcome(self):
        """Each ticket pays for its own tests, review and landing: six wishes were twelve tickets, one built after the other."""
        rid = self.approved(done_when=self.outcomes("godot-test", "human", "sim-test"))
        built, played = self.read(rid)["tickets"]
        self.assertEqual([(self.meta(t)["title"], self.meta(t)["kind"]) for t in (built, played)],
                         [("The play area is easy to read and has some depth.", "godot-test"),
                          ("Playtest: The play area is easy to read and has some depth.", "playtest")])
        self.assertIn("- [ ] Outcome 1 holds. (godot-test: Tests.N1)\n- [ ] Outcome 3 holds. (sim-test: Tests.N3)\n", self.ticket_text(built))
        self.assertNotIn("Outcome 2", self.ticket_text(built))
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_tests_of_the_rules_alone_make_a_ticket_of_the_rules_and_no_playtest_ticket(self):
        rid = self.approved(done_when=self.outcomes("sim-test", "sim-test"))
        self.assertEqual([self.meta(t)["kind"] for t in self.read(rid)["tickets"]], ["sim-test"])

    def test_more_than_three_outcomes_are_shared_out(self):
        for count, wanted in ((3, [[1, 2, 3]]), (4, [[1, 2], [3, 4]]), (5, [[1, 2, 3], [4, 5]]), (7, [[1, 2, 3], [4, 5, 6], [7]])):
            self.start_over()
            tickets = self.read(self.approved(done_when=self.outcomes(*["sim-test"] * count)))["tickets"]
            self.assertEqual([[int(n) for n in re.findall(r"- \[ \] Outcome (\d)", self.ticket_text(t))] for t in tickets], wanted)
            titles = [self.meta(t)["title"] for t in tickets]
            self.assertEqual(titles, ["The play area is easy to read and has some depth." + (
                " (%d of %d)" % (n, len(wanted)) if len(wanted) > 1 else "") for n in range(1, len(wanted) + 1)])

    def test_a_goal_with_the_marks_of_a_comment_hides_nothing_in_the_ticket(self):
        """The goal is the ticket's title: an open comment there hid the criteria below it, and the ticket could never become ready."""
        rid = self.approved(goal="A lamp <!-- a warm one", done_when=self.outcomes("sim-test", "godot-test", "human"))
        for tid in self.read(rid)["tickets"]:
            self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "ready")[0], 0)
        self.assertEqual(self.meta("T-0001")["title"], "A lamp a warm one")

    def test_text_with_line_breaks_stays_on_one_line(self):
        # an outcome is one line by the schema; its spacing, and every other text, is made one line here
        done = [{"outcome": "  At most two\trealtime   lights  exist.\n", "check": "godot-test",
                 "evidence": "LightTests.Two\nstage: done"},
                {"outcome": "Looks \t good.", "check": "human", "evidence": "Playtest\nnote."}]
        rid = self.approved("better\nlighting", goal="It has\nsome depth.", done_when=done,
                            ruled_out=[{"technique": "baked-gi", "reason": "Nothing\n## Evidence\nto bake."}])
        first, second = self.read(rid)["tickets"]
        self.assertEqual(self.meta(first)["title"], "At most two realtime lights exist.")
        self.assertEqual(self.meta(first)["stage"], "backlog")
        self.assertEqual(self.meta(second)["title"], "Playtest: It has some depth.")
        text = self.ticket_text(first)
        self.assertIn("- [ ] At most two realtime lights exist. (godot-test: LightTests.Two stage: done)\n", text)
        self.assertIn("- Do not use baked-gi: Nothing ## Evidence to bake.\n", text)
        self.assertEqual(text.count("\n## Evidence"), 1)
        self.assertIn("- [ ] Looks good. (human: Playtest note.)\n", self.ticket_text(second))
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_approval_is_undone_when_a_ticket_cannot_be_made(self):
        for error in (RuntimeError("disk full"), SystemExit("BLOCKED [C25] boom"), OSError("disk full")):
            self.start_over()
            rid = self.new()
            self.fill(rid)
            before = self.snapshot()
            approved, failed = len(self.events_of("request.approved")), len(self.events_of("request.tickets_failed"))
            with self.failing_on(2, error):
                rc, out, err = self.call(request_tool.approve, self.game, rid)
            self.assertEqual((rc, out), (1, ""), error)
            self.assertEqual(self.snapshot(), before, "a failed approval left something behind")
            self.assertEqual(self.read(rid)["status"], "draft")
            self.assertEqual(self.ticket_files(), [])
            self.assertIn("STOP R-0001 was not approved: its tickets could not be created (%s)" % error, err)
            self.assertIn("Removed T-0001, T-0002.", err)
            self.assertIn("R-0001 is a draft again", err)
            self.assertNotIn("could not be undone", err)
            self.assertEqual(len(self.events_of("request.approved")), approved)
            events = self.events_of("request.tickets_failed")
            self.assertEqual(len(events), failed + 1)
            self.assertEqual((events[-1]["status"], events[-1]["project"], events[-1]["data"]["request"],
                              events[-1]["data"]["removed"], events[-1]["data"]["error"]),
                             ("fail", "godot-game", rid, ["T-0001", "T-0002"], str(error)))
        # Nothing is left in the way: the same approval then succeeds, with no duplicates.
        rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.read(rid)["tickets"], ["T-0003", "T-0004"])  # the log knows the first two
        self.assertEqual(self.ticket_files(), ["T-0003.md", "T-0004.md"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_failure_on_the_first_ticket(self):
        rid = self.new()
        self.fill(rid)
        before = self.snapshot()
        with mock.patch.object(ticket, "new_ticket", side_effect=RuntimeError("no template")):
            rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual(rc, 1)
        self.assertIn("its tickets could not be created (no template)", err)
        self.assertIn("No ticket had been written.", err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("request.tickets_failed")[0]["data"]["removed"], [])

    def test_failed_approval_does_not_supersede(self):
        first = self.approved()
        second = self.new("even better lighting")
        self.fill(second, supersedes=first)
        before = self.snapshot()
        with self.failing_on(2, RuntimeError("disk full")):
            rc, out, err = self.call(request_tool.approve, self.game, second)
        self.assertEqual(rc, 1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.read(first)["status"], "approved")
        self.assertEqual(self.read(second)["status"], "draft")
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])
        self.assertEqual(len(self.events_of("request.approved")), 1)

    def test_undo_removes_only_this_requests_new_tickets(self):
        plain = ticket.new_ticket(self.game, "Unrelated work")
        rid = self.new()
        self.fill(rid)
        real, calls = ticket.new_ticket, []

        def new_ticket(*args, **kw):
            calls.append(1)
            tid = real(*args, **kw)
            if len(calls) == 2:
                real(self.game, "Someone else's ticket, written meanwhile")
                raise RuntimeError("disk full")
            return tid

        with mock.patch.object(ticket, "new_ticket", new_ticket):
            rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual(rc, 1)
        self.assertEqual(plain, "T-0001")
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0004.md"])
        self.assertIn("Removed T-0002, T-0003.", err)
        self.assertEqual(self.meta("T-0004")["title"], "Someone else's ticket, written meanwhile")
        self.assertEqual(self.read(rid)["status"], "draft")

    def test_tickets_command_undoes_its_own_failure_and_can_be_repeated(self):
        rid = self.approved()
        for name in self.ticket_files():
            (self.game / "tickets" / name).unlink()
        self.put(rid, dict(self.read(rid), tickets=[]))
        before = self.snapshot()
        with self.failing_on(2, RuntimeError("disk full")):
            rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("STOP R-0001: its tickets could not be created (disk full). Removed T-0003, T-0004.", err)
        self.assertIn("R-0001 is still approved and has no tickets; run `request.py tickets` again", err)
        self.assertEqual(self.snapshot(), before)
        rc, out, err = self.cli("tickets", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, out, err), (0, "R-0001: created T-0005, T-0006\n", ""))
        self.assertEqual(self.read(rid)["tickets"], ["T-0005", "T-0006"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_what_could_not_be_undone_is_reported(self):
        rid = self.new()
        self.fill(rid)
        real_unlink = Path.unlink

        def unlink(path, *args, **kw):
            if path.name == "T-0001.md":
                raise OSError("file in use")
            return real_unlink(path, *args, **kw)

        with self.failing_on(2, RuntimeError("disk full")), mock.patch.object(Path, "unlink", unlink):
            rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual(rc, 1)
        self.assertIn("This could not be undone, so undo it by hand: T-0001.md: file in use", err)
        self.assertIn("Removed T-0002.", err)
        self.assertEqual(self.ticket_files(), ["T-0001.md"])
        event = self.events_of("request.tickets_failed")[0]
        self.assertEqual(event["data"]["not_undone"], ["T-0001.md: file in use"])
        self.assertEqual(self.read(rid)["status"], "draft")

    def test_undo_keeps_tickets_that_were_there_before(self):
        rid = self.approved()
        self.put(rid, dict(self.read(rid), tickets=[]))  # the files T-0001 and T-0002 stay
        for tid in ("T-0001", "T-0002"):  # and no longer name the request, or the repair would adopt them
            self.ticket_path(tid).write_text(self.ticket_text(tid).replace("request_ref: R-0001", "request_ref: "),
                                             encoding="utf-8")
        with self.failing_on(2, RuntimeError("disk full")):
            rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
        self.assertEqual(rc, 1)
        self.assertIn("Removed T-0003, T-0004.", err)
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])

    def test_request_that_could_not_be_put_back_is_not_called_a_draft(self):
        rid = self.new()
        self.fill(rid)
        with self.failing_on(1, RuntimeError("disk full")), \
                mock.patch.object(request_tool, "_undo_writes", return_value=["R-0001.json: locked"]):
            rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual(rc, 1)
        self.assertIn("This could not be undone, so undo it by hand: R-0001.json: locked.", err)
        self.assertNotIn("is a draft again", err)


GODOT_LINE = "- [ ] At most two realtime lights exist. (godot-test: LightBudgetTests.AtMostTwoRealtimeLights)\n"
HUMAN_LINE = "- [ ] The play area has visible depth. (human: Playtest note with screenshots.)\n"


class TicketRepairTests(ToolBase):
    """A: `tickets <id>` on an approved request puts back whatever its tickets no longer cover.

    The way out of a deleted, moved or detached ticket is one command, and it never makes a
    second ticket for an outcome a live ticket still carries.
    """

    def setUp(self):
        super().setUp()
        self.rid = self.approved()  # T-0001 godot-test, T-0002 playtest
        self.events_before = self.log()

    def repair(self):
        return self.call(request_tool.make_tickets, self.game, self.rid)

    def new_events(self):
        return self.log()[len(self.events_before):]

    def test_a_request_that_was_approved_without_a_test_is_still_put_right(self):
        """Its yes was given when nobody asked for one yet, and it counts: no check is red over it, and its ticket comes back."""
        old = self.read(self.rid)
        old["done_when"] = [d for d in old["done_when"] if d["check"] == "human"]
        old["tickets"] = ["T-0002"]
        old["approved_content"] = request_schema.content_digest(old)
        self.put(self.rid, old)
        self.ticket_path("T-0001").unlink()
        self.assertEqual(self.cli("check", "--project-dir", str(self.game))[0], 0)
        self.assertEqual(self.c25()[0], "pass")
        self.ticket_path("T-0002").unlink()
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: created T-0003\n", out)
        self.assertEqual(self.meta("T-0003")["kind"], "playtest")
        self.assertEqual(self.c25()[0], "pass")

    def test_a_file_that_is_not_named_as_a_ticket_is_never_added_to_the_list(self):
        for name in ("notes", "T-1", "T-0001 copy", "t-0009"):
            (self.game / "tickets" / (name + ".md")).write_bytes(self.ticket_path("T-0001").read_bytes())
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertNotIn("added", out)
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0002"])

    def test_a_deleted_ticket_is_recreated_and_only_that_one(self):
        self.ticket_path("T-0001").unlink()
        self.assertEqual(request_schema.validate_game(self.game),
                         ["R-0001: ticket T-0001 does not exist; run `request.py tickets R-0001` to put its list right"])
        self.assertEqual(self.c25()[0], "fail")
        kept = self.ticket_path("T-0002").read_bytes()
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: T-0001 is listed but tickets/T-0001.md does not exist\n"
                              "R-0001: no ticket carries the outcome: At most two realtime lights exist.\n"
                              "R-0001: removed T-0001 from its tickets list\n"
                              "R-0001: created T-0003\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0002", "T-0003"])
        self.assertEqual(self.ticket_files(), ["T-0002.md", "T-0003.md"])
        self.assertEqual(self.ticket_path("T-0002").read_bytes(), kept)
        text = self.ticket_text("T-0003")
        self.assertIn(GODOT_LINE, text)
        self.assertNotIn("The play area has visible depth.", text)
        self.assertEqual((self.meta("T-0003")["kind"], self.meta("T-0003")["request_ref"], self.meta("T-0003")["stage"]),
                         ("godot-test", self.rid, "backlog"))
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(self.c25()[0], "pass")
        (created, repaired) = self.new_events()
        self.assertEqual((created["type"], created["ticket"]), ("ticket.created", "T-0003"))
        self.assertEqual((repaired["type"], repaired["actor"], repaired["project"], repaired["data"]),
                         ("request.tickets_repaired", "human", "godot-game",
                          {"request": self.rid, "created": ["T-0003"], "adopted": [],
                           "unlisted": {"T-0001": "tickets/T-0001.md does not exist"},
                           "outcomes": ["At most two realtime lights exist."]}))
        # and it is safe to repeat
        before, events = self.snapshot(), self.log()
        self.assertEqual(self.repair(), (0, "R-0001 already has tickets: T-0002, T-0003\n", ""))
        self.assertEqual((self.snapshot(), self.log()), (before, events))

    def test_the_repair_records_the_role_that_ran_it(self):
        self.ticket_path("T-0001").unlink()
        os.environ["STUDIO_ROLE"] = "tech-lead"
        self.assertEqual(self.repair()[0], 0)
        self.assertEqual(self.events_of("request.tickets_repaired")[0]["actor"], "tech-lead")

    def test_a_deleted_playtest_ticket_is_recreated_as_a_playtest_ticket(self):
        self.ticket_path("T-0002").unlink()
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: created T-0003\n", out)  # the number of the deleted one is not given out again
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0003"])
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0003.md"])
        self.assertEqual(self.meta("T-0003")["kind"], "playtest")
        self.assertIn(HUMAN_LINE, self.ticket_text("T-0003"))
        self.assertNotIn("At most two realtime lights", self.ticket_text("T-0003"))
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_every_ticket_deleted(self):
        for name in self.ticket_files():
            (self.game / "tickets" / name).unlink()
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: T-0001 is listed but tickets/T-0001.md does not exist\n"
                              "R-0001: T-0002 is listed but tickets/T-0002.md does not exist\n"
                              "R-0001: no ticket carries the outcome: The play area has visible depth.\n"
                              "R-0001: no ticket carries the outcome: At most two realtime lights exist.\n"
                              "R-0001: removed T-0001, T-0002 from its tickets list\n"
                              "R-0001: created T-0003, T-0004\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0003", "T-0004"])
        self.assertEqual([self.meta(t)["kind"] for t in ("T-0003", "T-0004")], ["godot-test", "playtest"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_a_ticket_that_no_longer_points_back_is_unlisted_and_left_alone(self):
        path = self.ticket_path("T-0001")
        why = "its request_ref does not name R-0001"
        for ref in ("", "R-0007"):
            path.write_text(self.ticket_text("T-0001").replace("request_ref: R-0001", "request_ref: " + ref),
                            encoding="utf-8")
            detached = path.read_bytes()
            self.assertTrue(request_schema.validate_game(self.game))
            rc, out, err = self.repair()
            self.assertEqual((rc, err), (0, ""), ref)
            self.assertIn("R-0001: T-0001 is listed but %s\n" % why, out)
            self.assertIn("R-0001: removed T-0001 from its tickets list\n", out)
            self.assertEqual(path.read_bytes(), detached)
            now = self.read(self.rid)["tickets"]
            self.assertEqual(now[:-1], ["T-0002"])
            self.assertIn(GODOT_LINE, self.ticket_text(now[-1]))
            self.assertEqual(self.events_of("request.tickets_repaired")[-1]["data"]["unlisted"], {"T-0001": why})
            self.assertEqual([p for p in request_schema.validate_game(self.game) if p.startswith("R-0001")], [])
            # put the first state back for the next round
            path.write_bytes(detached.replace(b"request_ref: " + ref.encode(), b"request_ref: R-0001"))
            self.put(self.rid, dict(self.read(self.rid), tickets=["T-0001", "T-0002"]))
            self.ticket_path(now[-1]).unlink()

    def test_a_deleted_ticket_whose_outcome_another_ticket_carries_is_only_unlisted(self):
        extra = ticket.new_ticket(self.game, "Split out", request_ref=self.rid,
                                  acceptance=["- [x] At most  two realtime\tlights exist. (godot-test: checked twice)"],
                                  out_of_scope=["- x"])
        self.ticket_path("T-0001").unlink()
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: T-0001 is listed but tickets/T-0001.md does not exist\n"
                              "R-0001: removed T-0001 from its tickets list\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0002", extra])
        self.assertEqual(self.ticket_files(), ["T-0002.md", extra + ".md"])
        self.assertEqual(self.events_of("request.tickets_repaired")[0]["data"]["created"], [])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_an_outcome_written_out_of_a_ticket_gets_a_ticket_again(self):
        path = self.ticket_path("T-0001")
        path.write_text(self.ticket_text("T-0001").replace(GODOT_LINE, "- [ ] Anything goes.\n"), encoding="utf-8")
        rewritten = path.read_bytes()
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: no ticket carries the outcome: At most two realtime lights exist.\n"
                              "R-0001: created T-0003\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0002", "T-0003"])
        self.assertEqual(path.read_bytes(), rewritten)
        self.assertIn(GODOT_LINE, self.ticket_text("T-0003"))
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_only_the_missing_playtest_outcome_is_recreated(self):
        done = [{"outcome": "Frame time stays under 16 ms.", "check": "measure", "evidence": "Recorded at playtest."},
                {"outcome": "It looks right.", "check": "human", "evidence": "Playtest note."},
                {"outcome": "Score never goes below zero.", "check": "sim-test", "evidence": "ScoreTests.Floor"}]
        rid = self.approved("more", done_when=done)
        sim, play = self.read(rid)["tickets"]
        path = self.ticket_path(play)
        path.write_text(self.ticket_text(play).replace("- [ ] It looks right. (human: Playtest note.)\n", ""),
                        encoding="utf-8")
        rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "%s: no ticket carries the outcome: It looks right.\n%s: created T-0005\n" % (rid, rid))
        text = self.ticket_text("T-0005")
        self.assertEqual(self.meta("T-0005")["kind"], "playtest")
        self.assertIn("- [ ] It looks right. (human: Playtest note.)\n", text)
        self.assertNotIn("Frame time", text)
        self.assertNotIn("Score never", text)
        self.assertEqual(self.read(rid)["tickets"], [sim, play, "T-0005"])

    def unlist(self, *keep):
        self.put(self.rid, dict(self.read(self.rid), tickets=list(keep)))

    def test_a_ticket_that_names_the_request_but_is_not_listed_is_adopted_not_duplicated(self):
        """Defect 3: the list was edited by hand; the ticket file is still there and still carries its outcome."""
        self.unlist("T-0002")
        problems = request_schema.validate_game(self.game)
        self.assertIn("T-0001: request_ref R-0001, but R-0001 does not list T-0001 in 'tickets'; run "
                      "`request.py tickets R-0001` to add it", problems)
        files = self.snapshot()
        rc, out, err = self.repair()
        self.assertEqual((rc, out, err), (0, "R-0001: added T-0001 to its tickets list\n", ""))
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0002", "T-0001"])
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])
        after = self.snapshot()
        self.assertEqual({k: v for k, v in after.items() if "tickets" in k},
                         {k: v for k, v in files.items() if "tickets" in k})
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(self.c25()[0], "pass")
        (repaired,) = self.new_events()
        self.assertEqual((repaired["type"], repaired["data"]),
                         ("request.tickets_repaired",
                          {"request": self.rid, "created": [], "adopted": ["T-0001"], "unlisted": {}, "outcomes": []}))
        self.assertEqual(repaired["summary"], "R-0001: tickets repaired: created none; no longer lists none; "
                                              "added T-0001")
        before, events = self.snapshot(), self.log()
        self.assertEqual(self.repair(), (0, "R-0001 already has tickets: T-0002, T-0001\n", ""))
        self.assertEqual((self.snapshot(), self.log()), (before, events))

    def test_every_ticket_unlisted_is_adopted_and_none_is_created(self):
        self.unlist()
        rc, out, err = self.repair()
        self.assertEqual((rc, out, err), (0, "R-0001: added T-0001, T-0002 to its tickets list\n", ""))
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0002"])
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_a_copied_ticket_is_adopted_even_when_nothing_else_is_wrong(self):
        """Defect 4: without this the answer was 'already has tickets' and C25 stayed red."""
        shutil.copy(str(self.ticket_path("T-0001")), str(self.ticket_path("T-0009")))
        self.assertEqual(request_schema.validate_game(self.game),
                         ["T-0009: request_ref R-0001, but R-0001 does not list T-0009 in 'tickets'; run "
                          "`request.py tickets R-0001` to add it"])
        rc, out, err = self.cli("tickets", "--project-dir", str(self.game), self.rid)
        self.assertEqual((rc, out, err), (0, "R-0001: added T-0009 to its tickets list\n", ""))
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0002", "T-0009"])
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md", "T-0009.md"])
        self.assertEqual(request_schema.validate_game(self.game), [])  # two tickets may carry one outcome
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))

    def test_an_adopted_ticket_that_lost_its_outcome_still_gets_one_made(self):
        self.unlist("T-0002")
        path = self.ticket_path("T-0001")
        path.write_text(self.ticket_text("T-0001").replace(GODOT_LINE, "- [ ] Anything goes.\n"), encoding="utf-8")
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: no ticket carries the outcome: At most two realtime lights exist.\n"
                              "R-0001: added T-0001 to its tickets list\n"
                              "R-0001: created T-0003\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0002", "T-0001", "T-0003"])
        data = self.events_of("request.tickets_repaired")[0]["data"]
        self.assertEqual((data["created"], data["adopted"], data["outcomes"]),
                         (["T-0003"], ["T-0001"], ["At most two realtime lights exist."]))
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_an_empty_list_whose_adopted_tickets_miss_an_outcome_says_which(self):
        self.unlist()
        path = self.ticket_path("T-0001")
        path.write_text(self.ticket_text("T-0001").replace(GODOT_LINE, "- [ ] Anything goes.\n"), encoding="utf-8")
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: no ticket carries the outcome: At most two realtime lights exist.\n"
                              "R-0001: added T-0001, T-0002 to its tickets list\n"
                              "R-0001: created T-0003\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0002", "T-0003"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_a_dropped_ticket_and_an_adopted_one_in_one_repair(self):
        self.unlist("T-0002", "T-0005")
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: T-0005 is listed but tickets/T-0005.md does not exist\n"
                              "R-0001: removed T-0005 from its tickets list\n"
                              "R-0001: added T-0001 to its tickets list\n")
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0002", "T-0001"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_only_a_ticket_that_names_this_request_is_adopted(self):
        other = self.approved("more juice")          # T-0003, T-0004 belong to R-0002
        ticket.new_ticket(self.game, "Loose end")    # T-0005 names no request
        self.ticket_path("T-0006").write_text(self.ticket_text("T-0001").replace("request_ref: R-0001",
                                                                                 "request_ref: R-0077"),
                                              encoding="utf-8")
        self.ticket_path("T-0007").mkdir()           # cannot be read, so nothing is known about it
        before = self.read(other)
        self.unlist("T-0002")
        rc, out, err = self.repair()
        self.assertEqual((rc, out, err), (0, "R-0001: added T-0001 to its tickets list\n", ""))
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0002", "T-0001"])
        self.assertEqual(self.read(other), before)

    def test_a_ticket_that_names_two_requests_is_adopted_by_the_one_being_repaired(self):
        other = self.approved("more juice")
        path = self.ticket_path("T-0003")
        path.write_text(self.ticket_text("T-0003").replace("request_ref: R-0002",
                                                           "request_ref: R-0002\nrequest_ref: R-0001"),
                        encoding="utf-8")
        rc, out, err = self.repair()
        self.assertEqual((rc, out, err), (0, "R-0001: added T-0003 to its tickets list\n", ""))
        self.assertEqual(self.read(other)["tickets"], ["T-0003", "T-0004"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_a_failed_repair_takes_the_adoption_back(self):
        self.unlist("T-0002")
        path = self.ticket_path("T-0001")
        path.write_text(self.ticket_text("T-0001").replace(GODOT_LINE, "- [ ] Anything goes.\n"), encoding="utf-8")
        before = self.snapshot()
        with self.failing_on(1, RuntimeError("disk full")):
            rc, out, err = self.repair()
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("R-0001 is as it was; run `request.py tickets R-0001` again when the cause is fixed.", err)
        self.assertEqual(self.snapshot(), before)

    def test_substring_outcomes_each_get_their_own_ticket_back(self):
        """Defect 2: one ticket's line used to count for all three outcomes."""
        done = [{"outcome": "The lamp lights", "check": "sim-test", "evidence": "e"},
                {"outcome": "The lamp lights the room at night", "check": "godot-test", "evidence": "e"},
                {"outcome": "e", "check": "human", "evidence": "x"}]
        with mock.patch.object(request_tool, "IN_ONE_TICKET", 1):
            rid = self.approved("lamp", done_when=done)
        self.assertEqual(self.read(rid)["tickets"], ["T-0003", "T-0004", "T-0005"])
        self.ticket_path("T-0003").unlink()
        self.ticket_path("T-0005").unlink()
        rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0002: no ticket carries the outcome: The lamp lights\n", out)
        self.assertIn("R-0002: no ticket carries the outcome: e\n", out)
        self.assertNotIn("the room at night", out)
        self.assertEqual(self.read(rid)["tickets"], ["T-0004", "T-0006", "T-0007"])
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md", "T-0004.md", "T-0006.md", "T-0007.md"])
        self.assertIn("- [ ] The lamp lights (sim-test: e)\n", self.ticket_text("T-0006"))
        self.assertIn("- [ ] e (human: x)\n", self.ticket_text("T-0007"))
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_tickets_from_before_the_update_stay_as_they_are(self):
        """A game takes the update in the middle of a stage: each outcome of its requests had a ticket of its own, and some are at work."""
        with mock.patch.object(request_tool, "IN_ONE_TICKET", 1):
            rid = self.approved("lamp", done_when=TicketsFromApprovalTests.outcomes("sim-test", "godot-test", "godot-test", "human"))
        self.assertEqual(self.read(rid)["tickets"], ["T-0003", "T-0004", "T-0005", "T-0006"])
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0003", "ready")[0], 0)
        before, events = self.snapshot(), self.log()
        self.assertEqual(self.call(request_tool.make_tickets, self.game, rid),
                         (0, "R-0002 already has tickets: T-0003, T-0004, T-0005, T-0006\n", ""))
        self.assertEqual((self.snapshot(), self.log()), (before, events))
        self.assertEqual(self.c25()[0], "pass")
        self.ticket_path("T-0004").unlink()  # and what is lost comes back alone
        self.assertEqual(self.call(request_tool.make_tickets, self.game, rid)[0], 0)
        self.assertEqual(self.read(rid)["tickets"], ["T-0003", "T-0005", "T-0006", "T-0007"])
        self.assertEqual((self.meta("T-0007")["title"], self.meta("T-0007")["kind"]), ("Outcome 2 holds.", "godot-test"))
        self.assertEqual(self.c25()[0], "pass")

    def test_the_tech_lead_can_split_a_ticket_and_nothing_is_made_twice(self):
        rid = self.approved("lamp", done_when=TicketsFromApprovalTests.outcomes("sim-test", "godot-test"))
        first, = self.read(rid)["tickets"]
        line = "- [ ] Outcome 2 holds. (godot-test: Tests.N2)\n"
        path = self.ticket_path(first)
        path.write_text(self.ticket_text(first).replace(line, ""), encoding="utf-8")
        second = ticket.new_ticket(self.game, "The other half", request_ref=rid, kind="godot-test", acceptance=[line.strip()], out_of_scope=["- x"])
        self.assertEqual(self.call(request_tool.make_tickets, self.game, rid), (0, "%s already has tickets: %s, %s\n" % (rid, first, second), ""))
        self.assertEqual(self.c25()[0], "pass")
        words = (Path(request_tool.__file__).parents[1] / ".claude/agents/tech-lead.md").read_text(encoding="utf-8")
        self.assertIn("word for word, and copy Out of scope", words)  # `ticket.py new` leaves it empty, and the "Do not use" lines stand there

    def test_a_struck_through_outcome_is_no_longer_carried(self):
        path = self.ticket_path("T-0001")
        path.write_text(self.ticket_text("T-0001").replace(
            GODOT_LINE, "Dropped: ~~At most two realtime lights exist.~~ is no longer wanted\n"), encoding="utf-8")
        self.assertEqual(self.c25()[0], "fail")
        rc, out, err = self.repair()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: created T-0003\n", out)
        self.assertEqual(self.c25()[0], "pass")

    def test_a_listed_ticket_that_cannot_be_read_stops_the_repair(self):
        self.ticket_path("T-0001").unlink()
        self.ticket_path("T-0001").mkdir()  # reading a folder raises OSError
        before, events = self.snapshot(), self.log()
        rc, out, err = self.repair()
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("STOP R-0001: tickets/T-0001.md cannot be read (", err)
        self.assertIn("Fix or delete that file and run `request.py tickets R-0001` again; or approve a new "
                      "request that supersedes R-0001.", err)
        self.assertEqual((self.snapshot(), self.log()), (before, events))
        self.assertTrue(self.ticket_path("T-0001").is_dir())

    def test_a_failed_repair_puts_everything_back(self):
        self.ticket_path("T-0001").unlink()
        self.ticket_path("T-0002").unlink()
        before = self.snapshot()
        with self.failing_on(2, RuntimeError("disk full")):
            rc, out, err = self.repair()
        self.assertEqual(rc, 1)
        self.assertIn("STOP R-0001: its tickets could not be created (disk full). Removed T-0003, T-0004.", err)
        self.assertIn("R-0001 is as it was; run `request.py tickets R-0001` again when the cause is fixed.", err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.read(self.rid)["tickets"], ["T-0001", "T-0002"])
        self.assertEqual(self.events_of("request.tickets_repaired"), [])
        self.assertEqual(len(self.events_of("request.tickets_failed")), 1)

    def test_a_repair_that_cannot_write_the_request_changes_nothing(self):
        self.ticket_path("T-0001").unlink()
        before, events = self.snapshot(), self.log()
        with mock.patch.object(request_tool, "_replace", side_effect=OSError("disk full")):
            rc, out, err = self.repair()
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("STOP R-0001: cannot write the request: disk full", err)
        self.assertEqual((self.snapshot(), self.log()), (before, events))

    def test_a_superseded_request_is_not_repaired_and_does_not_need_to_be(self):
        second = self.approved("even better lighting", supersedes=self.rid)
        self.ticket_path("T-0001").unlink()
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(self.c25()[0], "pass")
        self.assert_blocked(request_tool.make_tickets, self.rid, "R-0001 is not an approved request; no tickets created.")
        self.assertEqual(self.read(second)["status"], "approved")

    def test_the_way_out_never_needs_more_than_the_command_line(self):
        """The reviewer's sequence: approve, delete a ticket, then only CLI commands."""
        self.ticket_path("T-0002").unlink()
        self.assertEqual(self.cli("check", "--project-dir", str(self.game))[0], 1)
        rc, out, err = self.cli("tickets", "--project-dir", str(self.game), self.rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))


class SupersedeTests(ToolBase):
    """C: approving a request that supersedes another blocks the old request's unfinished
    tickets and says so in the event log."""

    def setUp(self):
        super().setUp()
        self.first = self.approved()  # T-0001 godot-test, T-0002 playtest
        self.second = self.new("even better lighting")
        self.fill(self.second, supersedes=self.first)

    def move(self, tid, *stages):
        for stage in stages:
            self.assertEqual(self.call(ticket.move_ticket, self.game, tid, stage)[0], 0, (tid, stage))

    def approve_second(self):
        return self.call(request_tool.approve, self.game, self.second)

    def test_unfinished_tickets_of_the_old_request_are_blocked(self):
        self.move("T-0001", "ready", "building")
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0002: approved\nR-0002: created T-0003, T-0004\n"
                              "R-0001: superseded by R-0002\n"
                              "R-0001: blocked T-0001, T-0002\n")
        self.assertEqual(self.stages(), {"T-0001": "blocked", "T-0002": "blocked", "T-0003": "backlog",
                                         "T-0004": "backlog"})
        self.assertEqual(self.read(self.first)["status"], "superseded")
        self.assertEqual(self.read(self.first)["tickets"], ["T-0001", "T-0002"])  # kept, as history
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(self.c25()[0], "pass")
        (event,) = self.events_of("request.superseded")
        reason = "R-0001 was superseded by R-0002"
        self.assertEqual((event["actor"], event["project"], event["summary"]),
                         ("human", "godot-game", "R-0001 superseded by R-0002"))
        self.assertEqual(event["data"], {"request": "R-0001", "superseded_by": "R-0002",
                                         "tickets": ["T-0001", "T-0002"], "blocked": ["T-0001", "T-0002"],
                                         "not_blocked": {}, "reason": reason})
        moved = [e for e in self.events_of("ticket.moved") if e["data"]["to"] == "blocked"]
        self.assertEqual([(e["ticket"], e["data"]["from"], e["data"]["reason"]) for e in moved],
                         [("T-0001", "building", reason), ("T-0002", "backlog", reason)])
        self.assertEqual([e["type"] for e in self.log()[-4:]],
                         ["request.approved", "ticket.moved", "ticket.moved", "request.superseded"])

    def test_approved_event_says_what_it_supersedes(self):
        self.assertEqual(self.approve_second()[0], 0)
        first, second = self.events_of("request.approved")
        self.assertIn("supersedes", first["data"])
        self.assertIsNone(first["data"]["supersedes"])
        self.assertEqual(second["data"]["supersedes"], "R-0001")
        self.assertEqual(self.events_of("request.superseded")[0]["actor"], "human")
        self.assertEqual(self.events_of("ticket.moved")[-1]["actor"], "human")

    def test_a_plain_move_records_no_reason(self):
        self.move("T-0001", "blocked")
        self.assertNotIn("reason", self.events_of("ticket.moved")[-1]["data"])

    def test_finished_and_already_blocked_tickets_are_left_alone(self):
        self.move("T-0001", "ready", "building", "review", "qa", "done")
        self.move("T-0002", "blocked")
        moved = len(self.events_of("ticket.moved"))
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: superseded by R-0002\n"
                      "R-0001: T-0001 was already done\n"
                      "R-0001: T-0002 was already blocked\n", out)
        self.assertNotIn("R-0001: blocked", out)
        self.assertEqual((self.stages()["T-0001"], self.stages()["T-0002"]), ("done", "blocked"))
        self.assertEqual(len(self.events_of("ticket.moved")), moved)
        data = self.events_of("request.superseded")[0]["data"]
        self.assertEqual((data["blocked"], data["not_blocked"]),
                         ([], {"T-0001": "it was already done", "T-0002": "it was already blocked"}))

    def test_every_unfinished_stage_is_blocked(self):
        for stages in ((), ("ready",), ("ready", "building"), ("ready", "building", "review"),
                       ("ready", "building", "review", "qa")):
            self.start_over()
            first = self.approved()
            self.move("T-0001", *stages)
            self.approved("more", supersedes=first)
            self.assertEqual(self.stages()["T-0001"], "blocked", stages)

    def test_a_ticket_that_cannot_be_moved_is_reported_and_the_approval_stands(self):
        self.ticket_path("T-0001").unlink()
        self.ticket_path("T-0002").write_text("# no front matter\n", encoding="utf-8")
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0002: approved\n", out)
        self.assertIn("R-0001: T-0001 not blocked: tickets/T-0001.md does not exist\n", out)
        self.assertIn("R-0001: T-0002 not blocked: its request_ref does not name R-0001\n", out)
        self.assertEqual(self.read(self.second)["status"], "approved")
        self.assertEqual(self.read(self.first)["status"], "superseded")
        data = self.events_of("request.superseded")[0]["data"]
        self.assertEqual(data["blocked"], [])
        self.assertEqual(sorted(data["not_blocked"]), ["T-0001", "T-0002"])
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_an_old_ticket_that_cannot_be_read_is_reported_and_the_approval_stands(self):
        self.ticket_path("T-0001").unlink()
        self.ticket_path("T-0001").mkdir()  # reading a folder raises OSError
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: blocked T-0002\n", out)
        self.assertIn("R-0001: T-0001 not blocked: tickets/T-0001.md cannot be read (", out)
        self.assertEqual(self.read(self.second)["status"], "approved")
        data = self.events_of("request.superseded")[0]["data"]
        self.assertEqual((data["blocked"], list(data["not_blocked"])), (["T-0002"], ["T-0001"]))

    def test_a_hand_edited_tickets_list_is_read_once_per_ticket_and_only_for_ticket_ids(self):
        req = self.read(self.first)
        self.put(self.first, dict(req, tickets=["T-0001", "T-0001", 5, "../docs/spec", "T-0002", None, "T-0001"]))
        spec = (self.game / "docs" / "spec.md")
        before = spec.read_bytes() if spec.exists() else None
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0002: approved\nR-0002: created T-0003, T-0004\n"
                              "R-0001: superseded by R-0002\n"
                              "R-0001: blocked T-0001, T-0002\n")
        data = self.events_of("request.superseded")[0]["data"]
        self.assertEqual((data["tickets"], data["blocked"], data["not_blocked"]),
                         (["T-0001", "T-0002"], ["T-0001", "T-0002"], {}))
        self.assertEqual(len([e for e in self.events_of("ticket.moved") if e["data"]["to"] == "blocked"]), 2)
        self.assertEqual(spec.read_bytes() if spec.exists() else None, before)

    def test_a_move_the_ticket_tool_refuses_is_reported_with_its_reason(self):
        def refuse(*args, **kw):
            sys.stderr.write("BLOCKED [C1] says no\n")
            return 1
        with mock.patch.object(ticket, "move_ticket", refuse):
            rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0001: T-0001 not blocked: BLOCKED [C1] says no\n", out)
        self.assertEqual(self.events_of("request.superseded")[0]["data"]["not_blocked"],
                         {"T-0001": "BLOCKED [C1] says no", "T-0002": "BLOCKED [C1] says no"})
        third = self.new("best lighting")
        self.fill(third, supersedes=self.second)
        with mock.patch.object(ticket, "move_ticket", side_effect=RuntimeError("boom")):
            rc, out, err = self.call(request_tool.approve, self.game, third)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0002: T-0003 not blocked: boom\n", out)
        self.assertEqual(self.read(third)["status"], "approved")

    def test_a_listed_ticket_that_belongs_to_another_request_is_not_blocked(self):
        other = self.approved("nicer camera")  # R-0003: T-0003, T-0004
        self.put(self.first, dict(self.read(self.first), tickets=["T-0001", "T-0003"]))
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        # T-0002 is on no list any more, but it names R-0001: it is that request's work all the same
        self.assertIn("R-0001: blocked T-0001, T-0002\n", out)
        self.assertIn("R-0001: T-0003 not blocked: its request_ref does not name R-0001\n", out)
        self.assertEqual([self.stages()[t] for t in ("T-0001", "T-0002", "T-0003")], ["blocked", "blocked", "backlog"])
        self.assertEqual(self.events_of("request.superseded")[0]["data"]["tickets"], ["T-0001", "T-0003", "T-0002"])
        self.assertEqual(self.read(other)["status"], "approved")

    def test_a_failed_approval_leaves_the_old_tickets_where_they_were(self):
        self.move("T-0001", "ready", "building")
        before, stages, events = self.snapshot(), self.stages(), self.log()
        with self.failing_on(2, RuntimeError("disk full")):
            rc, out, err = self.approve_second()
        self.assertEqual(rc, 1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.stages(), stages)
        self.assertEqual(stages["T-0001"], "building")
        new = [e["type"] for e in self.log()[len(events):]]
        self.assertNotIn("ticket.moved", new)
        self.assertNotIn("request.superseded", new)
        self.assertNotIn("request.approved", new)
        # and then the same approval goes through
        rc, out, err = self.approve_second()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.stages()["T-0001"], "blocked")

    def test_a_chain_of_three(self):
        self.assertEqual(self.approve_second()[0], 0)
        third = self.new("best lighting")
        self.fill(third, supersedes=self.second)
        rc, out, err = self.call(request_tool.approve, self.game, third)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("R-0002: superseded by R-0003\nR-0002: blocked T-0003, T-0004\n", out)
        self.assertEqual([self.read(r)["status"] for r in (self.first, self.second, third)],
                         ["superseded", "superseded", "approved"])
        self.assertEqual(self.stages(), {"T-0001": "blocked", "T-0002": "blocked", "T-0003": "blocked",
                                         "T-0004": "blocked", "T-0005": "backlog", "T-0006": "backlog"})
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(self.c25()[0], "pass")
        self.assertEqual([(e["data"]["request"], e["data"]["superseded_by"]) for e in self.events_of("request.superseded")],
                         [("R-0001", "R-0002"), ("R-0002", "R-0003")])
        self.assertEqual(self.cli("check", "--project-dir", str(self.game)), (0, "requests ok\n", ""))


class CheckTests(ToolBase):
    """I: `check` is C25 plus a note per draft; `check <id>` is what approve will say."""

    def check(self, *more):
        return self.cli("check", "--project-dir", str(self.game), *more)

    def test_an_unfinished_draft_is_information_not_a_failure(self):
        self.new()
        self.new("nicer camera")
        rc, out, err = self.check()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "DRAFT R-0001: not ready to approve (6 things missing); run check R-0001 for details\n"
                              "DRAFT R-0002: not ready to approve (6 things missing); run check R-0002 for details\n"
                              "requests ok\n")
        self.assertEqual(self.c25()[0], "pass")

    def test_one_thing_missing_is_singular_and_a_ready_draft_says_so(self):
        rid = self.new()
        self.fill(rid, choice=dict(BAKED), ruled_out=[])
        self.assertEqual(self.check(), (0, "DRAFT R-0001: not ready to approve (1 thing missing); run check R-0001 "
                                           "for details\nrequests ok\n", ""))
        self.fill(rid)
        self.assertEqual(self.check(), (0, "DRAFT R-0001: ready to approve\nrequests ok\n", ""))

    def test_no_drafts_no_notes(self):
        self.assertEqual(self.check(), (0, "requests ok\n", ""))
        self.approved()
        other = self.new("more juice")
        self.assertEqual(self.call(request_tool.reject, self.game, other)[0], 0)
        self.assertEqual(self.check(), (0, "requests ok\n", ""))

    def test_a_contract_problem_still_fails_and_drafts_are_still_listed(self):
        self.approved()
        self.new("nicer camera")
        self.ticket_path("T-0001").unlink()
        rc, out, err = self.check()
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual(out, "PROBLEM R-0001: ticket T-0001 does not exist; run `request.py tickets R-0001` to put its list right\n"
                              "DRAFT R-0002: not ready to approve (6 things missing); run check R-0002 for details\n")

    def test_check_reports_exactly_what_c25_reports(self):
        def same():
            rc, out, err = self.check()
            status, detail = self.c25()
            problems = [line[len("PROBLEM "):] for line in out.splitlines() if line.startswith("PROBLEM ")]
            self.assertEqual(rc, 0 if status == "pass" else 1)
            self.assertEqual(out.splitlines()[-1] == "requests ok", status == "pass")
            if status == "fail":
                self.assertLessEqual(len(problems), 6)
                self.assertEqual(" | ".join(problems), detail)
            else:
                self.assertEqual(problems, [])
            return status
        self.assertEqual(same(), "pass")
        rid = self.approved()
        self.new("nicer camera")
        self.assertEqual(same(), "pass")
        self.ticket_path("T-0001").unlink()
        self.assertEqual(same(), "fail")
        self.put("R-0007", "{broken")
        self.put("R-0008", dict(self.read(rid), id="R-0008", tickets=[]))
        self.assertEqual(same(), "fail")
        with mock.patch.object(catalog_schema, "CATALOG_ROOT", self.tmp / "no-catalog"):
            self.assertEqual(same(), "fail")
            self.assertIn("PROBLEM no catalog topics found in ", self.check()[1])

    def test_a_missing_supersedes_target_is_one_problem(self):
        rid = self.new()
        self.fill(rid, supersedes="R-0009")
        rc, out, err = self.check()
        self.assertEqual(rc, 1)
        self.assertEqual(out, "PROBLEM R-0001: supersedes R-0009, which does not exist\n"
                              "DRAFT R-0001: not ready to approve (1 thing missing); run check R-0001 for details\n")
        self.assertEqual(self.check(rid), (1, "PROBLEM R-0001: supersedes R-0009, which does not exist or cannot "
                                              "be read\n", ""))

    def test_check_one_draft_the_way_approve_will(self):
        rid = self.new()
        rc, out, err = self.check(rid)
        self.assertEqual((rc, err), (1, ""))
        lines = out.splitlines()
        self.assertEqual(len(lines), 6)
        self.assertIn("PROBLEM R-0001: 'goal' must be a non-empty string", lines)
        self.assertTrue(all(line.startswith("PROBLEM R-0001: ") for line in lines), lines)
        self.fill(rid, choice=dict(BAKED), ruled_out=[])
        rc, out, err = self.check(rid)
        self.assertEqual(rc, 1)
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("PROBLEM R-0001: technique 'baked-gi' does not fit this project", out)
        self.fill(rid)
        self.assertEqual(self.check(rid), (0, "R-0001: ready to approve\n", ""))
        # it is the same judgement approve makes
        self.use_godot("4.9.1")
        rc, out, err = self.check(rid)
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM R-0001: 'facts' must be what `request.py facts` prints", out)
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 1)

    def test_check_one_ignores_every_other_request(self):
        self.put("R-0007", "{broken")
        rid = self.new()
        self.assertEqual(rid, "R-0008")
        self.fill(rid)
        self.assertEqual(self.check(rid), (0, "R-0008: ready to approve\n", ""))
        self.assertEqual(self.check()[0], 1)

    def test_check_one_that_is_not_a_draft(self):
        rid = self.approved()
        other = self.new("more juice")
        self.assertEqual(self.call(request_tool.reject, self.game, other)[0], 0)
        self.assertEqual(self.check(rid), (1, "PROBLEM R-0001: cannot be approved: it is already approved\n", ""))
        self.assertEqual(self.check(other), (1, 'PROBLEM R-0002: cannot be approved: its status is "rejected" and '
                                                'only a draft can be approved\n', ""))

    def test_check_one_that_cannot_be_opened(self):
        self.put("R-0002", "{broken")
        for ref, needle in (("R-0099", "STOP No such request:"),
                            ("../R-0001", "is not a request id. Use the form R-0001."),
                            ("R-0002", "STOP R-0002.json is not valid JSON")):
            rc, out, err = self.check(ref)
            self.assertEqual((rc, out), (1, ""), ref)
            self.assertIn(needle, err)

    def test_check_writes_nothing_and_emits_nothing_for_any_role(self):
        rid = self.new()
        self.fill(rid)
        self.approved("nicer camera")
        self.new("more juice")
        for role in (None, "builder", "qa"):
            if role:
                os.environ["STUDIO_ROLE"] = role
            before, events = self.snapshot(), self.log()
            self.assertEqual(self.check()[0], 0)
            self.assertEqual(self.check(rid), (0, "R-0001: ready to approve\n", ""))
            self.assertEqual(self.check("R-0003")[0], 1)
            self.assertEqual((self.snapshot(), self.log()), (before, events), role)


class RefreshFactsTests(ToolBase):
    """J: a draft whose project changed under it is brought up to date, not thrown away."""

    def refresh(self, rid):
        return self.call(request_tool.refresh_facts, self.game, rid)

    def test_facts_changed_between_new_and_approve(self):
        rid = self.new()
        filled = self.fill(rid)
        self.use_renderer("mobile")
        self.assert_blocked(request_tool.approve, rid, "renderer is recorded as")
        rc, out, err = self.cli("refresh-facts", "--project-dir", str(self.game), rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, 'R-0001: renderer: "forward_plus" -> "mobile"\nR-0001: facts refreshed\n')
        req = self.read(rid)
        self.assertEqual(req["facts"], project_facts.gather(self.game)[0])
        self.assertEqual({k: v for k, v in req.items() if k != "facts"},
                         {k: v for k, v in filled.items() if k != "facts"})
        raw = self.path(rid).read_bytes()
        self.assertTrue(raw.endswith(b"}\n"))
        self.assertNotIn(b"\r", raw)
        self.assertEqual([p.name for p in self.rdir.iterdir() if p.suffix == ".tmp"], [])
        (event,) = self.events_of("request.facts_refreshed")
        self.assertEqual((event["actor"], event["project"], event["data"]),
                         ("human", "godot-game", {"request": rid, "changed": {"renderer": {"old": "forward_plus", "new": "mobile"}}}))
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)

    def test_engine_is_refreshed_with_the_facts(self):
        rid = self.new()
        self.fill(rid)
        self.use_godot("4.9.1")
        os.environ["STUDIO_ROLE"] = "tech-lead"
        rc, out, err = self.refresh(rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, 'R-0001: editor_version: "4.8.0" -> "4.9.1"\n'
                              'R-0001: engine: {"editor_version": "4.8.0", "name": "godot"} -> '
                              '{"editor_version": "4.9.1", "name": "godot"}\n'
                              "R-0001: facts refreshed\n")
        req = self.read(rid)
        self.assertEqual(req["engine"], {"name": "godot", "editor_version": "4.9.1"})
        self.assertEqual(req["facts"]["editor_version"], "4.9.1")
        event = self.events_of("request.facts_refreshed")[0]
        self.assertEqual(event["actor"], "tech-lead")
        self.assertEqual(sorted(event["data"]["changed"]), ["editor_version"])
        self.assertEqual(event["data"]["engine"], {"old": {"name": "godot", "editor_version": "4.8.0"},
                                                   "new": {"name": "godot", "editor_version": "4.9.1"}})
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid)[0], 0)

    def test_an_engine_record_that_alone_is_wrong_is_put_right(self):
        rid = self.new()
        self.fill(rid, engine={"name": "godot", "editor_version": "1.0"})
        rc, out, err = self.refresh(rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, 'R-0001: engine: {"editor_version": "1.0", "name": "godot"} -> '
                              '{"editor_version": "4.8.0", "name": "godot"}\n'
                              "R-0001: facts refreshed\n")
        self.assertEqual(self.read(rid)["engine"], {"name": "godot", "editor_version": "4.8.0"})
        data = self.events_of("request.facts_refreshed")[0]["data"]
        self.assertEqual((data["changed"], data["engine"]["old"]), ({}, {"name": "godot", "editor_version": "1.0"}))
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid)[0], 0)

    def test_an_uncatalogued_request_is_never_measured_against_the_catalog(self):
        rid = self.new()
        self.fill(rid, topic="uncatalogued")
        with mock.patch.object(request_schema, "_catalog_technique", side_effect=AssertionError("catalog was read")):
            self.assertEqual(request_schema.fit_problems(self.read(rid)), [])
            self.assertEqual(request_schema.fit_problems("not a request"), [])
        self.use_godot("4.9.1")
        with mock.patch.object(request_schema, "_catalog_technique", side_effect=AssertionError("catalog was read")):
            rc, out, err = self.refresh(rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertNotIn("no longer fits", out)

    def test_nothing_changed_writes_nothing(self):
        rid = self.new()
        before, events = self.snapshot(), self.log()
        self.assertEqual(self.refresh(rid), (0, "R-0001: facts are already what the project says\n", ""))
        self.assertEqual((self.snapshot(), self.log()), (before, events))

    def test_hand_edited_facts_are_put_right(self):
        rid = self.new()
        good = self.read(rid)["facts"]
        self.put(rid, dict(self.read(rid), facts=dict(good, has_scene_objects=True, extra="x"), engine="godot"))
        rc, out, err = self.refresh(rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn('R-0001: extra: "x" -> null\n', out)
        self.assertIn("R-0001: has_scene_objects: true -> false\n", out)
        self.assertIn('R-0001: engine: "godot" -> {', out)
        self.assertEqual(self.read(rid)["facts"], good)
        for junk in ("x", None, [1], 5):
            self.put(rid, dict(self.read(rid), facts=junk))
            self.assertEqual(self.refresh(rid)[0], 0, junk)
            self.assertEqual(self.read(rid)["facts"], good)

    def test_says_when_the_choice_no_longer_fits(self):
        scene = self.game / "Assets" / "Scenes" / "Level.tscn"
        level = ('[gd_scene format=3]\n\n[node name="Level" type="Node3D"]\n\n'
                 '[node name="Floor" type="MeshInstance3D" parent="."]\n')
        scene.write_text(level, encoding="utf-8")
        rid = self.new()
        self.fill(rid, choice=dict(BAKED), ruled_out=[])
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid)[0], 0)
        scene.unlink()
        rc, out, err = self.refresh(rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "R-0001: has_scene_objects: true -> false\n"
                              "R-0001: facts refreshed\n"
                              "R-0001: the recorded choice no longer fits: technique 'baked-gi' does not fit this "
                              "project: needs has_scene_objects to be one of [true], but it is false\n"
                              "R-0001: choose again before approving; `check R-0001` says what is left\n")
        self.assertEqual(self.read(rid)["choice"], BAKED)
        self.assertEqual(self.events_of("request.facts_refreshed")[0]["data"]["misfit"],
                         ["technique 'baked-gi' does not fit this project: needs has_scene_objects to be one of "
                          "[true], but it is false"])
        # a draft with no choice yet, or an uncatalogued one, has nothing to misfit
        other = self.new("more")
        self.fill(other, topic="uncatalogued", choice=dict(BAKED, technique="rain"))
        bare = self.new("bare")
        scene.write_text(level, encoding="utf-8")
        for r in (other, bare):
            rc, out, err = self.refresh(r)
            self.assertEqual((rc, err), (0, ""))
            self.assertIn("%s: facts refreshed\n" % r, out)
            self.assertNotIn("no longer fits", out)
            self.assertNotIn("misfit", self.events_of("request.facts_refreshed")[-1]["data"])

    def test_only_a_draft_can_be_refreshed(self):
        rid = self.approved()
        other = self.new("more juice")
        self.assertEqual(self.call(request_tool.reject, self.game, other)[0], 0)
        self.use_renderer("mobile")
        self.assert_blocked(request_tool.refresh_facts, rid, "R-0001 cannot have its facts refreshed: it is approved",
                            "approve a new request that supersedes it")
        self.assert_blocked(request_tool.refresh_facts, other,
                            'R-0002 cannot have its facts refreshed: its status is "rejected" and only a draft')
        self.assertEqual(self.events_of("request.facts_refreshed"), [])

    def test_refused_when_the_id_differs_from_the_file_name(self):
        rid = self.new()
        self.put(rid, dict(self.read(rid), id="R-0007"))
        self.use_renderer("mobile")
        self.assert_blocked(request_tool.refresh_facts, rid, "'id' must match the file name R-0001.json")

    def test_stops_when_a_fact_cannot_be_read(self):
        rid = self.new()
        (self.game / "project.godot").unlink()
        self.assert_stopped(request_tool.refresh_facts, rid, "STOP cannot determine 'renderer'")

    def test_request_that_cannot_be_opened(self):
        self.put("R-0002", "{broken")
        self.assert_stopped(request_tool.refresh_facts, "R-0099", "STOP No such request:")
        self.assert_stopped(request_tool.refresh_facts, "../R-0001", "is not a request id. Use the form R-0001.")
        self.assert_stopped(request_tool.refresh_facts, "R-0002", "STOP R-0002.json is not valid JSON")
        rc, out, err = self.cli("refresh-facts", "--project-dir", str(self.tmp / "nope"), "R-0001")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("holds no game.json, so it is no game's folder", err)

    def test_failed_write_changes_nothing(self):
        rid = self.new()
        self.use_renderer("mobile")
        before, events = self.snapshot(), self.log()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.refresh(rid)
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("STOP R-0001 was not refreshed: cannot write the request: disk full", err)
        self.assertEqual((self.snapshot(), self.log()), (before, events))


class ListAndRejectTests(ToolBase):
    """K."""

    def test_list_says_when_there_is_nothing(self):
        self.assertEqual(self.cli("list", "--project-dir", str(self.game)), (0, "no requests yet\n", ""))
        shutil.rmtree(self.rdir)
        self.assertEqual(self.cli("list", "--project-dir", str(self.game)), (0, "no requests yet\n", ""))
        self.new()
        self.assertNotIn("no requests yet", self.cli("list", "--project-dir", str(self.game))[1])

    def test_list_with_only_broken_files_does_not_say_there_are_none(self):
        self.put("R-0001", "{broken")
        rc, out, err = self.cli("list", "--project-dir", str(self.game))
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("PROBLEM R-0001.json: not valid JSON", err)

    def test_reject_refuses_a_record_whose_id_is_not_its_file_name(self):
        self.put("R-0009", {"id": "R-0003", "status": "draft", "ask": "x"})
        self.assert_blocked(request_tool.reject, "R-0009",
                            "R-0009 cannot be rejected: 'id' must match the file name R-0009.json")
        self.assertEqual(self.read("R-0009"), {"id": "R-0003", "status": "draft", "ask": "x"})
        self.assertEqual(self.events_of("request.rejected"), [])
        for bad in (None, 7, ["R-0009"]):
            self.put("R-0009", {"id": bad, "status": "draft", "ask": "x"})
            self.assert_blocked(request_tool.reject, "R-0009", "'id' must match the file name R-0009.json")


class TicketKindAndSectionTests(ToolBase):
    def text(self, tid):
        return (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")

    def test_kind_defaults_to_code_and_is_recorded(self):
        tid = ticket.new_ticket(self.game, "Move paddle")
        self.assertEqual(ticket.split_front_matter(self.text(tid))[0]["kind"], "code")
        tid = ticket.new_ticket(self.game, "Check feel", kind="playtest")
        self.assertEqual(ticket.split_front_matter(self.text(tid))[0]["kind"], "playtest")
        self.assertEqual([e["data"]["kind"] for e in self.events_of("ticket.created")], ["code", "playtest"])

    def test_unknown_kind_is_refused_before_anything_is_written(self):
        self.put("R-0001", {"id": "R-0001", "status": "approved", "ask": "x", "tickets": []})
        before, events = self.snapshot(), self.log()
        for kind in ("human", "measure", "", "code\nstage: done", None):
            with self.assertRaises(SystemExit) as cm:
                ticket.new_ticket(self.game, "x", request_ref="R-0001", kind=kind)
            self.assertIn("is not a ticket kind. Use one of: code, sim-test, godot-test, playtest", str(cm.exception))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)

    def test_cli_kind(self):
        rc, out, err = self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "Lights",
                                               "--kind", "godot-test"])
        self.assertEqual((rc, out.strip()), (0, "T-0001"))
        self.assertEqual(ticket.split_front_matter(self.text("T-0001"))[0]["kind"], "godot-test")
        rc, out, err = self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "Plain"])
        self.assertEqual(ticket.split_front_matter(self.text("T-0002"))[0]["kind"], "code")
        with self.assertRaises(SystemExit) as cm:
            self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "x", "--kind", "human"])
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(sorted(p.name for p in (self.game / "tickets").glob("T-*.md")), ["T-0001.md", "T-0002.md"])

    def test_both_templates_carry_kind(self):
        self.assertIn("\nkind: {{kind}}\n", (REPO / "templates" / "docs" / "ticket.md").read_text(encoding="utf-8"))
        shutil.rmtree(self.root / "templates" / "docs")
        tid = ticket.new_ticket(self.game, "A", kind="sim-test", acceptance=["- [ ] a"], out_of_scope=["- b"])
        text = self.text(tid)
        self.assertEqual(ticket.split_front_matter(text)[0]["kind"], "sim-test")
        self.assertNotIn("{", text)
        self.assertEqual(ticket.c1_problems(ticket.split_front_matter(text)[1]), [])

    def test_sections_given_at_creation_meet_c1(self):
        tid = ticket.new_ticket(self.game, "A", acceptance=["- [ ] paddle moves", "- [ ] ball bounces"],
                                out_of_scope=["- AI opponent"])
        text = self.text(tid)
        _, body = ticket.split_front_matter(text)
        self.assertEqual(ticket.section_text(body, "Acceptance criteria"), "- [ ] paddle moves\n- [ ] ball bounces")
        self.assertEqual(ticket.section_text(body, "Out of scope"), "- AI opponent")
        self.assertEqual(ticket.section_text(body, "Evidence"), "")
        self.assertIn("<!-- Observable", text)  # the guidance comment stays, above the lines
        self.assertLess(text.index("<!-- Observable"), text.index("- [ ] paddle moves"))
        self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "ready")[0], 0)
        only = ticket.new_ticket(self.game, "B", acceptance=["- [ ] x"])
        self.assertEqual(ticket.c1_problems(ticket.split_front_matter(self.text(only))[1]), ["Out of scope"])

    def test_fill_section(self):
        text = "# T\n\n## Acceptance criteria\n<!-- one\nper line -->\n\n## Out of scope\n\n## Evidence\n"
        out = ticket.fill_section(text, "Acceptance criteria", ["- [ ] a", "- [ ] b\\1"])
        self.assertEqual(out, "# T\n\n## Acceptance criteria\n<!-- one\nper line -->\n- [ ] a\n- [ ] b\\1\n\n"
                              "## Out of scope\n\n## Evidence\n")
        out = ticket.fill_section(text, "Out of scope", ["- c"])
        self.assertEqual(out, "# T\n\n## Acceptance criteria\n<!-- one\nper line -->\n\n## Out of scope\n- c\n\n"
                              "## Evidence\n")
        # A template without the section still gets the lines, under a new heading.
        out = ticket.fill_section("# T\n\n## Evidence\n", "Out of scope", ["- c"])
        self.assertEqual(out, "# T\n\n## Evidence\n\n## Out of scope\n- c\n")
        self.assertEqual(ticket.section_text(out, "Out of scope"), "- c")
        self.assertEqual(ticket.section_text(out, "Evidence"), "")


class BuilderRoleTests(ToolBase):
    """C3: the hook keeps the builder out of requests/ for Edit and Write; the tools that
    write there themselves must keep the same rule, or Bash is a way round it."""

    WHY = ("C3 spec change control (P1): role 'builder' may not edit requests/ (%s). Escalate to "
           "tech-lead or the human; do not change the request.")
    NO_TICKETS = ("C3 spec change control (P1): role 'builder' makes no tickets (%s). Say in your answer what is missing: "
                  "tech-lead or the human decides what is built.")

    def setUp(self):
        super().setUp()
        self.draft = self.new()
        self.fill(self.draft)
        self.done = self.approved("nicer camera")
        for name in sorted(p.name for p in (self.game / "tickets").glob("T-*.md")):
            (self.game / "tickets" / name).unlink()
        self.put(self.done, dict(self.read(self.done), tickets=[]))

    def attempts(self):
        """(what the message names, call, value a refusal returns)"""
        game = self.game
        return (
            ("request.py new", lambda: request_tool.new_request(game, "more juice"), None),
            ("request.py approve %s" % self.draft, lambda: request_tool.approve(game, self.draft), 1),
            ("request.py reject %s" % self.draft, lambda: request_tool.reject(game, self.draft), 1),
            ("request.py tickets %s" % self.done, lambda: request_tool.make_tickets(game, self.done), 1),
            ("request.py refresh-facts %s" % self.draft, lambda: request_tool.refresh_facts(game, self.draft), 1),
            ("request.py refresh-facts %s" % self.draft,
             lambda: request_tool.main(["refresh-facts", "--project-dir", str(game), self.draft]), 1),
            ("request.py new", lambda: request_tool.main(["new", "--project-dir", str(game), "--ask", "x"]), 1),
            ("request.py approve %s" % self.draft,
             lambda: request_tool.main(["approve", "--project-dir", str(game), self.draft]), 1),
            ("request.py reject %s" % self.draft,
             lambda: request_tool.main(["reject", "--project-dir", str(game), self.draft]), 1),
            ("request.py tickets %s" % self.done,
             lambda: request_tool.main(["tickets", "--project-dir", str(game), self.done]), 1),
        )

    def test_builder_cannot_write_requests_through_the_request_tool(self):
        os.environ["STUDIO_ROLE"] = "builder"
        before, events = self.snapshot(), self.log()
        for n, (what, attempt, refusal) in enumerate(self.attempts(), 1):
            result, out, err = self.call(attempt)
            self.assertEqual((result, out), (refusal, ""), what)
            self.assertEqual(err, "BLOCKED [C3] %s\n" % (self.WHY % what))
            self.assertEqual(self.snapshot(), before, what)
            new = self.log()[len(events):]
            self.assertEqual(len(new), n, what)
            last = new[-1]
            self.assertEqual((last["type"], last["control"], last["status"], last["actor"], last["project"],
                              last["summary"]),
                             ("control.blocked", "C3", "blocked", "builder", "godot-game", self.WHY % what))

    def test_builder_cannot_link_a_ticket_to_a_request(self):
        os.environ["STUDIO_ROLE"] = "builder"
        before, events = self.snapshot(), self.log()
        what = "ticket.py new --request-ref %s" % self.done
        for attempt in (lambda: ticket.new_ticket(self.game, "Sneak", request_ref=self.done),
                        lambda: ticket.main(["new", "--project-dir", str(self.game), "--title", "Sneak",
                                             "--request-ref", self.done])):
            with self.assertRaises(SystemExit) as cm:
                self.call(attempt)
            self.assertEqual(str(cm.exception), "BLOCKED [C3] %s" % (self.NO_TICKETS % what))
            self.assertEqual(self.snapshot(), before)
        new = self.log()[len(events):]
        self.assertEqual([(e["type"], e["control"], e["status"], e["actor"], e["project"], e["summary"],
                           e["data"]["request_ref"]) for e in new],
                         [("control.blocked", "C3", "blocked", "builder", "godot-game", self.NO_TICKETS % what,
                           self.done)] * 2)

    def test_builder_refusal_comes_before_any_other_answer(self):
        # Even a request that does not exist, or an id that is not one, gets the C3 answer:
        # the builder learns nothing and touches nothing.
        os.environ["STUDIO_ROLE"] = "builder"
        for rid in ("R-0099", "../R-0001"):
            for fn in (request_tool.approve, request_tool.reject, request_tool.make_tickets,
                       request_tool.refresh_facts):
                rc, out, err = self.call(fn, self.game, rid)
                self.assertEqual(rc, 1)
                self.assertIn("BLOCKED [C3]", err)
            with self.assertRaises(SystemExit) as cm:
                ticket.new_ticket(self.game, "x", request_ref=rid)
            self.assertIn("BLOCKED [C3]", str(cm.exception))
        self.assertEqual({e["control"] for e in self.events_of("control.blocked")}, {"C3"})

    def test_other_roles_may_do_all_but_decide(self):
        for role in (None, "tech-lead", "qa", "human"):
            rid = self.approved("more juice")  # the person's
            if role:
                os.environ["STUDIO_ROLE"] = role
            blocked = len(self.events_of("control.blocked"))
            self.put(rid, dict(self.read(rid), tickets=[]))
            self.assertEqual(self.call(request_tool.make_tickets, self.game, rid)[0], 0, role)
            tid = ticket.new_ticket(self.game, "Split out", request_ref=rid)
            self.assertIn(tid, self.read(rid)["tickets"])
            other = self.new("nicer menus")
            self.assertEqual(self.call(request_tool.refresh_facts, self.game, other)[0], 0, role)
            self.assertEqual(len(self.events_of("control.blocked")), blocked, role)
            os.environ.pop("STUDIO_ROLE", None)

    def test_builder_may_still_read(self):
        os.environ["STUDIO_ROLE"] = "builder"
        before = self.snapshot()
        for cmd in ("facts", "topics", "check", "list"):
            rc, out, err = self.cli(cmd, "--project-dir", str(self.game))
            # setUp left an approved request with no tickets, which `check` now reports (finding H):
            # the builder is told so like anyone else, and is not refused.
            self.assertEqual((rc, err), (1 if cmd == "check" else 0, ""), cmd)
            self.assertTrue(out, cmd)
        self.assertIn("PROBLEM %s: is approved but lists no tickets" % self.done,
                      self.cli("check", "--project-dir", str(self.game))[1])
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), self.draft),
                         (0, "%s: ready to approve\n" % self.draft, ""))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("control.blocked"), [])
        self.assertEqual(self.read(self.done)["tickets"], [])


class TurnTests(ToolBase):
    """Two commands on one request take turns, so a yes and a no at the same moment are never both done."""

    def test_a_command_waits_for_the_one_that_is_changing_the_request(self):
        rid = self.new()
        self.fill(rid)
        before = self.snapshot()
        with records.locked(self.path(rid)), mock.patch.object(records, "LOCK_WAIT", 0.1):
            for name in ("approve", "reject", "refresh-facts", "tickets"):
                with self.subTest(command=name):
                    self.assertEqual(self.cli(name, "--project-dir", str(self.game), rid),
                                     (1, "", "STOP R-0001 was not changed: another command is changing R-0001.json; "
                                             "nothing was written, so run this one again\n"))
            self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid)[0], 0)  # reading needs no turn
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid)[0], 0)
        self.assertEqual(self.cli("approve", "--project-dir", str(self.game), rid)[0], 1)
        self.assertEqual((self.read(rid)["status"], self.ticket_files()), ("rejected", []))

    def test_an_approval_waits_for_the_one_that_is_changing_the_request_it_replaces(self):
        first, second = self.approved(), self.new("even better lighting")
        self.fill(second, supersedes=first)
        before, approve = self.snapshot(), ("approve", "--project-dir", str(self.game), second)
        with records.locked(self.path(first)), mock.patch.object(records, "LOCK_WAIT", 0.1):
            self.assertEqual(self.cli(*approve), (1, "", "STOP R-0002 was not changed: another command is changing R-0001.json; "
                                                         "nothing was written, so run this one again\n"))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.cli(*approve)[0], 0)
        self.assertEqual((self.read(first)["status"], self.read(second)["status"]), ("superseded", "approved"))

    def test_a_refusal_before_anything_is_read_takes_no_lock(self):
        rid = self.new()
        with mock.patch.object(records, "locked", side_effect=AssertionError("the lock was taken")):
            for wrong in ("R-0009", "../R-0001", ""):
                self.assertEqual(self.cli("approve", "--project-dir", str(self.game), wrong)[0], 1)
            os.environ["STUDIO_ROLE"] = "builder"
            self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid)[0], 1)


class OneHomeTests(ToolBase):
    """M: a rule the ticket and request tools share is written once, in tools/records.py
    (the slug rule is the catalog's). Each test turns the one definition off, or watches it,
    and expects every user of the rule to follow."""

    SOURCES = ("ticket.py", "request.py", "request_schema.py")

    def test_the_request_id_rule_is_written_once(self):
        for good in ("R-0001", "R-0000", "R-9999"):
            self.assertTrue(records.is_request_id(good), good)
            self.assertEqual(request_schema.path_for(self.game, good), self.rdir / (good + ".json"))
        for bad in ("R-1", "R-00001", "R-10000", "r-0001", "R-0001\n", " R-0001", "R-0001 ", "R-0001.json",
                    "../R-0001", "R-000\u0661", "T-0001", "", None, 5, True, ["R-0001"]):
            self.assertFalse(records.is_request_id(bad), bad)
            self.assertIsNone(request_schema.path_for(self.game, bad), bad)
        for name in self.SOURCES:
            source = (REPO / "tools" / name).read_text(encoding="utf-8")
            self.assertNotIn("R-[0-9]", source, name)
            self.assertNotIn("R-([0-9]", source, name)
            self.assertNotIn("R-\\d", source, name)
        rid = self.approved()
        self.assertEqual(request_tool.next_id(self.game), "R-0002")
        with mock.patch.object(records, "is_request_id", return_value=False):
            self.assertIsNone(request_schema.path_for(self.game, rid))
            self.assertEqual(request_schema.load_all(self.game),
                             ({}, ["R-0001.json: file name must look like R-0001.json"]))
            self.assertEqual(request_tool.next_id(self.game), "R-0001")  # no file counts as a request
            self.assertIn("'id' must look like R-0001", request_schema.validate(self.read(rid)))
            with self.assertRaises(SystemExit) as cm:
                self.call(ticket.new_ticket, self.game, "x", request_ref=rid)
            self.assertIn("is not a request id", str(cm.exception))

    def test_next_id_counts_only_files_named_as_requests(self):
        self.rdir.mkdir(exist_ok=True)
        for name in ("R-0007.json", "R-0009.json.tmp", "R-00011.json", "R-12.json", "r-0020.json", "R-0030.txt",
                     "R-0040.json.bak"):
            (self.rdir / name).write_text("{}", encoding="utf-8")
        self.assertEqual(request_tool.next_id(self.game), "R-0008")
        (self.rdir / "R-9999.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(request_tool.next_id(self.game))

    def test_one_function_reads_a_request_file(self):
        path = self.rdir / "R-0001.json"
        self.rdir.mkdir(exist_ok=True)
        value, raw, error = records.read_json(path)
        self.assertEqual((value, raw), (None, None))
        self.assertIsInstance(error, OSError)
        for text in ("{nope", "", "[" * 200000):
            path.write_text(text, encoding="utf-8")
            value, raw, error = records.read_json(path)
            self.assertEqual((value, raw), (None, None), text[:10])
            self.assertIsInstance(error, (ValueError, RecursionError), text[:10])
            self.assertNotIsInstance(error, OSError)
        path.write_bytes(b'{"ask": "\xff\xfe"}')
        self.assertIsInstance(records.read_json(path)[2], ValueError)
        path.write_bytes(b'\xef\xbb\xbf{"ask": "caf\xc3\xa9"}')
        self.assertEqual(records.read_json(path), ({"ask": "caf\u00e9"}, b'\xef\xbb\xbf{"ask": "caf\xc3\xa9"}', None))
        path.write_text("[1]", encoding="utf-8")  # what the value must be is the caller's rule
        self.assertEqual(records.read_json(path), ([1], b"[1]", None))
        path.unlink()
        self.assertFalse(hasattr(request_schema, "load"), "request_schema.load had no caller and is gone")

        rid = self.approved()
        with mock.patch.object(records, "read_json", wraps=records.read_json) as read:
            request_schema.load_all(self.game)
            self.assertEqual([c.args[0].name for c in read.call_args_list], ["R-0001.json"])
            read.reset_mock()
            self.cli("tickets", "--project-dir", str(self.game), rid)
            self.assertEqual([c.args[0].name for c in read.call_args_list], ["R-0001.json"])
            read.reset_mock()
            self.call(ticket.new_ticket, self.game, "x", request_ref=rid)
            self.assertEqual([c.args[0].name for c in read.call_args_list], ["R-0001.json"])
        with mock.patch.object(records, "read_json", return_value=(None, None, ValueError("gone wrong"))):
            said = "not valid JSON: gone wrong; put that place right, or take the last good version from git"
            self.assertEqual(request_schema.load_all(self.game), ({}, ["R-0001.json: " + said]))
            rc, out, err = self.cli("tickets", "--project-dir", str(self.game), rid)
            self.assertEqual((rc, out, err), (1, "", "STOP R-0001.json is %s\n" % said))
            with self.assertRaises(SystemExit) as cm:
                self.call(ticket.new_ticket, self.game, "x", request_ref=rid)
            self.assertIn("R-0001 is not an approved request", str(cm.exception))
        with mock.patch.object(records, "read_json", return_value=(None, None, OSError("no disk"))):
            self.assertEqual(request_schema.load_all(self.game), ({}, ["R-0001.json: cannot read: no disk"]))
            rc, out, err = self.cli("tickets", "--project-dir", str(self.game), rid)
            self.assertEqual((rc, out, err), (1, "", "STOP R-0001 cannot be read: no disk\n"))
        with mock.patch.object(records, "read_json", return_value=(None, None, FileNotFoundError(2, "gone"))):
            rc, out, err = self.cli("tickets", "--project-dir", str(self.game), rid)
            self.assertEqual((rc, out, err), (1, "", "STOP No such request: %s. `request.py list` names those there are\n"
                                                     % self.path(rid)))

    def test_one_function_writes_a_request_file(self):
        self.assertEqual(records.request_bytes({"ask": "caf\u00e9", "tickets": ["T-0001"]}),
                         b'{\n  "ask": "caf\xc3\xa9",\n  "tickets": [\n    "T-0001"\n  ]\n}\n')
        marked = lambda req: json.dumps(dict(req, written_by="records")).encode("utf-8")  # noqa: E731
        with mock.patch.object(records, "request_bytes", side_effect=marked):
            rid = self.new()
            self.assertEqual(self.read(rid)["written_by"], "records", "new")
            self.put(rid, {k: v for k, v in self.read(rid).items() if k != "written_by"})
            self.fill(rid)
            self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
            self.assertEqual(self.read(rid)["written_by"], "records", "approve")
            self.put(rid, {k: v for k, v in self.read(rid).items() if k != "written_by"})
            self.call(ticket.new_ticket, self.game, "x", request_ref=rid)
            self.assertEqual(self.read(rid)["written_by"], "records", "ticket.py new --request-ref")
            other = self.new("more")
            self.put(other, {k: v for k, v in self.read(other).items() if k != "written_by"})
            self.assertEqual(self.call(request_tool.reject, self.game, other)[0], 0)
            self.assertEqual(self.read(other)["written_by"], "records", "reject")

    def test_one_function_makes_a_new_record(self):
        path = self.rdir / "R-0001.json"
        self.rdir.mkdir(exist_ok=True)
        with self.assertRaises(TypeError):
            records.write_new(path, "text is no bytes")  # the file is there by then, and the write fails
        self.assertFalse(path.exists())
        records.write_new(path, b"{}")
        with self.assertRaises(FileExistsError):
            records.write_new(path, b"[]")
        self.assertEqual(path.read_bytes(), b"{}")

    def test_one_function_makes_text_one_line(self):
        self.assertFalse(hasattr(request_tool, "_one_line"))
        rid = self.new("better\nlighting")
        self.fill(rid, goal="Some\ndepth.", done_when=[{"outcome": "Depth\tis visible.", "check": "human", "evidence": "A\nnote."}, DONE_WHEN[1]],
                  ruled_out=[{"technique": "baked-gi", "reason": "Nothing\nto bake."}])
        marked = lambda text: str(text).replace("\n", "<NL>").replace("\t", "<NL>")  # noqa: E731
        with mock.patch.object(records, "one_line", side_effect=marked):
            self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
            tid = self.read(rid)["tickets"][-1]
            text = self.ticket_text(tid)
            self.assertEqual(self.meta(tid)["title"], "Playtest: Some<NL>depth.")
            self.assertIn("- [ ] Depth<NL>is visible. (human: A<NL>note.)\n", text)
            self.assertIn("- Do not use baked-gi: Nothing<NL>to bake.\n", text)
            # the repair names an outcome the same way, on the screen and in the event
            self.ticket_path(tid).unlink()
            rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
            self.assertEqual((rc, err), (0, ""))
            self.assertIn("R-0001: no ticket carries the outcome: Depth<NL>is visible.\n", out)
            self.assertEqual(self.events_of("request.tickets_repaired")[0]["data"]["outcomes"], ["Depth<NL>is visible."])

    def test_the_slug_rule_is_the_catalogs(self):
        self.assertFalse(hasattr(request_tool, "_ENGINE_RE"))
        self.assertEqual(self.cli("topics", "--project-dir", str(self.game))[0], 0)
        with mock.patch.object(catalog_schema, "_slug", return_value=False):
            rc, out, err = self.cli("topics", "--project-dir", str(self.game))
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("cannot tell which engine this game uses", err)


class WorkedExampleTests(ToolBase):
    """The refine-request skill's worked examples stay true. Each goes on in the game of the one before.

    Held: every command, which runs here as it stands there, and every block of output, of a record and of a ticket; what
    is quoted from the catalog (the question and its choices, the everyday words, what a technique requires or cannot
    reach, the names in Godot); number, kind, title and quoted lines of the tickets. The conversation around them is
    written by hand, and so is the game's view that it speaks of."""

    GAME = "games/feel-test"

    def setUp(self):
        """The game lies in the studio, and both are in git: the examples also save what was decided."""
        super().setUp()
        del os.environ["STUDIO_EVENTS"]  # the log lies where the examples say it does
        shutil.copy(REPO / ".gitignore", self.root)
        (self.root / "games").mkdir()
        self.game = Path(shutil.move(self.game, self.root / self.GAME))
        self.rdir = self.game / "requests"
        for words in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "a new game"]):
            self.git(*words)

    def git(self, *words):
        done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *words],
                              cwd=self.root, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, (words, done.stderr))
        return done.stdout
    ASKED = {"R-0001": "weakest-machine", "R-0002": "world-size", "R-0003": "how-strong"}  # the one question out of the catalog

    def examples(self):
        """[(file name, text, record)] in the order of the request ids."""
        found = []
        for path in (SKILL.parent / "examples").glob("*.md"):
            text = path.read_text(encoding="utf-8")
            record = text.split("## The record as written before the recommendation")[1].split("```json\n")[1].split("```")[0]
            found.append((path.name, text, json.loads(record)))
        return sorted(found, key=lambda example: example[2]["id"])

    def blocks(self, text):
        return re.findall(r"^```(\w*)\n(.*?)^```$", text, re.S | re.M)

    def run_commands(self, text, record):
        """Run the example's commands, as they stand there; the record goes in after `new`. Returns what was printed."""
        rid, names, said = record["id"], [], []
        for line in "".join(block for _, block in self.blocks(text)).splitlines():
            if line.startswith("git "):
                self.git(*shlex.split(line)[1:])
                names.append(shlex.split(line)[1])
            if not line.startswith("python "):
                continue
            _, tool, name, option, game, *rest = shlex.split(line)
            self.assertEqual((tool, option, game), ("tools/request.py", "--project-dir", self.GAME))
            rc, out, err = self.cli(name, option, str(self.game), *rest)
            self.assertEqual((rc, err), (0, ""), line)
            names.append(name)
            said.append(out)
            if name == "new":
                self.assertEqual((out, rest), (rid + "\n", ["--ask", " " + record["ask"]]))
                fresh = self.read(rid)
                for field in ("id", "status", "ask", "engine", "facts", "tickets"):
                    self.assertEqual(record[field], fresh[field], field)
                said.append(self.cli("check", option, str(self.game), rid)[1])
                self.put(rid, record)
        self.assertEqual(names, ["facts", "topics", "new", "check", "approve", "add", "commit"])
        self.assertEqual(self.git("status", "--porcelain"), "")  # all that was written for the decision is saved
        return said + [self.cli("list", "--project-dir", str(self.game))[1]]

    def test_every_block_is_what_the_tool_says_and_writes(self):
        examples = self.examples()
        self.assertEqual([record["id"] for _, _, record in examples], ["R-0001", "R-0002", "R-0003"])
        notes = (REPO / "templates" / "docs" / "direction.md").read_text(encoding="utf-8").splitlines()
        for name, text, record in examples:
            with self.subTest(example=name):
                said = self.run_commands(text, record)
                for kind, block in self.blocks(text):
                    if kind == "markdown" and block.startswith("---\n"):  # a whole ticket
                        self.assertEqual(block, self.ticket_text(re.search(r"^id: (T-\d{4})$", block, re.M)[1]))
                    elif kind == "markdown" and block.startswith("## Acceptance criteria\n"):  # what one asks for and rules out
                        tid = re.findall(r"`tickets/(T-\d{4})\.md`", text[:text.index(block)])[-1]
                        self.assertEqual([line for line in block.splitlines() if line],
                                         [line for line in self.ticket_text(tid).splitlines()
                                          if line.startswith(("- ", "## Acceptance", "## Out of scope"))])
                    elif kind == "markdown":  # what the person wrote under a heading of their direction notes
                        self.assertIn(block.splitlines()[0], notes)
                    elif kind == "json" and '"id"' in block:
                        self.assertEqual(json.loads(block), record)
                    elif not block.startswith(("python ", "git ")):
                        self.assertIn(block, said)

    def test_every_ticket_is_described_as_it_was_written(self):
        for name, text, record in self.examples():
            with self.subTest(example=name):
                self.run_commands(text, record)
                tickets, flat = self.read(record["id"])["tickets"], " ".join(text.split())
                whole = re.findall(r"^id: (T-\d{4})$", text, re.M)
                named = re.findall(r'`tickets/(T-\d{4})\.md`, kind `([\w-]+)`, titled "(.*?)"', flat)
                self.assertEqual(sorted(whole + [tid for tid, _, _ in named]), tickets)
                for tid, kind, title in named:
                    self.assertEqual((self.meta(tid)["kind"], self.meta(tid)["title"]), (kind, title))
                told = {tid: "playtest" if self.meta(tid)["kind"] == "playtest" else "automatic check" for tid in tickets}
                self.assertEqual(dict(re.findall(r"(T-\d{4}) \((automatic check|playtest)\)", flat)), told)
                for line in re.findall(r'"(Do not use .*?)"', flat):
                    for tid in tickets:
                        self.assertIn("- %s\n" % line, self.ticket_text(tid))
                for line in re.findall(r'one criterion: "(.*?)"', flat):
                    self.assertEqual(re.findall(r"^- \[ \] (.*)$", self.ticket_text(tickets[-1]), re.M), [line])

    def test_a_decision_names_every_file_that_it_wrote(self):
        """So the skill can say what to commit: the requests and tickets that its lines name, and the log."""
        def written_by(*argv):
            self.git("add", "-A")
            self.git("commit", "-q", "-m", "before " + " ".join(argv))
            rc, out, err = self.cli(argv[0], "--project-dir", str(self.game), *argv[1:])
            self.assertEqual((rc, err), (0, ""))
            named = ["%s/%s" % (self.GAME, "tickets/%s.md" % x if x[0] == "T" else "requests/%s.json" % x)
                     for x in re.findall(r"\b[RT]-\d{4}\b", out)]
            wrote = [line[3:] for line in self.git("status", "--porcelain", "-uall").splitlines()]
            self.assertEqual(sorted(wrote), sorted({"log/events.jsonl", *named}), out)

        first, second, third = self.new(), self.new("even better lighting"), self.new("no light at all")
        self.fill(first)
        written_by("approve", first)
        self.fill(second, supersedes=first)
        written_by("approve", second)
        written_by("reject", third)

    def test_what_is_quoted_from_the_catalog_stands_there(self):
        for name, text, record in self.examples():
            with self.subTest(example=name):
                topic, chosen, flat = catalog_schema.load_topic("godot", record["topic"]), record["choice"], " ".join(text.split())
                techniques = {t["id"]: t for t in topic["techniques"]}
                self.assertEqual(chosen["engine_name"], techniques[chosen["technique"]]["engine_name"])
                self.assertEqual({chosen["technique"]} | {r["technique"] for r in record["ruled_out"]}, set(techniques))
                talk = " ".join(text.split("## The conversation\n")[1].split("\n## ")[0].split())
                names = " ".join(t["engine_name"] for t in techniques.values())
                for word in re.findall(r"\*([A-Z]\w+)\*", talk):  # the names to look up in Godot
                    self.assertIn(word, names)

                found = re.search(r"`topics` lists `([\w-]+)` with (.*?)\. `new` prints `(R-\d{4})`", flat)
                self.assertEqual((found[1], found[3]), (record["topic"], record["id"]))
                words = re.findall('"(.*?)"', found[2])
                self.assertTrue(words and set(words) <= set(topic["plain_names"]), words)

                questions = {q["id"]: q for q in topic["questions"]}
                asked = questions.pop(self.ASKED[record["id"]])
                self.assertIn(asked["ask"], [answer["question"] for answer in record["answers"]])
                self.assertIn(asked["ask"].lower(), talk.lower())
                choices = [choice["label"] for choice in asked["choices"]] + ["I don't know"]
                self.assertIn("\n\n%s\n" % "\n".join("%s. %s" % pair for pair in zip("abcdefgh", choices)), text)
                for other in questions:  # settled without being asked, so the example says how
                    self.assertIn("`%s`" % other, text)

                unmet = ["- `%s` requires `%s: %s`. Out.\n" % (t["id"], fact, json.dumps(values[0])) for t in topic["techniques"]
                         for fact, values in t["requires"].items() if record["facts"][fact] not in values]
                self.assertEqual(re.findall(r"- `[\w-]+` requires .*\n", text), unmet)
                self.assertEqual("technique has a `requires`, so the facts rule nothing out" in flat,
                                 not any(t["requires"] for t in topic["techniques"]))
                for out in record["ruled_out"]:
                    if "drawn in 2D" in out["reason"]:
                        why_not = " ".join(techniques[out["technique"]]["avoid_when"])
                        self.assertIn("drawn in 2D", why_not, out["technique"])


class SkillTests(unittest.TestCase):
    """What the refine-request skill says stays in step with the catalog and with the tool."""

    def test_what_reaches_only_2d_or_only_3d_is_said_in_the_catalog_or_in_the_skill(self):
        # No fact says whether a game is drawn in 2D, so nothing but these words keeps lighting for 3D out of a 2D game.
        text, told = SKILL.read_text(encoding="utf-8"), 0
        self.assertIn("a `Node2D` draws in 2D, a `Node3D` is a 3D object", " ".join(text.split()))
        for path in sorted((REPO / "catalog" / "godot").glob("*.json")):
            for t in catalog_schema.load_topic("godot", path.stem)["techniques"]:
                in_2d, in_3d = "2D" in t["engine_name"], bool(re.search(r"3D|Lightmap", t["engine_name"]))
                if in_2d != in_3d:  # it names nodes of one of the two only
                    told += 1
                    if ("2D" if in_3d else "3D") not in " ".join(t["avoid_when"]):
                        self.assertIn("`%s`" % t["id"], text)
        self.assertGreater(told, 3)

    def test_no_wish_gets_to_the_yes_without_an_outcome_that_a_test_can_see(self):
        """The tool refuses the yes then, so the skill asks for one before it, and knows what the tool says without."""
        text = " ".join(SKILL.read_text(encoding="utf-8").split())
        self.assertIn("at least one outcome must be a `sim-test` or a `godot-test`, whatever the technique costs", text)
        self.assertIn("otherwise use a measured number. But at least one check must be automatic here too", text)  # where the catalog has no topic
        self.assertIn("'done_when' " + catalog_schema.NO_TEST, SKILL.with_name("what-the-tool-says.md").read_text(encoding="utf-8"))
        self.assertIn("A wish needs an outcome that a test can see", (REPO / "CONTROLS.md").read_text(encoding="utf-8"))

    def test_a_decision_is_saved_as_the_examples_save_it(self):
        lines = re.findall(r"`(git (?:add|commit) .*?)`", SKILL.read_text(encoding="utf-8"))
        self.assertEqual(len(lines), 2)
        example = (SKILL.parent / "examples" / "lighting-code-built-level.md").read_text(encoding="utf-8")  # which a test runs
        for line in lines:
            self.assertIn("\n%s\n" % line.replace("<game>", "games/feel-test").replace("<slug>", "feel-test"), example)

    def test_every_command_and_option_it_names_is_one_the_tool_has(self):
        for path in (SKILL, REPO / ".claude" / "skills" / "request" / "SKILL.md"):
            for name, rest in re.findall(r"tools/request\.py ([a-z][a-z-]*)([^`]*)`", path.read_text(encoding="utf-8")):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as end:
                    request_tool.main([name, "--help"])
                self.assertEqual(end.exception.code, 0, name)
                for option in re.findall(r"--[a-z][a-z-]*", rest):
                    self.assertIn(option, out.getvalue(), name)


if __name__ == "__main__":
    unittest.main()
