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
from test_l_map_words import EXAMPLE, MAP, SKILL  # noqa: E402
import catalog_schema  # noqa: E402
import game_map  # noqa: E402
import map_schema  # noqa: E402
import ticket  # noqa: E402

BLOCKED_C28 = "BLOCKED [C28] C28 map contract (P6): "
WRITERS = (("mark", "controls", "needed"), ("done", "controls"), ("reopen", "controls"))
READERS = (("show",), ("show", "controls"), ("next",), ("brief", "--gate", "slice"))
DASHBOARD = (" A part of the map is marked in the conversation, in a terminal of the person's own, or with --answer Q-... when they have "
             "answered a question about it on the dashboard.\n")
UNREAD = """\
Work may be missing here, because this cannot be read:
- requests/R-0002.json: request must be a JSON object
- tickets/T-0001.md: it does not begin with a line ---, its fields and a second line ---
"""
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
Where the answer goes: docs/concept.md, heading Hook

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
You can say yes although something here is not finished.
With your yes this is good enough for this stage: The core loop, playable.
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

    def decide(self, gate, decision, project="demo", actor="human"):
        """Record a gate decision as .claude/skills/gate/SKILL.md has it recorded."""
        game_map.fc.emit("gate.decided", "%s: %s" % (gate, decision), project=project, actor=actor,
                         data={"gate": gate, "decision": decision})

    def spoil(self):
        """A request and a ticket on `controls` that are open and that nobody can read. See UNREAD."""
        (self.game / "requests" / "R-0002.json").write_text("[]", encoding="utf-8")
        self.ticket("T-0001", "controls")
        path = self.game / "tickets" / "T-0001.md"
        path.write_text("\n" + path.read_text(encoding="utf-8"), encoding="utf-8")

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

    def test_only_a_decision_of_the_persons_is_shown(self):
        """An agent's line in the log was shown as the person's decision, and one that came later replaced it."""
        self.decide("concept", "approve", actor="producer")
        self.assertEqual(self.ok("show"), FRESH)
        self.decide("concept", "reject")
        for agent in ("qa", "producer", "system"):
            self.decide("concept", "approve", actor=agent)
        out = self.ok("show")
        self.assertIn("  gate decision recorded: reject\n", out)
        self.assertEqual(out.count("gate decision recorded"), 1)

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
                fh.write(('{"type": "gate.decided", "project": "demo", "actor": "human", "data": %s}\n'
                          % data).encode("utf-8"))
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

    def test_open_work_on_a_part_that_is_marked_done_is_named_too(self):
        """Check C28 reported it, and neither the map nor the brief of the gate said a word."""
        for pid in ("idea", "controls"):
            self.ok("mark", pid, "needed")
            self.ok("done", pid)
        self.ticket("T-0007", "controls", "building")
        self.request("R-0003", "idea")
        lines = self.ok("show").splitlines()
        self.assertIn("     done for this stage  Controls that feel right (controls); open: T-0007", lines)
        self.assertIn("     done for this stage  The idea in one sentence (idea); open: R-0003", lines)
        self.assertEqual(self.ok("show", "controls").splitlines()[2], "State: done for this stage; open: T-0007")
        brief = self.ok("brief", "--gate", "slice").splitlines()
        self.assertIn("- Controls that feel right: done for this stage; open: T-0007", brief)
        self.assertIn("- The idea in one sentence: confirmed at concept; open: R-0003; still right?", brief)
        rc, out, _ = self.cli("check")
        self.assertEqual((rc, out.count("PROBLEM ")), (1, 2), out)

    def test_a_request_or_a_ticket_that_nobody_can_read_is_named_wherever_the_map_is_shown(self):
        """The map called such a part "not started", with no word of the file."""
        self.spoil()
        self.assertEqual(self.ok("show"), FRESH.replace("Suggested next:", UNREAD + "\nSuggested next:"))
        self.assertEqual(self.ok("next"), NEXT_IDEA.replace("needs it.\n", "needs it.\n" + UNREAD))
        self.assertIn("State: decide later\n" + UNREAD + "\nWhat it is: What controls is.\n", self.ok("show", "controls"))
        self.assertIn(UNREAD + "Waits for a later stage: ", self.ok("brief", "--gate", "slice"))
        rc, out, _ = self.cli("check")
        self.assertEqual((rc, [line.split(": ")[0] for line in out.splitlines()]),
                         (1, ["PROBLEM requests/R-0002.json", "PROBLEM tickets/T-0001.md"]))
        for pid in IDS:
            self.ok("mark", pid, "not-needed", "--reason", "not in this game")
        nothing = "Every part is done or not needed. Nothing to suggest.\n"
        self.assertEqual(self.ok("next"), nothing + UNREAD)
        self.assertTrue(self.ok("show").endswith(UNREAD + "\n" + nothing))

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


class BroughtTests(MapBase):
    """What every new game has from its first day. Only the file that proves it makes it so."""

    def setUp(self):
        super().setUp()
        studio = small_map()
        next(p for p in studio["parts"] if p["id"] == "menus")["brought"] = {
            "proof": ["Assets/Game/Frame.cs"], "has": "Escape pauses.", "ask": ["Is there a start screen?"], "whole": True}
        self.put_map(studio)
        self.proof = self.game / "Assets" / "Game" / "Frame.cs"

    def bring(self):
        self.proof.parent.mkdir(parents=True, exist_ok=True)
        self.proof.write_text("// the pause", encoding="utf-8")

    def test_a_game_from_before_hears_of_none_of_it(self):
        self.assertEqual(self.ok("show"), FRESH)
        self.assertTrue(self.ok("show", "menus").endswith("\nStarter questions:\n1. First question about menus?\n2. Second question?\n3. Third question?\n"))
        self.assertNotIn("already", self.ok("show", "menus") + self.ok("brief", "--gate", "milestone"))

    def test_a_new_game_is_told_of_it_and_asked_only_for_the_rest(self):
        self.bring()
        said = "Escape pauses. Nothing has to be built, unless you want more.\n"
        self.assertIn("no ticket builds it:\n- menus: " + said, self.ok("show"))
        self.assertTrue(self.ok("show", "menus").endswith("In the game already: %s\nStarter questions:\n1. Is there a start screen?\n" % said))
        brief = self.ok("brief", "--gate", "milestone")
        self.assertIn("there to be tried\n- " + said, brief)
        self.assertIn("Waits for a later stage, but for what is in the game already: ", brief)
        for pid in IDS[:IDS.index("menus")]:
            self.ok("mark", pid, "not-needed", "--reason", "it is a toy")
        self.assertIn("In the game already: " + said, self.ok("next"))

    def test_what_is_there_is_done_by_the_persons_word_alone_and_without_a_ticket(self):
        self.bring()
        self.assertEqual(self.parts()["menus"], LATER)
        self.ok("mark", "menus", "needed")
        self.assertEqual(self.ok("done", "menus"), "menus: done for the milestone stage\n")

    def test_a_ticket_for_what_is_there_is_told_so(self):
        def new():
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(game_map.ticket.main(["new", "--project-dir", str(self.game), "--title", "A pause", "--part", "menus"]), 0)
            return out.getvalue(), err.getvalue()
        self.assertEqual(new(), ("T-0001\n", ""))
        self.bring()
        self.assertEqual(new(), ("T-0002\n", "NOTE menus. In the game already: Escape pauses. Nothing has to be built, unless you want more. "
                                 "A ticket is only for what goes beyond that.\n"))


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
        self.assertNotIn("Where the answer goes:", out)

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
                                                "Reason: The work is finished. Only you can say that it is done."))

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
                         "You can say yes although something here is not finished.\n")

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
        self.assertEqual(self.ok("mark", "controls", "needed", "--reason", " yes, it has a paddle "),
                         "controls: needed\nreason: yes, it has a paddle\n")
        self.assertEqual(self.parts()["controls"], NEEDED)
        event = self.log()[-1]
        self.assertEqual((event["type"], event["actor"], event["project"], event["summary"], event["data"]),
                         ("map.marked", "human", "demo", "controls: needed: yes, it has a paddle",
                          {"part": "controls", "needed": "yes", "reason": "yes, it has a paddle"}))

    def test_the_reason_is_printed_back_as_it_was_recorded(self):
        """A shell takes `$5` and a double quote out of a sentence without a word. Printed back, somebody can see it."""
        self.assertEqual(self.ok("mark", "menus", "not-needed", "--reason", "no, it costs 0 and a\n save button"),
                         "menus: not needed\nreason: no, it costs 0 and a save button\n")
        said = "no, it costs $50, a \"save\" button, `x` and 'y'"
        self.assertEqual(self.ok("mark", "menus", "not-needed", "--reason", said),
                         "menus: not needed\nreason: %s\n" % said)
        self.assertEqual(self.parts()["menus"]["reason"], said)
        self.assertEqual(self.ok("mark", "menus", "later"), "menus: decide later\n")

    def test_not_needed_keeps_the_reason(self):
        self.assertEqual(self.ok("mark", "menus", "not-needed", "--reason", "one screen only"),
                         "menus: not needed\nreason: one screen only\n")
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

    def test_a_request_or_a_ticket_that_nobody_can_read_refuses(self):
        """Its work was passed over, and the part went through as done although a ticket on it was open."""
        for pid in ("controls", "menus"):
            self.ok("mark", pid, "needed")
        self.ok("done", "menus")
        self.spoil()
        for pid in ("controls", "menus"):  # its label cannot be read either, so it may be on any part
            self.assertEqual(self.refused("C28", "done", pid), BLOCKED_C28 +
                             "%s cannot be marked done now: there may be open work on it in what cannot be read "
                             "(requests/R-0002.json, tickets/T-0001.md); put that right first, `check` says what is "
                             "wrong\n" % pid)
        self.assertEqual(self.ok("reopen", "menus"), "menus: reopened\n")  # what takes a claim back is not held up
        (self.game / "requests" / "R-0002.json").unlink()
        self.ticket("T-0001", "controls", "done")
        self.assertEqual(self.ok("done", "controls"), "controls: done for the slice stage\n")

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

    def test_a_later_part_with_no_finished_work_is_done_with_a_note(self):
        for work in ("none", "given up"):
            with self.subTest(work):
                if work == "given up":
                    self.ticket("T-0001", "controls\ngiven_up: yes", "blocked")
                    self.ok("reopen", "controls")
                self.ok("mark", "controls", "needed")
                self.assertEqual(self.ok("done", "controls"), "controls: done for the slice stage\n"
                                                              "note: no finished work is labelled with this part\n")


class ReopenTests(MapBase):
    def test_reopen_clears_the_mark(self):
        self.ok("mark", "idea", "needed")
        self.ok("done", "idea")
        self.assertEqual(self.ok("reopen", "idea"), "idea: reopened\n")
        self.assertEqual(self.parts()["idea"], NEEDED)
        event = self.log()[-1]
        self.assertEqual((event["type"], event["actor"], event["summary"], event["data"]),
                         ("map.reopened", "human", "idea: reopened", {"part": "idea"}))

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

    def test_the_builder_is_refused_before_the_part_is_looked_at(self):
        os.environ["STUDIO_ROLE"] = "builder"
        err = self.refused("C3", "mark", "nope", "needed")
        self.assertIn("(game_map.py mark nope needed)", err)
        self.assertNotIn("is not a part of the game map", err)


class PersonTests(MapBase):
    """Only the person marks a part, finishes it or opens it again (P6), and the tool holds to it."""

    def test_no_agent_can_mark_a_part_finish_it_or_open_it_again(self):
        self.ok("mark", "controls", "needed")
        self.ok("done", "controls")
        agents = [role for role in game_map.fc.ACTORS if role not in ("human", "builder")]
        self.assertGreater(len(agents), 5)
        for role in agents:
            os.environ["STUDIO_ROLE"] = role
            for argv in WRITERS:
                with self.subTest(role=role, argv=argv):
                    err = self.refused("C28", *argv)
                    self.assertTrue(err.startswith(BLOCKED_C28 + "The mark on controls is for the person alone, and here "
                                                   "the role %r asks. " % role), err)
                    self.assertTrue(err.endswith(DASHBOARD), err)
                    event = self.log()[-1]
                    self.assertEqual((event["actor"], event["data"]), (role, {"part": "controls"}))
        self.assertEqual([e["actor"] for e in self.log() if e["type"].startswith("map.")], ["human", "human"])

    def test_in_a_session_without_the_guards_nobody_can(self):
        """Nobody can tell an agent from the person there."""
        os.environ.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1")
        for argv in WRITERS:
            with self.subTest(argv=argv):
                err = self.refused("C28", *argv)
                self.assertIn("nobody can tell here whether the person asks or an agent: ", err)
                self.assertTrue(err.endswith(DASHBOARD), err)
        for argv in READERS:
            self.ok(*argv)
        mark = self.events.parent / "sessions" / "s1"  # what the guards leave before every command
        mark.parent.mkdir(exist_ok=True)
        mark.write_text("", encoding="utf-8")
        self.assertEqual(self.ok("mark", "controls", "needed"), "controls: needed\n")
        self.assertEqual(self.log()[-1]["actor"], "human")

    def test_an_agent_is_refused_before_the_part_is_looked_at_and_before_any_file_is_touched(self):
        os.environ["STUDIO_ROLE"] = "qa"
        self.file.unlink()
        with mock.patch.object(game_map.records, "locked", side_effect=AssertionError("an agent took the lock")):
            err = self.refused("C28", "mark", "nope", "needed")
        self.assertNotIn("is not a part of the game map", err)
        self.assertEqual(sorted(p.name for p in self.game.iterdir() if p.is_file()), ["game.json"])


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
                err = self.stopped(*argv)
                self.assertTrue(err.startswith("STOP this game's map cannot be used: "), err)
                self.assertTrue(err.endswith("; put that place right, or take the last good version from git\n"), err)

    def test_a_game_json_that_does_not_name_the_game_stops_every_command_but_check(self):
        """The log knows a game by its slug alone: the marks were logged for a game called "studio", and the map
        forgot what the person had decided at a gate."""
        self.decide("concept", "approve")
        path = self.game / "game.json"
        for text, why in (("{", "not valid JSON: "), ("", "not valid JSON: "), ("[]", 'it has no "slug"'),
                          ("{}", 'it has no "slug"'), ('{"slug": " "}', 'it has no "slug"'),
                          ('{"slug": 5}', 'it has no "slug"')):
            path.write_text(text, encoding="utf-8")
            for argv in READERS + WRITERS:
                with self.subTest(text=text, argv=argv):
                    err = self.stopped(*argv)
                    self.assertTrue(err.startswith("STOP %s cannot be used: %s" % (path, why)), err)
                    self.assertEqual(len(err.splitlines()), 1)
            self.assertTrue(self.ok("check").startswith("game map ok ("))  # check C7 reports this file

    def test_in_a_tickets_copy_nothing_is_marked(self):
        """The mark went into the copy and was lost with it, and the log said that the person had made it."""
        own, copy = (self.root / "games" / folder for folder in ("demo", ".worktrees/demo-T-0001/games/demo"))
        shutil.copytree(self.game, own)
        shutil.copytree(self.game, copy)
        self.game, self.file = copy, copy / "game-map.json"
        for argv in WRITERS:
            with self.subTest(argv=argv):
                self.assertEqual(self.stopped(*argv), "STOP %s lies in the copy of T-0001, and the game map is kept in "
                                 "the game's own folder: %s.\n" % tuple(ticket.fc.typed(p.resolve()) for p in (copy, own)))
        for argv in READERS + (("check",),):
            self.ok(*argv)
        self.assertEqual(sorted(p.name for p in copy.iterdir() if p.is_file()), ["game-map.json", "game.json"])

    def test_a_mark_that_the_log_does_not_have_says_so(self):
        self.ok("mark", "idea", "needed")
        self.events.unlink()
        self.events.mkdir()  # no line can be written there
        for argv, said in ((("mark", "controls", "needed"), "controls: needed\n"),
                           (("done", "idea"), "idea: done for the concept stage\n"),
                           (("reopen", "idea"), "idea: reopened\n")):
            with self.subTest(argv=argv):
                rc, out, err = self.cli(*argv)
                self.assertEqual((rc, out), (0, said))
                self.assertTrue(err.startswith("NOTE %s: this counts, but it is not in the event log: " % argv[1]), err)
                self.assertEqual(len(err.splitlines()), 1)
        self.assertEqual(self.parts()["controls"], NEEDED)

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
        del os.environ["STUDIO_ROLE"]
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
            "once the person says so, delete this entry, or rename it to the part's new id "
            "(python tools/game_map.py affected lists every one)\n"))

    def test_a_game_with_no_map_file_is_still_read_for_labels(self):
        self.file.unlink()
        self.ticket("T-0001", "sound")
        self.assertEqual(self.affected()[1].splitlines()[0], "demo: T-0001 is labelled 'sound'")

    def test_a_map_file_that_cannot_be_read_is_said_and_the_game_is_not_called_clean(self):
        closing = ("1 game looked at. None names a part the studio map (version 1) does not have, as far as the files can "
                   "be read. Put right what could not be read, then run this again.\n")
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
        lines = self.affected()[1].splitlines()
        self.assertEqual(lines[1], "demo: T-0001 is labelled 'sound'")
        self.assertTrue(lines[2].startswith("1 game looked at. 1 names a part the studio map (version 1) does not have. "
                                            "Nothing mends a game for you: "), lines)
        self.assertTrue(lines[2].endswith(" Put right what could not be read, then run this again."), lines)
        self.assertEqual(self.log(), [])

    def test_a_request_or_a_ticket_that_cannot_be_read_is_said(self):
        """It may carry the label that is looked for, and nothing was said of it."""
        self.spoil()
        self.drop("controls")
        said = "demo: %s could not be read, so it was not checked: "
        rc, out, err = self.affected()
        lines = out.splitlines()
        self.assertEqual((rc, err, len(lines)), (0, "", 4))
        self.assertTrue(lines[0].startswith(said % "requests/R-0002.json"), out)
        self.assertTrue(lines[1].startswith(said % "tickets/T-0001.md"), out)
        self.assertEqual(lines[2], "demo: game-map.json names 'controls'")
        self.assertTrue(lines[3].endswith(" Put right what could not be read, then run this again."), out)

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
                         "requests/R-0001.json.lock", "requests/R-0001.json.tmp", "tickets/T-0001.md.lock", "tickets/T-0001.md.4242.tmp"]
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

    def test_an_agents_mark_is_refused_and_never_counts_as_the_persons(self):
        # An agent is known by the `--as <role>` that a hook puts into its command. The person's own has none.
        mark = ("mark", "--project-dir", "games/demo", "idea", "needed")
        for agent, control in (("builder/T-0001", "C3"), ("qa/T-0001", "C28"), ("producer", "C28"), ("system", "C28")):
            with self.subTest(agent=agent):
                rc, out, err = self.tool(self.root, "--as", agent, *mark)
                self.assertEqual((rc, out), (1, ""))
                self.assertTrue(err.startswith("BLOCKED [%s] " % control), err)
                self.assertFalse((self.game / "game-map.json").exists())
        self.assertEqual([(e["type"], e["actor"]) for e in game_map.fc.read_events_raw()],
                         [("control.blocked", agent) for agent in ("builder", "qa", "producer", "system")])


class SkillTableTests(MapBase):
    """The table "What the tool says" in the skill: an agent looks for its line there and does what stands beside it.
    So every line that is quoted there comes out of a run here, word for word (`...` stands for anything)."""
    TOOL_LINE = re.compile(r"STOP|BLOCKED|NOTE|PROBLEM|Work may|Where the answer|gate decision|game map ok|"
                           r"- requests/|- tickets/|[a-z-]+: ")
    NEEDED, DONE = ("mark", "controls", "needed"), ("done", "controls")

    def setUp(self):
        super().setUp()
        shutil.copy(str(MAP), str(self.catalog / "game-map.json"))  # the studio's own map: the table names its parts
        self.said = []

    def run_all(self, *commands, folder=None):
        for argv in commands:
            rc, out, err = self.run_in(folder or self.game, *argv)
            lines = [line.strip() for line in (out + err).splitlines()]
            refused = any(line.startswith(("STOP ", "BLOCKED [", "PROBLEM ")) for line in lines)
            self.assertEqual(rc, int(refused), (argv, lines))  # the sentence above the table
            self.said += lines

    def test_a_command_that_arrives_in_pieces_is_no_refusal(self):
        """The skill called every refusal exit code 1. A sentence that the shell takes apart ends with 2 and `usage:`."""
        self.assertIn("code 2 with `usage: ...` is no refusal", " ".join(SKILL.read_text(encoding="utf-8").split()))
        before = self.file.read_bytes()
        for argv in (("menus", "not-needed", "--reason", "-boring"), ("menus", "not-needed", "--reason", "it", "starts")):
            err = io.StringIO()
            with self.subTest(argv=argv), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
                game_map.main(["mark", "--project-dir", str(self.game)] + list(argv))
            self.assertEqual((stop.exception.code, err.getvalue()[:7]), (2, "usage: "))
        self.assertEqual((self.file.read_bytes(), self.log()), (before, []))

    def test_every_quoted_line_is_one_that_the_tool_says(self):
        for runs in (self.marks, self.open_work, self.not_the_person, self.files_that_do_not_open, self.wrong_folders,
                     self.damaged_maps):
            runs()
        table = SKILL.with_name("what-the-tool-says.md").read_text(encoding="utf-8").split("| Tool output | Meaning | Do |\n|---|---|---|\n")[1]
        rows = table.split("\n\n")[0].splitlines()
        self.assertGreater(len(rows), 25)
        for row in rows:
            spans = [double or single for double, single in re.findall(r"``(.+?)``|`([^`]+)`", row.split(" | ")[0])]
            quoted = [span for span in spans if self.TOOL_LINE.match(span)]
            self.assertTrue(quoted, "this row quotes no line of the tool: " + row[:80])
            for line in quoted:
                if "only the person says which parts" in line:  # the guard says this one, see test_l_map_words.py
                    continue
                with self.subTest(line=line):
                    wanted = re.compile(re.escape(line).replace(re.escape("..."), ".*"))
                    self.assertTrue(any(wanted.fullmatch(said) for said in self.said), "the tool never said this")

    def marks(self):
        idea = ("mark", "idea", "needed")
        self.run_all(self.NEEDED, self.NEEDED, ("mark", "menus", "needed"), ("mark", "menus", "later"), ("done", "menus"),
                     ("mark", "saved-progress", "not-needed"),
                     ("mark", "saved-progress", "not-needed", "--reason", "it's a weekend toy"),
                     ("mark", "menus", "needed", "--reason", "\ud83d"), ("mark", "sound", "needed"),
                     idea, ("done", "idea"), ("done", "idea"), ("mark", "idea", "later"), ("reopen", "idea"),
                     ("reopen", "idea"), ("show", "idea"), ("mark", "one-round", "needed"), ("done", "one-round"), ("check",))
        self.decide("concept", "approve")
        self.run_all(("show",))

    def open_work(self):
        self.request("R-0001", "controls")
        self.run_all(self.DONE)  # there is open work
        (self.game / "requests" / "R-0001.json").unlink()
        damaged = {self.game / "requests" / "R-0002.json": "{", self.game / "tickets" / "T-0001.md": "no front matter\n"}
        for path, text in damaged.items():  # there may be
            path.write_text(text, encoding="utf-8")
            self.run_all(self.DONE, ("show",), ("check",))
        for path in damaged:
            path.unlink()

    def not_the_person(self):
        for env in ({"STUDIO_ROLE": "qa"}, {"STUDIO_ROLE": "builder"}, {"CLAUDECODE": "1"}):
            with mock.patch.dict(os.environ, env):
                self.run_all(self.DONE)

    def files_that_do_not_open(self):
        with game_map.records.locked(self.file), mock.patch.object(game_map, "LOCK_WAIT", 0.1):
            self.run_all(self.NEEDED)
        refused = PermissionError(13, "Permission denied", str(self.game / "game-map.json.lock"))
        with mock.patch.object(game_map.records, "_OPEN_GRACE", 0), \
                mock.patch.object(game_map.records.os, "open", side_effect=refused):
            self.run_all(self.NEEDED)
        with mock.patch.object(map_schema, "write_game_map", side_effect=OSError(28, "No space left on device")):
            self.run_all(("mark", "controls", "later"))
        (self.root / "no-log").mkdir()  # no line can be written there
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": str(self.root / "no-log")}):
            self.run_all(("mark", "controls", "later"))

    def wrong_folders(self):
        empty, own = self.tmp / "empty", self.root / "games" / "demo"
        copy = self.root / "games" / ".worktrees" / "demo-T-0001" / "games" / "demo"
        empty.mkdir()
        for game in (own, copy):
            shutil.copytree(self.game, game)
        for folder in (empty, empty / "nothing", copy):
            self.run_all(self.NEEDED, folder=folder)
        for text in ("{", "{}"):
            (own / "game.json").write_text(text, encoding="utf-8")
            self.run_all(self.NEEDED, folder=own)

    def damaged_maps(self):
        data = json.loads(self.file.read_text(encoding="utf-8"))
        data["parts"]["sound"] = dict(LATER)
        for text in (json.dumps(data), "{"):
            self.file.write_text(text, encoding="utf-8")
            self.run_all(("show",))
        (self.catalog / "game-map.json").write_text("{", encoding="utf-8")
        self.run_all(("show",))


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

    def test_a_console_with_another_code_page_gets_utf8_like_everything_the_studio_prints(self):
        pid = map_schema.part_ids(self.studio)[0]
        data = map_schema.new_game_map(self.studio)
        data["parts"][pid] = {"needed": "no", "reason": "\u65e5\u672c \u2192 no", "done": None}
        map_schema.write_game_map(self.game, data)
        env = dict(self.env, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        for argv in (("show", pid), ("brief", "--gate", "concept")):
            with self.subTest(argv=argv):
                p = subprocess.run(self.argv(*argv), env=env, capture_output=True, timeout=120)
                self.assertEqual((p.returncode, p.stderr), (0, b""))
                self.assertIn("not needed (\u65e5\u672c \u2192 no)".encode("utf-8"), p.stdout)


if __name__ == "__main__":
    unittest.main()
