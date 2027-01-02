"""Tests for the switch that lets the studio begin with a plan before the person's yes to it (C19): each person sets it for their own studio."""
import json
import os
import shutil
import unittest
from unittest import mock

from studio_case import a_run, on_the_page
from test_b_server import TellBase
from test_p_page_run import PageCase
from test_p_whats_next import NextBase, YES
import experiment
import factory_common as fc
import game_map
import question
import running
import studio_events
import studio_view
import ticket
import whats_next


class SwitchBase(NextBase):
    def setUp(self):
        super().setUp()
        self.slice(planned=False)
        self.mark("slice", needed="no")
        self.rules("The ball falls.")

    def rules(self, words):
        (self.game / "docs").mkdir(exist_ok=True)
        (self.game / "docs" / "spec.md").write_text("# Spec\n%s\n" % words, encoding="utf-8")

    def switch(self, at_once=True):
        self.assertIsNone(on_the_page(lambda: running.set_plans(at_once)))

    def shown(self, title="Shall it be so?", field="plan"):
        """The question about the plan, as the run asks it: with the rules and every ticket to read."""
        tickets = [p.stem for p in sorted((self.game / "tickets").glob("T-*.md"))]
        return question.ask("demo", {"title": title, "fields": [{"id": field, "label": "Well?", "choices": YES}], "then": "do it",
                                     "show": ["docs/spec.md"] + ["tickets/%s.md" % t for t in tickets], "about": ["demo plan"] + ["demo " + t for t in tickets]}, self.game)

    def said(self, qid, say="yes", close=True):
        on_the_page(lambda: question.answer(qid, {question.everything()[qid]["fields"][0]["id"]: {"choice": say, "words": ""}}))
        if close:
            question.close(qid, "done")

    def begins(self, tid):
        """Does the ticket begin, by the tool? It is put back."""
        file = self.game / "tickets" / (tid + ".md")
        before = file.read_bytes()
        with mock.patch.object(ticket, "c1_problems", return_value=[]):
            code, _, err = self.call(ticket.main, ["move", "--project-dir", str(self.game), tid, "building"])
        file.write_bytes(before)
        self.assertEqual(code != 0, "BLOCKED [C19]" in err, err)
        return code == 0

    def begun(self):
        return whats_next.plans(self.view())["begun"]


class PlanTests(SwitchBase):
    def test_who_changes_nothing_is_asked_first(self):
        self.ticket("T-0001", "ready")
        with a_run():
            self.assertIn("Nothing is built before the yes", self.one("plan")["how"])
            self.shown()
            self.assertEqual((self.now(), self.begins("T-0001"), self.begun()), ([], False, []))
            self.assertFalse(whats_next.plans(self.view())["at_once"])

    def test_switched_on_the_studio_builds_before_the_answer(self):
        self.switch()
        self.ticket("T-0001", "backlog")
        self.ticket("T-0002", "ready")
        with a_run():
            self.assertEqual(self.now(), ["plan demo plan"])
            self.assertIn("building begins once the question is there", self.one("plan")["how"])
            self.assertFalse(self.begins("T-0002"), "nobody can read the plan yet")
            qid = self.shown()
            self.assertEqual((self.now(), self.begins("T-0002"), self.begun()), (["build demo T-0002", "sort demo T-0001"], True, [qid]))
            self.assertIn("question demo " + qid, [i["key"] for i in self.items()["waits"]], "they still see it")
            self.ticket("T-0002", "building")
            self.ticket("T-0001", "ready")
            self.assertEqual(self.now(), ["carry-on demo T-0002", "build demo T-0001"], "its text has changed with that, and the question holds all the same")
            self.said(qid, close=False)
            self.assertEqual(self.now()[0], "answered demo " + qid)
            self.assertIn("leave out what `then` says", self.one("answered")["how"])
            question.close(qid, "good")
            self.assertIn("build demo T-0001", self.now())

    def test_it_holds_for_a_question_that_stood_there_before(self):
        self.ticket("T-0001", "ready")
        with a_run():
            self.shown()
            self.assertEqual(self.now(), [])
            self.switch()
            self.assertEqual(self.now(), ["build demo T-0001"])

    def test_outside_of_a_run_the_conversation_asks_as_ever(self):
        self.switch()
        self.ticket("T-0001", "ready")
        self.assertIn("Nothing is built before the yes", self.one("plan")["how"])
        self.shown()
        self.assertEqual((self.now(), self.begun()), ([], []))

    def test_a_change_stops_what_has_not_begun_until_the_changed_plan_is_shown(self):
        self.switch()
        self.ticket("T-0001", "building")
        self.ticket("T-0002", "ready")
        with a_run():
            qid = self.shown()
            self.said(qid, "no", close=False)
            self.assertEqual((self.now(), self.begins("T-0002")), (["answered demo " + qid, "carry-on demo T-0001"], False))
            self.ticket("T-0001", "review")
            self.assertTrue(self.begins("T-0001"), "its reviewer sends it back: that is begun")
            question.close(qid, "changed")
            self.assertEqual(self.now(), ["carry-on demo T-0001", "plan demo plan"])
            same = self.shown("It cannot be done otherwise. Still so?")
            self.assertEqual((self.now(), self.begins("T-0002"), self.begun()), (["carry-on demo T-0001"], False, []), "they have said no to this very plan")
            question.close(same, "changed after all", take_back=True)
            self.rules("The ball falls slowly.")
            back = self.shown("What do you mean by slower?", field="slower")
            self.assertEqual(self.begun(), [], "to ask back is not to show the plan")
            question.close(back, "clear now", take_back=True)
            again = self.shown("And like this?")
            self.assertEqual((self.now(), self.begins("T-0002"), self.begun()), (["carry-on demo T-0001", "build demo T-0002"], True, [again]))

    def test_a_question_about_something_in_the_plan_does_not_hold_it(self):
        self.ticket("T-0001", "ready")
        with a_run():
            qid = self.shown()
            wish = self.shown("Your wish about the sketch: now or later?", field="when")
            self.assertEqual(self.now(), [], "they are asked first")
            self.switch()
            self.assertEqual((self.now(), self.begins("T-0001"), self.begun()), (["build demo T-0001"], True, [qid]))
            self.said(wish)
            self.assertEqual((self.now(), self.begun()), (["build demo T-0001"], [qid]), "what they answered there is no word about the plan")

    def test_switched_off_again_what_is_begun_goes_on_and_nothing_new_begins(self):
        self.switch()
        self.ticket("T-0001", "building")
        self.ticket("T-0002", "ready")
        with a_run():
            qid = self.shown()
            self.switch(False)
            self.assertEqual((self.now(), self.begins("T-0002"), self.begun()), (["carry-on demo T-0001"], False, []))
            self.ticket("T-0001", "qa")
            self.assertEqual(self.now(), ["carry-on demo T-0001"])
            self.assertTrue(self.begins("T-0001"))
            question.close(qid, "out of date", take_back=True)
            self.assertFalse(self.begins("T-0002"), "what was built meanwhile is no yes")
            self.said(self.shown())
            self.assertTrue(self.begins("T-0002"))

    def test_rules_that_changed_after_they_saw_the_plan_are_shown_anew_first(self):
        self.switch()
        self.ticket("T-0001", "ready")
        with a_run():
            qid = self.shown()
            self.rules("The ball flies.")
            self.assertEqual((self.now(), self.begins("T-0001")), (["answered demo " + qid], False))

    def test_an_answer_to_the_plan_is_none_about_how_its_tickets_went(self):
        self.switch()
        self.ticket("T-0001", "blocked")
        with a_run():
            qid = self.shown()
            self.emit("ticket.moved", ticket="T-0001", data={"to": "blocked"})
            self.said(qid)
            self.assertEqual(self.now(), ["blocked demo T-0001"])

    def test_what_is_theirs_still_waits(self):
        self.switch()
        self.ticket("T-0001", "ready")
        self.experiment("E-0001", "draft")
        game = ["--project-dir", str(self.game)]
        with a_run():
            self.shown()
            for tool, words in ((experiment.main, ["approve", *game, "E-0001"]), (ticket.main, ["move", *game, "T-0001", "blocked", "--given-up"]),
                                (game_map.main, ["mark", *game, "controls", "needed"]),
                                (studio_events._cli, ["emit", "--type", "gate.decided", "--project", "demo", "--summary", "x", "--set", "gate=slice", "--set", "decision=approve"])):
                code, _, err = self.call(tool, words)
                self.assertTrue(code and "BLOCKED" in err, (words, code, err))


class SecondDecisionTests(SwitchBase):
    """After the yes to the game itself the studio comes to the second decision without needing anything more."""
    def setUp(self):
        super().setUp()
        self.mark("slice", done=False, only=["controls", "one-round"])
        self.ticket("T-0001", "done", part="controls")
        self.ticket("T-0002", "ready", kind="playtest", part="one-round")

    def test_the_gate_stands_beside_what_they_are_asked_after_playing(self):
        self.switch()
        with a_run():
            self.shown()
            self.assertEqual(self.now(), ["play demo T-0002", "gate demo slice"])
            self.ask("demo T-0002", "demo controls", "demo one-round", title="How was it to play?")
            self.assertEqual(self.now(), ["gate demo slice"])
            self.ticket("T-0003", "blocked", part="controls")
            self.assertNotIn("gate demo slice", self.now(), "something that was planned is not built")

    def test_nor_does_what_the_first_stage_lacks_hold_it(self):
        self.switch()
        self.mark("concept", done=False, only=["kill-criteria"])
        with a_run():
            self.shown()
            self.ask("demo kill-criteria", "demo concept", title="When would you stop?")
            self.assertIn("gate demo slice", self.now())

    def test_one_ticket_can_build_parts_that_it_does_not_name(self):
        """So it was in a real run: one ticket built the whole round, and the map called the other parts "not started" until the person had played."""
        self.switch()
        self.mark("slice", done=False, only=["on-screen-info"])
        with a_run():
            self.shown()
            self.ticket("T-0003", "building")
            self.ask("demo T-0002", "demo controls", "demo one-round", title="How was it to play?")
            self.assertEqual(self.now(), ["carry-on demo T-0003", "start demo on-screen-info"])
            self.ask("demo on-screen-info", title="Is it good enough like this?")
            self.assertEqual(self.now(), ["carry-on demo T-0003"], "a ticket that names no part is not built yet")
            self.ticket("T-0003", "done")
            self.assertEqual(self.now(), ["gate demo slice"])

    def test_who_is_asked_first_gets_it_after_that(self):
        with a_run():
            self.said(self.shown())
            self.emit("ticket.moved", ticket="T-0001", data={"from": "qa", "to": "done"})
            self.assertEqual(self.now(), ["play demo T-0002"])


class TheirsTests(SwitchBase):
    def switched(self):
        return [(e["actor"], e["control"], e["data"]) for e in self.log() if e["type"] == "plans.set"]

    def test_only_the_person_sets_it(self):
        def tries(why):
            for how in ("at-once", "ask-first"):
                code, _, err = self.call(running.main, ["plans", how])
                self.assertEqual((code, err[:13], self.switched()), (1, "BLOCKED [C19]", []), why)
        for role in ("system", "designer", "tech-lead", "builder", "qa", "producer", "reviewer"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                tries(role)
        with a_run():
            tries("the conversation of a run")
        for actor in ("human", "qa"):
            self.assertEqual(self.call(studio_events._cli, ["emit", "--type", "plans.set", "--actor", actor, "--summary", "x", "--data", '{"at_once": true}'])[0], 2)
        fc.emit("plans.set", "x", actor="qa", data={"at_once": True})
        fc.emit("plans.set", "x", actor="human", data={"at_once": "yes"})
        self.assertIsNone(running.plans_at_once())

    def test_no_switch_of_the_persons_can_be_written_into_the_log_by_hand(self):
        """Each has one tool that writes it, on the person's own word. A line that somebody makes up with `emit` would count like theirs."""
        for kind in ("wishes.set", "awake.set", "photos.set", "numbers.set", "calls.set", "quiet.set", "pulse.for", "pulse.measured"):
            code, _, err = self.call(studio_events._cli, ["emit", "--type", kind, "--actor", "human", "--summary", "x", "--data", '{"on": true}'])
            self.assertEqual((code, "`emit` never does" in err), (2, True), kind)
        self.assertFalse(running.photos())

    def test_their_word_in_a_conversation_stands_in_the_log_and_waits_to_be_saved(self):
        self.assertEqual(self.call(running.main, ["plans", "at-once"])[0], 0)
        self.assertEqual(self.call(running.main, ["plans", "at-once"])[0], 0)
        self.assertEqual(self.switched(), [("human", "C19", {"at_once": True})], "once said is said")
        self.assertTrue(studio_view._decided(next(e for e in self.log() if e["type"] == "plans.set")))
        self.assertEqual([p.name for p in self.root.rglob("*") if "plans" in p.name], [], "no file says it")

    def test_the_later_word_counts_when_git_has_put_two_logs_together(self):
        self.switch()
        self.switch(False)
        kept, copy, _ = fc.log_files()
        if copy and copy.exists():
            copy.unlink()
        lines = kept.read_bytes().splitlines(keepends=True)
        kept.write_bytes(b"".join(reversed(lines)))  # the one from the cloud stands behind the one from home, or before it
        self.assertIs(running.plans_at_once(), False)
        kept.write_bytes(b"".join(lines))
        self.assertIs(running.plans_at_once(), False)

    def test_it_holds_for_every_game_also_for_one_that_comes_later(self):
        self.switch()
        asked = [{"id": "Q-1", "project": "later", "state": "open", "answered": "", "asked": "1", "about": ["later plan"], "show": ["docs/spec.md"], "texts": {}, "fields": [
            {"id": "plan", "choices": [{"id": "yes"}]}]}]
        with mock.patch.object(question, "changed", return_value=[]):
            self.assertTrue(whats_next.may_begin(asked, "later", []))
            self.switch(False)
            self.assertFalse(whats_next.may_begin(asked, "later", []))


class ServerTests(TellBase):
    def asked(self, title):
        qid = question.ask("demo", {"title": title, "about": ["demo plan"], "then": "x", "fields": [{"id": "plan", "label": "The plan", "words": "may", "choices": YES}]})
        return qid, question.everything()[qid]["seen"]

    def answer(self, say, **more):
        qid, seen = self.asked("Like this? %s %s" % (say, more))
        return self.tell("answer", dict({"question": qid, "answers": {"plan": {"choice": say, "words": "x"}}, "seen": seen}, **more))

    def test_the_tick_counts_with_the_yes_and_does_nothing_without_it(self):
        self.assertEqual((self.answer("yes"), running.plans_at_once()), ((200, {"ok": True}), None))
        self.assertEqual((self.answer("no", at_once=True), running.plans_at_once()), ((200, {"ok": True}), None))
        self.assertEqual((self.answer("yes", at_once="yes"), running.plans_at_once()), ((400, {"error": "invalid at_once"}), None))
        self.assertEqual((self.answer("yes", at_once=True), running.plans_at_once()), ((200, {"ok": True, "at_once": True}), True))
        qid, _ = self.asked("One more")
        self.assertEqual(self.tell("answer", {"question": qid, "answers": {"plan": {"choice": "yes"}}, "seen": "0" * 64, "at_once": True})[1].get("at_once"), None)

    def test_the_button_sets_it_both_ways_and_only_from_the_page(self):
        for headers in ({"Origin": None}, {"Origin": "http://evil.example"}):
            self.assertEqual((self.tell("run", {"do": "plans-at-once"}, **headers)[0], running.plans_at_once()), (403, None))
        for do, at_once in (("plans-at-once", True), ("plans-ask-first", False)):
            self.assertEqual((self.tell("run", {"do": do}), running.plans_at_once()), ((200, {"ok": True}), at_once))


class PageTests(PageCase):
    switched = "null"

    def card(self, at_once, begun=(), stage="ready", press=""):
        q = {"id": "Q-1", "project": "demo", "title": "Like this?", "state": "open", "text": "", "fields": [
            {"id": "plan", "label": "The plan", "help": "", "must": True, "suggest": "yes", "words": "may", "choices": [dict(c, means="", text="", picture="") for c in YES]}],
            "play": "", "about": ["demo plan"], "asked": "", "answers": {}, "said": [], "answered": "", "outcome": "", "closed": "", "seen": "x", "changed": False, "shown": []}
        view = self.studio({"state": "working"}, questions=[q], plans={"at_once": at_once, "begun": list(begun)},
                           waiting=[{"kind": "question", "game": "demo", "title": "Demo", "id": "Q-1", "text": "", "ts": "", "seen": "x"}])
        view["game"]["demo"]["tickets"]["list"] = [dict(id="T-0001", stage=stage, kind="code", title="Jump", request_ref="", experiment_ref="", part="")]
        return self.ask([view], """const bare = el; el = (...all) => Object.assign(bare(...all), { getBoundingClientRect: () => ({ top: 0 }) });
            unchanged = () => true; drawAnew = () => null; const card = questionCard({ w: studio.waiting[0], shows: [] }).flat(Infinity).filter(Boolean);
            for (const key of %s) if (key === "PLANS") { studio.plans = %s; drawn("plans"); } else find(card, key).on.click({ detail: 0 }); const seen = (n) => n.hidden ? "" : n.kids ? n.kids.map(seen).join("") : String(n.textContent ?? n); return [card.map(seen).join(""), sent];""" % (json.dumps(press or []), self.switched))[0]

    def test_the_tick_goes_only_with_the_yes(self):
        tick, yes, no, send = "answer/at-once", "answer/plan/yes", "answer/plan/no", "answer/send"
        words, _ = self.card(False)
        self.assertIn("From now on, begin with a plan at once, without waiting for my yes", words)
        self.assertNotIn("The studio has begun", words)
        for press, goes in (([tick, yes, send], True), ([yes, send], None), ([tick, no, send], None), ([tick, tick, yes, send], None)):
            (_, body), = self.card(False, press=press)[1]
            self.assertEqual(body.get("at_once"), goes, press)

    def test_the_card_says_by_itself_that_the_studio_has_begun(self):
        for stage, says in (("building", "The studio has begun with this plan already."), ("ready", "The studio begins with this plan now.")):
            words, _ = self.card(True, ["Q-1"], stage)
            self.assertIn(says, words)
            self.assertNotIn("From now on, begin", words)
        self.assertNotIn("with this plan", self.card(True)[0], "it is the one that they said no to")

    def test_an_open_card_says_it_too_as_soon_as_the_button_was_pressed(self):
        self.switched = '{"at_once": true, "begun": ["Q-1"]}'
        words, ((_, body),) = self.card(False, press=["answer/at-once", "answer/plan/yes", "PLANS", "answer/send"])
        self.assertIn("The studio begins with this plan now.", words)
        self.assertNotIn("From now on, begin", words)
        self.assertNotIn("at_once", body)

    def test_the_switch_is_always_there_and_says_what_it_means_before_it_is_pressed(self):
        code = "const d = drawn('plans'); find(d, 'plans/set').on.click({ detail: 0 }); return [said(d), sent.pop()];"
        off, on = self.ask([self.studio(None, plans={"at_once": at_once, "begun": []}) for at_once in (False, True)], code)
        self.assertIn("builds nothing of it before your yes", off[0])
        self.assertIn("its plan: how the game works, and what is built first", off[0])
        self.assertIn("You can take this back here at any time", off[0])
        self.assertIn("begins with the plan of a game at once", on[0])
        for words, _ in (off, on):
            for part in ("You still see each plan here", "some of the work was for nothing", "The four big decisions and experiments still wait for your yes"):
                self.assertIn(part, words)
        self.assertEqual([off[1], on[1]], [["/api/run", {"do": "plans-at-once"}], ["/api/run", {"do": "plans-ask-first"}]])
        self.assertEqual(self.ask([self.studio()], "return drawn('plans');"), [None], "an older server knows nothing of it")


if __name__ == "__main__":
    unittest.main()
