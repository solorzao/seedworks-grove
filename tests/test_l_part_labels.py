"""Tests for the game map label: the optional `part` of a request and of a ticket.

A label names one part of the studio's game map (catalog/game-map.json). Check C28 and
tools/game_map.py read the labels to say how far each part is; these tests cover writing
them: tools/request_schema.py (the form), tools/request.py (`new --part`, approval) and
tools/ticket.py and tools/experiment.py (the ticket's `part:` line).

Each test works on a copy of templates/godot-game in a temp dir (the ToolBase of
test_h_request_tool.py), so the real event log is never touched.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base  # noqa: E402
from test_e_requests import good_request  # noqa: E402
from test_h_request_tool import ToolBase  # noqa: E402
from test_k_experiment_tool import MEASURES, VARIANTS  # noqa: E402
from test_k_experiment_tool import ToolBase as ExperimentBase  # noqa: E402
import checks  # noqa: E402
import experiment  # noqa: E402
import map_schema  # noqa: E402
import request as request_tool  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

PARTS = ("core-loop", "controls", "menus")
FORM = "'part' must be a part id like core-loop"
NOT_ON_MAP = "part 'no-such-part' is not on the game map (catalog/game-map.json)"
NO_MAP = "part 'controls' cannot be checked: catalog/game-map.json is missing or not valid"
BAD_FORMS = ("", " ", "Core Loop", "core_loop", "-controls", "controls-", "controls\nstage: done", 5, True,
             ["controls"], {"id": "controls"})


class LabelBase(ToolBase):
    """A scratch game. The studio map's part ids are fixed here, so no test depends on what
    the real catalog/game-map.json holds today."""

    def setUp(self):
        super().setUp()
        self.map_is(PARTS)

    def map_is(self, ids):
        """Make the studio map hold exactly these part ids; None means it cannot be read."""
        patcher = mock.patch.object(map_schema, "known_part_ids", lambda catalog_root=None: ids)
        patcher.start()
        self.addCleanup(patcher.stop)


class RequestPartFormTests(unittest.TestCase):
    def test_a_request_without_a_part_is_valid(self):
        draft = {"id": "R-0002", "status": "draft", "ask": "nicer camera"}
        self.assertEqual(request_schema.validate(draft), [])
        self.assertEqual(request_schema.validate(dict(draft, part=None)), [])
        self.assertEqual(request_schema.validate(good_request()), [])

    def test_a_part_id_is_valid_on_every_status(self):
        for part in ("controls", "core-loop", "win-lose-score", "a1"):
            self.assertEqual(request_schema.validate({"id": "R-0002", "status": "draft", "ask": "x", "part": part}), [])
            for status in ("approved", "rejected", "superseded"):
                self.assertEqual(request_schema.validate(good_request(status=status, part=part)), [], (status, part))

    def test_what_is_not_a_part_id_is_a_problem_in_a_draft_too(self):
        for bad in BAD_FORMS:
            draft = {"id": "R-0002", "status": "draft", "ask": "x", "part": bad}
            self.assertEqual(request_schema.validate(draft), [FORM], repr(bad))
            self.assertEqual(request_schema.validate(good_request(part=bad)), [FORM], repr(bad))

    def test_the_form_check_does_not_read_the_map(self):
        with mock.patch.object(map_schema, "known_part_ids", side_effect=AssertionError("the map was read")):
            self.assertEqual(request_schema.validate(good_request(part="no-such-part")), [])


class NewWithPartTests(LabelBase):
    def new_with(self, part, ask="the ball is hard to follow"):
        return self.call(request_tool.new_request, self.game, ask, part)

    def test_new_writes_the_part_and_says_so_in_the_event(self):
        rid, out, err = self.new_with("controls")
        self.assertEqual((rid, err), ("R-0001", ""))
        req = self.read(rid)
        self.assertEqual(req["part"], "controls")
        self.assertEqual(list(req)[-2:], ["tickets", "part"])  # the label is the last key
        self.assertEqual(request_schema.validate(req), [])
        (event,) = self.events_of("request.created")
        self.assertEqual(event["data"], {"request": "R-0001", "ask": "the ball is hard to follow", "part": "controls"})

    def test_new_without_a_part_writes_no_part_key(self):
        rid = self.new("better lighting")
        self.assertNotIn("part", self.read(rid))
        (event,) = self.events_of("request.created")
        self.assertEqual(event["data"], {"request": "R-0001", "ask": "better lighting"})

    def test_the_command_line_takes_the_part(self):
        rc, out, err = self.cli("new", "--project-dir", str(self.game), "--ask", "too hard", "--part", "menus")
        self.assertEqual((rc, out, err), (0, "R-0001\n", ""))
        self.assertEqual(self.read("R-0001")["part"], "menus")
        rc, out, err = self.cli("new", "--project-dir", str(self.game), "--ask", "too hard")
        self.assertEqual((rc, out, err), (0, "R-0002\n", ""))
        self.assertNotIn("part", self.read("R-0002"))

    def refused(self, part, message):
        before, events = self.snapshot(), self.log()
        rid, out, err = self.new_with(part)
        self.assertIsNone(rid, repr(part))
        self.assertEqual((out, err), ("", "STOP --part: %s\n" % message), repr(part))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)

    def test_new_refuses_what_is_not_a_part_id(self):
        for bad in ("", "Core Loop", "core_loop", "controls\nstage: done", 5):
            self.refused(bad, "%r is not a part id; a part id looks like core-loop" % (bad,))

    def test_new_refuses_a_part_that_is_not_on_the_map(self):
        self.refused("no-such-part", NOT_ON_MAP)

    def test_new_refuses_a_part_when_the_map_cannot_be_read(self):
        self.map_is(None)
        self.refused("controls", NO_MAP)
        self.assertEqual(self.new("better lighting"), "R-0001")  # a request with no label needs no map

    def test_the_command_line_refusal_is_exit_1(self):
        rc, out, err = self.cli("new", "--project-dir", str(self.game), "--ask", "x", "--part", "no-such-part")
        self.assertEqual((rc, out, err), (1, "", "STOP --part: %s\n" % NOT_ON_MAP))

    def test_list_does_not_show_the_part(self):
        self.new_with("controls", "better lighting")
        rc, out, err = self.cli("list", "--project-dir", str(self.game))
        self.assertEqual((rc, out, err), (0, "R-0001  draft      -            better lighting\n", ""))

    def test_the_builder_is_refused_before_the_part_is_looked_at(self):
        before = self.snapshot()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "builder"}), \
                mock.patch.object(map_schema, "known_part_ids", side_effect=AssertionError("the map was read")):
            rc, out, err = self.cli("new", "--project-dir", str(self.game), "--ask", "x", "--part", "controls")
        self.assertEqual((rc, out), (1, ""))
        self.assertTrue(err.startswith("BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit "
                                       "requests/ (request.py new)."), err)
        self.assertEqual(err.count("\n"), 1)
        self.assertEqual(self.snapshot(), before)

    def test_the_ask_is_checked_before_the_part(self):
        before, events = self.snapshot(), self.log()
        with mock.patch.object(map_schema, "known_part_ids", side_effect=AssertionError("the map was read")):
            rc, out, err = self.cli("new", "--project-dir", str(self.game), "--part", "controls", "--ask", " ")
        self.assertEqual((rc, out, err), (1, "", "STOP --ask must hold the person's words\n"))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)

    def test_refresh_facts_and_reject_keep_the_part(self):
        rid, out, err = self.new_with("controls")
        self.assertEqual(self.cli("refresh-facts", "--project-dir", str(self.game), rid)[0], 0)
        self.assertEqual(self.read(rid)["part"], "controls")
        self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid)[0], 0)
        req = self.read(rid)
        self.assertEqual((req["status"], req["part"]), ("rejected", "controls"))


class ApproveWithPartTests(LabelBase):
    def labelled(self, part="controls", **over):
        rid = self.call(request_tool.new_request, self.game, "better lighting", part)[0]
        self.fill(rid, **over)
        return rid

    def test_approval_keeps_the_part_and_says_so_in_the_event(self):
        rid = self.labelled()
        rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual((self.read(rid)["status"], self.read(rid)["part"]), ("approved", "controls"))
        (event,) = self.events_of("request.approved")
        self.assertEqual(event["data"]["part"], "controls")
        self.assertEqual(self.c25()[0], "pass")

    def test_approval_without_a_part_has_no_part_in_the_event(self):
        rid = self.approved()
        self.assertNotIn("part", self.read(rid))
        (event,) = self.events_of("request.approved")
        self.assertNotIn("part", event["data"])

    def test_a_part_that_is_not_on_the_map_cannot_be_approved(self):
        rid = self.new()
        self.fill(rid, part="no-such-part")  # written into the draft by hand
        last = self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved: " + NOT_ON_MAP)
        self.assertEqual(last["data"]["problems"], [NOT_ON_MAP])
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid),
                         (1, "PROBLEM R-0001: %s\n" % NOT_ON_MAP, ""))
        self.fill(rid, part="menus")
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid), (0, "R-0001: ready to approve\n", ""))
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)

    def test_a_null_part_is_approved_and_is_not_in_the_event(self):
        rid = self.new()
        self.fill(rid, part=None)  # "part": null in the file
        self.assertIn('"part": null', self.path(rid).read_text(encoding="utf-8"))
        with mock.patch.object(map_schema, "known_part_ids", side_effect=AssertionError("the map was read")):
            rc, out, err = self.call(request_tool.approve, self.game, rid)
        self.assertEqual((rc, err), (0, ""))
        (event,) = self.events_of("request.approved")
        self.assertNotIn("part", event["data"])

    def test_check_names_a_part_that_is_not_a_part_id(self):
        rid = self.new()
        self.fill(rid, part="Core Loop")
        self.assertEqual(self.cli("check", "--project-dir", str(self.game), rid),
                         (1, "PROBLEM R-0001: %s\n" % FORM, ""))

    def test_c25_does_not_report_an_approved_request_whose_part_is_not_on_the_map(self):
        rid = self.approved()
        self.put(rid, dict(self.read(rid), part="no-such-part"))  # written by hand after approval
        topics, problems = request_schema.contract_problems(self.game)
        self.assertEqual([p for p in problems if "part" in p], [])
        self.assertEqual(problems, [])  # the label is C28's to report, not C25's
        self.assertEqual(self.c25()[0], "pass")

    def test_what_is_not_a_part_id_cannot_be_approved(self):
        rid = self.new()
        for bad in ("", "Core Loop", 5, ["controls"]):
            self.fill(rid, part=bad)
            last = self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved: " + FORM)
            self.assertEqual(last["data"]["problems"], [FORM])

    def test_a_labelled_request_cannot_be_approved_when_the_map_cannot_be_read(self):
        rid = self.labelled()
        other = self.new("more juice")
        self.fill(other)
        self.map_is(None)
        self.assert_blocked(request_tool.approve, rid, "R-0001 cannot be approved: " + NO_MAP)
        self.assertEqual(self.call(request_tool.approve, self.game, other)[0], 0)  # no label, so no map needed

    def test_a_draft_with_a_bad_label_is_counted_as_not_ready(self):
        rid = self.new()
        self.fill(rid, part="no-such-part")
        rc, out, err = self.cli("check", "--project-dir", str(self.game))
        self.assertEqual((rc, err), (0, ""))  # C25 has nothing to say: the label is C28's to report
        self.assertEqual(out, "DRAFT R-0001: not ready to approve (1 thing missing); run check R-0001 for details\n"
                              "requests ok\n")

    def test_a_request_that_supersedes_another_states_its_own_part(self):
        first = self.labelled()
        self.assertEqual(self.call(request_tool.approve, self.game, first)[0], 0)
        second = self.new("even better lighting")
        self.fill(second, supersedes=first)
        self.assertEqual(self.call(request_tool.approve, self.game, second)[0], 0)
        self.assertNotIn("part", self.read(second))  # nothing is carried over from the request it replaces
        self.assertEqual(self.read(first)["part"], "controls")


class RealMapTests(ToolBase):
    """The same calls against the studio's own catalog/game-map.json."""

    def test_every_part_of_the_real_map_can_label_a_request(self):
        ids = map_schema.known_part_ids()
        self.assertTrue(ids, "catalog/game-map.json is missing or not valid")
        for part in ids:
            self.assertIsNone(map_schema.label_problem(part), part)
        rid, out, err = self.call(request_tool.new_request, self.game, "better lighting", ids[0])
        self.assertEqual((rid, err), ("R-0001", ""))
        self.fill(rid)
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
        self.assertEqual(self.read(rid)["part"], ids[0])

    def test_label_problem_wording(self):
        self.assertEqual(map_schema.label_problem("no-such-part"), NOT_ON_MAP)
        self.assertEqual(map_schema.label_problem("Core Loop"), "'Core Loop' is not a part id; a part id looks like core-loop")
        self.assertEqual(map_schema.label_problem(None), "None is not a part id; a part id looks like core-loop")
        self.assertEqual(map_schema.label_problem("controls", catalog_root=self.tmp / "no-catalog"), NO_MAP)

    def test_a_very_long_label_is_cut_short_in_the_problem(self):
        cut = "%r (300 characters)" % ("a" * 60 + "...")
        self.assertEqual(map_schema.label_problem("a" * 300), "part %s is not on the game map (catalog/game-map.json)" % cut)
        self.assertEqual(map_schema.label_problem("A" * 300),
                         "%r (300 characters) is not a part id; a part id looks like core-loop" % ("A" * 60 + "...",))
        self.assertEqual(map_schema.label_problem("a" * 300, catalog_root=self.tmp / "no-catalog"),
                         "part %s cannot be checked: catalog/game-map.json is missing or not valid" % cut)


def header(text):
    """The lines of a ticket above its closing ---: the opening --- and one line per key."""
    return text.split("\n---\n")[0].splitlines()


PLAIN_KEYS = ["id", "title", "stage", "spec_ref", "request_ref", "kind"]
NOT_AN_ID = "The ticket was not created: %r is not a part id; a part id looks like core-loop."


class TicketPartTests(Base):
    """tools/ticket.py: the `part:` line is written only when there is a part."""

    def text(self, tid):
        return (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")

    def meta(self, tid):
        return ticket.split_front_matter(self.text(tid))[0]

    def created(self):
        return [e for e in self.log() if e["type"] == "ticket.created"]

    def both_templates(self):
        """Run the loop body with the studio's template, then with the one built into the tool."""
        yield "studio"
        shutil.rmtree(self.root / "templates" / "docs")
        yield "built-in"

    def test_a_ticket_without_a_part_has_no_part_line(self):
        for which in self.both_templates():
            tid = ticket.new_ticket(self.game, "plain")
            self.assertEqual(list(self.meta(tid)), PLAIN_KEYS, which)
            self.assertEqual(len(header(self.text(tid))), 7, which)
            self.assertNotIn("part:", self.text(tid), which)
            self.assertNotIn("{", self.text(tid), which)
            self.assertNotIn("part", self.created()[-1]["data"], which)

    def test_a_part_is_the_last_line_of_the_front_matter(self):
        for which in self.both_templates():
            tid = ticket.new_ticket(self.game, "Move the paddle", part="controls")
            self.assertEqual(list(self.meta(tid)), PLAIN_KEYS + ["part"], which)
            self.assertEqual(header(self.text(tid))[-1], "part: controls", which)
            self.assertEqual(self.created()[-1]["data"],
                             {"title": "Move the paddle", "spec_ref": "", "request_ref": "", "kind": "code",
                              "part": "controls"}, which)
            tid = ticket.new_ticket(self.game, "Apply", kind="tuning", experiment_ref="E-0001", part="controls")
            self.assertEqual(list(self.meta(tid)),
                             ["id", "title", "stage", "spec_ref", "request_ref", "experiment_ref", "kind", "part"], which)

    def test_both_templates_have_the_line_after_kind(self):
        studio = (REPO / "templates" / "docs" / "ticket.md").read_text(encoding="utf-8")
        self.assertIn("\nkind: {{kind}}\npart: {{part}}\n---\n", studio)
        self.assertIn("\nkind: {kind}\npart: {part}\n---\n", ticket.BUILTIN_TEMPLATE)

    def test_an_older_template_without_the_line_still_gets_it(self):
        tpl = self.root / "templates" / "docs" / "ticket.md"
        tpl.write_text("---\nid: {{id}}\nstage: {{stage}}\n---\n\n# {{title}}\n", encoding="utf-8")
        tid = ticket.new_ticket(self.game, "Move", part="controls")
        self.assertEqual(self.text(tid), "---\nid: T-0001\nstage: backlog\npart: controls\n---\n\n# Move\n")
        tid = ticket.new_ticket(self.game, "Move")  # and nothing is added when there is no part
        self.assertEqual(self.text(tid), "---\nid: T-0002\nstage: backlog\n---\n\n# Move\n")
        tpl.write_text("# {{id}}: {{title}}\n", encoding="utf-8")  # no front matter at all
        tid = ticket.new_ticket(self.game, "Move", part="controls")
        self.assertEqual(list(self.meta(tid)), PLAIN_KEYS + ["part"])
        self.assertEqual(self.meta(tid)["part"], "controls")
        tid = ticket.new_ticket(self.game, "Apply", experiment_ref="E-0001", part="menus")
        self.assertEqual((self.meta(tid)["experiment_ref"], self.meta(tid)["part"]), ("E-0001", "menus"))

    def test_what_is_not_a_part_id_is_refused_before_a_ticket_is_written(self):
        for bad in ("Core Loop", "core_loop", "controls\nstage: done", 5, None, ["controls"]):
            with self.assertRaises(SystemExit) as stop:
                ticket.new_ticket(self.game, "t", part=bad)
            self.assertEqual(str(stop.exception), NOT_AN_ID % (bad,))
        self.assertEqual(list((self.game / "tickets").glob("T-*.md")), [])
        self.assertEqual(self.log(), [])
        tid = ticket.new_ticket(self.game, "t", part=" controls,one-round ")  # spaces round an id are no part of it
        self.assertEqual(self.meta(tid)["part"], "controls, one-round")

    def test_a_title_cannot_remove_or_fake_the_line(self):
        tid = ticket.new_ticket(self.game, "part: {{part}}", "x\npart: menus")
        meta = self.meta(tid)
        self.assertEqual((meta["title"], meta["spec_ref"]), ("part: {{part}}", "x part: menus"))
        self.assertNotIn("part", meta)
        self.assertEqual(len(header(self.text(tid))), 7)
        tid = ticket.new_ticket(self.game, "{{part}} or {part}", part="controls")
        meta = self.meta(tid)
        self.assertEqual((meta["title"], meta["part"]), ("{{part}} or {part}", "controls"))

    def test_moving_a_ticket_keeps_its_part(self):
        tid = ticket.new_ticket(self.game, "Move", part="controls")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.move_ticket(self.game, tid, "blocked"), 0)
        self.assertEqual((self.meta(tid)["stage"], self.meta(tid)["part"]), ("blocked", "controls"))
        self.assertEqual(header(self.text(tid))[-1], "part: controls")

    def test_new_ticket_itself_does_not_read_the_map(self):
        # The command line checks that the part is on the map; a caller inside the tools has
        # already done so (approval) or must not be stopped by it (an experiment's decision).
        with mock.patch.object(map_schema, "known_part_ids", side_effect=AssertionError("the map was read")):
            tid = ticket.new_ticket(self.game, "t", part="no-such-part")
        self.assertEqual(self.meta(tid)["part"], "no-such-part")

    def test_the_list_line_of_a_labelled_ticket_is_unchanged(self):
        ticket.new_ticket(self.game, "Move the paddle", part="controls")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ticket.list_tickets(self.game)
        self.assertEqual(out.getvalue(), "T-0001  backlog   Move the paddle\n")


class TicketCommandLineTests(LabelBase):
    def new(self, *argv):
        return self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "Move the paddle"] + list(argv))

    def test_the_command_line_takes_the_part(self):
        self.assertEqual(self.new("--part", "controls"), (0, "T-0001\n", ""))
        self.assertEqual(self.meta("T-0001")["part"], "controls")
        self.assertEqual(self.new(), (0, "T-0002\n", ""))
        self.assertNotIn("part", self.meta("T-0002"))

    def refused(self, part, message):
        before, events = self.snapshot(), self.log()
        with self.assertRaises(SystemExit) as stop:
            self.new("--part", part)
        self.assertEqual(str(stop.exception), "The ticket was not created: %s." % message)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)

    def test_a_part_that_is_not_on_the_map_is_refused(self):
        self.refused("no-such-part", NOT_ON_MAP)
        self.refused("Core Loop", "'Core Loop' is not a part id; a part id looks like core-loop")

    def test_a_part_is_refused_when_the_map_cannot_be_read(self):
        self.map_is(None)
        self.refused("controls", NO_MAP)
        self.assertEqual(self.new(), (0, "T-0001\n", ""))  # a ticket with no label needs no map

    def test_the_command_line_still_does_not_offer_the_tuning_kind(self):
        before = self.snapshot()
        with self.assertRaises(SystemExit) as stop:
            self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "t", "--kind", "tuning",
                                    "--part", "controls"])
        self.assertEqual(stop.exception.code, 2)
        self.assertEqual(self.snapshot(), before)


class TicketsInheritThePartTests(LabelBase):
    def labelled(self, part="controls"):
        rid = self.call(request_tool.new_request, self.game, "better lighting", part)[0]
        self.fill(rid)
        self.assertEqual(self.call(request_tool.approve, self.game, rid)[0], 0)
        return rid

    def parts(self):
        return {name[:-3]: self.meta(name[:-3]).get("part") for name in self.ticket_files()}

    def test_approval_gives_every_ticket_the_requests_part(self):
        rid = self.labelled()
        self.assertEqual(self.parts(), {"T-0001": "controls", "T-0002": "controls"})
        for tid in ("T-0001", "T-0002"):
            self.assertEqual(list(self.meta(tid)), PLAIN_KEYS + ["part"])
            self.assertNotIn("{", self.ticket_text(tid))
        self.assertEqual([(e["ticket"], e["data"]["request_ref"], e["data"]["part"])
                          for e in self.events_of("ticket.created")],
                         [("T-0001", rid, "controls"), ("T-0002", rid, "controls")])
        self.assertEqual(self.c25()[0], "pass")

    def test_tickets_of_a_request_without_a_part_have_no_part_line(self):
        self.approved()
        self.assertEqual(self.parts(), {"T-0001": None, "T-0002": None})
        for tid in ("T-0001", "T-0002"):
            self.assertEqual(len(header(self.ticket_text(tid))), 7)
            self.assertNotIn("{", self.ticket_text(tid))
        self.assertEqual([e for e in self.events_of("ticket.created") if "part" in e["data"]], [])

    def test_a_repair_gives_the_new_ticket_the_part_and_leaves_the_others_alone(self):
        rid = self.labelled()
        self.ticket_path("T-0001").unlink()
        kept = self.ticket_path("T-0002").read_bytes()
        self.assertEqual(self.call(request_tool.make_tickets, self.game, rid)[0], 0)
        self.assertEqual(self.parts(), {"T-0002": "controls", "T-0003": "controls"})
        self.assertEqual(self.ticket_path("T-0002").read_bytes(), kept)

    def test_a_ticket_made_by_hand_from_a_request_carries_its_part(self):
        rid = self.labelled()
        tid = ticket.new_ticket(self.game, "Split off", request_ref=rid)
        self.assertEqual(self.meta(tid)["part"], "controls")
        tid = ticket.new_ticket(self.game, "Split again", request_ref=rid, part="controls")  # saying it is fine
        self.assertEqual(self.meta(tid)["part"], "controls")
        rc, out, err = self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "And again",
                                               "--request-ref", rid])
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.meta(out.strip())["part"], "controls")

    def test_a_ticket_cannot_carry_a_different_part_from_its_request(self):
        rid = self.labelled()
        plain = self.approved("more juice")
        before, events = self.snapshot(), self.log()
        for ref, why in ((rid, "R-0001 is labelled part controls"), (plain, "R-0002 has no part")):
            with self.assertRaises(SystemExit) as stop:
                ticket.new_ticket(self.game, "Split off", request_ref=ref, part="menus")
            self.assertEqual(str(stop.exception),
                             "The ticket was not created: %s, and a ticket made from a request carries that "
                             "request's part. Leave --part out." % why)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.log(), events)

    def test_a_request_whose_part_was_spoilt_by_hand_gives_no_ticket(self):
        rid = self.labelled()
        self.put(rid, dict(self.read(rid), part="Core Loop"))
        before = self.snapshot()
        with self.assertRaises(SystemExit) as stop:
            ticket.new_ticket(self.game, "Split off", request_ref=rid)
        self.assertEqual(str(stop.exception), "The ticket was not created: the part of R-0001 is 'Core Loop', which "
                                              "is not a part id. Fix the request first.")
        self.assertEqual(self.snapshot(), before)

    def test_a_superseding_request_does_not_hand_on_the_old_part(self):
        first = self.labelled()
        second = self.new("even better lighting")
        self.fill(second, supersedes=first)
        self.assertEqual(self.call(request_tool.approve, self.game, second)[0], 0)
        self.assertEqual(self.parts(), {"T-0001": "controls", "T-0002": "controls", "T-0003": None, "T-0004": None})
        self.assertEqual(self.stages()["T-0001"], "blocked")  # blocked, and still labelled

    def test_the_repair_adopts_an_unlabelled_ticket_as_it_is(self):
        rid = self.labelled()
        path = self.ticket_path("T-0001")
        path.write_bytes(path.read_bytes().replace(b"part: controls\n", b""))  # a hand-written ticket, no label
        self.assertNotIn("part", self.meta("T-0001"))
        self.put(rid, dict(self.read(rid), tickets=["T-0002"]))
        kept = path.read_bytes()
        rc, out, err = self.call(request_tool.make_tickets, self.game, rid)
        self.assertEqual((rc, out, err), (0, "R-0001: added T-0001 to its tickets list\n", ""))
        self.assertEqual(self.read(rid)["tickets"], ["T-0002", "T-0001"])
        self.assertEqual(path.read_bytes(), kept)
        self.assertEqual(self.parts(), {"T-0001": None, "T-0002": "controls"})

    def test_the_builder_is_refused_before_the_part_is_compared(self):
        rid = self.labelled()
        before = self.snapshot()
        for part in ("controls", "menus"):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": "builder"}), self.assertRaises(SystemExit) as stop:
                self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "t", "--part", part,
                                        "--request-ref", rid])
            self.assertTrue(str(stop.exception).startswith(
                "BLOCKED [C3] C3 spec change control (P1): role 'builder' makes no tickets (ticket.py new "
                "--request-ref R-0001)."), str(stop.exception))
            self.assertEqual(self.snapshot(), before)


class TuningTicketPartTests(ExperimentBase):
    """tools/experiment.py: the ticket that applies a winner carries the part of the experiment's request."""

    def request(self, **over):
        rdir = self.game / "requests"
        rdir.mkdir(exist_ok=True)
        req = dict({"id": "R-0001", "status": "approved", "ask": "rallies end too fast", "tickets": []}, **over)
        (rdir / "R-0001.json").write_text(json.dumps(req), encoding="utf-8")

    def decided_for(self, **over):
        self.request(**over)
        eid = self.ran(request_ref="R-0001")
        self.ok("shortlist", eid, "a", "b")
        return eid

    def meta(self, tid="T-0001"):
        return ticket.split_front_matter(self.ticket_text(tid))[0]

    def test_the_tuning_ticket_carries_the_part_of_the_experiments_request(self):
        eid = self.decided_for(part="controls")
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "it felt right"),
                         "E-0001: decided a\nE-0001: created T-0001\n")
        self.assertEqual(self.meta(), {"id": "T-0001", "title": "Apply E-0001 variant a", "stage": "backlog",
                                       "spec_ref": "", "request_ref": "", "experiment_ref": "E-0001",
                                       "kind": "tuning", "part": "controls"})
        (event,) = self.events_of("ticket.created")
        self.assertEqual((event["data"]["experiment_ref"], event["data"]["part"]), ("E-0001", "controls"))
        self.assertEqual(checks.check_c27(checks.Runner(self.game))[0], "pass")

    def test_the_request_may_be_in_any_status(self):
        eid = self.decided_for(part="menus", status="draft")
        self.ok("decide", eid, "a", "--reason", "it felt right")
        self.assertEqual(self.meta()["part"], "menus")

    def mark_done(self, part, stage="slice"):
        entries = {pid: {"needed": "later", "reason": "", "done": None} for pid in ("controls", "menus")}
        entries[part] = {"needed": "yes", "reason": "", "done": {"stage": stage, "seq": 1}}
        (self.game / "game-map.json").write_text(json.dumps({"map_version": 1, "parts": entries}), encoding="utf-8")

    def note(self):
        return ("note: T-0001 is labelled with the part controls, which is marked done for the slice stage. Check C28 "
                "fails while T-0001 is open. Tell the person, and ask whether to reopen the part: %s\n"
                % self.typed("reopen controls", "game_map.py").strip("`"))

    def test_decide_says_so_when_the_inherited_part_is_marked_done(self):
        eid = self.decided_for(part="controls")
        self.mark_done("controls")
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "it felt right"),
                         "E-0001: decided a\nE-0001: created T-0001\n" + self.note())
        self.assertEqual(self.meta()["part"], "controls")  # the decision stands; the note only says it
        self.assertEqual(self.read(eid)["status"], "decided")

    def test_decide_adds_nothing_when_the_part_is_not_done_or_the_map_cannot_be_read(self):
        for n, spoil in enumerate((None, "menus", "{broken", "[]", '{"map_version": 1, "parts": {"controls": 5}}'), 1):
            with self.subTest(spoil=spoil):
                eid, tid = "E-%04d" % n, "T-%04d" % n
                self.request(part="controls")
                self.assertEqual(self.ok("new", "--ask", "q%d" % n, "--request-ref", "R-0001").split("\n")[0], eid)
                self.edit(eid, variants=[dict(v) for v in VARIANTS], measures=[dict(m) for m in MEASURES],
                          fixed={"seeds": [1, 2], "ticks": 600})
                self.ok("approve", eid)
                self.ok("run", eid)
                self.ok("shortlist", eid, "a", "b")
                if spoil == "menus":
                    self.mark_done("menus")
                elif spoil is not None:
                    (self.game / "game-map.json").write_text(spoil, encoding="utf-8")
                self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"),
                                 "%s: decided a\n%s: created %s\n" % (eid, eid, tid))

    def test_a_leftover_ticket_labelled_with_a_done_part_gets_the_note_too(self):
        eid = self.decided_for(part="controls")
        kwargs = experiment._apply_ticket(eid, self.read(eid), "a")
        kwargs["part"] = "controls"
        self.assertEqual(ticket.new_ticket(self.game, **kwargs), "T-0001")
        self.mark_done("controls")
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"),
                         "E-0001: decided a\nE-0001: uses T-0001, which was already there\n" + self.note())

    def test_no_part_on_the_request_means_no_part_line(self):
        eid = self.decided_for()
        self.ok("decide", eid, "a", "--reason", "it felt right")
        self.assertNotIn("part", self.meta())
        self.assertNotIn("part", self.events_of("ticket.created")[0]["data"])

    def test_a_request_that_cannot_be_used_never_stops_the_decision(self):
        for n, spoil in enumerate(("{broken", "[]", json.dumps({"id": "R-0001", "part": "Core Loop"}),
                                   json.dumps({"id": "R-0001", "part": 5})), 1):
            with self.subTest(spoil=spoil):
                eid = "E-%04d" % n
                self.request()
                self.assertEqual(self.ok("new", "--ask", "q%d" % n, "--request-ref", "R-0001").split("\n")[0], eid)
                self.edit(eid, variants=[dict(v) for v in VARIANTS], measures=[dict(m) for m in MEASURES],
                          fixed={"seeds": [1, 2], "ticks": 600})
                self.ok("approve", eid)
                self.ok("run", eid)
                self.ok("shortlist", eid, "a", "b")
                (self.game / "requests" / "R-0001.json").write_text(spoil, encoding="utf-8")
                self.ok("decide", eid, "a", "--reason", "it felt right")
                self.assertNotIn("part", self.meta("T-%04d" % n))

    def test_apply_gives_a_ticket_it_creates_again_the_part(self):
        eid = self.decided_for(part="controls")
        self.ok("decide", eid, "a", "--reason", "it felt right")
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "building")[0], 0)
        (self.game / "tickets" / "T-0001.md").unlink()
        rc, out, err = self.cli("apply", eid)
        self.assertEqual((rc, out), (1, "E-0001: created T-0002 again (T-0001 was missing)\n"))  # no number comes twice
        self.assertEqual([self.meta("T-0002")[key] for key in ("stage", "part")], ["backlog", "controls"])
        self.assertEqual(self.events_of("ticket.created")[-1]["data"]["part"], "controls")

    def test_a_leftover_ticket_is_used_with_the_label_it_has(self):
        for n, (theirs, kept) in enumerate(((None, None), ("menus", "menus")), 1):
            with self.subTest(leftover=theirs):
                eid, tid = "E-%04d" % n, "T-%04d" % n
                self.request(part="controls")
                self.assertEqual(self.ok("new", "--ask", "q%d" % n, "--request-ref", "R-0001").split("\n")[0], eid)
                self.edit(eid, variants=[dict(v) for v in VARIANTS], measures=[dict(m) for m in MEASURES],
                          fixed={"seeds": [1, 2], "ticks": 600})
                self.ok("approve", eid)
                self.ok("run", eid)
                self.ok("shortlist", eid, "a", "b")
                kwargs = experiment._apply_ticket(eid, self.read(eid), "a")
                if theirs:
                    kwargs["part"] = theirs
                self.assertEqual(ticket.new_ticket(self.game, **kwargs), tid)
                text = self.ticket_text(tid)
                self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"),
                                 "%s: decided a\n%s: uses %s, which was already there\n" % (eid, eid, tid))
                self.assertEqual(self.ticket_text(tid), text)
                self.assertEqual(self.meta(tid).get("part"), kept)


if __name__ == "__main__":
    unittest.main()
