"""Tests for questions that somebody can answer, and only once: at most three on a card, a click that is the yes itself, sentences below it that
frighten nobody, and words about the sketch that change the plan before the first piece of it is begun (tools/question.py, C19, C25)."""
import re
import unittest

from studio_case import a_run, on_the_page
from test_dd_switch import SwitchBase
from test_nn_flow import OwnWords
from test_p_page_run import PageCase
from test_p_questions import TalkBase
import question
import running
import ticket
import wish

ASK = "The far side has a pond, so that the frog arrives somewhere."


class Sketch(SwitchBase):
    """The plan is T-0002 and T-0003, and its card asks first what should be different in the sketch."""

    def setUp(self):
        super().setUp()
        self.ticket("T-0001", "done", kind="sketch")
        self.ticket("T-0002", "ready")
        self.ticket("T-0003", "ready")

    def card(self):
        return question.ask("demo", {"title": "Shall it be built like this?", "then": "Do it.", "fields": [
            {"id": "sketch", "label": "You have played the sketch. What should be different?", "must": False},
            {"id": "plan", "label": "The plan", "words": "may", "choices": [{"id": "yes", "label": "Yes, build it"}, {"id": "change", "label": "Change something"}]}],
            "show": ["docs/spec.md", "tickets/T-0002.md", "tickets/T-0003.md"], "about": ["demo plan", "demo T-0002", "demo T-0003"]}, self.game)

    def say(self, qid, sketch="", plan=""):
        on_the_page(lambda: question.answer(qid, {"sketch": {"choice": "", "words": sketch}, "plan": {"choice": "yes", "words": plan}}))

    def test_what_they_say_of_the_sketch_changes_the_plan_before_the_first_piece_is_begun(self):
        """Their words lay unread, the first piece was built as the sketch had been, and then built again."""
        for more in ({"sketch": "The cars come too fast"}, {"plan": "And slower cars"}):
            with self.subTest(more), a_run():
                qid = self.card()
                self.say(qid, **more)
                self.assertFalse(self.begins("T-0002"))
                question.close(qid, "the cars are slower in the plan")
                self.assertTrue(self.begins("T-0002"), "the same yes holds, and nobody asks again")

    def test_a_yes_without_words_begins_at_once(self):
        with a_run():
            self.say(self.card())
            self.assertTrue(self.begins("T-0002"))

    def test_words_that_come_after_the_yes_change_the_plan_as_long_as_nobody_builds(self):
        with a_run():
            qid = self.card()
            self.say(qid)
            question.close(qid, "done")
            wid = on_the_page(lambda: wish.make("demo", "the frog should hop further", "played", "", "T-0001"))
            self.assertIn("so it belongs into the plan", self.one("wish")["how"])
            self.assertFalse(self.begins("T-0002"))
            wish.take(wid, "the frog hops further in the plan")
            self.assertTrue(self.begins("T-0002"))

    def test_once_the_first_piece_is_begun_their_words_stop_nobody(self):
        with a_run():
            qid = self.card()
            self.say(qid)
            question.close(qid, "done")
            self.ticket("T-0002", "building")
            self.emit("ticket.moved", ticket="T-0002", data={"to": "building"})
            on_the_page(lambda: wish.make("demo", "and a whale"))
            self.assertTrue(self.begins("T-0003"))


class OneYes(OwnWords):
    def points(self, rid, label=ASK):
        return question.ask("demo", {"title": "What would do your game good?", "then": "Do it.", "about": ["demo suggestions"], "fields": [
            {"id": "pond", "label": label, "words": "may", "suggest": "yes", "choices": [
                {"id": "yes", "label": "Yes, I want that", "decides": ["approve " + rid]}, {"id": "leave", "label": "Leave it", "decides": ["give-up " + rid]}]}]}, self.game)

    def click(self, qid, choice="yes", words=""):
        on_the_page(lambda: question.answer(qid, {"pond": {"choice": choice, "words": words}}))
        question.close(qid, "done")

    def test_what_they_have_clicked_is_begun_and_no_second_card_comes(self):
        rid = self.draft(ASK)
        with a_run():
            self.assertEqual(self.waits(), [rid], "without their yes it has its card")
            qid = self.points(rid)
            self.click(qid)
            self.assertEqual((self.waits(), self.now()), ([], ["request demo " + rid]))
            code, _, err = self.begin(rid)
            self.assertEqual((code, self.status(rid)["status"], self.status(rid)["agreed"]), (0, "approved", qid), err)
        self.assertIsNone(running.wishes_at_once(), "they have switched nothing, and need not")

    def test_what_they_leave_or_only_write_about_has_no_yes(self):
        for choice, words, status in (("leave", "", "rejected"), ("", "rather a lake", "draft")):
            rid = self.draft(ASK)
            with self.subTest(choice), a_run():
                self.click(self.points(rid), choice, words)
                self.assertEqual((self.begin(rid)[0], self.status(rid)["status"]), (1, status))

    def test_only_what_the_card_did_not_say_is_asked(self):
        rid = self.draft(ASK)
        with a_run():
            self.click(self.points(rid))
            self.fill(rid, needs_yes="It takes the small island out of the game.")
            self.assertEqual((self.waits(), self.begin(rid)[0], self.status(rid)["needs_yes"]), ([rid], 1, "It takes the small island out of the game."))

    def test_the_yes_is_to_the_sentence_that_they_read(self):
        """Another sentence above the button, or one that is changed after the click, is another thing."""
        rid = self.draft(ASK)
        with self.assertRaises(question.Refused):
            self.points(rid, "A pond.")
        with a_run():
            self.click(self.points(rid))
            self.put(rid, dict(self.read(rid), ask="The far side has a castle."))
            self.assertEqual((self.begin(rid)[0], self.waits()), (1, [rid]))

    def test_what_they_wrote_beside_the_yes_is_held_before_it_is_begun(self):
        rid = self.draft(ASK)
        with a_run():
            self.click(self.points(rid), words="with a duck")
            self.assertEqual(self.begin(rid)[0], 1)
            self.fill(rid, answers=self.read(rid)["answers"] + [{"question": "What did they write?", "answer": "with a duck"}])
            self.assertEqual(self.begin(rid)[0], 0)

    def test_no_agent_says_yes_for_them(self):
        rid = self.draft(ASK)
        with a_run():
            qid = self.points(rid)
            with self.assertRaises(question.Refused):
                question.answer(qid, {"pond": {"choice": "yes", "words": ""}})
            self.assertEqual((self.begin(rid)[0], self.status(rid)["status"]), (1, "draft"))

    def test_a_wish_that_the_plan_has_taken_in_is_not_called_given_up(self):
        """"This gives up "the island should feel bigger"" stood below the yes to the very plan that had it."""
        rid = self.draft(ASK)
        qid = question.ask("demo", {"title": "Shall it be built like this?", "then": "Do it.", "about": ["demo plan"], "fields": [
            {"id": "plan", "label": "The plan", "choices": [{"id": "yes", "label": "Yes, build it", "decides": ["give-up " + rid]}, {"id": "change", "label": "Change something"}]}]}, self.game)
        said = question.everything()[qid]["fields"][0]["help"]
        self.assertIn("is in the plan now", said)
        self.assertNotRegex(said, "does not come|give")


class WhatIsAsked(TalkBase):
    def fields(self, n, **more):
        return [dict({"id": "f%d" % i, "label": "How was it?"}, **more) for i in range(n)]

    def test_more_than_somebody_reads_is_refused(self):
        """A first form had twelve questions and 1500 words, and came back as it was suggested, without one word."""
        for n, text, more, why in ((4, "", {}, "3"), (1, "word " * 151, {}, "150"), (1, "", {"help": "word " * 251}, "250"), (1, "", {"label": "How many pictures a second were there?"}, "Measure it")):
            with self.subTest(why):
                self.assertIn(why, self.refused(question.ask, "demo", {"title": "How was it?", "text": text, "then": "Do it.", "fields": self.fields(n, **more)}, self.game))
        self.assertTrue(question.ask("demo", {"title": "How was it?", "text": "word " * 150, "then": "Do it.", "fields": [
            *self.fields(2), {"id": "stutter", "label": "Did it stutter anywhere?", "must": False, "words": "may"}]}, self.game))

    def test_a_longer_one_from_before_can_still_be_answered(self):
        self.assertEqual(question.problems_of({"title": "How was it?", "then": "Do it.", "fields": self.fields(question.MOST_FIELDS)}), [])

    def test_no_sentence_below_a_choice_frightens(self):
        """"With "Good enough" this is done: "Playtest: The island"." was read twice, for what is only tidied up when they have played."""
        ticket.new_ticket(self.game, "Playtest: The island", kind="playtest", acceptance=["- [ ] it is clear"], out_of_scope=["- the rest"])
        qid = self.ask({"id": "ok", "label": "Is it clear what to do?", "choices": [{"id": "yes", "label": "Good enough", "decides": ["done T-0001"]}, {"id": "no", "label": "Not yet"}]})
        self.assertEqual(question.everything()[qid]["fields"][0]["help"], "")
        said = " ".join(text for _, _, text in question.DEEDS)
        self.assertNotRegex(said, re.compile(r"\b(?:delete|remove|lost|gives? up|given up|abandon|cancel|reject|fail|not built|stop|limit|steps?)\w*\b", re.I))


class OnThePage(PageCase):
    SKETCH = "You have played the sketch. What should be different?"

    def card(self, **more):
        fields = [{"id": "sketch", "label": self.SKETCH, "must": False, "choices": [], "suggest": ""},
                  {"id": "plan", "label": "The plan", "must": True, "suggest": "yes", "choices": [{"id": i, "label": i, "means": "", "text": "", "picture": ""} for i in ("yes", "change")]}]
        q = {"id": "Q-1", "project": "demo", "title": "Like this?", "state": "open", "text": "THE WHOLE PLAN", "fields": [dict(f, help="", words="may") for f in fields], "play": "sketch",
             "about": ["demo plan"], "asked": "", "answers": {}, "said": [], "answered": "", "outcome": "", "closed": "", "seen": "x", "changed": False, "shown": []}
        view = self.studio({"state": "working"}, questions=[q], plans={"at_once": False, "begun": []}, screen=True,
                           waiting=[{"kind": "question", "game": "demo", "title": "Demo", "id": "Q-1", "text": "", "ts": "", "seen": "x"}], **more)
        view["games"][0]["sketch"] = {"state": "there", "ticket": "T-0001", "why": ""}
        return self.ask([view], """const bare = el; el = (...all) => Object.assign(bare(...all), { getBoundingClientRect: () => ({ top: 0 }) });
            unchanged = () => true; drawAnew = () => null;
            const card = questionCard({ w: studio.waiting[0], shows: [] }).flat(Infinity).filter(Boolean), words = card.map((n) => said(n)).join(" ");
            find(card, "answer/plan/yes").on.click({ detail: 0 }); find(card, "answer/send").on.click({ detail: 0 }); return [words, sent.pop()];""")[0]

    def test_what_should_be_different_in_the_sketch_is_asked_before_the_plan_is_read(self):
        words, (_, body) = self.card()
        self.assertLess(words.index(self.SKETCH), words.index("THE WHOLE PLAN"))
        self.assertEqual(body["answers"]["sketch"], {"choice": "", "words": ""}, "it can stay empty")
        self.assertEqual(body["answers"]["plan"]["choice"], "yes")

    def test_who_has_not_played_the_sketch_is_told_that_they_can_do_that_first(self):
        says = "If you have not played the sketch yet, you can do that first."
        self.assertIn(says, self.card()[0])
        self.assertNotIn(says, self.card(playing={"project": "demo", "sketch": True, "state": "closed", "since": "", "variant": "", "said": []})[0])


del OwnWords, SwitchBase, TalkBase  # their own files run them


if __name__ == "__main__":
    unittest.main()
