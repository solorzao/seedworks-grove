"""Tests for the experiment record schema (C27): tools/experiment_schema.py and the id in records.py."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import experiment_schema as es  # noqa: E402
import records  # noqa: E402

LIMITS = {"variants": 6, "shortlist": 3}
BASELINE = {"ai_dead_zone": 1500, "ball_max_speed": 2200, "ball_speed_per_hit": 60,
            "ball_start_speed": 1000, "paddle_speed": 1200}
MEASURES = {"hits_per_point": 4.25, "steps_per_point": 310.5, "score_gap": 2}
RANGE = "from -2147483648 to 2147483647"
# not allowed in a single line: every character below 0x20, and 0x7f; at an end of the text too
CONTROL = tuple("a%sb" % chr(c) for c in list(range(0x20)) + [0x7f]) + ("ab\n", "\tab", "ab\x7f", "ab\x00", "\x1bab")


def draft():
    return {
        "id": "E-0001",
        "status": "draft",
        "question": "rallies end too fast",
        "request_ref": None,
        "baseline": dict(BASELINE),
        "counters": ["points", "score1", "score2", "ticks", "total_hits"],
        "variants": [
            {"id": "a", "values": {"ball_speed_per_hit": 30}, "tests": "Slower build-up: do rallies last longer?"},
            {"id": "b", "values": {"paddle_speed": 900}, "tests": "Slower paddles: are points shorter?"},
        ],
        "fixed": {"seeds": list(range(1, 21)), "ticks": 3600},
        "measures": [
            {"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]},
            {"name": "steps_per_point", "kind": "ratio", "of": ["ticks", "points"]},
            {"name": "score_gap", "kind": "gap", "of": ["score1", "score2"]},
        ],
        "results": None,
        "shortlist": [],
        "decision": None,
        "ticket": None,
        "applied": None,
    }


def row(variant, **changed):
    return {"variant": variant, "values": dict(BASELINE, **changed), "measures": dict(MEASURES)}


def ran():
    exp = draft()
    exp["status"] = "ran"
    exp["results"] = {"rows": [row("current"), row("a", ball_speed_per_hit=30), row("b", paddle_speed=900)]}
    exp["shortlist"] = ["a"]
    return exp


def decided():
    exp = ran()
    exp["status"] = "decided"
    exp["decision"] = {"choice": "a", "reason": "Rallies felt right."}
    exp["ticket"] = "T-0003"
    return exp


def left_out():
    """A run in which some games had no point at all: `hits_per_point` cannot be worked out for them."""
    exp = ran()
    exp["results"]["rows"][1]["left_out"] = {"hits_per_point": 14, "steps_per_point": 14}
    exp["results"]["rows"][2]["left_out"] = {"hits_per_point": 20}
    return exp


def abandoned_run():
    exp = ran()
    exp["status"] = "abandoned"
    return exp


def many(n):
    """A draft with n variants, a onwards."""
    exp = draft()
    exp["variants"] = [{"id": "abcdefgh"[i], "values": {"paddle_speed": 100 + i}, "tests": "t"} for i in range(n)]
    return exp


def many_ran(n=7):
    exp = many(n)
    exp["status"] = "ran"
    exp["results"] = {"rows": [row("current")] + [row("abcdefgh"[i], paddle_speed=100 + i) for i in range(n)]}
    exp["shortlist"] = ["a", "b"]
    return exp


def many_decided(n=7):
    exp = many_ran(n)
    exp["status"] = "decided"
    exp["decision"] = {"choice": "a", "reason": "Rallies felt right."}
    exp["ticket"] = "T-0003"
    return exp


class Base(unittest.TestCase):
    def only(self, exp, message, limits=LIMITS):
        self.assertEqual(es.validate(exp, limits), [message])

    def ok(self, exp, limits=LIMITS):
        self.assertEqual(es.validate(exp, limits), [])


class Ids(unittest.TestCase):
    def test_experiment_id(self):
        self.assertTrue(records.is_experiment_id("E-0001"))
        self.assertTrue(records.is_experiment_id("E-9999"))

    def test_not_experiment_ids(self):
        for bad in ("E-1", "E-00001", "e-0001", "R-0001", "E-0001 ", "E-0001\n", "E-00a1", "", None, 1, ["E-0001"],
                    "E-\u0661\u0662\u0663\u0664"):
            self.assertFalse(records.is_experiment_id(bad), bad)


class Shape(Base):
    def test_good_records(self):
        for make in (draft, ran, decided):
            self.ok(make())

    def test_not_an_object(self):
        for bad in (None, [], "E-0001", 3, True, 1.5):
            self.assertEqual(es.validate(bad, LIMITS), ["experiment must be a JSON object"])

    def test_never_raises_on_junk(self):
        junk = [None, True, 0, 1.5, float("nan"), "x", "", [], [[]], {}, {"a": {"b": [1, {"c": None}]}}, [1, "a", None],
                10 ** 400]
        for status in es.STATUSES + ("nope",):
            for field in draft():
                for value in junk:
                    for make in (draft, ran, decided, many_decided):
                        exp = make()
                        exp["status"] = status
                        exp[field] = value
                        self.assertIsInstance(es.validate(exp, LIMITS), list)
                        self.assertIsInstance(es.ready_problems(exp, LIMITS), list)
                        es.full_values(exp, "a")
        for value in junk:
            self.assertIsInstance(es.validate(draft(), value), list)
            self.assertIsInstance(es.validate({"variants": [value], "measures": [value], "fixed": value,
                                               "results": {"rows": [value]}, "status": "decided",
                                               "decision": {"choice": value}}, LIMITS), list)

    def test_never_raises_on_junk_inside(self):
        junk = [None, True, 1.5, "x", [], {}, [[]], {"a": 1}, 10 ** 400, -10 ** 400]
        for value in junk:
            for make in (ran, decided, abandoned_run):
                exp = make()
                exp["baseline"]["paddle_speed"] = value
                exp["fixed"]["ticks"] = value
                exp["results"]["rows"][0]["values"]["ai_dead_zone"] = value
                exp["results"]["rows"][2]["measures"]["score_gap"] = value
                exp["variants"][0]["id"] = value
                exp["variants"][1]["values"] = value
                exp["measures"][0]["of"] = value
                exp["measures"][1]["name"] = value
                exp["fixed"]["seeds"] = [value]
                exp["results"]["rows"][1] = value
                exp["shortlist"] = [value]
                exp["decision"] = {"choice": value, "reason": value}
                exp["applied"] = {"ticket": value, "values": value}
                self.assertIsInstance(es.validate(exp, LIMITS), list)

    def test_never_raises_on_one_piece_of_junk_inside(self):
        junk = [None, True, 1.5, float("nan"), "x", [], {}, [[]], {"a": 1}, 10 ** 400, -10 ** 400]
        places = (lambda e: e["baseline"], lambda e: e["variants"][0], lambda e: e["variants"][1]["values"],
                  lambda e: e["fixed"], lambda e: e["measures"][0], lambda e: e["results"],
                  lambda e: e["results"]["rows"][1], lambda e: e["results"]["rows"][2]["values"],
                  lambda e: e["results"]["rows"][2]["measures"], lambda e: e["decision"], lambda e: e["applied"])
        for make in (ran, decided, abandoned_run, Applied().applied, left_out, Applied().again):
            for place in places:
                target = place(make())
                for key in (list(target) if isinstance(target, dict) else []):
                    for value in junk:
                        exp = make()
                        place(exp)[key] = value
                        self.assertIsInstance(es.validate(exp, LIMITS), list)
                        self.assertIsInstance(es.validate(exp, {"variants": value, "shortlist": value}), list)

    def test_empty_object_reports_each_field_once(self):
        problems = es.validate({}, LIMITS)
        self.assertEqual(len(problems), len(set(problems)))
        self.assertIn("'id' must look like E-0001", problems)

    def test_id(self):
        for bad in ("E-1", "R-0001", None, 7):
            exp = draft()
            exp["id"] = bad
            self.only(exp, "'id' must look like E-0001")

    def test_status(self):
        for bad in ("done", None, ["draft"]):
            exp = draft()
            exp["status"] = bad
            self.only(exp, "'status' must be one of: draft, approved, ran, decided, abandoned")

    def test_question(self):
        for bad in ("", "   ", "one\ntwo", None, 5) + CONTROL:
            exp = draft()
            exp["question"] = bad
            self.only(exp, "'question' must be a non-empty single line")

    def test_single_lines_may_hold_other_characters(self):
        exp = draft()
        exp["question"] = "  caf\u00e9: is 30% ~ enough? \u4e2d  "
        exp["variants"][0]["tests"] = "a b\u00a0c"
        self.ok(exp)

    def test_request_ref(self):
        exp = draft()
        exp["request_ref"] = "R-0002"
        self.ok(exp)
        for bad in ("R-2", "E-0001", "", 0, False):
            exp["request_ref"] = bad
            self.only(exp, "'request_ref' must be null or a request id like R-0001")


class Baseline(Base):
    def test_not_an_object_or_empty(self):
        for bad in (None, {}, [], "x"):
            exp = draft()
            exp["baseline"] = bad
            self.only(exp, "'baseline' must be a non-empty object of name to whole number")

    def test_value_not_whole(self):
        for bad in (1.5, 60.0, "60", None, True):
            exp = draft()
            exp["baseline"]["ball_speed_per_hit"] = bad
            self.only(exp, "'baseline': 'ball_speed_per_hit' must be a whole number " + RANGE)

    def test_value_range(self):
        exp = draft()
        for fine in (2147483647, -2147483648, 0):
            exp["baseline"]["ai_dead_zone"] = fine
            self.ok(exp)
        for bad in (2147483648, -2147483649, 10 ** 400):
            exp["baseline"]["ai_dead_zone"] = bad
            self.only(exp, "'baseline': 'ai_dead_zone' must be a whole number " + RANGE)

    def test_name(self):
        for bad in ("Paddle", "paddle speed", "paddle-speed", "", "pad\u00e9"):
            exp = draft()
            exp["baseline"][bad] = 1
            self.only(exp, "'baseline': name '%s' must be lowercase letters, digits and underscore" % bad)


class Counters(Base):
    MESSAGE = "'counters' must be a non-empty list of distinct names (lowercase letters, digits and underscore)"

    def test_bad(self):
        good = draft()["counters"]
        for bad in (None, [], "points", good + ["points"], good + ["Points"], good + [3], good + [""]):
            exp = draft()
            exp["counters"] = bad
            self.only(exp, self.MESSAGE)


class Variants(Base):
    def test_not_a_list(self):
        for bad in (None, {}, "a"):
            exp = draft()
            exp["variants"] = bad
            self.only(exp, "'variants' must be a list of {id, values, tests}")

    def test_draft_may_have_none(self):
        exp = draft()
        exp["variants"] = []
        self.ok(exp)

    def test_entry_not_an_object(self):
        exp = draft()
        exp["variants"].append("c")
        self.only(exp, "variants[2] must be {id, values, tests}")

    def test_id(self):
        for bad in ("A", "aa", "1", "", None, 1, "\u00e9"):
            exp = draft()
            exp["variants"][1]["id"] = bad
            self.only(exp, "variants[1]: 'id' must be a single lowercase letter, a to z")

    def test_id_twice(self):
        exp = draft()
        exp["variants"][1]["id"] = "a"
        self.only(exp, "variants[1]: id 'a' is used twice")

    def test_values_empty_or_not_an_object(self):
        for bad in ({}, None, [], 3):
            exp = draft()
            exp["variants"][0]["values"] = bad
            self.only(exp, "variant a: 'values' must be a non-empty object of name to whole number")

    def test_unknown_name(self):
        exp = draft()
        exp["variants"][0]["values"]["x"] = 1
        self.only(exp, "variant a: 'x' is not one of this game's values")

    def test_value_not_whole(self):
        for bad in (1.5, 30.0, "30", None, True, False):
            exp = draft()
            exp["variants"][0]["values"]["ball_speed_per_hit"] = bad
            self.only(exp, "variant a: 'ball_speed_per_hit' must be a whole number from -2147483648 to 2147483647")

    def test_value_range(self):
        exp = draft()
        for fine in (2147483647, -2147483648, 0):
            exp["variants"][0]["values"]["ball_speed_per_hit"] = fine
            self.ok(exp)
        for bad in (2147483648, -2147483649):
            exp["variants"][0]["values"]["ball_speed_per_hit"] = bad
            self.only(exp, "variant a: 'ball_speed_per_hit' must be a whole number from -2147483648 to 2147483647")

    def test_changes_nothing(self):
        exp = draft()
        exp["variants"][0]["values"] = {"ball_speed_per_hit": 60, "paddle_speed": 1200}
        self.only(exp, "variant a changes nothing")

    def test_one_changed_value_is_enough(self):
        exp = draft()
        exp["variants"][0]["values"] = {"ball_speed_per_hit": 60, "paddle_speed": 1100}
        self.ok(exp)

    def test_same_as_another(self):
        exp = draft()
        exp["variants"][1]["values"] = {"ball_speed_per_hit": 30, "paddle_speed": 1200}
        self.only(exp, "variant b is the same as variant a")

    def test_tests(self):
        for bad in ("", "  ", "one\ntwo", None, 4) + CONTROL:
            exp = draft()
            exp["variants"][0]["tests"] = bad
            self.only(exp, "variant a: 'tests' must be a non-empty single line")

    def test_broken_baseline_gives_one_message(self):
        exp = draft()
        exp["baseline"] = None
        self.assertEqual(len(es.validate(exp, LIMITS)), 1)

    OVER = "6 variants at most; this has 7 (the limit is budgets.experiment_variants in studio.json)"

    def _many(self, n):
        return many(n)

    def test_at_the_limit(self):
        self.ok(self._many(6))

    def test_over_the_limit(self):
        self.only(self._many(7),
                  "6 variants at most; this has 7 (the limit is budgets.experiment_variants in studio.json)")

    def test_limit_comes_from_limits(self):
        self.ok(self._many(7), {"variants": 7, "shortlist": 3})
        self.only(self._many(3), "2 variants at most; this has 3 (the limit is budgets.experiment_variants in "
                                 "studio.json)", {"variants": 2, "shortlist": 3})

    def test_unreadable_limits_are_the_defaults(self):
        for limits in (None, {}, {"variants": "many", "shortlist": True}, []):
            self.ok(self._many(6), limits)
            self.assertEqual(len(es.validate(self._many(7), limits)), 1)

    def test_a_limit_that_is_not_a_whole_number_of_at_least_one_is_the_default(self):
        for bad in (True, False, 0, -1, 7.0, 7.9, "7", None, [7], float("inf"), float("nan"), 10.0 ** 30):
            limits = {"variants": bad, "shortlist": 3}
            self.ok(self._many(6), limits)
            self.only(self._many(7), self.OVER, limits)

    def test_limit_holds_while_the_plan_or_the_run_is_live(self):
        for status in ("draft", "approved"):
            exp = self._many(7)
            exp["status"] = status
            self.only(exp, self.OVER)
        self.only(many_ran(), self.OVER)

    def test_limit_does_not_reach_back_into_history(self):
        self.ok(many_decided())
        exp = many_ran()
        exp["status"] = "abandoned"
        self.ok(exp)
        exp = self._many(7)
        exp["status"] = "abandoned"
        self.ok(exp)

    def test_history_over_the_limit_is_still_held_to_its_results(self):
        exp = many_decided()
        del exp["results"]["rows"][3]
        self.only(exp, "'results.rows' must be one row each for: current, a, b, c, d, e, f, g (in that order)")


class Fixed(Base):
    SEEDS = "'fixed.seeds' must be a non-empty list of distinct whole numbers " + RANGE + ", 50 at most"
    TICKS = "'fixed.ticks' must be a whole number from 60 to 216000"

    def test_not_an_object(self):
        for bad in (None, [], 3):
            exp = draft()
            exp["fixed"] = bad
            self.only(exp, "'fixed' must be {seeds, ticks}")

    def test_seeds(self):
        for bad in (None, [], [1, 1], [1, 2.0], [1, "2"], [True, 2], list(range(51)), 5):
            exp = draft()
            exp["fixed"]["seeds"] = bad
            self.only(exp, self.SEEDS)

    def test_seed_range(self):
        exp = draft()
        exp["fixed"]["seeds"] = [-2147483648, 0, 2147483647]
        self.ok(exp)
        for bad in (2147483648, -2147483649, 10 ** 400):
            exp["fixed"]["seeds"] = [1, bad]
            self.only(exp, self.SEEDS)

    def test_fifty_seeds(self):
        exp = draft()
        exp["fixed"]["seeds"] = list(range(50))
        self.ok(exp)

    def test_ticks(self):
        for bad in (59, 216001, 0, -60, 3600.0, "3600", None, True):
            exp = draft()
            exp["fixed"]["ticks"] = bad
            self.only(exp, self.TICKS)

    def test_ticks_ends(self):
        for fine in (60, 216000):
            exp = draft()
            exp["fixed"]["ticks"] = fine
            self.ok(exp)


class Measures(Base):
    def test_not_a_list(self):
        for bad in (None, {}, "hits"):
            exp = draft()
            exp["measures"] = bad
            self.only(exp, "'measures' must be a list of {name, kind, of}")

    def test_draft_may_have_none(self):
        exp = draft()
        exp["measures"] = []
        self.ok(exp)

    def test_entry_not_an_object(self):
        exp = draft()
        exp["measures"].append("x")
        self.only(exp, "measures[3] must be {name, kind, of}")

    def test_name(self):
        for bad in ("", "Hits", "hits per point", None, 3):
            exp = draft()
            exp["measures"][0]["name"] = bad
            self.only(exp, "measures[0]: 'name' must be lowercase letters, digits and underscore")

    def test_name_twice(self):
        exp = draft()
        exp["measures"][1]["name"] = "hits_per_point"
        self.only(exp, "measures[1]: name 'hits_per_point' is used twice")

    def test_kind(self):
        for bad in ("sum", None, 2, ["ratio"]):
            exp = draft()
            exp["measures"][0]["kind"] = bad
            self.only(exp, "measure hits_per_point: 'kind' must be one of: ratio, gap, value")

    def test_how_many_counters(self):
        cases = (("ratio", ["ticks"], "2 counter names"), ("ratio", ["ticks", "points", "score1"], "2 counter names"),
                 ("gap", ["score1"], "2 counter names"), ("value", ["ticks", "points"], "1 counter name"),
                 ("value", [], "1 counter name"), ("value", "ticks", "1 counter name"), ("gap", None, "2 counter names"),
                 ("gap", ["score1", 2], "2 counter names"))
        for kind, of, want in cases:
            exp = draft()
            exp["measures"][0].update(kind=kind, of=of)
            self.only(exp, "measure hits_per_point: 'of' must be %s for kind %s" % (want, kind))

    def test_counters_must_differ(self):
        for kind in ("ratio", "gap"):
            exp = draft()
            exp["measures"][0].update(kind=kind, of=["points", "points"])
            self.only(exp, "measure hits_per_point: 'of' must name 2 different counters")
            exp["measures"][0]["of"] = ["nope", "nope"]
            self.only(exp, "measure hits_per_point: 'of' must name 2 different counters")

    def test_value_takes_one(self):
        exp = draft()
        exp["measures"][0].update(kind="value", of=["ticks"])
        self.ok(exp)

    def test_unknown_counter(self):
        exp = draft()
        exp["measures"][2]["of"] = ["score1", "score3"]
        self.only(exp, "measure score_gap: 'score3' is not one of this game's counters")


class Shortlist(Base):
    MESSAGE = "'shortlist' must be a list of distinct variant ids of this experiment"

    def test_bad(self):
        for bad in (None, "a", ["c"], ["a", "a"], ["current"], [1], [["a"]]):
            exp = ran()
            exp["shortlist"] = bad
            self.only(exp, self.MESSAGE)

    def test_over_the_limit(self):
        exp = ran()
        exp["shortlist"] = ["a", "b"]
        self.ok(exp)
        self.only(exp, "1 shortlisted at most; this has 2 (the limit is budgets.experiment_shortlist in studio.json)",
                  {"variants": 6, "shortlist": 1})

    def test_limit_does_not_reach_back_into_history(self):
        limits = {"variants": 6, "shortlist": 1}
        exp = decided()
        exp["shortlist"] = ["a", "b"]
        self.ok(exp, limits)
        exp = abandoned_run()
        exp["shortlist"] = ["a", "b"]
        self.ok(exp, limits)

    def test_a_limit_that_is_not_a_whole_number_of_at_least_one_is_the_default(self):
        exp = many_ran(4)
        for bad in (True, False, 0, -2, 1.0, "1", None):
            exp["shortlist"] = ["a", "b", "c"]
            self.ok(exp, {"variants": 6, "shortlist": bad})
            exp["shortlist"] = ["a", "b", "c", "d"]
            self.only(exp, "3 shortlisted at most; this has 4 (the limit is budgets.experiment_shortlist in "
                           "studio.json)", {"variants": 6, "shortlist": bad})

    def test_default_limit_is_three(self):
        exp = draft()
        exp["variants"] = [{"id": c, "values": {"paddle_speed": 100 + i}, "tests": "t"} for i, c in enumerate("abcd")]
        exp["status"] = "ran"
        exp["results"] = {"rows": [row("current")] + [row(c, paddle_speed=100 + i) for i, c in enumerate("abcd")]}
        exp["shortlist"] = ["a", "b", "c"]
        self.ok(exp)
        exp["shortlist"] = ["a", "b", "c", "d"]
        self.only(exp, "3 shortlisted at most; this has 4 (the limit is budgets.experiment_shortlist in studio.json)")


class BeforeTheRun(Base):
    def test_fields_must_be_empty(self):
        for status in ("draft", "approved"):
            for field, value in (("results", ran()["results"]), ("decision", {"choice": "none", "reason": "r"}),
                                 ("ticket", "T-0001")):
                exp = draft()
                exp["status"] = status
                exp[field] = value
                self.only(exp, "'%s' must be null while the status is %s" % (field, status))

    def test_shortlist_must_be_empty(self):
        for status in ("draft", "approved"):
            exp = draft()
            exp["status"] = status
            exp["shortlist"] = ["a"]
            self.only(exp, "'shortlist' must be empty while the status is %s" % status)

    def test_applied_must_be_null(self):
        for status in ("draft", "approved", "ran", "abandoned"):
            exp = draft() if status in ("draft", "approved") else ran()
            exp["status"] = status
            exp["applied"] = {"ticket": "T-0003", "values": dict(BASELINE, ball_speed_per_hit=30)}
            self.only(exp, "'applied' must be null unless the experiment is decided for a variant")

    def test_approved_needs_a_variant_and_a_measure(self):
        for status in ("approved", "ran", "decided"):
            exp = draft()
            exp["status"] = status
            exp["variants"] = []
            self.assertIn("'variants' needs at least one variant", es.validate(exp, LIMITS))
            exp = draft()
            exp["status"] = status
            exp["measures"] = []
            self.assertIn("'measures' needs at least one measure", es.validate(exp, LIMITS))

    def test_abandoned_draft_and_abandoned_run(self):
        for make in (draft, ran):
            exp = make()
            exp["status"] = "abandoned"
            self.ok(exp)
        exp = draft()
        exp["status"] = "abandoned"
        exp["variants"], exp["measures"] = [], []
        self.ok(exp)


class Abandoned(Base):
    def test_no_decision_or_ticket(self):
        for make in (draft, ran):
            exp = make()
            exp["status"] = "abandoned"
            exp["decision"] = {"choice": "none", "reason": "r"}
            self.only(exp, "'decision' must be null while the status is abandoned")
            exp = make()
            exp["status"] = "abandoned"
            exp["ticket"] = "T-0001"
            self.only(exp, "'ticket' must be null while the status is abandoned")

    def test_applied_must_be_null(self):
        exp = abandoned_run()
        exp["applied"] = {"ticket": "T-0003", "values": dict(BASELINE, ball_speed_per_hit=30), "seq": 1}
        self.only(exp, "'applied' must be null unless the experiment is decided for a variant")

    def test_what_is_needed_to_read_it_is_judged(self):
        for field, bad, message in (("id", "E-1", "'id' must look like E-0001"), ("id", None, "'id' must look like E-0001"),
                                    ("question", "", "'question' must be a non-empty single line"),
                                    ("question", "one\ntwo", "'question' must be a non-empty single line")):
            exp = abandoned_run()
            exp[field] = bad
            self.only(exp, message)

    def test_an_abandoned_plan_may_be_faulty(self):
        """That is why it was abandoned: nothing of the plan, the table or the links is judged."""
        faults = (
            ("variants", "oops"), ("variants", None), ("variants", [{"id": "a", "values": {"ball_spin": 5}, "tests": "spin"}]),
            ("variants", [{"id": "a", "values": {"paddle_speed": 1200}, "tests": "changes nothing"}]),
            ("variants", [{"id": "a", "values": {"paddle_speed": 900}, "tests": "t"}] * 2), ("variants", [7]),
            ("measures", [{"name": "x", "kind": "ratio", "of": ["nope", "points"]}]), ("measures", {}),
            ("fixed", None), ("fixed", {"seeds": [], "ticks": 1}), ("shortlist", ["z"]), ("shortlist", None),
            ("results", {"rows": []}), ("results", "x"), ("results", {"rows": [1, 2]}), ("baseline", None),
            ("baseline", {"Bad Name": 1.5}), ("counters", None), ("counters", ["a", "a"]),
            ("request_ref", "../x"), ("request_ref", 5), ("approved_plan", "0" * 64), ("approved_plan", 5))
        for field, value in faults:
            for make in (draft, abandoned_run):
                with self.subTest(field=field, value=value, make=make.__name__):
                    exp = make()
                    exp["status"] = "abandoned"
                    exp[field] = value
                    self.ok(exp)
        exp = {"id": "E-0001", "status": "abandoned", "question": "q"}  # everything else is missing
        self.ok(exp)
        exp = many_ran()
        exp["status"] = "abandoned"
        self.ok(exp, {"variants": 1, "shortlist": 1})

    def test_the_same_faults_are_faults_in_every_other_status(self):
        for status in ("draft", "approved", "ran"):
            exp = ran() if status == "ran" else draft()
            exp["status"] = status
            exp["variants"] = [{"id": "a", "values": {"paddle_speed": 1200}, "tests": "changes nothing"}]
            self.assertIn("variant a changes nothing", es.validate(exp, LIMITS))

    def test_what_was_decided_before_it_was_abandoned_is_kept_and_not_judged(self):
        for kept in ({"choice": "a", "reason": "Rallies felt right.", "ticket": "T-0003"},
                     {"choice": "none", "reason": "r", "ticket": None}, None, "x", {"choice": 5}):
            exp = abandoned_run()
            exp["abandon_reason"] = "its values are out of date"
            exp["abandoned_decision"] = kept
            self.ok(exp)

    def test_never_raises(self):
        junk = [None, True, 1.5, float("nan"), "x", [], {}, [[]], {"a": 1}, 10 ** 400]
        for value in junk:
            for field in ("id", "question", "decision", "ticket", "applied", "variants", "abandoned_decision"):
                exp = abandoned_run()
                exp[field] = value
                self.assertIsInstance(es.validate(exp, LIMITS), list)


class Ready(Base):
    def test_ready(self):
        self.assertEqual(es.ready_problems(draft(), LIMITS), [])

    def test_needs_a_variant(self):
        exp = draft()
        exp["variants"] = []
        self.assertEqual(es.ready_problems(exp, LIMITS), ["'variants' needs at least one variant"])

    def test_needs_a_measure(self):
        exp = draft()
        exp["measures"] = []
        self.assertEqual(es.ready_problems(exp, LIMITS), ["'measures' needs at least one measure"])

    def test_includes_everything_validate_reports(self):
        exp = draft()
        exp["question"] = ""
        exp["variants"] = []
        self.assertEqual(es.ready_problems(exp, LIMITS),
                         ["'question' must be a non-empty single line", "'variants' needs at least one variant"])
        self.assertEqual(es.ready_problems(None, LIMITS), ["experiment must be a JSON object"])

    def test_limit(self):
        exp = draft()
        self.assertEqual(len(es.ready_problems(exp, {"variants": 1, "shortlist": 3})), 1)

    def test_does_not_repeat_what_validate_reports(self):
        exp = draft()
        exp["status"] = "approved"
        exp["variants"] = []
        self.assertEqual(es.ready_problems(exp, LIMITS), ["'variants' needs at least one variant"])
        exp["measures"] = []
        self.assertEqual(es.ready_problems(exp, LIMITS),
                         ["'variants' needs at least one variant", "'measures' needs at least one measure"])


class Results(Base):
    ROWS = "'results.rows' must be one row each for: current, a, b (in that order)"

    def test_missing(self):
        for status in ("ran", "decided"):
            for bad in (None, [], {}, {"rows": None}, {"rows": {}}):
                exp = decided()
                if status == "ran":
                    exp = ran()
                exp["results"] = bad
                self.only(exp, "'results' must be {rows: [...]}")

    def test_current_first(self):
        exp = ran()
        rows = exp["results"]["rows"]
        rows[0], rows[1] = rows[1], rows[0]
        self.only(exp, self.ROWS)

    def test_variants_in_order(self):
        exp = ran()
        rows = exp["results"]["rows"]
        rows[1], rows[2] = rows[2], rows[1]
        self.only(exp, self.ROWS)

    def test_row_missing_or_extra_or_junk(self):
        exp = ran()
        del exp["results"]["rows"][2]
        self.only(exp, self.ROWS)
        exp = ran()
        exp["results"]["rows"].append(row("c"))
        self.only(exp, self.ROWS)
        exp = ran()
        exp["results"]["rows"][1] = "a"
        self.only(exp, self.ROWS)
        exp = ran()
        exp["results"]["rows"] = []
        self.only(exp, self.ROWS)

    def test_decided_is_held_to_its_rows_too(self):
        exp = decided()
        del exp["results"]["rows"][0]
        self.only(exp, self.ROWS)

    def test_row_values(self):
        message = "results row a: 'values' must be the baseline with that variant's values over it"
        for bad in (dict(BASELINE), {"ball_speed_per_hit": 30}, None, dict(BASELINE, ball_speed_per_hit=30, extra=1),
                    dict(BASELINE, ball_speed_per_hit=30.0)):
            exp = ran()
            exp["results"]["rows"][1]["values"] = bad
            self.only(exp, message)

    def test_current_row_values(self):
        exp = ran()
        exp["results"]["rows"][0]["values"]["paddle_speed"] = 1
        self.only(exp, "results row current: 'values' must be the baseline with that variant's values over it")

    def test_row_values_bool_is_not_a_number(self):
        exp = ran()
        exp["baseline"]["paddle_speed"] = 1
        for r in exp["results"]["rows"]:
            r["values"]["paddle_speed"] = 1
        exp["results"]["rows"][2]["values"]["paddle_speed"] = 900
        self.ok(exp)
        exp["results"]["rows"][0]["values"]["paddle_speed"] = True
        self.only(exp, "results row current: 'values' must be the baseline with that variant's values over it")

    def test_row_measures(self):
        for bad in ("4.2", None, True, float("nan"), float("inf"), [1]):
            exp = ran()
            exp["results"]["rows"][2]["measures"]["score_gap"] = bad
            self.only(exp, "results row b: 'measures' must hold a number for every measure; not so for: score_gap")

    def test_huge_whole_number_is_a_number_and_does_not_raise(self):
        for huge in (10 ** 400, -10 ** 400):
            exp = ran()
            exp["results"]["rows"][2]["measures"]["score_gap"] = huge
            self.ok(exp)

    def test_broken_variant_gives_one_message(self):
        exp = ran()
        exp["variants"][1]["values"] = None
        self.only(exp, "variant b: 'values' must be a non-empty object of name to whole number")

    def test_broken_measure_gives_one_message(self):
        exp = ran()
        exp["measures"][0]["kind"] = "sum"
        self.only(exp, "measure hits_per_point: 'kind' must be one of: ratio, gap, value")
        for r in exp["results"]["rows"]:  # nothing could have measured it, so no row is blamed for lacking it
            del r["measures"]["hits_per_point"]
        self.only(exp, "measure hits_per_point: 'kind' must be one of: ratio, gap, value")

    def test_row_measures_missing(self):
        exp = ran()
        exp["results"]["rows"][0]["measures"] = {"steps_per_point": 1}
        self.only(exp, "results row current: 'measures' must hold a number for every measure; not so for: "
                       "hits_per_point, score_gap")
        exp["results"]["rows"][0]["measures"] = None
        self.only(exp, "results row current: 'measures' must hold a number for every measure; not so for: "
                       "hits_per_point, steps_per_point, score_gap")

    def test_runs_that_a_ratio_leaves_out(self):
        self.ok(left_out())
        exp = ran()
        exp["results"]["rows"][1]["left_out"] = {}
        self.ok(exp)
        for bad in ([], "x", 5, True, {"score_gap": 1}, {"nope": 1}, {"hits_per_point": 0}, {"hits_per_point": -1},
                    {"hits_per_point": 1.0}, {"hits_per_point": True}, {"hits_per_point": None}, {"hits_per_point": "1"}):
            exp = left_out()
            exp["results"]["rows"][1]["left_out"] = bad
            self.only(exp, "results row a: 'left_out' must be an object of ratio measure to number of runs")

    def test_ran_has_no_decision_or_ticket(self):
        exp = ran()
        exp["decision"] = {"choice": "a", "reason": "r"}
        self.only(exp, "'decision' must be null while the status is ran")
        exp = ran()
        exp["ticket"] = "T-0001"
        self.only(exp, "'ticket' must be null while the status is ran")


class Decided(Base):
    def test_decision_shape(self):
        for bad in (None, "a", [], ["a", "because"]):
            exp = decided()
            exp["decision"] = bad
            self.only(exp, "'decision' must be {choice, reason}")

    def test_choice(self):
        for bad in ("b", "c", "current", "", None, 1, ["a"]):
            exp = decided()
            exp["decision"]["choice"] = bad
            self.only(exp, "'decision.choice' must be 'none' or a shortlisted variant id")

    def test_reason(self):
        for bad in ("", "   ", None, 3):
            exp = decided()
            exp["decision"]["reason"] = bad
            self.only(exp, "'decision.reason' must be non-empty")

    def test_variant_needs_a_ticket(self):
        for bad in (None, "T-3", "R-0001", 3):
            exp = decided()
            exp["ticket"] = bad
            self.only(exp, "'ticket' must be a ticket id like T-0001 when a variant is chosen")

    def test_none_has_no_ticket(self):
        exp = decided()
        exp["decision"]["choice"] = "none"
        self.only(exp, "'ticket' must be null when the choice is 'none'")
        exp["ticket"] = None
        self.ok(exp)

    def test_none_with_nothing_shortlisted(self):
        exp = decided()
        exp["decision"]["choice"] = "none"
        exp["ticket"] = None
        exp["shortlist"] = []
        self.ok(exp)


class Applied(Base):
    def applied(self):
        exp = decided()
        exp["applied"] = {"ticket": "T-0003", "values": dict(BASELINE, ball_speed_per_hit=30), "seq": 1}
        return exp

    def again(self, *dropped):
        """Applied once more after the game lost some of its numbers."""
        exp = self.applied()
        exp["applied"]["dropped"] = list(dropped or ("ai_dead_zone",))
        for name in exp["applied"]["dropped"]:
            del exp["applied"]["values"][name]
        return exp

    def test_names_that_the_game_lost(self):
        self.ok(self.again())
        self.ok(self.again("ai_dead_zone", "ball_speed_per_hit"))  # also the number that was decided about
        exp = self.again()
        exp["applied"]["dropped"] = []
        self.only(exp, "'applied.values' must be variant a's full values")
        exp = self.applied()
        exp["applied"]["dropped"] = []
        self.ok(exp)
        for change in ({"ai_dead_zone": 1500}, {"paddle_speed": 900}, {"new": 1}):  # there again, another, one more
            exp = self.again()
            exp["applied"]["values"].update(change)
            self.only(exp, "'applied.values' must be variant a's full values, without those in 'applied.dropped'")
        for bad in (None, "ai_dead_zone", {"ai_dead_zone": 1}, 5, [5], [None], ["Ai"], ["ai_dead_zone", "ai_dead_zone"], [[]]):
            exp = self.again()
            exp["applied"]["dropped"] = bad
            self.only(exp, "'applied.dropped' must be a list of distinct names")

    def test_unshortlisted_choice_gives_one_message(self):
        exp = self.applied()
        exp["shortlist"] = []
        self.only(exp, "'decision.choice' must be 'none' or a shortlisted variant id")

    def test_missing_decision_gives_one_message(self):
        exp = self.applied()
        exp["decision"] = None
        self.only(exp, "'decision' must be {choice, reason}")

    def test_good(self):
        self.ok(self.applied())

    def test_not_when_decided_none(self):
        exp = self.applied()
        exp["decision"]["choice"] = "none"
        exp["ticket"] = None
        self.only(exp, "'applied' must be null unless the experiment is decided for a variant")

    def test_shape(self):
        for bad in ("yes", [], True, 0):
            exp = self.applied()
            exp["applied"] = bad
            self.only(exp, "'applied' must be {ticket, values, seq}")

    def test_values(self):
        for bad in (dict(BASELINE), {"ball_speed_per_hit": 30}, dict(BASELINE, paddle_speed=900), None,
                    dict(BASELINE, ball_speed_per_hit=30.0)):
            exp = self.applied()
            exp["applied"]["values"] = bad
            self.only(exp, "'applied.values' must be variant a's full values")

    def test_ticket(self):
        for bad in ("T-0004", None):
            exp = self.applied()
            exp["applied"]["ticket"] = bad
            self.only(exp, "'applied.ticket' must be the experiment's ticket, T-0003")

    def test_seq(self):
        for good in (1, 2, 9999, 10 ** 12):
            exp = self.applied()
            exp["applied"]["seq"] = good
            self.ok(exp)
        for bad in (0, -1, 1.0, 1.5, True, "1", None, [1], {}):
            exp = self.applied()
            exp["applied"]["seq"] = bad
            self.only(exp, "'applied.seq' must be a whole number, 1 or more")
        exp = self.applied()
        del exp["applied"]["seq"]  # applied before applies were numbered
        self.only(exp, "'applied.seq' must be a whole number, 1 or more")


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class Pins(unittest.TestCase):
    """plan_digest, rows_digest and pin_problems: what the tool writes and C27 holds a record to."""

    def pinned(self, exp):
        exp["approved_plan"] = es.plan_digest(exp)
        if exp["results"] is not None:
            exp["results"].update(plan=exp["approved_plan"], digest=es.rows_digest(exp["results"]["rows"]))
        return exp

    def test_plan_digest_is_sha256_of_the_four_plan_fields(self):
        exp = draft()
        want = sha({key: exp[key] for key in ("baseline", "variants", "fixed", "measures")})
        self.assertEqual(es.plan_digest(exp), want)
        self.assertEqual(es.PLAN_FIELDS, ("baseline", "variants", "fixed", "measures"))
        for field in ("status", "question", "results", "shortlist", "decision", "ticket", "applied", "approved_plan"):
            self.assertEqual(es.plan_digest(dict(exp, **{field: "changed"})), want, field)
        for field, value in (("baseline", dict(BASELINE, paddle_speed=1201)), ("variants", exp["variants"][:1]),
                             ("fixed", {"seeds": [1], "ticks": 3600}), ("measures", exp["measures"][:1])):
            self.assertNotEqual(es.plan_digest(dict(exp, **{field: value})), want, field)

    def test_how_the_record_is_spelled_does_not_change_the_digest(self):
        exp = draft()
        respelled = json.loads(json.dumps({key: exp[key] for key in reversed(list(exp))}, indent=7))
        respelled["baseline"] = {name: exp["baseline"][name] for name in reversed(list(exp["baseline"]))}
        self.assertEqual(es.plan_digest(respelled), es.plan_digest(exp))

    def test_rows_digest(self):
        rows = ran()["results"]["rows"]
        self.assertEqual(es.rows_digest(rows), sha(rows))
        changed = json.loads(json.dumps(rows))
        changed[1]["measures"]["score_gap"] = 3
        self.assertNotEqual(es.rows_digest(changed), es.rows_digest(rows))

    def test_the_digests_never_raise(self):
        for junk in (None, 5, "x", [], [draft()]):
            self.assertIsNone(es.plan_digest(junk))
        self.assertIsNone(es.plan_digest({"baseline": {1, 2}}))
        self.assertIsNone(es.rows_digest({1, 2}))
        self.assertEqual(es.plan_digest({}), sha(dict.fromkeys(es.PLAN_FIELDS)))
        self.assertEqual(es.rows_digest(None), sha(None))

    def test_pin_problems(self):
        approved = dict(draft(), status="approved")
        for make in (lambda: approved, ran, decided):
            exp = self.pinned(json.loads(json.dumps(make())))
            self.assertEqual(es.validate(exp, LIMITS), [])
            self.assertEqual(es.pin_problems(exp), [])
            self.assertEqual(es.pin_problems(dict(exp, fixed={"seeds": [4], "ticks": 600})),
                             ["the plan was changed after it was approved"])
            self.assertEqual(es.pin_problems(dict(exp, approved_plan=None)), ["the plan was changed after it was approved"])
            if exp["results"] is not None:
                self.assertEqual(es.pin_problems(dict(exp, results=dict(exp["results"], plan="0" * 64))),
                                 ["the results table no longer matches the approved plan"])
                self.assertEqual(es.pin_problems(dict(exp, results=dict(exp["results"], digest="0" * 64))),
                                 ["the results table was edited by hand"])
        self.assertEqual(es.pin_problems(draft()), [])
        self.assertEqual(es.pin_problems(abandoned_run()), [])


class NextSeq(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.game = Path(self.tmp.name)
        (self.game / "experiments").mkdir()

    def put(self, eid, applied):
        (self.game / "experiments" / (eid + ".json")).write_text(
            applied if isinstance(applied, str) else json.dumps(dict(decided(), id=eid, applied=applied)), encoding="utf-8")

    def test_one_for_the_first_then_one_more_than_the_highest(self):
        self.assertEqual(es.next_seq(self.game / "no-such-game"), 1)
        self.assertEqual(es.next_seq(self.game), 1)
        self.put("E-0001", None)
        self.assertEqual(es.next_seq(str(self.game)), 1)
        self.put("E-0002", {"ticket": "T-0001", "values": {}, "seq": 1})
        self.assertEqual(es.next_seq(self.game), 2)
        self.put("E-0001", {"ticket": "T-0002", "values": {}, "seq": 7})  # the highest is not on the highest id
        self.assertEqual(es.next_seq(self.game), 8)

    def test_what_is_not_a_seq_is_passed_over(self):
        self.put("E-0001", {"ticket": "T-0001", "values": {}, "seq": 3})
        for n, junk in enumerate(({"seq": "9"}, {"seq": True}, {"seq": 9.0}, {}, "yes", [9], {"seq": -4}), 2):
            self.put("E-%04d" % n, junk)
        self.put("E-0020", "{nope")
        self.put("E-0021", "[]")
        self.assertEqual(es.next_seq(self.game), 4)


class Helpers(unittest.TestCase):
    def test_full_values(self):
        self.assertEqual(es.full_values(draft(), "a"), dict(BASELINE, ball_speed_per_hit=30))
        self.assertEqual(es.full_values(draft(), "b"), dict(BASELINE, paddle_speed=900))

    def test_full_values_current_is_the_baseline(self):
        exp = draft()
        full = es.full_values(exp, "current")
        self.assertEqual(full, BASELINE)
        full["paddle_speed"] = 1
        self.assertEqual(exp["baseline"], BASELINE)

    def test_full_values_names_are_sorted(self):
        exp = draft()
        exp["baseline"] = {"b": 1, "a": 2}
        exp["variants"] = [{"id": "a", "values": {"b": 5}, "tests": "t"}]
        self.assertEqual(list(es.full_values(exp, "a").items()), [("a", 2), ("b", 5)])

    def test_full_values_unknown(self):
        self.assertIsNone(es.full_values(draft(), "c"))
        self.assertIsNone(es.full_values(draft(), None))
        self.assertIsNone(es.full_values(draft(), ["a"]))
        self.assertIsNone(es.full_values(None, "a"))
        self.assertIsNone(es.full_values({"baseline": 3, "variants": 4}, "a"))

    def test_limits_from(self):
        self.assertEqual(es.limits_from({"budgets": {"experiment_variants": 4, "experiment_shortlist": 2}}),
                         {"variants": 4, "shortlist": 2})

    def test_limits_default(self):
        default = {"variants": 6, "shortlist": 3}
        for studio in ({}, {"budgets": {}}, {"budgets": None}, {"budgets": []}, None, [], "x",
                       {"budgets": {"tool_calls_per_ticket": 400}}):
            self.assertEqual(es.limits_from(studio), default)

    def test_limits_unreadable_value_is_the_default(self):
        for bad in (None, True, False, "many", [], {}, float("nan"), float("inf"), 0, -1, 4.0, 4.9, "4", [4],
                    -10 ** 400):
            self.assertEqual(es.limits_from({"budgets": {"experiment_variants": bad, "experiment_shortlist": bad}}),
                             {"variants": 6, "shortlist": 3}, bad)

    def test_limits_one_bad_one_good(self):
        self.assertEqual(es.limits_from({"budgets": {"experiment_variants": "x", "experiment_shortlist": 1}}),
                         {"variants": 6, "shortlist": 1})

    def test_path_for(self):
        self.assertEqual(es.path_for("game", "E-0007"), Path("game") / "experiments" / "E-0007.json")

    def test_path_for_refuses_what_is_not_an_id(self):
        for bad in ("../E-0001", "E-1", "R-0001", "", None, "E-0001.json", "E-0001/../../x"):
            self.assertIsNone(es.path_for("game", bad))


class LoadAll(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name)
        self.dir = self.game / "experiments"
        self.dir.mkdir()

    def put(self, name, text, bom=False):
        (self.dir / name).write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))

    def test_no_folder(self):
        self.dir.rmdir()
        self.assertEqual(es.load_all(self.game), {})

    def test_reads_records(self):
        self.put("E-0002.json", json.dumps(dict(draft(), id="E-0002")))
        self.put("E-0001.json", json.dumps(draft()))
        loaded = es.load_all(self.game)
        self.assertEqual(list(loaded), ["E-0001", "E-0002"])
        self.assertEqual(loaded["E-0001"], draft())

    def test_only_files_named_as_an_id(self):
        self.put("E-0001.json", json.dumps(draft()))
        for other in ("E-1.json", "E-0001 copy.json", "notes.json", "E-0002.txt", "R-0001.json", ".gitkeep"):
            self.put(other, json.dumps(draft()))
        self.assertEqual(list(es.load_all(self.game)), ["E-0001"])

    def test_byte_order_mark(self):
        self.put("E-0001.json", json.dumps(draft()), bom=True)
        self.assertEqual(es.load_all(self.game)["E-0001"], draft())

    def test_not_json_is_an_error_string(self):
        self.put("E-0001.json", "{not json")
        error = es.load_all(self.game)["E-0001"]
        self.assertIsInstance(error, str)
        self.assertTrue(error.startswith("not valid JSON: "), error)

    def test_two_versions_that_git_wrote_are_called_by_their_name(self):
        """"Expecting value: line 1 column 1" told nobody that the record of another computer stood in it too."""
        self.put("E-0001.json", "<<<<<<< HEAD\n%s\n=======\n%s\n>>>>>>> origin/main\n" % ((json.dumps(draft()),) * 2))
        error = es.load_all(self.game)["E-0001"]
        self.assertTrue(error.startswith("not valid JSON: git could not put two versions of it together and wrote both into it; "), error)
        self.assertTrue(error.endswith("When they are two different ones, keep both: the second one as a new experiment (`%s`), which "
                                       "needs the person's yes again" % es.command(self.game, "new --ask ...")), error)

    def test_not_an_object_is_an_error_string(self):
        self.put("E-0001.json", "[1, 2]")
        self.assertEqual(es.load_all(self.game)["E-0001"], "experiment must be a JSON object")

    def test_unreadable_is_an_error_string(self):
        (self.dir / "E-0001.json").mkdir()
        error = es.load_all(self.game)["E-0001"]
        self.assertIsInstance(error, str)
        self.assertTrue(error.startswith("cannot read: "), error)

    def test_does_not_validate(self):
        self.put("E-0001.json", "{}")
        self.assertEqual(es.load_all(self.game), {"E-0001": {}})


if __name__ == "__main__":
    unittest.main()
