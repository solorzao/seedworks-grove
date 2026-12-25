"""Tests for check C25 (request contract) in tools/checks.py, and for the rule that
tickets and requests must point at each other (tools/request_schema.validate_game).

Controls: C25. Nothing here needs Godot. Only DefaultRunTests needs dotnet.
Every test works on a temp game directory and a temp STUDIO_ROOT / STUDIO_EVENTS, so
neither the template nor the real event log is touched.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "tools" / "checks.py"
TEMPLATE = ROOT / "templates" / "godot-game"

sys.path.insert(0, str(ROOT / "tools"))
import catalog_schema  # noqa: E402
import checks  # noqa: E402
import request_schema  # noqa: E402

FACTS = {"engine": "godot", "editor_version": "4.8.0", "renderer": "forward_plus", "has_scene_objects": False}
DRAFT = {"id": "R-0002", "status": "draft", "ask": "nicer camera"}
REPAIR = "; run `request.py tickets R-0001` to put its list right"

# C25, C27 and C28 run by default once everything they judge is in the studio. The tests of the default run wait for
# those files, and never for the default itself: that is what they hold.
AWAITED = [rel for rel in ("catalog/game-map.json", "tools/experiment.py") if not (ROOT / rel).is_file()]
once_all_is_here = unittest.skipIf(AWAITED, "not here yet: " + ", ".join(AWAITED))


def good_request(**over):
    """An approved request that fits the real catalog (same record as tests/test_e_requests.py)."""
    req = {
        "id": "R-0001", "status": "approved", "ask": "better lighting",
        "goal": "The play area is easy to read and has some depth.",
        "topic": "lighting",
        "engine": {"name": "godot", "editor_version": "4.8.0"},
        "facts": dict(FACTS),
        "answers": [{"question": "During play, do any lights move?", "answer": "No"}],
        "choice": {"technique": "realtime-lights", "engine_name": "OmniLight3D with ShadowEnabled",
                   "reason": "The level is created by code, so there is nothing to bake.", "cost": "medium"},
        "ruled_out": [{"technique": "baked-gi", "reason": "Nothing is in the scene file to bake."}],
        "done_when": [
            {"outcome": "The play area has visible depth.", "check": "human", "evidence": "Playtest note with screenshots."},
            {"outcome": "At most two realtime lights exist.", "check": "godot-test", "evidence": "LightBudgetTests.AtMostTwoRealtimeLights"},
        ],
        "tickets": [],
    }
    req.update(over)
    return req


def with_yes(req):
    """The record as `request.py approve` leaves it: an approved one also says what the person said yes to."""
    if req.get("status") != "approved" or "approved_content" in req:
        return req
    return dict(req, approved_content=request_schema.content_digest(req))


OUTCOMES = [o["outcome"] for o in good_request()["done_when"]]


class GameDirCase(unittest.TestCase):
    """A bare temp game directory with helpers to write requests and tickets."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        (self.game / "requests").mkdir(parents=True)
        (self.game / "tickets").mkdir()

    def put(self, req):
        (self.game / "requests" / (req["id"] + ".json")).write_text(json.dumps(with_yes(req)), encoding="utf-8")

    def ticket(self, tid, *request_refs, accept=None, stage="backlog"):
        """Write a ticket. By default it carries every outcome of good_request()."""
        refs = "".join("request_ref: %s\n" % ref for ref in request_refs) or "request_ref: \n"
        lines = ["- [ ] %s" % o for o in OUTCOMES] if accept is None else accept
        (self.game / "tickets" / (tid + ".md")).write_text(
            "---\nid: %s\ntitle: t\nstage: %s\nspec_ref: \n%s---\n\n# %s\n\n## Acceptance criteria\n%s\n"
            "## Out of scope\n- x\n" % (tid, stage, refs, tid, "".join(line + "\n" for line in lines)), encoding="utf-8")


class TicketRequestLinkTests(GameDirCase):
    """A ticket's request_ref and a request's tickets list must agree in both directions."""

    def problems(self):
        return request_schema.validate_game(self.game)

    def test_links_that_agree_are_valid(self):
        self.put(good_request(tickets=["T-0001", "T-0002"]))
        self.ticket("T-0001", "R-0001")
        self.ticket("T-0002", "R-0001")
        self.ticket("T-0003")
        self.assertEqual(self.problems(), [])

    def test_ticket_points_at_a_request_that_does_not_list_it(self):
        self.put(good_request(tickets=[]))
        self.ticket("T-0001", "R-0001")
        # two faults since finding H: the approved request has no tickets, and a ticket claims it
        self.assertEqual(self.problems(),
                         ["R-0001: is approved but lists no tickets; run `request.py tickets R-0001` to create them",
                          "T-0001: request_ref R-0001, but R-0001 does not list T-0001 in 'tickets'; run `request.py tickets R-0001` to add it"])
        self.put(good_request(tickets=["T-0002"]))
        self.ticket("T-0002", "R-0001")
        self.assertEqual(self.problems(),
                         ["T-0001: request_ref R-0001, but R-0001 does not list T-0001 in 'tickets'; run `request.py tickets R-0001` to add it"])

    def test_ticket_points_at_a_request_with_no_tickets_list_at_all(self):
        # Since finding A only an approved request is held to its tickets, so a superseded one is not.
        self.put(dict(DRAFT, status="superseded"))
        self.ticket("T-0001", "R-0002", stage="done")
        self.assertEqual(self.problems(), [])
        # An approved request with no list at all is one fault, reported as the record's own.
        req = good_request()
        del req["tickets"]
        self.put(req)
        self.ticket("T-0001", "R-0001")
        self.assertEqual(self.problems(), ["R-0001.json: 'tickets' must be a list of ticket ids like T-0001"])

    def test_request_lists_a_ticket_that_has_no_request_ref(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001")
        said = "R-0001: lists ticket T-0001, but T-0001 has no request_ref" + REPAIR
        self.assertEqual(self.problems(), [said])
        (self.game / "tickets" / "T-0001.md").write_text("# no front matter\nrequest_ref: R-0001\n", encoding="utf-8")
        self.assertEqual(self.problems(), [said])

    def test_request_lists_a_ticket_that_belongs_to_another_request(self):
        self.put(good_request(tickets=["T-0001"]))
        self.put(good_request(id="R-0002", status="superseded", tickets=["T-0001"]))
        self.ticket("T-0001", "R-0002", stage="done")
        self.assertEqual(self.problems(), ["R-0001: lists ticket T-0001, but T-0001 has request_ref R-0002" + REPAIR])

    def test_one_wrong_link_is_reported_once(self):
        # T-0001 names R-0002, R-0001 lists T-0001, R-0002 does not list it: one fault, one message.
        # R-0002 is approved (with a ticket of its own), so it is held to the rule too.
        self.put(good_request(tickets=["T-0001"]))
        self.put(good_request(id="R-0002", tickets=["T-0002"]))
        self.ticket("T-0002", "R-0002")
        self.ticket("T-0001", "R-0002")
        self.assertEqual(self.problems(), ["R-0001: lists ticket T-0001, but T-0001 has request_ref R-0002" + REPAIR])

    def test_a_ticket_with_two_refs_must_be_listed_by_both(self):
        self.put(good_request(tickets=["T-0001"]))
        self.put(good_request(id="R-0002", tickets=["T-0002"]))  # approved, so held to its tickets
        self.ticket("T-0002", "R-0002")
        self.ticket("T-0001", "R-0001", "R-0002")
        self.assertEqual(self.problems(),
                         ["T-0001: request_ref R-0002, but R-0002 does not list T-0001 in 'tickets'; run `request.py tickets R-0002` to add it"])

    def test_a_ticket_with_two_refs_listed_by_a_third_request_reports_every_fault(self):
        self.put(good_request(tickets=["T-0001"]))
        self.put(good_request(id="R-0002", tickets=["T-0001"]))
        self.put(good_request(id="R-0003", tickets=["T-0003"]))  # approved, so held to its tickets
        self.ticket("T-0003", "R-0003")
        self.ticket("T-0001", "R-0002", "R-0003")
        self.assertEqual(self.problems(),
                         ["R-0001: lists ticket T-0001, but T-0001 has request_ref R-0002, R-0003" + REPAIR,
                          "T-0001: request_ref R-0003, but R-0003 does not list T-0001 in 'tickets'; run `request.py tickets R-0003` to add it"])

    def test_a_request_ref_already_reported_is_not_reported_again(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0005")
        self.assertEqual(self.problems(), ["T-0001: request_ref R-0005 does not exist; correct the request_ref line in tickets/T-0001.md or "
                         "delete that file"])
        self.ticket("T-0001", "none")
        self.assertEqual(self.problems(), ["T-0001: request_ref 'none' must look like R-0001"])

    def test_a_tickets_field_of_the_wrong_shape_is_reported_once(self):
        for bad in ("T-0001", 5, {"T-0001": 1}):
            self.put(dict(DRAFT, status="rejected", tickets=bad))
            self.ticket("T-0001", "R-0002", stage="done")
            self.assertEqual(self.problems(),
                             ["R-0002.json: 'tickets' must be a list of ticket ids like T-0001"], bad)
            self.put(good_request(id="R-0002", tickets=bad))  # approved: still one fault, one message
            self.assertEqual(self.problems(),
                             ["R-0002.json: 'tickets' must be a list of ticket ids like T-0001"], bad)

    def test_listed_tickets_that_are_not_text_are_reported_once_not_raised(self):
        self.ticket("T-0001")
        for bad in ([["T-0001"]], [{"a": 1}], [None, 5]):
            self.put(dict(DRAFT, tickets=bad))
            self.assertEqual(self.problems(),
                             ["R-0002.json: 'tickets' must be a list of ticket ids like T-0001"], bad)

    def test_a_listed_ticket_that_does_not_exist_is_reported_once(self):
        self.put(good_request(tickets=["T-0007"]))
        self.assertEqual(self.problems(), ["R-0001: ticket T-0007 does not exist" + REPAIR])

    def test_a_listed_ticket_that_cannot_be_read_is_reported_once(self):
        self.put(good_request(tickets=["T-0001"]))
        (self.game / "tickets" / "T-0001.md").mkdir()  # reading a folder raises OSError
        problems = self.problems()
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith("T-0001: cannot read: "), problems)

    def test_an_unreadable_ticket_is_reported_after_the_requests(self):
        self.put(good_request(tickets=["T-0007"]))
        (self.game / "tickets" / "T-0001.md").mkdir()
        problems = self.problems()
        self.assertEqual(len(problems), 2, problems)
        self.assertEqual(problems[0], "R-0001: ticket T-0007 does not exist" + REPAIR)
        self.assertTrue(problems[1].startswith("T-0001: cannot read: "), problems)

    def test_request_problems_come_before_ticket_problems(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001")
        self.ticket("T-0002", "R-0001")
        self.assertEqual(self.problems(),
                         ["R-0001: lists ticket T-0001, but T-0001 has no request_ref" + REPAIR,
                          "T-0002: request_ref R-0001, but R-0001 does not list T-0002 in 'tickets'; run `request.py tickets R-0001` to add it"])


class OnlyApprovedRequestsAreHeldToTheirTicketsTests(GameDirCase):
    """A: a superseded or rejected request keeps its tickets list as history. Only an approved
    request must still have every ticket it lists, pointing back at it."""

    def problems(self):
        return request_schema.validate_game(self.game)

    def test_a_missing_ticket_matters_only_for_an_approved_request(self):
        for status in ("superseded", "rejected", "draft"):
            self.put(good_request(status=status, tickets=["T-0007"]))
            self.assertEqual(self.problems(), [], status)
        self.put(good_request(tickets=["T-0007"]))
        self.assertEqual(self.problems(), ["R-0001: ticket T-0007 does not exist" + REPAIR])

    def test_a_ticket_that_points_elsewhere_matters_only_for_an_approved_request(self):
        self.put(dict(DRAFT, status="superseded", tickets=[]))
        for status in ("superseded", "rejected", "draft"):
            self.put(good_request(status=status, tickets=["T-0001", "T-0002"]))
            self.ticket("T-0001")
            self.ticket("T-0002", "R-0002", stage="done")
            self.assertEqual(self.problems(), [], status)
        self.put(good_request(tickets=["T-0001", "T-0002"]))
        self.assertEqual(self.problems(), ["R-0001: lists ticket T-0001, but T-0001 has no request_ref" + REPAIR,
                                           "R-0001: lists ticket T-0002, but T-0002 has request_ref R-0002" + REPAIR])

    def test_a_ticket_naming_a_request_that_is_not_approved_need_not_be_listed_by_it(self):
        for status in ("superseded", "rejected"):
            self.put(good_request(status=status, tickets=[]))
            self.ticket("T-0001", "R-0001", stage="done")
            self.assertEqual(self.problems(), [], status)
        self.put(good_request(tickets=["T-0002"]))
        self.ticket("T-0002", "R-0001")
        self.assertEqual(self.problems(), ["T-0001: request_ref R-0001, but R-0001 does not list T-0001 in 'tickets'; run `request.py tickets R-0001` to add it"])

    def test_a_ticket_must_still_name_a_request_that_exists_whatever_its_status(self):
        self.put(good_request(status="superseded", tickets=["T-0001"]))
        self.ticket("T-0001", "R-0009")
        self.assertEqual(self.problems(), ["T-0001: request_ref R-0009 does not exist; correct the request_ref line in tickets/T-0001.md or "
                         "delete that file"])

    def test_the_stuck_state_is_gone_once_the_request_is_superseded(self):
        self.put(good_request(status="superseded", tickets=["T-0001", "T-0003"]))
        self.put(good_request(id="R-0002", supersedes="R-0001", tickets=["T-0002"]))
        self.ticket("T-0001", "R-0001", stage="blocked")
        self.ticket("T-0002", "R-0002")
        self.assertEqual(self.problems(), [])
        self.assertEqual(checks.check_c25(checks.Runner(self.game))[0], "pass")

    def test_a_superseded_or_rejected_request_may_name_a_request_that_is_gone(self):
        for status in ("superseded", "rejected"):
            self.put(good_request(status=status, supersedes="R-0009"))
            self.assertEqual(self.problems(), [], status)
        self.put(dict(DRAFT, supersedes="R-0009"))
        self.assertEqual(self.problems(), ["R-0002: supersedes R-0009, which does not exist"])


class ApprovedRequestNeedsTicketsTests(GameDirCase):
    """H: an approval made by the tool always leaves at least one ticket, so an approved
    request that lists none was not approved by the tool, or lost them."""

    MESSAGE = "R-0001: is approved but lists no tickets; run `request.py tickets R-0001` to create them"

    def test_an_approved_request_with_no_tickets_is_a_problem(self):
        self.put(good_request(tickets=[]))
        self.assertEqual(request_schema.validate_game(self.game), [self.MESSAGE])
        status, detail = checks.check_c25(checks.Runner(self.game))
        self.assertEqual((status, detail), ("fail", self.MESSAGE))

    def test_it_is_reported_even_when_the_record_has_other_problems(self):
        self.put(good_request(tickets=[], goal=""))
        self.assertEqual(request_schema.validate_game(self.game),
                         ["R-0001.json: 'goal' must be a non-empty string", self.MESSAGE])

    def test_a_missing_tickets_field_is_reported_once_as_a_shape_problem(self):
        req = good_request()
        del req["tickets"]
        self.put(req)
        self.assertEqual(request_schema.validate_game(self.game),
                         ["R-0001.json: 'tickets' must be a list of ticket ids like T-0001"])

    def test_only_an_approved_request_needs_tickets(self):
        for status in ("draft", "rejected", "superseded"):
            self.put(good_request(status=status, tickets=[]))
            self.assertEqual(request_schema.validate_game(self.game), [], status)

    def test_one_ticket_is_enough(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001")
        self.assertEqual(request_schema.validate_game(self.game), [])


class OnlyTheYesCountsTests(GameDirCase):
    """Approved is what the person said yes to. `request.py approve` keeps the digest of it in the record, so a status
    written by hand, or a change after the yes, does not pass for an approval."""

    NOT_WRITTEN = ("R-0001: says that it is approved, but `request.py approve` did not write that: set its status back to "
                   "\"draft\" and let the person decide")
    CHANGED = ("%s: was changed after the person approved it: put it back as it was, or let the person approve a new request "
               "that supersedes it")

    def setUp(self):
        super().setUp()
        self.req = with_yes(good_request(tickets=["T-0001"]))
        self.put(self.req)
        self.ticket("T-0001", "R-0001")

    def problems(self):
        return request_schema.validate_game(self.game)

    def test_what_was_approved_is_in_order_whatever_it_is_labelled_and_however_it_is_laid_out(self):
        self.assertEqual(self.problems(), [])
        for changed in ({"part": "core-loop"}, {"note": "seen on Monday"}):
            self.put(dict(self.req, **changed))
            self.assertEqual(self.problems(), [], changed)
        (self.game / "requests" / "R-0001.json").write_text(json.dumps(self.req, indent=7, sort_keys=True), encoding="utf-8")
        self.assertEqual(self.problems(), [])

    def test_a_status_written_by_hand_is_no_approval(self):
        self.put(dict(self.req, approved_content=None))
        self.assertEqual(self.problems(), [self.NOT_WRITTEN])
        self.assertEqual(checks.check_c25(checks.Runner(self.game)), ("fail", self.NOT_WRITTEN))

    def test_nothing_of_what_was_approved_may_change(self):
        changes = {"ask": "more light", "goal": "Another goal.", "topic": "uncatalogued",
                   "engine": {"name": "godot", "editor_version": "4.9.0"}, "facts": dict(FACTS, renderer="mobile"),
                   "answers": self.req["answers"] * 2, "choice": dict(self.req["choice"], reason="Another reason."),
                   "ruled_out": [], "done_when": self.req["done_when"][1:], "supersedes": "R-0009"}
        self.assertEqual(sorted(list(changes) + ["id"]), sorted(request_schema.APPROVED_FIELDS))
        for field, value in changes.items():
            self.put(dict(self.req, **{field: value}))
            self.assertIn(self.CHANGED % "R-0001", self.problems(), field)
        self.put(self.req)
        self.put(dict(self.req, id="R-0002", tickets=["T-0002"]))  # a copy under another number
        self.ticket("T-0002", "R-0002")
        self.assertEqual(self.problems(), [self.CHANGED % "R-0002"])

    def test_nothing_else_is_said_about_a_request_nobody_approved(self):
        # Its list, its outcomes and its tickets are all wrong too. The repair they would name makes tickets, and
        # nobody has said yes to those.
        self.put(dict(self.req, approved_content="0" * 64, tickets=["T-0007"], supersedes="R-0009"))
        self.assertEqual(self.problems(), [self.CHANGED % "R-0001"])

    def test_a_draft_that_has_tickets_was_approved_once(self):
        self.put(dict(self.req, status="draft", tickets=[]))
        self.assertEqual(self.problems(), [
            "R-0001: is a draft, but tickets were made for it already (T-0001), so it was approved once and then written over; "
            "put requests/R-0001.json back as it was, or reject it, move its tickets to blocked and write a new request"])
        self.assertEqual(checks.check_c25(checks.Runner(self.game))[0], "fail")

    def test_nobody_works_for_a_request_that_is_over(self):
        for status in ("rejected", "superseded"):
            self.put(dict(self.req, status=status))
            for stage in ("backlog", "ready", "building", "review", "qa"):
                self.ticket("T-0001", "R-0001", stage=stage)
                self.assertEqual(self.problems(), ["R-0001: is %s, but still has open tickets (T-0001); move them to blocked "
                                                   "with tools/ticket.py" % status], stage)
            for stage in ("done", "blocked"):
                self.ticket("T-0001", "R-0001", stage=stage)
                self.assertEqual(self.problems(), [], (status, stage))

    def test_the_request_that_took_its_place_ends_the_work_for_it(self):
        self.put(dict(self.req, status="superseded"))
        self.put(good_request(id="R-0002", supersedes="R-0001", tickets=["T-0002"]))
        self.ticket("T-0002", "R-0002")
        self.assertEqual(self.problems(), ["R-0001: is superseded, but still has open tickets (T-0001); run `request.py tickets "
                                           "R-0002` to block them"])
        self.ticket("T-0001", "R-0001", "R-0002")  # split out for both: it is still wanted
        self.put(good_request(id="R-0002", supersedes="R-0001", tickets=["T-0002", "T-0001"]))
        self.assertEqual(self.problems(), [])


class DamagedRequestTests(GameDirCase):
    """A request file that is there and cannot be used is named once, with what puts it right. Its tickets, and the
    request that takes its place, are in order as soon as it can be read again: nothing may advise to delete them."""

    def setUp(self):
        super().setUp()
        self.put(good_request(status="superseded", tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001", stage="blocked")
        self.put(good_request(id="R-0002", supersedes="R-0001", tickets=["T-0002"]))
        self.ticket("T-0002", "R-0002")

    def problems(self):
        return request_schema.validate_game(self.game)

    def damage(self, rid, change):
        path = self.game / "requests" / (rid + ".json")
        path.write_text(change(json.dumps(json.loads(path.read_text(encoding="utf-8")), indent=2)), encoding="utf-8")

    def test_it_is_named_once_and_its_tickets_are_left_alone(self):
        self.assertEqual(self.problems(), [])
        for rid in ("R-0001", "R-0002"):
            whole = (self.game / "requests" / (rid + ".json")).read_text(encoding="utf-8")
            for change in (lambda text: text.replace('"cost": "medium"', '"cost": "medium",'), lambda text: text[:300],
                           lambda text: ""):
                self.damage(rid, change)
                (said,) = self.problems()
                self.assertRegex(said, r"^%s\.json: not valid JSON: .*; put that place right, or take the last good version "
                                       r"from git$" % rid)
                (self.game / "requests" / (rid + ".json")).write_text(whole, encoding="utf-8")

    def test_the_marks_of_git_are_called_by_their_name(self):
        self.damage("R-0002", lambda text: "<<<<<<< HEAD\n%s\n=======\n%s\n>>>>>>> ticket/pong-T-0001\n" % (text, text))
        self.assertEqual(self.problems(), ["R-0002.json: not valid JSON: git could not put two versions of it together and wrote "
                                           "both into it; keep one of them and take out the lines that begin with <<<<<<<, "
                                           "======= and >>>>>>>"])

    def test_a_file_that_cannot_be_opened(self):
        path = self.game / "requests" / "R-0001.json"
        path.unlink()
        path.mkdir()
        (said,) = self.problems()
        self.assertTrue(said.startswith("R-0001.json: cannot read: "), said)


class OutcomeCoverageTests(GameDirCase):
    """G: every done_when outcome of an approved request is still in the Acceptance criteria
    of one of its tickets."""

    DEPTH, LIGHTS = OUTCOMES

    def setUp(self):
        super().setUp()
        self.put(good_request(tickets=["T-0001", "T-0002"]))
        self.ticket("T-0001", "R-0001", accept=["- [ ] %s (godot-test: LightBudgetTests.X)" % self.LIGHTS])
        self.ticket("T-0002", "R-0001", accept=["- [ ] %s (human: Playtest note.)" % self.DEPTH])

    def problems(self):
        return request_schema.validate_game(self.game)

    def missing(self, outcome):
        return ("R-0001: outcome \"%s\" is not in the Acceptance criteria of any of its tickets; put it back, "
                "or run `request.py tickets R-0001` to make a ticket for it" % outcome)

    def test_tickets_that_carry_every_outcome_are_valid(self):
        self.assertEqual(self.problems(), [])

    def test_an_acceptance_line_replaced_is_reported_by_request_and_outcome(self):
        self.ticket("T-0001", "R-0001", accept=["- [ ] Anything goes."])
        self.assertEqual(self.problems(), [self.missing(self.LIGHTS)])
        status, detail = checks.check_c25(checks.Runner(self.game))
        self.assertEqual((status, detail), ("fail", self.missing(self.LIGHTS)))
        self.ticket("T-0002", "R-0001", accept=[])
        self.assertEqual(self.problems(), [self.missing(self.DEPTH), self.missing(self.LIGHTS)])

    def test_a_reworded_outcome_is_reported(self):
        for reworded in ("At most three realtime lights exist.", "at most two realtime lights exist.",
                         "At most two realtime lights exist", "At most two realtime lights"):
            self.ticket("T-0001", "R-0001", accept=["- [ ] " + reworded])
            self.assertEqual(self.problems(), [self.missing(self.LIGHTS)], reworded)

    def test_extra_criteria_and_other_layout_are_fine(self):
        self.ticket("T-0001", "R-0001", accept=["- [ ] Loads in under a second.",
                                                "- [x]   At most  two realtime\tlights exist.  ",
                                                "- [ ] Another one."])
        self.assertEqual(self.problems(), [])

    def test_the_outcome_is_compared_the_way_it_was_written_into_the_ticket(self):
        req = good_request(tickets=["T-0001", "T-0002"])
        req["done_when"][1]["outcome"] = "  At most two realtime   lights\texist.\t"
        self.put(req)
        self.assertEqual(self.problems(), [])
        self.ticket("T-0001", "R-0001", accept=["- [ ] nothing"])
        self.assertEqual(self.problems(), [self.missing(self.LIGHTS)])

    def test_the_outcome_must_be_under_acceptance_criteria(self):
        path = self.game / "tickets" / "T-0001.md"
        front = "---\nid: T-0001\ntitle: %s\nstage: backlog\nrequest_ref: R-0001\n---\n" % self.LIGHTS
        for body in ("\n# %s\n\n## Acceptance criteria\n- [ ] x\n\n## Out of scope\n- %s\n",
                     "\n# %s\n\n## Acceptance criteria\n<!-- - [ ] %s -->\n- [ ] x\n\n## Out of scope\n- y\n",
                     "\n# %s\n\n## Out of scope\n- y\n\n## Evidence\n%s\n",
                     "%s%s"):
            path.write_text(front + body % (self.LIGHTS, self.LIGHTS), encoding="utf-8")
            self.assertEqual(self.problems(), [self.missing(self.LIGHTS)], body)
        path.write_text(front + "\n## acceptance CRITERIA  \n- [ ] %s\n" % self.LIGHTS, encoding="utf-8")
        self.assertEqual(self.problems(), [])

    def test_a_line_that_only_contains_the_outcome_does_not_carry_it(self):
        for line in ("- [ ] %s Checked twice." % self.LIGHTS,
                     "- [ ] Not: %s" % self.LIGHTS,
                     "Dropped: ~~%s~~ is no longer wanted" % self.LIGHTS,
                     "- [ ] ~~%s~~" % self.LIGHTS,
                     "- [ ] %s (done)" % self.LIGHTS,
                     "- [ ] %s (godot-test: )" % self.LIGHTS,
                     "- [ ] %s (godot-test: X" % self.LIGHTS,
                     "- [ ] %s (godot-test: LightBudgetTests.X and more" % self.LIGHTS,
                     "- [ ] %s (godot-test:X)" % self.LIGHTS,
                     "- [ ] %s(godot-test: X)" % self.LIGHTS,
                     "- [ ] %s (human: X)" % self.LIGHTS,       # another kind of check is another promise
                     "- [ ] - [ ] %s" % self.LIGHTS,
                     "> - [ ] %s" % self.LIGHTS):
            self.ticket("T-0001", "R-0001", accept=[line])
            self.assertEqual(self.problems(), [self.missing(self.LIGHTS)], line)

    def test_an_outcome_broken_over_two_lines_is_not_carried(self):
        self.ticket("T-0001", "R-0001", accept=["- [ ] At most two realtime", "  lights exist."])
        self.assertEqual(self.problems(), [self.missing(self.LIGHTS)])

    def test_a_shorter_outcome_is_not_carried_by_the_line_of_a_longer_one(self):
        done = [{"outcome": "The lamp lights", "check": "sim-test", "evidence": "e"},
                {"outcome": "The lamp lights the room at night", "check": "godot-test", "evidence": "e"},
                {"outcome": "e", "check": "human", "evidence": "x"}]
        self.put(good_request(tickets=["T-0001"], done_when=done))
        self.ticket("T-0001", "R-0001", accept=["- [ ] The lamp lights the room at night (godot-test: e)"])
        os.remove(self.game / "tickets" / "T-0002.md")
        self.assertEqual(self.problems(), [self.missing("The lamp lights"), self.missing("e")])
        self.ticket("T-0001", "R-0001", accept=["- [ ] The lamp lights the room at night (godot-test: e)",
                                                "- [ ] The lamp lights (sim-test: e)", "- [ ] e (human: x)"])
        self.assertEqual(self.problems(), [])

    def test_every_list_marker_and_the_suffix_the_tool_writes_are_allowed(self):
        for line in ("- [ ] %s", "- [x] %s", "- [X] %s", "- %s", "* %s", "1. %s", "12. %s", "%s", "   -   [x]   %s  ",
                     "- [ ] %s (godot-test: LightBudgetTests.AtMostTwoRealtimeLights)",
                     "- [x] %s (godot-test: renamed (twice) since)",
                     "* %s   (godot-test:   spaced   out)  "):
            self.ticket("T-0001", "R-0001", accept=["- [ ] other", line % self.LIGHTS, "- [ ] more"])
            self.assertEqual(self.problems(), [], line)
        self.ticket("T-0001", "R-0001", accept=["- [ ]  At most  two realtime\tlights exist. "])
        self.assertEqual(self.problems(), [])

    def test_two_tickets_may_carry_the_same_outcome(self):
        self.put(good_request(tickets=["T-0001", "T-0002", "T-0009"]))
        shutil.copy(str(self.game / "tickets" / "T-0001.md"), str(self.game / "tickets" / "T-0009.md"))
        self.assertEqual(self.problems(), [])

    def test_an_approved_request_with_a_comment_in_an_outcome_is_a_record_problem(self):
        req = good_request(tickets=["T-0001", "T-0002"])
        req["done_when"][0]["outcome"] = "<!-- hidden -->"
        self.put(req)
        self.assertEqual(self.problems(), ["R-0001.json: done_when[0]: 'outcome' must not contain '<!--' or '-->'; "
                                           "say it without those characters"])

    def test_any_ticket_of_the_request_may_carry_the_outcome(self):
        self.ticket("T-0001", "R-0001", accept=["- [ ] split"])
        self.ticket("T-0002", "R-0001", accept=["- [ ] " + self.DEPTH, "- [ ] " + self.LIGHTS])
        self.assertEqual(self.problems(), [])

    def test_a_ticket_added_by_hand_carries_no_outcome_and_that_is_fine(self):
        self.put(good_request(tickets=["T-0001", "T-0002", "T-0003"]))
        self.ticket("T-0003", "R-0001", accept=[])
        self.assertEqual(self.problems(), [])
        (self.game / "tickets" / "T-0003.md").write_text(
            "---\nid: T-0003\ntitle: t\nstage: backlog\nspec_ref: \nrequest_ref: R-0001\nkind: code\n---\n",
            encoding="utf-8")
        self.assertEqual(self.problems(), [])

    def test_a_ticket_the_request_does_not_list_does_not_count(self):
        self.ticket("T-0001", "R-0001", accept=["- [ ] x"])
        self.ticket("T-0003", accept=["- [ ] " + self.LIGHTS])
        self.assertEqual(self.problems(), [self.missing(self.LIGHTS)])

    def test_only_an_approved_request_is_held_to_its_outcomes(self):
        self.ticket("T-0001", "R-0001", accept=["- [ ] Anything goes."], stage="done")
        self.ticket("T-0002", "R-0001", accept=["- [ ] Anything goes."], stage="blocked")
        for status in ("rejected", "superseded"):
            self.put(good_request(status=status, tickets=["T-0001", "T-0002"]))
            self.assertEqual(self.problems(), [], status)

    def test_one_fault_gives_one_message(self):
        # a missing ticket is reported as missing, not also as each outcome it carried
        os.remove(self.game / "tickets" / "T-0001.md")
        self.assertEqual(self.problems(), ["R-0001: ticket T-0001 does not exist" + REPAIR])
        self.ticket("T-0001", accept=["- [ ] x"])
        self.assertEqual(self.problems(), ["R-0001: lists ticket T-0001, but T-0001 has no request_ref" + REPAIR])
        os.remove(self.game / "tickets" / "T-0001.md")
        (self.game / "tickets" / "T-0001.md").mkdir()
        self.assertEqual(len(self.problems()), 1)
        # and a record with shape problems is not also checked for outcomes
        os.rmdir(self.game / "tickets" / "T-0001.md")
        self.ticket("T-0001", "R-0001", accept=["- [ ] x"])
        self.put(good_request(tickets=["T-0001", "T-0002"], goal=""))
        self.assertEqual(self.problems(), ["R-0001.json: 'goal' must be a non-empty string"])

    def test_outcomes_of_a_wrong_shape_are_reported_not_raised(self):
        for done in ([5], [{"outcome": 5, "check": "human", "evidence": "x"}], "x", None, [None]):
            self.put(good_request(tickets=["T-0001", "T-0002"], done_when=done))
            problems = self.problems()
            self.assertTrue(problems and all(p.startswith("R-0001.json: ") for p in problems), (done, problems))


class UncataloguedDetailTests(GameDirCase):
    """L: the passing detail says how many approved requests skipped the catalog rules."""

    def c25(self):
        return checks.check_c25(checks.Runner(self.game))

    def test_detail_counts_uncatalogued_requests(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001")
        status, detail = self.c25()
        self.assertEqual(status, "pass", detail)
        self.assertNotIn("uncatalogued", detail)
        self.put(good_request(id="R-0002", topic="uncatalogued", tickets=["T-0002"]))
        self.ticket("T-0002", "R-0002")
        status, detail = self.c25()
        self.assertEqual(status, "pass", detail)
        self.assertIn("; 2 requests valid (2 approved); 1 uncatalogued request not checked against the catalog; "
                      "2 tickets checked", detail)
        self.put(good_request(id="R-0003", topic="uncatalogued", tickets=["T-0003"]))
        self.ticket("T-0003", "R-0003")
        # a draft or a superseded request is not checked against the catalog whatever its topic
        self.put(dict(DRAFT, id="R-0004", topic="uncatalogued"))
        self.put(good_request(id="R-0005", status="superseded", topic="uncatalogued"))
        status, detail = self.c25()
        self.assertEqual(status, "pass", detail)
        self.assertIn("; 2 uncatalogued requests not checked against the catalog; 3 tickets checked", detail)


def one_topic_catalog(root, text=None):
    """Write a catalog with one topic file; text replaces the real lighting topic."""
    (root / "godot").mkdir(parents=True)
    source = (catalog_schema.CATALOG_ROOT / "godot" / "lighting.json").read_text(encoding="utf-8")
    (root / "godot" / "lighting.json").write_text(source if text is None else text, encoding="utf-8")
    return root


class C25CheckTests(GameDirCase):
    """check_c25 itself: what fails, and what the passing detail claims."""

    def c25(self, catalog_root=None):
        return checks.check_c25(checks.Runner(self.game), catalog_root)

    def real_topics(self):
        count, problems = catalog_schema.validate_all()
        self.assertEqual(problems, [])
        self.assertGreater(count, 1)
        return count

    def test_no_requests_folder_passes_and_says_no_requests(self):
        shutil.rmtree(self.game / "requests")
        shutil.rmtree(self.game / "tickets")
        status, detail = self.c25()
        self.assertEqual(status, "pass", detail)
        self.assertEqual(detail, "%d catalog topics valid; no requests; no tickets" % self.real_topics())

    def test_empty_requests_folder_says_no_requests(self):
        status, detail = self.c25()
        self.assertEqual(status, "pass", detail)
        self.assertIn("; no requests;", detail)
        self.assertNotRegex(detail, r"requests? valid")
        self.assertNotRegex(detail, r"\d+ request")

    def test_detail_counts_requests_and_their_statuses(self):
        self.put(good_request(tickets=["T-0001"]))  # an approved request always has a ticket (finding H)
        self.ticket("T-0001", "R-0001")
        status, detail = self.c25()
        self.assertEqual((status, detail), ("pass", "%d catalog topics valid; 1 request valid (1 approved); "
                                                    "1 ticket checked" % self.real_topics()))
        self.put(dict(DRAFT))
        self.put(dict(DRAFT, id="R-0003"))
        self.put(good_request(id="R-0004", status="rejected"))
        status, detail = self.c25()
        self.assertEqual(status, "pass", detail)
        self.assertIn("; 4 requests valid (2 draft, 1 approved, 1 rejected);", detail)
        self.assertNotIn("superseded", detail)
        self.assertNotIn("no requests", detail)

    def test_detail_counts_tickets(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001")
        self.assertTrue(self.c25()[1].endswith("; 1 ticket checked"), self.c25())
        self.ticket("T-0002")
        self.assertTrue(self.c25()[1].endswith("; 2 tickets checked"), self.c25())
        (self.game / "tickets" / "README.md").write_text("not a ticket\n", encoding="utf-8")
        self.assertTrue(self.c25()[1].endswith("; 2 tickets checked"), self.c25())

    def test_detail_counts_the_catalog_it_was_given(self):
        root = one_topic_catalog(self.tmp / "catalog")
        self.assertEqual(self.c25(root), ("pass", "1 catalog topic valid; no requests; no tickets"))

    def test_bad_request_fails_and_names_the_file_and_the_problem(self):
        self.put({"id": "R-0001", "status": "approved", "ask": "better lighting"})
        status, detail = self.c25()
        self.assertEqual(status, "fail")
        self.assertIn("R-0001.json: 'goal' must be a non-empty string", detail)
        self.assertNotIn("valid", detail)

    def test_request_that_is_not_json_fails(self):
        (self.game / "requests" / "R-0001.json").write_text("{nope", encoding="utf-8")
        status, detail = self.c25()
        self.assertEqual(status, "fail")
        self.assertIn("R-0001.json: not valid JSON", detail)

    def test_request_that_does_not_fit_the_catalog_fails(self):
        bad = good_request()
        bad["choice"]["technique"] = "baked-gi"
        self.put(bad)
        status, detail = self.c25()
        self.assertEqual(status, "fail")
        self.assertIn("R-0001: technique 'baked-gi' does not fit this project", detail)

    def test_ticket_pointing_at_nothing_fails_even_with_no_requests(self):
        self.ticket("T-0001", "R-0042")
        self.assertEqual(self.c25(), ("fail", "T-0001: request_ref R-0042 does not exist; correct the request_ref line in tickets/T-0001.md or "
                         "delete that file"))

    def test_one_way_link_fails(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001")
        self.assertEqual(self.c25(), ("fail", "R-0001: lists ticket T-0001, but T-0001 has no request_ref" + REPAIR))

    def test_invalid_catalog_fails_even_with_no_requests(self):
        root = one_topic_catalog(self.tmp / "catalog", "{nope")
        status, detail = self.c25(root)
        self.assertEqual(status, "fail")
        self.assertIn("catalog godot/lighting.json: not valid JSON", detail)
        root = one_topic_catalog(self.tmp / "catalog2", json.dumps({"topic": "lighting", "engine": "godot"}))
        status, detail = self.c25(root)
        self.assertEqual(status, "fail")
        self.assertIn("catalog godot/lighting.json: 'summary' must", detail)

    def test_catalog_with_no_topics_fails(self):
        (self.tmp / "empty").mkdir()
        for root in (self.tmp / "empty", self.tmp / "missing"):
            status, detail = self.c25(root)
            self.assertEqual(status, "fail", root)
            self.assertIn("no catalog topics found", detail)
            self.assertIn(str(root), detail)

    def test_the_catalog_it_was_given_is_the_one_requests_are_checked_against(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001")
        self.assertEqual(self.c25()[0], "pass")
        root = self.tmp / "catalog"
        (root / "godot").mkdir(parents=True)
        shutil.copy(catalog_schema.CATALOG_ROOT / "godot" / "camera.json", root / "godot" / "camera.json")
        status, detail = self.c25(root)
        self.assertEqual(status, "fail")
        self.assertIn("R-0001: topic 'lighting' is not in the godot catalog", detail)

    def test_catalog_and_request_problems_are_both_reported(self):
        root = one_topic_catalog(self.tmp / "catalog", "{nope")
        self.ticket("T-0001", "R-0042")
        status, detail = self.c25(root)
        self.assertEqual(status, "fail")
        self.assertIn("catalog godot/lighting.json", detail)
        self.assertIn("R-0042", detail)

    def test_long_problem_lists_are_cut_with_a_count(self):
        for n in range(1, 9):
            self.ticket("T-000%d" % n, "R-004%d" % n)
        status, detail = self.c25()
        self.assertEqual(status, "fail")
        self.assertEqual(detail.count(" | "), 5)
        self.assertIn("R-0046", detail)
        self.assertNotIn("R-0047", detail)
        self.assertTrue(detail.endswith(" (+2 more)"), detail)
        os.remove(self.game / "tickets" / "T-0008.md")
        os.remove(self.game / "tickets" / "T-0007.md")
        detail = self.c25()[1]
        self.assertEqual(detail.count(" | "), 5)
        self.assertNotIn("more)", detail)

    def test_never_skipped_without_dotnet(self):
        runner = checks.Runner(self.game)
        runner.dotnet = None
        self.assertEqual(checks.check_c25(runner)[0], "pass")
        self.ticket("T-0001", "R-0042")
        self.assertEqual(checks.check_c25(runner)[0], "fail")


class MainTests(unittest.TestCase):
    """main() with every check patched out: the control list, the table, the events."""

    IDS = tuple(checks.NAMES)  # every control, in the order of the default run

    def setUp(self):
        self.emitted = []
        self.ran = []
        patches = [mock.patch.object(checks, "make_emitter", lambda slug: lambda *a: self.emitted.append(a))]
        for cid in self.IDS:
            patches.append(mock.patch.object(checks, "check_" + cid.lower(), self.fake(cid)))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake(self, cid):
        def check(r, *args):
            self.ran.append((cid, args))
            return "pass", "ok"
        return check

    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checks.main([str(TEMPLATE), *args])
        return code, out.getvalue(), err.getvalue()

    @once_all_is_here
    def test_default_runs_every_check_in_order(self):
        code, out, _ = self.main()
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.ran], list(self.IDS))
        self.assertTrue(out.rstrip().endswith("RESULT: PASS"))

    def test_c25_alone_runs_only_c25(self):
        for value in ("C25", "c25", " c25 ,"):
            self.ran.clear()
            code, out, _ = self.main("--controls", value)
            self.assertEqual(code, 0, value)
            self.assertEqual(self.ran, [("C25", ())], value)
            self.assertRegex(out, r"C25\s+request contract\s+PASS\s+ok")

    def test_each_id_runs_its_own_check(self):
        for cid in self.IDS:
            self.ran.clear()
            self.assertEqual(self.main("--controls", cid)[0], 0)
            self.assertEqual([c for c, _ in self.ran], [cid])

    def test_table_columns_line_up(self):
        _, out, _ = self.main("--controls", ",".join(self.IDS))
        lines = out.splitlines()
        self.assertEqual(len(lines), len(self.IDS) + 2, out)
        at = lines[0].index("STATUS")
        for line, cid in zip(lines[1:-1], self.IDS):
            self.assertEqual(line[:at], cid.ljust(5) + checks.NAMES[cid].ljust(at - 6) + " ", line)
            self.assertTrue(line[at:].startswith("PASS "), line)
            self.assertEqual(line[lines[0].index("DETAIL"):], "ok", line)

    def test_c25_result_is_emitted(self):
        self.main("--controls", "C25")
        self.assertEqual([e[:3] for e in self.emitted], [("C25", "pass", "ok")])
        self.assertEqual(self.emitted[0][3]["game_dir"], str(TEMPLATE.resolve()))

    def test_failing_c25_fails_the_run(self):
        with mock.patch.object(checks, "check_c25", lambda r: ("fail", "R-0001.json: bad")):
            code, out, _ = self.main("--controls", ",".join(self.IDS))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C25\s+request contract\s+FAIL\s+R-0001.json: bad")
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C25)"))
        self.assertEqual([e[:2] for e in self.emitted if e[0] == "C25"], [("C25", "fail")])

    def test_c25_that_raises_is_a_fail(self):
        def boom(r):
            raise RuntimeError("kaput")
        with mock.patch.object(checks, "check_c25", boom):
            code, out, _ = self.main("--controls", "C25")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C25\s+request contract\s+FAIL\s+checker error: RuntimeError: kaput")

    def test_usage_errors_know_about_c25(self):
        code, out, err = self.main("--controls", ",")
        self.assertEqual(code, 2)
        self.assertIn("C7, C8, C9, C25", err)
        code, out, err = self.main("--controls", "C25,C26")
        self.assertEqual(code, 2)
        self.assertIn("C26", err)
        self.assertNotIn("C25", err)
        self.assertNotIn("RESULT", out)
        self.assertEqual(self.ran, [])

    def test_godot_with_only_c25_is_a_usage_error(self):
        code, out, err = self.main("--controls", "C25", "--godot")
        self.assertEqual(code, 2)
        self.assertNotIn("RESULT", out)
        self.assertEqual(self.ran, [])

    def help(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            checks.main(["--help"])
        return " ".join(out.getvalue().split())

    @once_all_is_here
    def test_help_and_docstring_say_that_c25_runs_by_default(self):
        self.assertIn("default C7,C8,C9,C25", self.help())
        self.assertIn("[--controls %s]" % ",".join(checks.NAMES), checks.__doc__)

    def test_help_and_docstring_name_every_control(self):
        self.assertIn("C7, C8, C9, C25", self.help())
        doc = checks.__doc__
        self.assertIn("C25 (request contract)", doc)
        self.assertIn("\nC25 the studio catalog validated", doc)


class EmitterTests(unittest.TestCase):
    """What a C25 run writes to the event log (C16)."""

    def test_c25_event(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        log = tmp / "events.jsonl"
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": str(log), "STUDIO_ROOT": str(tmp)}):
            emit = checks.make_emitter("demo")
            emit("C25", "pass", "3 catalog topics valid; no requests; no tickets", {})
            emit("C25", "fail", "R-0001.json: bad", {})
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["type"], e["control"], e["status"]) for e in events],
                         [("check.run", "C25", "pass"), ("check.run", "C25", "fail")])
        self.assertEqual(events[0]["summary"],
                         "C25 request contract pass: 3 catalog topics valid; no requests; no tickets")
        self.assertEqual(events[1]["summary"], "C25 request contract fail: R-0001.json: bad")


class TemplateCopyCase(unittest.TestCase):
    """Runs checks.py as a real process on a temp copy of the template."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))
        self.events = self.tmp / "events.jsonl"
        self.env = dict(os.environ, STUDIO_ROOT=str(self.tmp), STUDIO_EVENTS=str(self.events),
                        DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
        self.env.pop("GODOT_BIN", None)

    def run_checks(self, *extra, env=None):
        return subprocess.run([sys.executable, str(CHECKS), str(self.game), *extra], env=env or self.env,
                              capture_output=True, text=True, timeout=900)

    def c25_events(self):
        events = [json.loads(line) for line in self.events.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [e for e in events if e.get("type") == "check.run" and e.get("control") == "C25"]


class RunTests(TemplateCopyCase):
    """C25 alone, run for real; needs no dotnet."""

    def test_template_passes_c25_and_says_no_requests(self):
        p = self.run_checks("--controls", "C25")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C25\s+request contract\s+PASS\s+\d+ catalog topics valid; no requests; no tickets")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")
        runs = self.c25_events()
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["status"], "pass")
        self.assertIn("no requests", runs[0]["summary"])

    def test_c25_runs_without_dotnet(self):
        env = dict(self.env, PATH=str(self.tmp / "nothing-here"), PATHEXT=".EXE")
        p = self.run_checks("--controls", "C25", env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C25\s+request contract\s+PASS")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")
        p = self.run_checks("--controls", "C9,C25", env=env)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C25\s+request contract\s+PASS")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: INCOMPLETE (skipped: C9)")

    def test_c25_fails_on_a_bad_request(self):
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "requests" / "R-0001.json").write_text(
            json.dumps({"id": "R-0001", "status": "approved", "ask": "better lighting"}), encoding="utf-8")
        p = self.run_checks("--controls", "C25")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C25\s+request contract\s+FAIL\s+R-0001\.json: ")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: FAIL (C25)")
        self.assertEqual(self.c25_events()[-1]["status"], "fail")

    def test_c25_fails_on_a_ticket_pointing_at_nothing(self):
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "tickets" / "T-0001.md").write_text(
            "---\nid: T-0001\ntitle: t\nstage: backlog\nspec_ref: \nrequest_ref: R-0042\n---\n", encoding="utf-8")
        p = self.run_checks("--controls", "C25")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("R-0042", p.stdout)

    def test_c25_passes_with_a_linked_request_and_counts_it(self):
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "requests" / "R-0001.json").write_text(
            json.dumps(with_yes(good_request(tickets=["T-0001"]))), encoding="utf-8")
        (self.game / "tickets" / "T-0001.md").write_text(
            "---\nid: T-0001\ntitle: t\nstage: backlog\nspec_ref: \nrequest_ref: R-0001\n---\n\n"
            "## Acceptance criteria\n%s" % "".join("- [ ] %s\n" % o for o in OUTCOMES), encoding="utf-8")
        p = self.run_checks("--controls", "C25")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("1 request valid (1 approved); 1 ticket checked", p.stdout)


@once_all_is_here
@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class DefaultRunTests(TemplateCopyCase):
    """The default control list, run for real."""

    def test_default_run_includes_c25(self):
        p = self.run_checks()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rows = [line.split()[0] for line in p.stdout.splitlines()[1:-1]]
        self.assertEqual(rows, list(checks.NAMES))
        for cid in rows:
            self.assertRegex(p.stdout, rf"(?m)^{cid}\s+\S.*PASS")
        self.assertRegex(p.stdout, r"C25\s+request contract\s+PASS\s+\d+ catalog topics valid; no requests; no tickets")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")

    def test_default_run_fails_on_a_bad_request(self):
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "requests" / "R-0001.json").write_text("{nope", encoding="utf-8")
        p = self.run_checks()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: FAIL (C25)")


if __name__ == "__main__":
    unittest.main()
