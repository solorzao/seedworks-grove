"""Tests for one visit that is enough: the person's own words need no second yes once they have decided that (C19, C25), what they said before their
yes to the plan belongs into the plan, and the parts of the next stage are asked about beside the card of this one."""
import json
import unittest

from studio_case import a_run, on_the_page
from test_b_server import TellBase
from test_dd_switch import SwitchBase
from test_p_page_run import PageCase
from test_p_whats_next import NextBase, YES
import question
import request
import running
import studio_events
import studio_view
import whats_next
import wish


class OwnWords(NextBase):
    SAID = "Two things: the island should feel bigger, with something far away. And more of the evening, please."

    def setUp(self):
        super().setUp()
        self.slice()
        self.mark("slice", needed="no")

    def switch(self, at_once=True):
        self.assertIsNone(on_the_page(lambda: running.set_wishes(at_once)))

    def wish(self, text=SAID, **more):
        wid = on_the_page(lambda: wish.make("demo", text, **more))
        wish.take(wid, "it is being written out")
        return wid

    def draft(self, ask="The island should feel bigger, with something far away.", **more):
        rid = self.new(ask, **more)
        self.fill(rid)
        return rid

    def begin(self, rid):
        return self.cli("begin", "--project-dir", str(self.game), rid)

    def status(self, rid):
        return next(r for r in self.view()["game"]["demo"]["requests"]["list"] if r["id"] == rid)

    def waits(self):
        return [w["id"] for w in self.view()["waiting"] if w["kind"] == "request"]


class WishTests(OwnWords):
    def test_who_has_chosen_nothing_is_asked_first_also_with_plans_at_once(self):
        """Nobody gets more than they have chosen: the switch for plans says nothing about wishes."""
        on_the_page(lambda: running.set_plans(True))
        self.wish()
        rid = self.draft()
        with a_run():
            self.assertEqual((self.waits(), self.now()), ([rid], []))
            code, _, err = self.begin(rid)
            self.assertEqual((code, "has not decided" in err, self.status(rid)["status"]), (1, True, "draft"))
        self.assertEqual((running.plans_at_once(), running.wishes_at_once()), (True, None))

    def test_their_own_words_go_into_work_without_a_card(self):
        self.switch()
        wid = self.wish()
        rid = self.draft()
        with a_run():
            self.assertEqual((self.waits(), self.now()), ([], ["request demo " + rid]))
            self.assertIn("request.py begin --project-dir", self.one("request")["how"])
            code, out, err = self.begin(rid)
            self.assertEqual(code, 0, err)
            self.assertIn("%s: begun" % rid, out)
            self.assertEqual((self.status(rid)["status"], self.status(rid)["begun"]), ("approved", True))
            self.assertEqual(self.now(), ["sort demo T-0001"])
        last = [e for e in studio_view.sound_events() if e["type"] == "request.approved"][-1]
        self.assertEqual((last["actor"], last["data"]["words"]), ("system", wid), "the log does not say that they clicked")
        self.assertEqual(self.cli("check", "--project-dir", str(self.game))[0], 0)
        self.assertIsNone(running.plans_at_once(), "and the plans go as before")

    def test_what_costs_or_gives_up_something_waits_for_them_in_plain_words(self):
        """The switch is about a second question to the same words, and not about money, or about what is there already."""
        self.switch()
        self.wish()
        rid = self.draft()
        for said, why in (("It takes the small island out of the game.", "It takes the small island out of the game."), ("", "nobody has written down"), (None, "nobody has written down")):
            req = self.fill(rid, needs_yes=said)
            if said is None:  # a draft from before there was this field
                del req["needs_yes"]
                self.put(rid, req)
            with a_run():
                self.assertEqual(self.status(rid)["goes"], False)
                code, _, err = self.begin(rid)
                self.assertEqual((code, why in err, self.status(rid)["status"]), (1, True, "draft"), err)
        self.fill(rid, needs_yes="It takes the small island out of the game.")
        with a_run():
            self.assertEqual((self.waits(), self.status(rid)["needs_yes"]), ([rid], "It takes the small island out of the game."))
        self.fill(rid, goal="Everybody sends their island to others over the internet", needs_yes="nothing")
        with a_run():
            self.assertIn('its text says "internet"', self.begin(rid)[2])
        self.fill(rid, needs_yes="Nothing.")
        with a_run():
            self.assertEqual(self.begin(rid)[0], 0)
        req = self.read(rid)
        self.assertIsNone(request.request_schema.approval_fault(req))
        self.assertIsNotNone(request.request_schema.approval_fault(dict(req, needs_yes="It costs money")), "it is part of what they have said yes to")

    def test_a_nothing_does_not_hide_that_their_words_ask_for_money_or_take_something_away(self):
        """Whoever writes the request out may be wrong about it, and then only its text is left to say so."""
        self.switch()
        for ask, named in (("Please buy a real recording for the evening.", "Please buy"), ("Use a paid voice for the keeper.", "paid"),
                           ("Save my best number on a website.", "website"), ("Take the small island out of the game.", "Take the small island out of the game"),
                           ("Please take the fog out.", "take the fog out"), ("Remove the boat.", "Remove"), ("Make it a racing game instead.", "instead")):
            self.wish(ask)
            rid = self.draft(ask)
            self.fill(rid, needs_yes="nothing")
            with a_run():
                self.assertIn('its text says "%s", so it may ' % named, self.status(rid)["needs_yes"])
                self.assertEqual((rid in self.waits(), self.status(rid)["goes"], self.begin(rid)[0]), (True, False, 1), ask)
        for ask in ("The evening should last longer.", "The boat should go out to sea.", "The fox takes the lamp out of its bag and buys bread."):
            self.wish(ask)
            rid = self.draft(ask)
            self.fill(rid, needs_yes="None.", choice=dict(self.read(rid)["choice"], reason="The online pages could not be opened"))
            with a_run():
                self.assertEqual((self.status(rid)["needs_yes"], self.begin(rid)[0]), ("", 0), ask)

    def test_a_new_draft_is_not_ready_before_somebody_has_answered_what_it_costs(self):
        rid = self.draft()
        self.assertTrue(self.status(rid)["ready"])
        self.fill(rid, needs_yes="")
        self.assertIn("'needs_yes' must say in one plain sentence what of it costs money", " ".join(self.status(rid)["not_ready"]))

    def test_what_the_studio_has_put_in_itself_is_said_and_refused_by_nobody(self):
        self.switch()
        self.wish()
        rid = self.draft()
        self.fill(rid, goal="The island is bigger, and a dragon sleeps on the mountain", done_when=[
            {"outcome": "The dragon wakes when somebody comes near", "check": "sim-test", "evidence": "a test"},
            {"outcome": "From the jetty one sees the mountain", "check": "godot-test", "evidence": "a picture"}])
        (self.game / "docs" / "spec.md").write_text("The boat lands at the jetty.\n", encoding="utf-8")
        self.assertEqual(self.status(rid)["added"], ["dragon", "mountain"])
        self.assertIn("their words do not name: dragon, mountain", self.cli("check", "--project-dir", str(self.game), rid)[1])
        with a_run():
            self.assertEqual(self.begin(rid)[0], 0)
        self.assertEqual([e["data"]["added"] for e in studio_view.sound_events() if e["type"] == "request.approved"], [["dragon", "mountain"]])
        self.assertEqual(self.status(rid)["added"], ["dragon", "mountain"], "no card has asked them, so the page says it where it is built")

    def test_what_they_chose_with_a_click_and_what_they_wrote_beside_it_are_their_words(self):
        self.switch()
        qid = question.ask("demo", {"title": "How shall it look?", "about": ["demo real-look"], "then": "x", "fields": [{"id": "look", "label": "Which one?", "words": "may", "choices": [
            {"id": "a", "label": "Golden lamplight"}, {"id": "b", "label": "Blue hour"}]}]})
        on_the_page(lambda: question.answer(qid, {"look": {"choice": "a", "words": "I like the warm light on the snow."}}))
        question.close(qid, "done")
        ids = [self.draft(ask) for ask in ("Golden lamplight. I like the warm light on the snow.", "Golden lamplight", "Blue hour", "Golden lamplight, and a dragon")]
        with a_run():
            self.assertEqual([self.status(rid)["goes"] for rid in ids], [True, True, False, False])
            self.assertEqual(sorted(self.waits()), sorted(ids[2:]))
            self.assertEqual(self.begin(ids[3])[0], 1)

    def test_a_note_at_a_gate_is_a_word_of_theirs_and_what_an_agent_wrote_is_none(self):
        self.switch()
        self.emit("gate.decided", actor="human", data={"gate": "slice", "decision": "reject", "note": "The dark comes too fast."})
        self.emit("wish.made", actor="designer", data={"wish": "W-aaaaaa", "kind": "wish", "text": "A red ball", "title": "", "about": ""})
        ours, theirs = self.draft("A red ball"), self.draft("The dark comes too fast.")
        with a_run():
            self.assertEqual([self.status(i)["goes"] for i in (ours, theirs)], [False, True])

    def test_what_the_studio_suggests_and_what_takes_something_back_waits_for_them(self):
        self.switch()
        qid = question.ask("demo", {"title": "What would do it good?", "about": ["demo suggestions"], "then": "x", "fields": [
            {"id": "far", "label": "Far flowers hold three grains", "words": "may", "choices": YES + [{"id": "more", "label": "Far flowers hold three grains"}]}]})
        on_the_page(lambda: question.answer(qid, {"far": {"choice": "more", "words": "And a red one."}}))
        question.close(qid, "done")
        offered, own = self.draft("Far flowers hold three grains"), self.draft("And a red one.")
        file = self.game / "requests" / (own + ".json")
        with a_run():
            self.assertEqual([self.status(i)["goes"] for i in (offered, own)], [False, True])
            said = json.loads(file.read_text(encoding="utf-8"))
            for more in ({"gives": ["Assets/Game/Frame.cs"]}, {"supersedes": "R-0009"}):
                self.assertEqual(request.words_of(dict(said, **more), studio_view.sound_events()), "", more)

    def test_it_holds_only_while_the_studio_works_by_itself_and_not_while_it_is_held(self):
        self.switch()
        self.wish()
        rid = self.draft()
        self.assertEqual((self.waits(), self.begin(rid)[0]), ([rid], 1), "the conversation asks as ever")
        with a_run():
            self.assertEqual(self.waits(), [])
            on_the_page(running.pause)
            self.assertEqual(self.waits(), [rid])
            on_the_page(running.go_on)
            self.switch(False)
            self.assertEqual((self.waits(), self.begin(rid)[0]), ([rid], 1))

    def test_they_can_stop_it_and_the_same_words_are_asked_about_then(self):
        self.switch()
        self.wish()
        rid = self.draft()
        with a_run():
            self.assertEqual(self.begin(rid)[0], 0)
            code, _, err = self.cli("reject", "--project-dir", str(self.game), rid)
            self.assertNotEqual(code, 0, "no agent and no conversation of a run stops it in their name")
            self.ticket("T-0001", "building", request=rid)
            code, out, err = on_the_page(lambda: self.cli("reject", "--project-dir", str(self.game), rid, "--expect", self.status(rid)["seen"], "--reason", "I meant a longer way."))
            self.assertEqual(code, 0, err)
            self.assertIn("blocked T-0001", out)
            view = self.view()
            self.assertEqual(({t["stage"] for t in view["game"]["demo"]["tickets"]["list"]}, self.status(rid)["status"]), ({"blocked"}, "rejected"))
            again, meant = self.draft(), self.draft("I meant a longer way.")
            self.assertEqual([self.status(i)["goes"] for i in (again, meant)], [False, True], "what they meant instead is a word of its own")
        self.assertEqual([w["text"] for w in wish.read(studio_view.sound_events()).values()][-1], "I meant a longer way.")
        self.assertEqual(self.cli("check", "--project-dir", str(self.game))[0], 0)

    def test_half_a_sentence_of_theirs_is_no_word_of_theirs(self):
        """Out of "I do not want a dragon" nobody may take "a dragon"."""
        self.switch()
        self.wish("I do not want a red ball. Please never make the island bigger! Yes. Not these: a shop, a dragon. Two things: more snow on the roofs; and a far bell.")
        events = studio_view.sound_events()
        for ask in ("a red ball", "want a red ball", "make the island bigger", "a shop, a dragon", "yes", "Yes.", "more snow"):
            self.assertEqual(request.words_of({"ask": ask}, events), "", ask)
        for ask in ("More snow on the roofs", "Two things: more snow on the roofs. And a far bell.", "I do not want a red ball"):
            self.assertTrue(request.words_of({"ask": ask}, events), ask)

    def test_what_they_stopped_does_not_come_back_out_of_an_older_wish_with_the_same_words(self):
        self.switch()
        self.wish()
        self.wish()
        rid = self.draft()
        with a_run():
            self.assertEqual(self.begin(rid)[0], 0)
            on_the_page(lambda: self.cli("reject", "--project-dir", str(self.game), rid))
            again = self.draft()
            self.assertEqual((self.status(again)["goes"], self.begin(again)[0]), (False, 1))
            self.wish()
            self.assertTrue(self.status(again)["goes"], "they have said it once more, after their no")

    def test_nothing_is_begun_while_they_hold_the_studio(self):
        self.switch()
        self.wish()
        rid = self.draft()
        with a_run():
            on_the_page(running.pause)
            code, _, err = self.begin(rid)
            self.assertEqual((code, "holds the studio" in err, self.status(rid)["status"]), (1, True, "draft"))

    def test_an_agent_that_builds_what_was_stopped_is_ended(self):
        self.switch()
        self.wish()
        rid = self.draft()
        with a_run():
            self.begin(rid)
            self.emit("agent.started", actor="builder", ticket="T-0001", data={"agent_id": "b1", "session_id": "me-1"})
            on_the_page(lambda: self.cli("reject", "--project-dir", str(self.game), rid))
            view = self.view()
            view["studio"].update(unsaved=1, taken_out=0)
            view["working"] = [{"project": "demo", "role": "builder", "ticket": "T-0001", "quiet": False, "since": ""}]
            self.assertIn("They have stopped what T-0001 is for: end the builder agent", whats_next.items(view)["now"][0]["how"])

    def test_what_has_their_click_or_is_built_cannot_be_stopped_so(self):
        rid = self.approved()
        self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid)[0], 1)
        self.switch()
        self.wish()
        mine = self.draft()
        with a_run():
            self.begin(mine)
            for t in self.status(mine)["tickets"]:
                self.ticket(t, "done", request=mine)
            code, _, err = on_the_page(lambda: self.cli("reject", "--project-dir", str(self.game), mine))
            self.assertEqual((code, "is built already" in err), (1, True))

    def test_only_the_person_sets_it(self):
        with a_run():
            for how in ("at-once", "ask-first"):
                code, _, err = self.call(running.main, ["wishes", how])
                self.assertEqual((code, "BLOCKED [C19]" in err), (1, True))
        for actor in ("human", "system"):
            self.assertEqual(self.call(studio_events._cli, ["emit", "--type", "wishes.set", "--actor", actor, "--summary", "x", "--data", '{"at_once": true}'])[0], 2)
        self.emit("wishes.set", actor="qa", data={"at_once": True})
        self.assertIsNone(running.wishes_at_once())
        self.assertEqual(self.call(running.main, ["wishes", "at-once"])[0], 0)
        self.assertEqual((running.wishes_at_once(), running.plans_at_once()), (True, None))


class BeforeThePlansYes(SwitchBase):
    BELONGS = "so it belongs into the plan"

    def test_words_from_before_the_first_builder_go_into_the_plan_without_a_question(self):
        self.ticket("T-0001", "ready")
        qid = self.shown()
        on_the_page(lambda: wish.make("demo", "the island should feel bigger", "played", "", "T-0001"))
        self.assertNotIn(self.BELONGS, self.one("wish")["how"], "the plan has no yes yet")
        self.said(qid)
        self.assertIn(self.BELONGS, self.one("wish")["how"])
        on_the_page(lambda: wish.make("demo", "and a boat"))
        self.assertEqual([self.BELONGS in i["how"] for i in self.items()["now"] if i["kind"] == "wish"], [True, True], "nobody has begun to build it")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "building"})
        on_the_page(lambda: wish.make("demo", "and a whale"))
        whale, = (i for i in self.items()["now"] if i["kind"] == "wish" and "a whale" in i["text"])
        self.assertNotIn(self.BELONGS, whale["how"], "from here on it is a wish as every other")
        self.ticket("T-0001", "done")
        self.assertNotIn(self.BELONGS, self.one("wish")["how"], "what was planned is there")


class OneVisit(NextBase):
    def test_the_parts_of_the_next_stage_stand_beside_the_card_of_this_one(self):
        self.slice()
        self.mark("slice")
        self.gate("slice")
        self.assertEqual(self.now(), ["parts demo milestone"])
        self.assertIn("nothing of it is built before", self.one("parts")["how"])
        self.settle("demo milestone")
        self.assertEqual(self.now(), [])
        self.gate("slice", "approve")
        self.assertNotIn("parts", [i["kind"] for i in self.items()["now"]], "they have answered it already")

    def test_what_they_have_said_already_is_read_back_in_one_field(self):
        """Three of eight questions about the parts had been answered in the first form."""
        self.slice()
        self.mark("slice")
        self.gate("slice")
        says = 'The first field is "These belong to your game, as you have said"'
        self.assertIn(says, self.one("parts")["how"])
        self.gate("slice", "approve")
        self.assertIn(says, self.one("parts")["how"])

    def test_the_first_stage_asks_nothing_of_the_second_beside_it(self):
        self.mark("concept")
        self.gate("concept")
        self.assertEqual(self.now(), [], "the plan comes first")


class ServerTests(TellBase):
    def test_the_button_sets_it_both_ways_and_only_from_the_page(self):
        self.assertEqual((self.tell("run", {"do": "wishes-at-once"}, Origin="http://evil.example")[0], running.wishes_at_once()), (403, None))
        for do, at_once in (("wishes-at-once", True), ("wishes-ask-first", False)):
            self.assertEqual((self.tell("run", {"do": do}), running.wishes_at_once(), running.plans_at_once()), ((200, {"ok": True}), at_once, None))


class PageTests(PageCase):
    def begun(self, code, stage="building", begun=True):
        view = self.studio({"state": "working"}, plans={"at_once": False, "wishes": True, "begun": []})
        view["game"]["demo"]["requests"]["list"] = [dict(id="R-0001", status="approved", begun=begun, ask="the island should feel bigger", goal="A far hill that one can walk to", seen="5e", tickets=["T-0001", "T-0002"])]
        view["game"]["demo"]["tickets"]["list"] = [dict(id=i, stage=s, kind=k, title="x", request_ref="R-0001", experiment_ref="", part="") for i, s, k in (("T-0001", stage, "code"), ("T-0002", "backlog", "playtest"))]
        return self.ask([view], "const bare = el; el = (...all) => Object.assign(bare(...all), { getBoundingClientRect: () => ({ top: 0 }) });\n" + code)[0]

    def test_the_page_says_what_is_built_of_their_words_and_they_can_stop_it(self):
        words, asked, went = self.begun("""const d = drawn('begun'), words = said(d); find(d, 'begun/demo/R-0001').on.click({ detail: 0 });
            const asked = said(d); find(d, 'begun/demo/R-0001/sure').on.click({ detail: 0 }); return [words, asked, sent.pop()];""")
        for part in ("the island should feel bigger", "A far hill that one can walk to", "It is being built.", "That is not what I meant"):
            self.assertIn(part, words)
        self.assertIn("What is in the game already stays", asked)
        self.assertEqual(went, ["/api/request", {"project": "demo", "request": "R-0001", "decision": "reject", "reason": "", "seen": "5e"}])

    def test_what_is_built_or_has_their_click_does_not_stand_there(self):
        self.assertIsNone(self.begun("return drawn('begun');", stage="done"))
        self.assertIsNone(self.begun("return drawn('begun');", begun=False))

    def test_the_switch_says_what_it_means_before_it_is_pressed(self):
        code = "const d = drawn('plans'); find(d, 'wishes/set').on.click({ detail: 0 }); return [said(d), sent.pop()];"
        off, on = self.ask([self.studio(None, plans={"at_once": False, "wishes": wishes, "begun": []}) for wishes in (False, True)], code)
        self.assertIn("asks you once more before it builds it", off[0])
        self.assertIn("at once. The page shows what it is, and you can stop it there", on[0])
        for words, _ in (off, on):
            self.assertIn("What the studio suggests by itself, what costs money and what gives something up is still asked first.", words)
        self.assertEqual([off[1], on[1]], [["/api/run", {"do": "wishes-at-once"}], ["/api/run", {"do": "wishes-ask-first"}]])
        self.assertNotIn("your own wishes", self.ask([self.studio(None, plans={"at_once": False, "begun": []})], "return said(drawn('plans'));")[0], "an older server knows nothing of it")


if __name__ == "__main__":
    unittest.main()
