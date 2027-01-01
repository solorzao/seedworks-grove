"""A game stays light (tools/weight.py): what it may take, heavier and too heavy, the ticket that mends it, and what only the person says (C11, C19)."""
import contextlib
import io
import json
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
for folder in ("tests", "dashboard", "hooks", "tools"):
    sys.path.insert(0, str(REPO / folder))

from studio_case import a_run, on_the_page  # noqa: E402
from test_m_dashboard import RouteBase  # noqa: E402
from test_p_whats_next import NextBase  # noqa: E402
import game_schema  # noqa: E402
import protect_tests  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import shell_guard  # noqa: E402
import ticket  # noqa: E402
import weight  # noqa: E402

LIGHT = {"by": "studio", "piece": "T-0001", "computer": "a", "card": "llvmpipe", "real_card": False, "draws": 400, "triangles": 300000, "memory": 300, "graphics": 120,
         "garbage": 20, "cpu_ms": 9, "gpu_ms": 90, "rules_ms": 0.3, "fps": 4, "disk": {"game": 20}, "worst": {"tick": 300, "where": "The harbour"}}
REAL = dict(LIGHT, card="b", real_card=True, cpu_ms=3, gpu_ms=4, fps=60)


def rows(*changes, of=LIGHT):
    return [dict(of, at="2027-01-01T%02d:00:00Z" % n, piece="T-%04d" % (n + 1), **one) for n, one in enumerate(changes)]


def names(found):
    return [one["what"] for one in found]


class TestWhatItMayTake(unittest.TestCase):
    def test_every_kind_of_computer_has_every_number_and_a_larger_one_never_less(self):
        known = weight.limits()
        self.assertEqual(tuple(known["for"]), weight.KINDS)
        for what in (*weight.STEADY, *weight.ITS_OWN, *weight.TIMES):
            small, usual, large = (known["for"][kind]["takes"][what] for kind in weight.KINDS)
            if what in weight.TIMES[:2]:
                self.assertGreaterEqual(small, usual)  # it shows fewer pictures a second, so each of them has longer
            else:
                self.assertTrue(small <= usual <= large, what)
            self.assertIn(what, weight.SAYS)
            self.assertIn(what, known["why"], "who changes it later has to find why it is that one")

    def test_a_game_says_what_it_shall_run_on_and_nothing_else_fits(self):
        good = {"slug": "a", "title": "A", "studio_version": "1", "engine": "godot", "godot_version": "4.8.0"}
        self.assertEqual(game_schema.validate(dict(good, **{"for": "laptop"})), [])
        for wrong in ("phone", "", 5):
            self.assertTrue(game_schema.validate(dict(good, **{"for": wrong})), wrong)


class TestHeavier(unittest.TestCase):
    def test_half_as_much_again_is_heavier_and_says_since_which_piece_and_where(self):
        self.assertEqual(weight.heavier(rows({}, {"draws": 900})), [
            {"what": "draws", "before": 400, "now": 900, "piece": "T-0002", "at": "2027-01-01T01:00:00Z", "where": "The harbour", "tick": 300}])

    def test_a_little_more_and_much_of_very_little_are_not(self):
        self.assertEqual(weight.heavier(rows({}, {"draws": 590})), [])
        self.assertEqual(weight.heavier(rows({"draws": 20}, {"draws": 100})), [])

    def test_a_person_who_goes_elsewhere_makes_no_game_heavier(self):
        self.assertEqual(weight.heavier(rows({}, {"draws": 2000, "by": "play"})), [])
        self.assertEqual(names(weight.heavier(rows({}, {"draws": 100, "by": "play"}, {"draws": 900}))), ["draws"])

    def test_times_count_only_with_a_real_card_on_a_quiet_computer_and_twice(self):
        slow = {"cpu_ms": 7, "gpu_ms": 9}
        self.assertEqual(weight.heavier(rows({}, slow, slow)), [], "the processor draws here")
        self.assertEqual(weight.heavier(rows({}, slow, of=REAL)), [], "once is noise")
        self.assertEqual(weight.heavier(rows({}, dict(slow, busy=True), dict(slow, busy=True), of=REAL)), [])
        self.assertEqual(weight.heavier(rows({}, dict(slow, computer="c"), dict(slow, computer="c"), of=REAL)), [], "another computer")
        self.assertEqual(names(weight.heavier(rows({}, slow, slow, of=REAL))), ["cpu_ms", "gpu_ms"])

    def test_memory_has_to_grow_twice_in_a_row(self):
        self.assertEqual(weight.heavier(rows({}, {"memory": 900})), [])
        self.assertEqual([(one["what"], one["piece"]) for one in weight.heavier(rows({}, {"memory": 900}, {"memory": 900}))], [("memory", "T-0002")])

    def test_a_finished_program_is_not_held_against_a_folder(self):
        self.assertEqual(weight.heavier(rows({"disk": {"game": 20}}, {"disk": {"game": 20, "program": 180}})), [])


class TestTooHeavy(unittest.TestCase):
    def test_what_is_beyond_it_depends_on_the_computer_that_it_is_for(self):
        lines = rows({}, {"draws": weight.limits()["for"]["laptop"]["takes"]["draws"] + 1})
        self.assertEqual([names(weight.too_heavy(lines, kind)) for kind in weight.KINDS], [["draws"], [], []])
        self.assertEqual(weight.too_heavy(lines, "laptop")[0]["before"], 400)

    def test_it_names_the_piece_that_brought_it_and_not_the_last_one(self):
        self.assertEqual(weight.too_heavy(rows({}, {"draws": 9000}, {"draws": 9100}))[0]["piece"], "T-0002")

    def test_a_person_in_a_quiet_corner_makes_no_game_lighter_but_finds_what_the_studio_missed(self):
        self.assertEqual(names(weight.too_heavy(rows({"draws": 9000}, {"by": "play", "draws": 10}))), ["draws"])
        self.assertEqual(names(weight.too_heavy(rows({}, {"by": "play", "draws": 9000}))), ["draws"])
        self.assertEqual(weight.too_heavy(rows({"draws": 9000}, {})), [], "the studio measured it anew")

    def test_slow_pictures_without_a_card_or_on_a_busy_computer_say_nothing(self):
        self.assertEqual(weight.too_heavy(rows({}, {}, {})), [])
        slow = {"fps": 20, "gpu_ms": 50}
        self.assertEqual(weight.too_heavy(rows(dict(slow, busy=True), dict(slow, busy=True), of=REAL)), [])
        self.assertEqual(weight.too_heavy(rows({}, slow, of=REAL)), [])
        self.assertEqual(names(weight.too_heavy(rows(slow, slow, of=REAL))), ["gpu_ms", "fps"])


class TestTheMending(NextBase):
    def setUp(self):
        super().setUp()
        self.slice()
        self.ticket("T-0001", "done")

    def measured(self, *changes):
        file = self.game / weight.RECORD
        file.parent.mkdir(exist_ok=True)
        with file.open("a", encoding="utf-8") as out:
            for one in changes:
                out.write(json.dumps(dict(LIGHT, at=question.fc._now(), **one)) + "\n")

    def heavy(self):
        return [i for i in self.items()["now"] if i["kind"] == "heavy"]

    def mend(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return weight.mend(self.game)

    def to(self, tid, stage):
        file = self.game / "tickets" / (tid + ".md")
        file.write_text(records.set_front_matter(file.read_text(encoding="utf-8"), "stage", stage), encoding="utf-8")
        self.emit("ticket.moved", ticket=tid, data={"to": stage})

    def test_a_game_that_is_light_or_was_never_measured_is_left_alone(self):
        self.assertEqual(self.heavy(), [])
        self.measured({}, {})
        self.assertEqual(self.heavy(), [])
        with self.assertRaises(weight.Refused):
            self.mend()

    def test_too_heavy_becomes_a_ticket_by_itself_with_all_that_is_known(self):
        self.measured({}, {"draws": 9000, "piece": "T-0001"})
        self.assertEqual([i["key"] for i in self.heavy()], ["heavy demo draws"])
        self.assertIn("weight.py mend", self.heavy()[0]["how"])
        tid = self.mend()
        text = (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")
        for known in ("9,000", "400 before", "The harbour", "tick 300", "T-0001", "2,500", "stage: ready"):
            self.assertIn(known, text)
        self.assertEqual(ticket.c1_problems(text), [])
        self.assertEqual(self.heavy(), [])
        self.assertIn(tid, self.one("build")["ids"])

    def test_the_same_thing_is_not_begun_again_until_it_has_grown_anew(self):
        self.measured({"draws": 9000})
        tid = self.mend()
        self.measured({"draws": 20000})
        self.assertEqual(self.heavy(), [], "its ticket is at work")
        self.to(tid, "done")
        self.assertEqual(self.heavy(), [], "nobody has measured since")
        self.measured({"draws": 2400})
        self.measured({"draws": 2600})
        self.assertEqual(self.heavy(), [])
        self.measured({"draws": 3100})
        self.assertEqual(len(self.heavy()), 1)

    def test_what_the_person_gave_up_stays_given_up(self):
        self.measured({"draws": 9000})
        self.ticket(self.mend(), "blocked", given_up=True)
        self.measured({"draws": 9000}, {"draws": 9100})
        self.assertEqual(self.heavy(), [])

    def test_heavier_leaves_one_line_in_the_log(self):
        self.measured({}, {"draws": 900})
        weight.look(self.game)
        last = self.log()[-1]
        self.assertEqual((last["type"], last["data"]["piece"], last["data"]["numbers"][0]["what"]), ("pulse.heavier", "T-0001", "draws"))
        self.assertIn("HEAVIER: 900 things drawn one by one", "\n".join(weight.in_words(self.game)))
        before = len(self.log())
        self.measured({"draws": 900})
        weight.look(self.game)
        self.assertEqual(len(self.log()), before)


class TestNoise(unittest.TestCase):
    def test_numbers_that_sway_a_little_call_nobody(self):
        """Two hundred games with twenty pieces each, of which none makes the game heavier. The same recording sways by a few of a hundred (catalog/pulse.json)."""
        sway, called = random.Random(7), 0
        usual = {"draws": 1600, "triangles": 1_500_000, "memory": 900, "graphics": 700, "garbage": 300, "cpu_ms": 5, "gpu_ms": 7, "rules_ms": 0.5, "fps": 60}
        for _ in range(200):
            lines = []
            for _ in range(20):
                lines += rows(dict({what: value * sway.gauss(1, 0.04 if what == "fps" else 0.06) for what, value in usual.items()}, real_card=True, busy=False))
                called += bool(weight.heavier(lines[-3:]) or weight.too_heavy(lines[-3:], "computer"))
        self.assertLessEqual(called, 4, "of 4000 landings")


class TestTheRecord(NextBase):
    """tools/pulse.py keeps the record and makes the card: they say what is said here, and not something of their own."""
    def test_what_is_kept_behind_a_landing_is_held_against_the_one_before(self):
        import pulse
        for n, draws in enumerate((400, 9000), 1):
            pulse.keep(self.game, dict({k: v for k, v in LIGHT.items() if k not in ("by", "piece", "disk")}, draws=draws), "studio", "T-%04d" % n)
        self.assertEqual([e["data"]["piece"] for e in self.log() if e["type"] == "pulse.heavier"], ["T-0002"])
        card = pulse.card(self.game)
        self.assertEqual(card["beyond"], [{"number": "draws", "now": 9000, "may": weight.limits()["for"]["computer"]["takes"]["draws"]}])
        self.assertEqual((card["for"], [one["number"] for one in card["heavier"]]), ("computer", ["draws"]))
        said = "\n".join(pulse.told(self.game))
        self.assertIn("It shall run well on an ordinary computer", said)
        self.assertIn("TOO HEAVY: 9,000 things drawn one by one", said)

    def test_a_computer_that_was_too_slow_to_count_hides_no_growth(self):
        """Such a measuring has no draws and no triangles. The card and the log look past it, to the one before."""
        import pulse
        lines = rows({}, {"draws": None, "triangles": None}, {"draws": 3000})
        self.assertEqual([(one["number"], one["was"], one["now"], one["piece"]) for one in pulse.grown(lines)], [("draws", 400, 3000, "T-0003")])
        self.assertEqual([(one["what"], one["before"], one["now"], one["piece"]) for one in weight.heavier(lines)], [("draws", 400, 3000, "T-0003")])
        self.assertEqual((pulse.grown(lines[:2]), weight.heavier(lines[:2])), ([], []))


class TestThePersonsWord(NextBase):
    def setUp(self):
        super().setUp()
        self.file = self.game / "game.json"

    def says(self):
        return json.loads(self.file.read_text(encoding="utf-8")).get("for")

    def asked(self, decides=True):
        return question.ask("demo", {"title": "What shall it run on?", "about": ["demo laptop", "demo gaming"], "then": "go on", "fields": [
            {"id": "on", "label": "Your computer", "choices": [dict({"id": k, "label": k}, **({"decides": ["runs-on " + k]} if decides else {})) for k in ("laptop", "gaming")],
             "words": "may"}]}, self.game)

    def test_their_click_changes_it_and_leaves_their_line(self):
        self.assertEqual(weight.kind_of(self.game), "computer")
        self.assertTrue(on_the_page(lambda: weight.runs_on(self.game, "laptop")))
        self.assertEqual((self.says(), self.log()[-1]["type"], self.log()[-1]["actor"]), ("laptop", "pulse.for", "human"))
        self.assertFalse(on_the_page(lambda: weight.runs_on(self.game, "laptop")))

    def test_no_agent_and_no_studio_that_works_by_itself_says_it_for_them(self):
        with mock.patch.dict("os.environ", STUDIO_ROLE="tech-lead"), self.assertRaises(weight.NotThePerson):
            weight.runs_on(self.game, "gaming")
        with a_run(), self.assertRaises(weight.NotThePerson):
            weight.runs_on(self.game, "gaming")
        self.assertIsNone(self.says())

    def test_a_click_in_a_question_does_it_and_the_studio_cannot_take_the_other_one_from_it(self):
        with a_run():
            qid = self.asked()
            on_the_page(lambda: question.answer(qid, {"on": {"choice": "laptop"}}))
            self.assertEqual(self.says(), "laptop")
            with self.assertRaises(weight.NotThePerson):
                weight.runs_on(self.game, "gaming", answer=qid)
        self.assertEqual(self.says(), "laptop")

    def test_what_they_have_answered_in_words_can_be_the_ground(self):
        with a_run():
            qid = self.asked(decides=False)
            on_the_page(lambda: question.answer(qid, {"on": {"words": "My old laptop"}}))
            self.assertTrue(weight.runs_on(self.game, "laptop", answer=qid))
        self.assertEqual(self.log()[-1]["data"]["answer"], qid)

    def test_no_hand_writes_it_into_the_file(self):
        for role in ("builder", "tech-lead", "system"):
            for given in ({"content": '{"slug": "demo", "for": "gaming"}'}, {"content": '{"slug": "demo", "\\u0066or": "gaming"}'},
                          {"old_string": '{', "new_string": '{"for": "gaming", '}):
                found = protect_tests.by_hand(str(self.file), role, None, None, given)
                self.assertEqual(found and found[0], "C19", (role, given))
        text = self.file.read_text(encoding="utf-8")
        self.assertIsNone(protect_tests.by_hand(str(self.file), "tech-lead", None, None, {"content": text.replace("Demo", "Other")}))
        self.assertIsNone(protect_tests.by_hand(str(self.file), "human", None, None, {"content": '{"for": "gaming"}'}))

    def test_no_command_does_either(self):
        for who in ("tech-lead", "qa", "builder", "general-purpose"):
            for command in ("python tools/weight.py runs-on %s gaming" % self.game.as_posix(), "sed -i s/demo/x/ %s" % self.file.as_posix(),
                            "curl -s -X POST http://127.0.0.1:8765/api/pulse -d '{}'"):
                got = self.hook("shell_guard.py", {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(REPO), "agent_id": "a1", "agent_type": who})
                self.assertEqual(got.returncode, 2, (who, command, got.stderr))
        self.assertIn(("weight", "runs-on"), shell_guard.ANSWERED)


class TestTheRoute(RouteBase):
    def tell(self, body, **headers):
        status, _, raw = self.ask("POST", "/api/pulse", body, headers)
        return status, json.loads(raw)

    def test_a_click_on_the_card_changes_it(self):
        self.assertEqual(self.tell({"project": "demo", "for": "laptop"}), (200, {"ok": True, "for": "laptop"}))
        self.assertEqual(weight.kind_of(self.game), "laptop")

    def test_what_does_not_fit_or_comes_from_no_page_does_nothing(self):
        for body in ({"project": "demo", "for": "phone"}, {"project": "demo", "for": ["laptop"]}, {"project": "demo"}, {"project": "../x", "for": "laptop"}):
            self.assertEqual(self.tell(body)[0], 400, body)
        self.assertEqual(self.tell({"project": "other", "for": "laptop"})[0], 404)
        self.assertEqual(self.tell({"project": "demo", "for": "laptop"}, Origin=None)[0], 403)
        self.assertEqual(weight.kind_of(self.game), "computer")


if __name__ == "__main__":
    unittest.main()
