"""Tests for tools/game_map.py: show, next, brief, mark, done, reopen, check, affected (C28, C3).

Each test works on the small game studio_case.Base makes, with a small studio map in a
temp catalog, so neither the real catalog nor the real event log is touched.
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
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base  # noqa: E402
from test_l_map_words import waits_for  # noqa: E402
import catalog_schema  # noqa: E402
import game_map  # noqa: E402
import map_schema  # noqa: E402

BLOCKED_C28 = "BLOCKED [C28] C28 map contract (P6): "
WRITERS = (("mark", "controls", "needed"), ("done", "controls"), ("reopen", "controls"))
LATER = {"needed": "later", "reason": "", "done": None}
NEEDED = {"needed": "yes", "reason": "", "done": None}


def part(pid, stage, title, **extra):
    out = {"id": pid, "stage": stage, "title": title, "what": "What %s is." % pid, "why": "Why %s matters." % pid,
           "enough": "Enough for %s." % pid,
           "starter_questions": ["First question about %s?" % pid, "Second question?", "Third question?"],
           "guides": [], "often_not_needed_when": "The game has no use for %s." % pid}
    out.update(extra)
    return out


def small_map():
    return {
        "version": 1,
        "words": {"playtest": "Someone plays the game while you watch."},
        "stages": [
            {"id": "concept", "title": "Before the concept gate: decide what the game is",
             "leaves_out": "Anything you can play waits for the next stage."},
            {"id": "slice", "title": "Before the slice gate: one thin playable path",
             "leaves_out": "Menus and the real look wait for the next stage."},
            {"id": "milestone", "title": "Before the milestone gate: a whole game, rough",
             "leaves_out": "Polish and the installer wait for the last stage."},
            {"id": "release", "title": "Before the release gate: finished and shippable",
             "leaves_out": "Nothing. This is the last stage."},
        ],
        "parts": [
            part("idea", "concept", "The idea in one sentence", answered_in="docs/concept.md, heading Hook"),
            part("core-loop", "concept", "What the player does over and over"),
            part("controls", "slice", "Controls that feel right"),
            part("core-loop-playable", "slice", "The core loop, playable"),
            part("menus", "milestone", "Menus: start, pause, game over"),
            part("known-problems", "release", "Known problems written down"),
        ],
    }


IDS = [p["id"] for p in small_map()["parts"]]
NO_LIST = 'studio.json has no "projects" list'

FRESH = """\
Game map for demo

Before the concept gate: decide what the game is
  -> decide later         The idea in one sentence (idea)
     decide later         What the player does over and over (core-loop)

Before the slice gate: one thin playable path
     decide later         Controls that feel right (controls)
     decide later         The core loop, playable (core-loop-playable)

Before the milestone gate: a whole game, rough
     decide later         Menus: start, pause, game over (menus)

Before the release gate: finished and shippable
     decide later         Known problems written down (known-problems)

Suggested next: The idea in one sentence (idea)
Nobody has said yet whether this game needs it.
"""

MIXED = """\
Game map for demo

Before the concept gate: decide what the game is
     done for this stage  The idea in one sentence (idea)
     not needed           What the player does over and over (core-loop)

Before the slice gate: one thin playable path
  -> in progress          Controls that feel right (controls); open: T-0001, R-0001
     work finished        The core loop, playable (core-loop-playable)

Before the milestone gate: a whole game, rough
     not started          Menus: start, pause, game over (menus)

Before the release gate: finished and shippable
     decide later         Known problems written down (known-problems)

Suggested next: Controls that feel right (controls)
Work on it is still open.
"""

NEXT_IDEA = """\
Suggested next: The idea in one sentence (idea)
Stage: Before the concept gate: decide what the game is
State: decide later
Reason: Nobody has said yet whether this game needs it.

What it is: What idea is.
Why it matters: Why idea matters.
Enough for now: Enough for idea.
Often not needed when: The game has no use for idea.
Already answered in: docs/concept.md, heading Hook

Starter questions:
1. First question about idea?
2. Second question?
3. Third question?
"""

BRIEF_SLICE = """\
Parts for the slice gate
- Controls that feel right: in progress (open: T-0001, R-0001)
- The core loop, playable: work finished
From earlier stages
- The idea in one sentence: confirmed at concept; still right?
Waits for a later stage: Menus and the real look wait for the next stage.
Unfinished parts do not stop the gate. You decide.
"""

NOPE = "STOP 'nope' is not a part of the game map. `show` lists the parts.\n"


class MapBase(Base):
    def setUp(self):
        super().setUp()
        self.catalog = self.root / "catalog"
        self.catalog.mkdir()
        self.put_map(small_map())
        patcher = mock.patch.object(catalog_schema, "CATALOG_ROOT", self.catalog)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.game / "requests").mkdir()
        self.file = self.game / "game-map.json"
        self.file.write_text(json.dumps(map_schema.new_game_map(small_map()), indent=2) + "\n", encoding="utf-8")

    def put_map(self, studio_map):
        (self.catalog / "game-map.json").write_text(json.dumps(studio_map, indent=2), encoding="utf-8")

    def run_in(self, folder, cmd, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = game_map.main([cmd, "--project-dir", str(folder)] + list(argv))
        return rc, out.getvalue(), err.getvalue()

    def cli(self, cmd, *argv):
        return self.run_in(self.game, cmd, *argv)

    def ok(self, cmd, *argv):
        rc, out, err = self.cli(cmd, *argv)
        self.assertEqual((rc, err), (0, ""), out)
        return out

    def _unchanged(self, start, cmd, argv):
        """Run a command that must fail with stderr starting `start` and write nothing. Returns (stderr, new events)."""
        before, events = self.file.read_bytes() if self.file.exists() else None, len(self.log())
        rc, out, err = self.cli(cmd, *argv)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertTrue(err.startswith(start), err)
        self.assertEqual(self.file.read_bytes() if self.file.exists() else None, before)
        return err, self.log()[events:]

    def refused(self, control, cmd, *argv):
        """The command is refused under this control and changes nothing. Returns stderr."""
        err, new = self._unchanged("BLOCKED [%s] " % control, cmd, argv)
        self.assertEqual([(e["type"], e["control"], e["status"]) for e in new], [("control.blocked", control, "blocked")])
        return err

    def stopped(self, cmd, *argv):
        """The command stops with a STOP line, writes nothing and emits nothing. Returns stderr."""
        err, new = self._unchanged("STOP ", cmd, argv)
        self.assertEqual(new, [])
        return err

    def parts(self):
        return json.loads(self.file.read_text(encoding="utf-8"))["parts"]

    def events_of(self, kind):
        return [e for e in self.log() if e["type"] == kind]

    def decide(self, gate, decision, project="demo"):
        """Record a gate decision as .claude/commands/gate.md has it recorded."""
        game_map.fc.emit("gate.decided", "%s: %s" % (gate, decision), project=project, actor="human",
                         data={"gate": gate, "decision": decision})

    def ticket(self, tid, part_id, stage="building", request_ref=""):
        (self.game / "tickets" / (tid + ".md")).write_text(
            "---\nid: %s\ntitle: t\nstage: %s\nspec_ref: \nrequest_ref: %s\nkind: code\npart: %s\n---\n# %s\n"
            % (tid, stage, request_ref, part_id, tid), encoding="utf-8")

    def request(self, rid, part_id, status="draft", **extra):
        (self.game / "requests" / (rid + ".json")).write_text(json.dumps(
            dict({"id": rid, "status": status, "ask": "make it better", "part": part_id}, **extra)), encoding="utf-8")

    def mixed(self):
        """One part in each of the six states: see MIXED."""
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        self.ok("mark", "core-loop", "not-needed", "--reason", "it is a toy with no goal")
        for pid in ("controls", "core-loop-playable", "menus"):
            self.ok("mark", pid, "needed")
        self.request("R-0001", "controls")
        self.ticket("T-0001", "controls", "building")
        self.ticket("T-0002", "core-loop-playable", "done")


class ShowTests(MapBase):
    def test_a_new_game_shows_every_part_as_decide_later(self):
        self.assertEqual(self.ok("show"), FRESH)
        self.assertEqual(self.log(), [])

    def test_each_state_has_its_word_and_the_suggestion_is_marked(self):
        self.mixed()
        self.assertEqual(self.ok("show"), MIXED)

    def test_a_game_with_no_file_reads_as_decide_later_and_says_so(self):
        self.file.unlink()
        lines = self.ok("show").splitlines()
        self.assertEqual(lines[1], "This game has no game-map.json yet. The first mark creates it.")
        self.assertEqual([lines[0]] + lines[2:], FRESH.splitlines())
        self.assertFalse(self.file.exists())

    def test_one_part_in_full(self):
        self.ok("mark", "menus", "not-needed", "--reason", "one screen only")
        out = self.ok("show", "menus")
        self.assertEqual(out.splitlines()[:3], ["Part: Menus: start, pause, game over (menus)",
                                                "Stage: Before the milestone gate: a whole game, rough",
                                                "State: not needed (one screen only)"])
        self.assertIn("\nStarter questions:\n1. First question about menus?\n", out)
        self.assertNotIn("Reason:", out)

    def test_a_recorded_gate_decision_is_shown_under_its_stage(self):
        self.decide("concept", "approve")
        lines = self.ok("show").splitlines()
        self.assertEqual(lines[2:4], ["Before the concept gate: decide what the game is",
                                      "  gate decision recorded: approve"])
        self.assertEqual(lines[:3] + lines[4:], FRESH.splitlines())

    def test_the_last_decision_for_a_stage_is_the_one_shown(self):
        self.decide("slice", "reject")
        self.decide("slice", "approve")
        out = self.ok("show")
        self.assertIn("Before the slice gate: one thin playable path\n  gate decision recorded: approve\n", out)
        self.assertEqual(out.count("gate decision recorded"), 1)
        self.assertEqual(len(self.log()), 2)  # show reads the log and adds nothing to it

    def test_a_game_made_again_under_its_old_name_has_no_decision_yet(self):
        self.decide("concept", "approve")
        game_map.fc.emit("project.created", "another game", project="another-game")
        self.assertIn("gate decision recorded: approve", self.ok("show"))
        game_map.fc.emit("project.created", "the game was made again", project="demo")
        self.assertEqual(self.ok("show"), FRESH)

    def test_a_decision_that_is_not_this_games_or_not_a_real_one_is_not_shown(self):
        self.decide("concept", "approve", project="another-game")
        self.decide("beta", "approve")
        self.decide("concept", "maybe")
        game_map.fc.emit("gate.requested", "concept gate requested", project="demo", actor="producer",
                         status="waiting", data={"gate": "concept"})
        self.assertEqual(self.ok("show"), FRESH)

    def test_an_event_log_with_bytes_that_are_not_utf8_is_still_read(self):
        self.decide("slice", "reject")
        with open(self.events, "ab") as fh:  # a torn line: half a character, then a line cut in two
            fh.write(b'\xff\xfe broken\n{"type": "gate.decided", "project": "demo", "data": {"gate": "sl\xc3\n')
        self.decide("concept", "approve")
        before = self.events.read_bytes()
        lines = self.ok("show").splitlines()
        self.assertEqual(lines[2:4], ["Before the concept gate: decide what the game is",
                                      "  gate decision recorded: approve"])
        self.assertIn("  gate decision recorded: reject", lines)
        self.assertEqual(self.events.read_bytes(), before)

    def test_a_gate_event_whose_data_is_not_an_object_is_passed_over(self):
        with open(self.events, "ab") as fh:
            for data in ('"x"', "[1]", "5", "null", '{"gate": ["concept"], "decision": {}}'):
                fh.write(('{"type": "gate.decided", "project": "demo", "data": %s}\n' % data).encode("utf-8"))
        self.assertEqual(self.ok("show"), FRESH)
        self.decide("concept", "kill")
        self.assertIn("  gate decision recorded: kill", self.ok("show").splitlines())

    def test_a_reason_with_a_line_break_is_shown_on_one_line(self):
        self.ok("mark", "core-loop", "not-needed", "--reason", "line1\nline2\r\n\tline3")
        self.assertEqual(self.parts()["core-loop"]["reason"], "line1\nline2\r\n\tline3")  # kept as it was said
        self.assertEqual(self.ok("show", "core-loop").splitlines()[2], "State: not needed (line1 line2 line3)")
        self.assertEqual(self.ok("brief", "--gate", "concept").splitlines()[2],
                         "- What the player does over and over: not needed (line1 line2 line3)")

    def test_labelled_work_shows_on_a_part_that_is_not_marked_needed(self):
        # Work can be labelled before anyone marks the part needed; it must not be invisible.
        self.ok("mark", "menus", "not-needed", "--reason", "one screen only")
        self.ticket("T-0002", "controls", "building")
        self.request("R-0001", "controls")
        self.ticket("T-0003", "menus", "ready")
        self.ticket("T-0004", "idea", "done")  # finished work is not open work
        lines = self.ok("show").splitlines()
        self.assertIn("  -> decide later         The idea in one sentence (idea)", lines)
        self.assertIn("     decide later         Controls that feel right (controls); open: T-0002, R-0001", lines)
        self.assertIn("     not needed           Menus: start, pause, game over (menus); open: T-0003", lines)
        self.assertEqual(self.ok("show", "controls").splitlines()[2], "State: decide later; open: T-0002, R-0001")
        self.assertEqual(self.ok("show", "menus").splitlines()[2], "State: not needed (one screen only); open: T-0003")
        self.ok("mark", "controls", "needed")
        self.assertIn("     in progress          Controls that feel right (controls); open: T-0002, R-0001",
                      self.ok("show").splitlines())

    def test_a_part_the_game_file_lacks_reads_as_decide_later(self):
        data = json.loads(self.file.read_text(encoding="utf-8"))
        del data["parts"]["menus"]
        self.file.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.ok("show"), FRESH)

    def test_guides_are_named_when_a_part_has_them(self):
        studio = small_map()
        studio["parts"][2]["guides"] = ["camera", "game-feel"]
        self.put_map(studio)
        self.assertIn("\nGuides: camera, game-feel\n", self.ok("show", "controls"))
        self.assertNotIn("Guides:", self.ok("show", "idea"))

    def test_an_unknown_part_stops(self):
        self.assertEqual(self.stopped("show", "nope"), NOPE)

    def test_every_role_may_read(self):
        for role in ("builder", "qa", "nobody"):
            os.environ["STUDIO_ROLE"] = role
            for argv in (("show",), ("next",), ("brief", "--gate", "concept"), ("check",)):
                with self.subTest(role=role, argv=argv):
                    rc, _, err = self.cli(*argv)
                    self.assertEqual((rc, err), (0, ""))


class NextTests(MapBase):
    def test_the_first_undecided_part_with_its_questions(self):
        self.assertEqual(self.ok("next"), NEXT_IDEA)

    def test_it_passes_over_done_and_not_needed_parts(self):
        self.mixed()
        out = self.ok("next")
        self.assertEqual(out.splitlines()[:4], ["Suggested next: Controls that feel right (controls)",
                                                "Stage: Before the slice gate: one thin playable path",
                                                "State: in progress; open: T-0001, R-0001",
                                                "Reason: Work on it is still open."])
        self.assertNotIn("Already answered in:", out)

    def test_an_earlier_stage_comes_first_whatever_its_state(self):
        for pid in IDS:
            self.ok("mark", pid, "needed")
        self.ticket("T-0001", "controls", "done")
        self.ok("done", "idea")
        lines = self.ok("next").splitlines()
        self.assertEqual((lines[0], lines[3]), ("Suggested next: What the player does over and over (core-loop)",
                                                "Reason: The game needs it and nothing has been started."))
        self.ok("done", "core-loop")
        lines = self.ok("next").splitlines()
        self.assertEqual((lines[0], lines[3]), ("Suggested next: Controls that feel right (controls)",
                                                "Reason: The work is finished. It waits for you to say it is done."))

    def test_nothing_to_suggest(self):
        for pid in IDS:
            self.ok("mark", pid, "not-needed", "--reason", "not in this game")
        self.assertEqual(self.ok("next"), "Every part is done or not needed. Nothing to suggest.\n")
        lines = self.ok("show").splitlines()
        self.assertEqual(lines[-1], "Every part is done or not needed. Nothing to suggest.")
        self.assertEqual([line for line in lines if line.startswith("  ->")], [])


class BriefTests(MapBase):
    def test_the_gates_parts_then_earlier_ones(self):
        self.mixed()
        self.assertEqual(self.ok("brief", "--gate", "slice"), BRIEF_SLICE)

    def test_the_first_gate_has_no_earlier_stages(self):
        self.mixed()
        self.assertEqual(self.ok("brief", "--gate", "concept"),
                         "Parts for the concept gate\n"
                         "- The idea in one sentence: done for this stage\n"
                         "- What the player does over and over: not needed (it is a toy with no goal)\n"
                         "Waits for a later stage: Anything you can play waits for the next stage.\n"
                         "Unfinished parts do not stop the gate. You decide.\n")

    def test_a_part_confirmed_again_for_this_gate_is_done_for_this_stage(self):
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        self.assertIn("- The idea in one sentence: confirmed at concept; still right?\n",
                      self.ok("brief", "--gate", "milestone"))
        self.ok("done", "idea", "--stage", "milestone")
        self.assertIn("- The idea in one sentence: done for this stage\n", self.ok("brief", "--gate", "milestone"))
        self.assertIn("- The idea in one sentence: done for this stage\n", self.ok("brief", "--gate", "slice"))
        self.assertIn("- The idea in one sentence: confirmed at milestone; still right?\n",
                      self.ok("brief", "--gate", "release"))

    def test_an_earlier_part_that_is_still_open_is_listed_with_its_state(self):
        self.ok("mark", "core-loop", "needed")
        self.assertEqual(self.ok("brief", "--gate", "slice").splitlines()[3:6],
                         ["From earlier stages", "- The idea in one sentence: decide later",
                          "- What the player does over and over: not started"])

    def test_labelled_work_on_a_part_that_is_not_marked_needed_is_in_the_brief(self):
        self.ok("mark", "core-loop", "not-needed", "--reason", "a toy")
        self.ok("mark", "idea", "not-needed", "--reason", "no idea yet")
        self.ticket("T-0001", "controls", "building")
        self.ticket("T-0002", "core-loop", "building")
        self.assertEqual(self.ok("brief", "--gate", "slice").splitlines()[:5],
                         ["Parts for the slice gate", "- Controls that feel right: decide later; open: T-0001",
                          "- The core loop, playable: decide later", "From earlier stages",
                          "- What the player does over and over: not needed (a toy); open: T-0002"])

    def test_a_game_with_no_file_says_so(self):
        self.file.unlink()
        self.assertEqual(self.cli("brief", "--gate", "slice"), (0, "no game map\n", ""))
        self.assertFalse(self.file.exists())
        self.assertEqual(self.log(), [])

    def test_an_unknown_gate_stops(self):
        self.assertEqual(self.stopped("brief", "--gate", "beta"),
                         "STOP 'beta' is not a stage. The stages are: concept, slice, milestone, release.\n")


class MarkTests(MapBase):
    def test_needed(self):
        os.environ["STUDIO_ROLE"] = "producer"
        self.assertEqual(self.ok("mark", "controls", "needed", "--reason", " yes, it has a paddle "),
                         "controls: needed\n")
        self.assertEqual(self.parts()["controls"], NEEDED)
        event = self.log()[-1]
        self.assertEqual((event["type"], event["actor"], event["project"], event["summary"], event["data"]),
                         ("map.marked", "producer", "demo", "controls: needed: yes, it has a paddle",
                          {"part": "controls", "needed": "yes", "reason": "yes, it has a paddle"}))

    def test_not_needed_keeps_the_reason(self):
        self.assertEqual(self.ok("mark", "menus", "not-needed", "--reason", "one screen only"), "menus: not needed\n")
        self.assertEqual(self.parts()["menus"], {"needed": "no", "reason": "one screen only", "done": None})
        event = self.log()[-1]
        self.assertEqual((event["actor"], event["summary"], event["data"]),
                         ("human", "menus: not needed: one screen only",
                          {"part": "menus", "needed": "no", "reason": "one screen only"}))

    def test_not_needed_without_a_reason_stops(self):
        for argv in ((), ("--reason", "   ")):
            with self.subTest(argv=argv):
                self.assertEqual(self.stopped("mark", "menus", "not-needed", *argv),
                                 "STOP --reason must say why the game does not need it\n")

    def test_a_reason_that_cannot_be_saved_stops_whatever_the_choice(self):
        # Half a character (a lone surrogate): the event is the only place a `needed` reason lives.
        for choice in ("needed", "later", "not-needed"):
            with self.subTest(choice=choice):
                if choice == "later":
                    self.ok("mark", "menus", "needed")
                err = self.stopped("mark", "menus", choice, "--reason", "half \ud800 char")
                self.assertTrue(err.startswith("STOP menus was not changed: --reason holds text that cannot be "
                                               "saved as UTF-8: "), err)
                self.assertEqual(len(err.splitlines()), 1, err)

    def test_later_puts_it_back_and_drops_the_reason(self):
        self.ok("mark", "menus", "not-needed", "--reason", "one screen only")
        self.assertEqual(self.ok("mark", "menus", "later"), "menus: decide later\n")
        self.assertEqual(self.parts()["menus"], LATER)
        event = self.log()[-1]
        self.assertEqual((event["summary"], event["data"]),
                         ("menus: decide later", {"part": "menus", "needed": "later", "reason": ""}))

    def test_a_done_part_must_be_reopened_first(self):
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        for choice in (("not-needed", "--reason", "changed my mind"), ("later",)):
            with self.subTest(choice=choice):
                self.assertEqual(self.refused("C28", "mark", "idea", *choice), BLOCKED_C28 +
                                 "idea is marked done for the concept stage; reopen it before changing whether "
                                 "the game needs it\n")
        self.assertEqual(self.log()[-1]["data"], {"part": "idea"})
        self.assertEqual(self.ok("mark", "idea", "needed"), "idea: no change\n")

    def test_the_same_mark_again_changes_nothing(self):
        self.ok("mark", "controls", "needed")
        before, events = self.file.read_bytes(), len(self.log())
        self.assertEqual(self.ok("mark", "controls", "needed"), "controls: no change\n")
        self.assertEqual((self.file.read_bytes(), len(self.log())), (before, events))

    def test_only_the_named_part_changes_and_the_file_keeps_map_order(self):
        self.ok("mark", "menus", "needed")
        text = self.file.read_text(encoding="utf-8")
        data = json.loads(text)
        self.assertEqual((data["map_version"], list(data["parts"])), (1, IDS))
        self.assertEqual(data["parts"], dict({pid: LATER for pid in IDS}, menus=NEEDED))
        self.assertTrue(text.endswith("}\n"), text[-20:])

    def test_an_unknown_part_stops(self):
        self.assertEqual(self.stopped("mark", "nope", "needed"), NOPE)

    def test_an_unknown_choice_is_a_usage_error(self):
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()):
            game_map.main(["mark", "--project-dir", str(self.game), "controls", "maybe"])
        self.assertEqual(caught.exception.code, 2)


class DoneTests(MapBase):
    def test_a_concept_part_is_done_from_not_started(self):
        self.ok("mark", "idea", "needed")
        self.assertEqual(self.ok("done", "idea"), "idea: done for the concept stage\n")
        self.assertEqual(self.parts()["idea"], {"needed": "yes", "reason": "", "done": {"stage": "concept", "seq": 1}})
        event = self.log()[-1]
        self.assertEqual((event["type"], event["actor"], event["summary"], event["data"]),
                         ("map.done", "human", "idea: done for the concept stage", {"part": "idea", "stage": "concept"}))

    def test_finished_work_gives_no_note_and_seq_counts_up(self):
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        self.ok("mark", "controls", "needed")
        self.ticket("T-0001", "controls", "done", "R-0001")
        self.request("R-0001", "controls", "approved", tickets=["T-0001"])
        self.request("R-0002", "controls", "rejected")
        self.request("R-0003", "controls", "superseded")
        self.assertEqual(self.ok("done", "controls"), "controls: done for the slice stage\n")
        self.assertEqual(self.parts()["controls"]["done"], {"stage": "slice", "seq": 2})

    def test_open_work_refuses(self):
        self.ok("mark", "controls", "needed")
        cases = (
            (lambda: self.ticket("T-0001", "controls", "blocked"), "T-0001"),
            (lambda: self.request("R-0001", "controls"), "T-0001, R-0001"),
            (lambda: self.request("R-0002", "controls", "approved", tickets=[]), "T-0001, R-0001, R-0002"),
        )
        for add, named in cases:
            add()
            with self.subTest(named=named):
                self.assertEqual(self.refused("C28", "done", "controls"), BLOCKED_C28 +
                                 "controls still has open work (%s); finish it or close it first\n" % named)

    def test_a_part_that_is_not_needed_or_undecided_refuses(self):
        self.assertEqual(self.refused("C28", "done", "controls"), BLOCKED_C28 +
                         "controls is not marked as needed (it is \"decide later\"); mark it needed first\n")
        self.ok("mark", "controls", "not-needed", "--reason", "no input at all")
        self.assertEqual(self.refused("C28", "done", "controls"), BLOCKED_C28 +
                         "controls is not marked as needed (it is \"not needed\"); mark it needed first\n")

    def test_stage_may_be_later_than_the_parts_own_never_earlier(self):
        self.ok("mark", "controls", "needed")
        self.assertEqual(self.refused("C28", "done", "controls", "--stage", "concept"), BLOCKED_C28 +
                         "controls belongs to the slice stage, so it cannot be done for the concept stage\n")
        self.assertEqual(self.stopped("done", "controls", "--stage", "beta"),
                         "STOP 'beta' is not a stage. The stages are: concept, slice, milestone, release.\n")
        self.ok("done", "controls")
        self.assertEqual(self.ok("done", "controls"), "controls: already done for the slice stage\n")
        self.assertEqual(len(self.events_of("map.done")), 1)
        self.assertEqual(self.ok("done", "controls", "--stage", "release").splitlines()[0],
                         "controls: done for the release stage")
        self.assertEqual(self.parts()["controls"]["done"], {"stage": "release", "seq": 2})
        event = self.log()[-1]  # the event names the stage that was asked for, not the part's own
        self.assertEqual((event["type"], event["summary"], event["data"]),
                         ("map.done", "controls: done for the release stage", {"part": "controls", "stage": "release"}))

    def test_a_plain_done_does_not_move_a_later_stages_mark_back(self):
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        self.ok("done", "idea", "--stage", "release")
        before, events = self.file.read_bytes(), len(self.log())
        self.assertEqual(self.ok("done", "idea"), "idea: already done for the release stage\n")
        self.assertEqual((self.file.read_bytes(), len(self.log())), (before, events))
        self.assertEqual(self.parts()["idea"]["done"], {"stage": "release", "seq": 2})
        # the person may still name an earlier stage outright: that is their own word, and it is recorded
        self.assertEqual(self.ok("done", "idea", "--stage", "slice"), "idea: done for the slice stage\n")
        self.assertEqual(self.parts()["idea"]["done"], {"stage": "slice", "seq": 3})

    def test_a_later_part_with_no_labelled_work_is_done_with_a_note(self):
        self.ok("mark", "controls", "needed")
        self.assertEqual(self.ok("done", "controls"), "controls: done for the slice stage\n"
                                                      "note: no request or ticket is labelled with this part\n")


class ReopenTests(MapBase):
    def test_reopen_clears_the_mark(self):
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        os.environ["STUDIO_ROLE"] = "qa"
        self.assertEqual(self.ok("reopen", "idea"), "idea: reopened\n")
        self.assertEqual(self.parts()["idea"], NEEDED)
        event = self.log()[-1]
        self.assertEqual((event["type"], event["actor"], event["summary"], event["data"]),
                         ("map.reopened", "qa", "idea: reopened", {"part": "idea"}))

    def test_a_part_that_is_not_done_stops(self):
        self.assertEqual(self.stopped("reopen", "idea"),
                         "STOP idea is not marked done, so there is nothing to reopen\n")


class BuilderTests(MapBase):
    def test_the_builder_is_refused_every_command_that_writes(self):
        os.environ["STUDIO_ROLE"] = " Builder "
        for argv in WRITERS:
            with self.subTest(argv=argv):
                what = "game_map.py %s" % " ".join(argv)
                self.assertEqual(self.refused("C3", *argv),
                                 "BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit game-map.json "
                                 "(%s). Only the person marks a part of the map; ask the human.\n" % what)
                event = self.log()[-1]
                self.assertEqual((event["actor"], event["data"]), ("builder", {"command": what}))

    def test_a_role_that_names_no_role_is_refused_as_the_builder(self):
        os.environ["STUDIO_ROLE"] = "bulder"
        err = self.refused("C3", "mark", "controls", "needed")
        self.assertIn("role 'builder' may not edit game-map.json (game_map.py mark controls needed).", err)
        self.assertEqual(self.log()[-1]["data"],
                         {"command": "game_map.py mark controls needed", "studio_role": "bulder"})

    def test_other_roles_are_not_refused_by_the_tool(self):
        # The stated limit: only the skill keeps an agent that is not the builder from marking.
        for role in ("producer", "designer", "tech-lead", "qa", "reviewer"):
            os.environ["STUDIO_ROLE"] = role
            self.ok("mark", "controls", "later" if self.parts()["controls"]["needed"] == "yes" else "needed")
        self.assertEqual([e["actor"] for e in self.events_of("map.marked")],
                         ["producer", "designer", "tech-lead", "qa", "reviewer"])

    def test_the_builder_is_refused_before_the_part_is_looked_at(self):
        os.environ["STUDIO_ROLE"] = "builder"
        err = self.refused("C3", "mark", "nope", "needed")
        self.assertIn("(game_map.py mark nope needed)", err)
        self.assertNotIn("is not a part of the game map", err)


class FileTests(MapBase):
    def test_the_first_mark_creates_a_missing_file(self):
        self.file.unlink()
        self.assertEqual(self.ok("mark", "controls", "needed"), "controls: needed\n")
        self.assertEqual(self.parts(), dict({pid: LATER for pid in IDS}, controls=NEEDED))
        events = self.log()
        self.assertEqual([e["type"] for e in events], ["map.created", "map.marked"])
        self.assertEqual((events[0]["summary"], events[0]["project"], events[0]["data"]),
                         ("game map created for demo (6 parts, version 1)", "demo", {"map_version": 1, "parts": 6}))

    def test_a_write_adds_the_parts_the_file_lacked_and_takes_the_maps_version(self):
        data = json.loads(self.file.read_text(encoding="utf-8"))
        del data["parts"]["menus"]
        self.file.write_text(json.dumps(data), encoding="utf-8")
        studio = small_map()
        studio["version"] = 2
        self.put_map(studio)
        self.ok("mark", "controls", "needed")
        data = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual((data["map_version"], list(data["parts"]), data["parts"]["menus"]), (2, IDS, LATER))
        self.assertEqual(self.events_of("map.created"), [])

    def test_a_file_that_cannot_be_used_stops_every_command_but_check(self):
        self.file.write_text("{not json", encoding="utf-8")
        for argv in (("show",), ("next",), ("brief", "--gate", "slice")) + WRITERS:
            with self.subTest(argv=argv):
                self.assertTrue(self.stopped(*argv).startswith("STOP this game's map cannot be used: "))

    def test_a_studio_map_that_cannot_be_used_stops(self):
        path = self.catalog / "game-map.json"
        for text in ("{not json", "[]", None):
            with self.subTest(text=text):
                path.unlink() if text is None else path.write_text(text, encoding="utf-8")
                for argv in (("show",), ("mark", "controls", "needed")):
                    self.assertTrue(self.stopped(*argv).startswith("STOP the studio's game map cannot be used: "))

    def test_a_part_the_studio_map_does_not_have_stops(self):
        data = json.loads(self.file.read_text(encoding="utf-8"))
        data["parts"]["gone"] = dict(LATER)
        self.file.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(self.stopped("mark", "controls", "needed").startswith(
            "STOP this game's map cannot be used: "))

    def test_a_failed_write_changes_nothing(self):
        with mock.patch.object(map_schema, "write_game_map", side_effect=OSError("disk full")):
            self.assertEqual(self.stopped("mark", "controls", "needed"),
                             "STOP controls was not changed: cannot write game-map.json: disk full\n")

    def test_a_failed_write_stops_done_and_reopen_too(self):
        self.ok("mark", "controls", "needed")
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        with mock.patch.object(map_schema, "write_game_map", side_effect=OSError("disk full")):
            self.assertEqual(self.stopped("done", "controls"),
                             "STOP controls was not changed: cannot write game-map.json: disk full\n")
            self.assertEqual(self.stopped("done", "idea", "--stage", "release"),
                             "STOP idea was not changed: cannot write game-map.json: disk full\n")
            self.assertEqual(self.stopped("reopen", "idea"),
                             "STOP idea was not changed: cannot write game-map.json: disk full\n")
        self.assertEqual((len(self.events_of("map.done")), self.events_of("map.reopened")), (1, []))
        self.assertEqual(self.parts()["idea"]["done"], {"stage": "concept", "seq": 1})

    def test_a_command_that_writes_waits_its_turn_and_says_so_when_it_cannot_have_it(self):
        with game_map.records.locked(self.file):  # another command is in the middle of a change
            with mock.patch.object(game_map, "LOCK_WAIT", 0.2):
                for argv in WRITERS:
                    with self.subTest(argv=argv):
                        self.assertEqual(self.stopped(*argv), "STOP controls was not changed: another command is "
                                         "changing game-map.json; nothing was written, so run this one again\n")
        self.assertEqual(self.ok("mark", "controls", "needed"), "controls: needed\n")
        self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()), ["game-map.json", "game.json"])

    def test_a_lock_file_that_cannot_be_opened_stops_at_once_with_the_real_error(self):
        # A folder where the lock file goes (or a read-only one, or a game folder that takes no new
        # file) is no other command at work: waiting LOCK_WAIT and saying "run again" helps nobody.
        (self.game / "game-map.json.lock").mkdir()
        for argv in WRITERS:
            with self.subTest(argv=argv):
                started = time.monotonic()
                err = self.stopped(*argv)
                self.assertLess(time.monotonic() - started, game_map.LOCK_WAIT / 2)
                self.assertTrue(err.startswith("STOP controls was not changed: cannot lock game-map.json: "), err)
                self.assertIn("game-map.json.lock", err)
                self.assertNotIn("another command", err)
                self.assertEqual(len(err.splitlines()), 1)
        self.assertTrue((self.game / "game-map.json.lock").is_dir())

    def test_a_lock_file_that_cannot_be_opened_for_a_moment_is_tried_again(self):
        # On Windows a lock file its last holder is taking away refuses to open for an instant.
        records, real, calls = game_map.records, os.open, []

        def once_refused(path, *args, **kwargs):
            if str(path).endswith(".lock"):
                calls.append(path)
                if len(calls) < 3:
                    raise PermissionError(13, "Permission denied", str(path))
            return real(path, *args, **kwargs)

        with mock.patch.object(records.os, "open", side_effect=once_refused), \
                mock.patch.object(records, "_OPEN_GRACE", 5.0):
            self.assertEqual(self.ok("mark", "controls", "needed"), "controls: needed\n")
        self.assertEqual(len(calls), 3)
        self.assertEqual(sorted(p.name for p in self.game.iterdir()), sorted(
            ["Assets", "SimTests", "docs", "game-map.json", "game.json", "requests", "tests", "tickets"]))

    def test_a_reader_that_holds_the_file_for_a_moment_does_not_fail_the_write(self):
        # Windows refuses to replace a file while `show` or `check` has it open (WinError 5).
        records, real, calls = game_map.records, os.replace, []

        def twice_refused(src, dst):
            calls.append(dst)
            if len(calls) < 3:
                raise PermissionError(13, "Access is denied", str(src))
            return real(src, dst)

        with mock.patch.object(records.os, "replace", side_effect=twice_refused), \
                mock.patch.object(records.time, "sleep"):
            self.assertEqual(self.ok("mark", "controls", "needed"), "controls: needed\n")
        self.assertEqual((len(calls), self.parts()["controls"]), (3, NEEDED))
        with mock.patch.object(records.os, "replace", side_effect=PermissionError(13, "Access is denied")) as gone, \
                mock.patch.object(records.time, "sleep"):
            err = self.stopped("mark", "controls", "later")
        self.assertTrue(err.startswith("STOP controls was not changed: cannot write game-map.json: "), err)
        self.assertGreater(gone.call_count, 1)
        with mock.patch.object(records.os, "replace", side_effect=OSError(28, "No space left")) as full, \
                mock.patch.object(records.time, "sleep"):
            self.stopped("mark", "controls", "later")
        self.assertEqual(full.call_count, 1)  # only a refusal that can pass is tried again
        self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()), ["game-map.json", "game.json"])

    def test_a_read_that_meets_a_write_for_a_moment_is_tried_again(self):
        # Windows refuses to open a file in the instant another process replaces it (Errno 13).
        records = game_map.records

        class Meets:
            def __init__(self, error, times):
                self.error, self.left, self.calls = error, times, 0

            def read_bytes(self):
                self.calls += 1
                if self.left:
                    self.left -= 1
                    raise self.error
                return b'{"a": 1}'

        with mock.patch.object(records.time, "sleep"):
            path = Meets(PermissionError(13, "Permission denied"), 2)
            self.assertEqual(records.read_json(path), ({"a": 1}, b'{"a": 1}', None))
            self.assertEqual(path.calls, 3)
            path = Meets(PermissionError(13, "Permission denied"), 1000)
            self.assertIsInstance(records.read_json(path)[2], PermissionError)
            self.assertLess(path.calls, 20)
            path = Meets(FileNotFoundError(2, "No such file"), 1000)
            self.assertIsInstance(records.read_json(path)[2], FileNotFoundError)
            self.assertEqual(path.calls, 1)  # a file that is not there is not waited for

    def test_a_temp_file_left_by_a_command_that_was_killed_is_taken_away_by_the_next_write(self):
        stale = self.game / "game-map.json.99999.tmp"
        stale.write_text("{half", encoding="utf-8")
        (self.game / "game-map.json.tmp.keep").write_text("not ours", encoding="utf-8")
        self.assertIn("decide later", self.ok("show"))
        self.assertTrue(stale.exists())  # a command that only reads takes nothing away
        self.assertEqual(self.ok("mark", "controls", "needed"), "controls: needed\n")
        self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()),
                         ["game-map.json", "game-map.json.tmp.keep", "game.json"])

    def test_a_refusal_leaves_no_lock_file_and_the_builder_makes_none(self):
        os.environ["STUDIO_ROLE"] = "builder"
        with mock.patch.object(game_map.records, "locked", side_effect=AssertionError("the builder took the lock")):
            self.refused("C3", "mark", "controls", "needed")
        os.environ["STUDIO_ROLE"] = "producer"
        self.stopped("mark", "nope", "needed")
        self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()), ["game-map.json", "game.json"])

    def test_not_a_game_folder(self):
        missing = self.tmp / "g" / "missing"
        self.assertEqual(self.run_in(missing, "show"),
                         (1, "", "STOP %s is not a directory, so it cannot be a game\n" % missing))
        empty = self.tmp / "g" / "empty"
        empty.mkdir()
        os.environ["STUDIO_ROLE"] = "builder"
        for argv in (("show",), ("check",), ("mark", "controls", "needed")):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_in(empty, *argv),
                                 (1, "", "STOP %s is not a game folder (no game.json)\n" % empty))
        self.assertEqual(self.log(), [])


class CheckTests(MapBase):
    def test_check_prints_what_the_contract_reports(self):
        for problems, detail, want in (([], "6 parts", (0, "game map ok (6 parts)\n")),
                                       ([], "no game map", (0, "game map ok (no game map)\n")),
                                       (["one thing", "another"], "", (1, "PROBLEM one thing\nPROBLEM another\n"))):
            with self.subTest(problems=problems), \
                    mock.patch.object(map_schema, "contract_problems", return_value=(problems, detail)) as rule:
                self.assertEqual(self.cli("check"), want + ("",))
                rule.assert_called_once_with(str(self.game))
        self.assertEqual(self.log(), [])

    def test_check_against_the_real_contract(self):
        self.ok("mark", "controls", "needed")
        self.ok("done", "controls")
        self.assertTrue(self.ok("check").startswith("game map ok ("))
        self.ticket("T-0001", "controls", "ready")
        rc, out, err = self.cli("check")
        self.assertEqual((rc, err), (1, ""))
        self.assertTrue(out.startswith("PROBLEM "), out)
        self.assertIn("controls", out)
        self.file.unlink()
        self.assertEqual(self.ok("check"), "game map ok (no game map)\n")


class AffectedTests(MapBase):
    """`affected`: after a part was removed or renamed, which games still name it."""

    NONE = "1 game looked at. None names a part the studio map (version %d) does not have.\n"

    def setUp(self):
        super().setUp()
        self.list_games({"slug": "demo", "title": "Demo", "path": str(self.game)})

    def list_games(self, *projects):
        path = self.root / "studio.json"
        studio = json.loads(path.read_text(encoding="utf-8"))
        studio["projects"] = list(projects)
        path.write_text(json.dumps(studio), encoding="utf-8")

    def affected(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = game_map.main(["affected"])
        return rc, out.getvalue(), err.getvalue()

    def drop(self, part_id):
        """Take one part out of the studio map and raise its version, as the person would."""
        studio = small_map()
        studio["parts"] = [p for p in studio["parts"] if p["id"] != part_id]
        studio["version"] = 2
        self.put_map(studio)

    def test_a_game_that_names_only_parts_of_the_map(self):
        self.ok("mark", "menus", "needed")
        self.ticket("T-0001", "controls")
        self.assertEqual(self.affected(), (0, self.NONE % 1, ""))

    def test_every_id_the_map_no_longer_has_is_listed_and_nothing_is_rewritten(self):
        self.ok("mark", "menus", "needed")
        self.request("R-0002", "menus", "approved")
        self.ticket("T-0004", "menus", "done")
        self.ticket("T-0005", "controls")
        before, events = self.file.read_bytes(), self.log()
        self.drop("menus")
        self.assertEqual(self.affected(), (0, (
            "demo: game-map.json names 'menus'\n"
            "demo: R-0002.json is labelled 'menus'\n"
            "demo: T-0004 is labelled 'menus'\n"
            "1 game looked at. 1 names a part the studio map (version 2) does not have. Nothing mends a game "
            "for you: in each one, delete or rename the entry in game-map.json and correct the part on each "
            "record, by hand.\n"), ""))
        self.assertEqual((self.file.read_bytes(), self.log()), (before, events))
        self.assertEqual(self.stopped("show"), (
            "STOP this game's map cannot be used: game-map.json: part 'menus': is not a part of the studio map; "
            "the person deletes this entry by hand, or renames it to the part's new id "
            "(python tools/game_map.py affected lists every one)\n"))

    def test_a_game_with_no_map_file_is_still_read_for_labels(self):
        self.file.unlink()
        self.ticket("T-0001", "sound")
        self.assertEqual(self.affected()[1].splitlines()[0], "demo: T-0001 is labelled 'sound'")

    def test_a_map_file_that_cannot_be_read_is_said_and_the_game_counts(self):
        closing = ("1 game looked at. 1 names a part the studio map (version 1) does not have. Nothing mends a "
                   "game for you: in each one, delete or rename the entry in game-map.json and correct the part "
                   "on each record, by hand.\n")
        said = "demo: game-map.json could not be read, so it was not checked: "
        for raw in (b"\xff{", b"{not json"):
            with self.subTest(raw=raw):
                self.file.write_bytes(raw)
                rc, out, err = self.affected()
                self.assertEqual((rc, err), (0, ""))
                first, rest = out.split("\n", 1)
                self.assertTrue(first.startswith(said) and len(first) > len(said), out)
                self.assertEqual(rest, closing)
                self.assertEqual(self.file.read_bytes(), raw)
        for raw in (b"[1]", b'{"parts": []}', b"{}"):
            with self.subTest(raw=raw):
                self.file.write_bytes(raw)
                self.assertEqual(self.affected(), (0, said + 'it is not a JSON object with a "parts" object\n'
                                                   + closing, ""))
        self.file.write_bytes(b"\xff{")
        self.ticket("T-0001", "sound")  # the labels are still read
        self.assertEqual(self.affected()[1].splitlines()[1], "demo: T-0001 is labelled 'sound'")
        self.assertEqual(self.log(), [])

    def test_a_listed_game_that_is_not_there_is_said_and_passed_over(self):
        gone = str(self.tmp / "g" / "gone")
        self.list_games({"slug": "gone", "path": gone}, "not a project", {"slug": "none"},
                        {"slug": "demo", "path": str(self.game)})
        self.assertEqual(self.affected(), (0, "gone: not looked at: %s is not a game folder\n"
                                              "none: not looked at: None is not a game folder\n" % gone
                                           + self.NONE % 1, ""))
        self.list_games()
        self.assertEqual(self.affected()[1], "0 games looked at. None names a part the studio map (version 1) "
                                             "does not have.\n")

    def test_a_game_in_the_studios_own_folder_is_listed_by_its_path_from_there(self):
        (self.root / "games").mkdir()
        self.game = self.game.rename(self.root / "games" / "demo")
        self.file = self.game / "game-map.json"
        self.list_games({"slug": "demo", "title": "Demo", "path": "games/demo"},
                        {"slug": "gone", "title": "Gone", "path": "games/gone"})
        self.assertEqual(self.affected(), (0, "gone: not looked at: games/gone is not a game folder\n"
                                           + self.NONE % 1, ""))
        self.ticket("T-0001", "sound")
        self.assertEqual(self.affected()[1].splitlines()[0], "demo: T-0001 is labelled 'sound'")

    def test_any_role_may_run_it_and_a_studio_map_that_cannot_be_used_stops(self):
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "builder"}):
            self.assertEqual(self.affected(), (0, self.NONE % 1, ""))
        (self.catalog / "game-map.json").write_text("{not json", encoding="utf-8")
        rc, out, err = self.affected()
        self.assertEqual((rc, out), (1, ""))
        self.assertTrue(err.startswith("STOP the studio's game map cannot be used: "), err)

    def test_a_list_of_games_that_cannot_be_read_stops_and_is_not_a_clean_studio(self):
        path = self.root / "studio.json"
        for text, why in (('{"projects": [', "studio.json is not valid JSON: "), ("[]", NO_LIST), ("x", "studio.json is not valid JSON: "),
                          ('{"projects": {}}', NO_LIST), ('{"version": 1}', NO_LIST), ("", "studio.json is not valid JSON: "),
                          (None, "studio.json is missing")):
            with self.subTest(text=text):
                path.unlink() if text is None else path.write_text(text, encoding="utf-8")
                rc, out, err = self.affected()
                self.assertEqual((rc, out), (1, ""))
                self.assertTrue(err.startswith("STOP the games could not be listed, so none was checked: " + why), err)
                self.assertEqual(len(err.splitlines()), 1)
        path.mkdir()  # there, and it cannot be read: a folder where the file goes
        rc, out, err = self.affected()
        self.assertEqual((rc, out), (1, ""))
        self.assertTrue(err.startswith("STOP the games could not be listed, so none was checked: "
                                       "studio.json cannot be read: "), err)
        self.assertEqual(len(err.splitlines()), 1)
        self.assertEqual(self.log(), [])


@waits_for(REPO / "tools" / "new_game.py")
class ScaffoldedGameTests(MapBase):
    def test_the_tool_on_a_scaffolded_game(self):
        import new_game
        with contextlib.redirect_stderr(io.StringIO()):  # the no-template warning
            target = new_game.scaffold("pong-map", "Pong Map", self.tmp / "out", root=self.root)
        self.game, self.file = target, target / "game-map.json"
        self.assertEqual(self.ok("show").splitlines()[0], "Game map for pong-map")
        self.assertTrue(self.ok("check").startswith("game map ok ("))
        self.assertEqual(self.ok("mark", "idea", "needed"), "idea: needed\n")
        self.assertEqual(self.ok("done", "idea"), "idea: done for the concept stage\n")
        self.assertEqual(self.ok("next").splitlines()[0],
                         "Suggested next: What the player does over and over (core-loop)")
        self.assertEqual([e["type"] for e in self.log()],
                         ["project.created", "map.created", "map.marked", "map.done"])


IGNORES = REPO / "templates" / "godot-game" / ".gitignore"


@waits_for(IGNORES)
class TemplateIgnoreTests(Base):
    """The lock file and the temp file of a game's map never show in the git status of the game's repository."""

    def test_a_new_games_gitignore_names_the_lock_file_and_the_temp_file(self):
        lines = IGNORES.read_text(encoding="utf-8").split("\n")
        self.assertIn("/game-map.json.lock", lines)
        self.assertIn("/game-map.json*.tmp", lines)

    def test_git_ignores_them_and_not_the_game_map(self):
        git = shutil.which("git")
        if git is None:
            self.skipTest("git is not installed")
        shutil.copy(str(REPO / ".gitignore"), str(self.root / ".gitignore"))
        inside = self.root / "games" / "demo"  # in the studio's repository; self.game is a repository of its own
        shutil.copytree(self.game, inside)
        for repository, game in ((self.game, self.game), (self.root, inside)):
            with self.subTest(game=game):
                shutil.copy(str(IGNORES), str(game / ".gitignore"))
                subprocess.run([git, "init", "-q", str(repository)], check=True, capture_output=True, timeout=120)
                (game / "requests").mkdir(exist_ok=True)
                names = ["game-map.json", "game-map.json.lock", "game-map.json.4242.tmp", "game-map.json.tmp",
                         "requests/R-0001.json.lock", "requests/R-0001.json.tmp", "tickets/T-0001.md.4242.tmp"]
                for name in names:
                    (game / name).write_text("{}", encoding="utf-8")
                p = subprocess.run([git, "-C", str(game), "status", "--short", "--untracked-files=all", "."],
                                   capture_output=True, text=True, timeout=120)
                shown = [line[3:] for line in p.stdout.splitlines()]
                self.assertEqual((p.returncode, [name for name in names if name in shown]),
                                 (0, ["game-map.json"]), p.stderr)


class InsideTheStudioTests(Base):
    """A game at games/demo in the studio's own folder, named as studio.json names it: by its path from the studio."""

    def setUp(self):
        super().setUp()
        (self.root / "games").mkdir()
        self.game = self.game.rename(self.root / "games" / "demo")
        for name in ("STUDIO_ROOT", "STUDIO_EVENTS"):  # the studio is the folder above, and the log is its own
            del self.env[name]
        del os.environ["STUDIO_EVENTS"]

    def tool(self, folder, *argv):
        p = subprocess.run([sys.executable, str(REPO / "tools" / "game_map.py")] + list(argv), cwd=str(folder),
                           env=self.env, capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr

    def test_a_mark_lands_in_the_game_and_its_event_in_the_studios_log(self):
        self.assertEqual(self.tool(self.root, "mark", "--project-dir", "games/demo", "idea", "needed"),
                         (0, "idea: needed\n", ""))
        self.assertEqual(self.tool(self.game, "done", "--project-dir", ".", "idea"),
                         (0, "idea: done for the concept stage\n", ""))
        self.assertEqual(json.loads((self.game / "game-map.json").read_text(encoding="utf-8"))["parts"]["idea"],
                         {"needed": "yes", "reason": "", "done": {"stage": "concept", "seq": 1}})
        self.assertEqual([(e["type"], e["project"], e["actor"]) for e in game_map.fc.read_events_raw()],
                         [(kind, "demo", "human") for kind in ("map.created", "map.marked", "map.done")])
        self.assertFalse((self.root / "game-map.json").exists())

    def test_an_agents_mark_is_refused_to_the_builder_and_never_counts_as_the_persons(self):
        # An agent is known by the `--as <role>` that a hook puts into its command. The person's own has none.
        mark = ("mark", "--project-dir", "games/demo", "idea", "needed")
        rc, out, err = self.tool(self.root, "--as", "builder/T-0001", *mark)
        self.assertEqual((rc, out), (1, ""))
        self.assertTrue(err.startswith("BLOCKED [C3] "), err)
        self.assertFalse((self.game / "game-map.json").exists())
        self.assertEqual(self.tool(self.root, "--as", "qa", *mark), (0, "idea: needed\n", ""))
        self.assertEqual([(e["type"], e["actor"]) for e in game_map.fc.read_events_raw()],
                         [("control.blocked", "builder"), ("map.created", "qa"), ("map.marked", "qa")])


EXAMPLE = REPO / ".claude" / "skills" / "walk-the-map" / "examples" / "falling-blocks-first-map.md"


@waits_for(REPO / "tools" / "request.py")
class WorkedExampleTests(Base):
    """The walk-the-map skill's worked example stays true: in a new game the tools print and write what it quotes."""

    def setUp(self):
        super().setUp()
        self.game = self.root / "games" / "block-drop"
        shutil.copytree(REPO / "templates" / "godot-game", self.game,
                        ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))
        about = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        (self.game / "game.json").write_text(json.dumps(dict(about, slug="block-drop")), encoding="utf-8")
        map_schema.write_game_map(self.game, map_schema.new_game_map(map_schema.load_map()))

    def test_the_tools_print_and_write_what_the_example_says(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        # a block of commands and the block with what they print, or one short mark inside a sentence
        quoted = re.findall(r"^```\n(python tools/.*?)^```\n\n```\n(.*?)^```$|`mark \.\.\. (.+?)` prints `(.+?)`",
                            text, re.M | re.S)
        self.assertEqual(len(quoted), 7)
        for commands, output, mark, answer in quoted:
            if mark:
                commands = "python tools/game_map.py mark --project-dir games/block-drop " + mark
                output = answer + "\n"
            printed = ""
            for line in commands.splitlines():
                script, *argv = shlex.split(line)[1:]
                p = subprocess.run([sys.executable, str(REPO / script)] + argv, cwd=str(self.root), env=self.env,
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual((p.returncode, p.stderr), (0, ""), line)
                printed += p.stdout
            self.assertEqual(printed, output, commands)
        shown = json.loads(re.search(r"^```json\n(.*?)^```$", text, re.M | re.S)[1])["parts"]
        parts = json.loads((self.game / "game-map.json").read_text(encoding="utf-8"))["parts"]
        self.assertEqual({pid: parts.pop(pid) for pid in shown}, shown)
        self.assertEqual(list(parts.values()), [LATER] * 17)
        self.assertEqual([(e["type"], e["data"]["part"]) for e in self.log()],
                         [("map.marked", pid) for pid in ("idea", "core-loop", "win-lose-score", "kill-criteria",
                                                          "controls")] + [("request.created", "controls")])


class RealProcessTests(Base):
    """tools/game_map.py as real processes, on a game that holds the real studio map's parts."""

    TOOL = REPO / "tools" / "game_map.py"

    def setUp(self):
        super().setUp()
        self.studio = map_schema.load_map()
        self.file = self.game / "game-map.json"
        map_schema.write_game_map(self.game, map_schema.new_game_map(self.studio))

    def argv(self, *argv):
        return [sys.executable, str(self.TOOL), argv[0], "--project-dir", str(self.game)] + list(argv[1:])

    def test_marks_run_at_the_same_time_all_land_and_the_file_stays_whole(self):
        ids = map_schema.part_ids(self.studio)[:8]
        for attempt in range(3):
            choice, said = (("needed", "yes"), ("later", "later"), ("needed", "yes"))[attempt]
            with self.subTest(attempt=attempt):
                running = [subprocess.Popen(self.argv("mark", pid, choice, "--reason", "race %d" % n), env=self.env,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                           for n, pid in enumerate(ids)]
                results = [(p.communicate(timeout=120), p.returncode) for p in running]
                data = json.loads(self.file.read_text(encoding="utf-8"))  # the file parses
                self.assertEqual(map_schema.validate_game_map(data, self.studio), [])
                for pid, ((out, err), rc) in zip(ids, results):
                    self.assertEqual((rc, err), (0, b""), pid)
                    self.assertEqual(data["parts"][pid]["needed"], said, "%s said ok and is not in the file" % pid)
                self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()),
                                 ["game-map.json", "game.json"])
        marked = [e["data"]["part"] for e in self.log() if e["type"] == "map.marked"]
        self.assertEqual(sorted(marked), sorted(ids * 3))

    def test_show_and_check_beside_marks_all_succeed(self):
        # On Windows a reader that has the file open refuses the writer's replace, and a reader that
        # opens it in the instant of the replace is refused itself. Neither is a failure of the game.
        ids = map_schema.part_ids(self.studio)[:8]
        for attempt in range(4):
            choice = ("needed", "later")[attempt % 2]
            with self.subTest(attempt=attempt):
                running = []
                for n, pid in enumerate(ids):
                    running.append(("mark " + pid, self.argv("mark", pid, choice)))
                    running.append(("show", self.argv("show")))
                    running.append(("check", self.argv("check")))
                running = [(name, subprocess.Popen(argv, env=self.env, stdout=subprocess.PIPE,
                                                   stderr=subprocess.PIPE)) for name, argv in running]
                for name, p in running:
                    out, err = p.communicate(timeout=120)
                    self.assertEqual((p.returncode, err), (0, b""), name)
                self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()),
                                 ["game-map.json", "game.json"])

    def test_a_console_that_cannot_show_a_character_does_not_raise(self):
        pid = map_schema.part_ids(self.studio)[0]
        data = map_schema.new_game_map(self.studio)
        data["parts"][pid] = {"needed": "no", "reason": "\u65e5\u672c \u2192 no", "done": None}
        map_schema.write_game_map(self.game, data)
        env = dict(self.env, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        for argv in (("show", pid), ("brief", "--gate", "concept")):
            with self.subTest(argv=argv):
                p = subprocess.run(self.argv(*argv), env=env, capture_output=True, timeout=120)
                self.assertEqual((p.returncode, p.stderr), (0, b""))
                self.assertIn(b"not needed (\\u65e5\\u672c \\u2192 no)", p.stdout)


if __name__ == "__main__":
    unittest.main()
