"""Tests for what the person's click does by itself: `decides` and `outcome` of a choice (tools/question.py; C19, C28, C12, C25, C27)."""
import json
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import a_run, on_the_page  # noqa: E402
from test_p_questions import TalkBase  # noqa: E402
import demo_studio  # noqa: E402
import factory_common as fc  # noqa: E402
import game_map  # noqa: E402
import map_schema  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import whats_next  # noqa: E402

PART = "first-minute"
GOOD = {"id": "yes", "label": "Good enough", "decides": ["done " + PART], "outcome": "This part is done."}
NOT_YET = {"id": "no", "label": "Not yet"}


def one(*choices, fid="part", **more):
    return dict({"id": fid, "label": "Is it good enough?", "help": "What it takes.", "words": "may", "choices": list(choices or (GOOD, NOT_YET))}, **more)


class ClickBase(TalkBase):
    def setUp(self):
        super().setUp()
        (self.root / "catalog").mkdir(exist_ok=True)
        (self.root / "catalog" / "game-map.json").write_bytes((REPO / "catalog" / "game-map.json").read_bytes())
        game_map.mark(self.game, PART, "needed")

    def ask(self, *fields, **changes):
        return super().ask(*fields, **dict({"about": [], "title": "Is this part good enough?"}, **changes))

    def click(self, qid, words="", **choices):
        """The person answers on the page."""
        return on_the_page(lambda: question.answer(qid, {fid: {"choice": choice, "words": words} for fid, choice in choices.items()}))

    def part(self, part=PART):
        return map_schema.read_game_map(self.game)[0]["parts"][part]

    def state(self, qid):
        return question.everything()[qid]["state"]

    def of(self, kind, **data):
        return [e for e in self.log() if e["type"] == kind and data.items() <= e["data"].items()]

    def to_play(self, title="Play the first minute", part=PART):
        return ticket.new_ticket(self.game, title, kind="playtest", part=part, acceptance=["- [ ] it is clear"], out_of_scope=["- the rest"])

    def meta(self, tid):
        return records.split_front_matter(records.read_text(self.game / "tickets" / (tid + ".md")))

    def busy(self):
        """Another program holds the map for as long as this is open."""
        return mock.patch.object(game_map, "_save", side_effect=records.Busy("another program has it"))


class WhatAClickDoes(ClickBase):
    def test_a_part_is_done_with_the_click_and_the_question_closes_itself(self):
        qid = self.ask(one())
        with a_run():
            self.click(qid, part="yes")
            self.assertEqual(self.part()["done"]["stage"], map_schema.part_by_id(map_schema.load_map(), PART)["stage"])
            done = self.of("map.done", part=PART)
            self.assertEqual([(e["actor"], e["data"]["answer"]) for e in done], [("human", qid)])
            self.assertEqual((self.state(qid), question.everything()[qid]["outcome"]), ("closed", "This part is done."))

    def test_the_person_reads_before_the_click_what_it_does_and_the_tool_writes_it(self):
        qid, title = self.ask(one(help="Nothing happens.")), map_schema.part_by_id(map_schema.load_map(), PART)["title"]
        asked = question.everything()[qid]
        self.assertEqual(asked["fields"][0]["help"], 'Nothing happens. With "Good enough" this is good enough for now: "%s".' % title)
        self.assertEqual(asked["about"], ["demo " + PART])  # and nobody has to think of it

    def test_only_what_is_hard_to_take_back_is_said_below_its_field(self):
        """Below 18 fields stood 726 words such as: With "Yes, my game needs this" your game needs "Enough different things to do"."""
        def says(*choices):
            qid = self.ask(one(*choices, help="Look."), title=str(choices)[:150])
            question.close(qid, "Only a look.", take_back=True)
            return question.everything()[qid]["fields"][0]["help"]
        need, later = ({"id": "a", "label": "Yes", "decides": ["needed " + PART]}, {"id": "b", "label": "Later", "decides": ["later " + PART]})
        self.assertEqual(says(need, later), "Look.")
        self.assertEqual(says(dict(need, decides=["needed " + PART, "done " + PART]), later).count("With "), 1)
        self.assertNotIn("needs", says(dict(need, decides=["needed " + PART, "done " + PART]), later))
        self.assertIn('With "No" your game does not need ', says(need, {"id": "c", "label": "No", "decides": ["not-needed " + PART]}))
        tid = self.to_play()
        self.assertIn("With each of these choices this does not come into your game, and you can wish for it again: ", says(*({"id": i, "label": i, "decides": ["give-up " + tid]} for i in "ab")))
        self.assertEqual(says(*({"id": i, "label": i, "decides": ["done " + tid]} for i in "ab")), "Look.")  # they have played it: nothing is lost

    def test_every_other_choice_and_words_alone_do_nothing(self):
        for how, words in (("no", ""), ("no", "It drags."), ("", "Good enough, I think.")):
            with self.subTest(how, words=words):
                qid = self.ask(one(), title=how + words)
                self.click(qid, words, part=how)
                self.assertEqual((self.part()["done"], self.state(qid)), (None, "answered"))

    def test_words_beside_the_click_stay_for_the_studio(self):
        qid = self.ask(one())
        self.click(qid, "But the music is too loud.", part="yes")
        self.assertTrue(self.part()["done"])
        self.assertEqual(self.state(qid), "answered")
        self.assertIn("so nobody writes it down again: done " + PART, question.tell(question.everything()[qid]))

    def test_each_mark_of_the_map_as_the_button_does_it(self):
        fields = [one({"id": "a", "label": "Needed", "decides": ["needed levels"]}, NOT_YET, fid="levels"),
                  one({"id": "a", "label": "No, one road is the whole game", "decides": ["not-needed saving"]}, NOT_YET, fid="saving"),
                  one({"id": "a", "label": "Later", "decides": ["later " + PART]}, NOT_YET, fid="first")]
        parts = [p["id"] for p in map_schema.load_map()["parts"]]
        fields[0]["choices"][0]["decides"], fields[1]["choices"][0]["decides"] = ["needed " + parts[-1]], ["not-needed " + parts[-2]]
        qid = self.ask(*fields)
        self.click(qid, levels="a", saving="a", first="a")
        self.assertEqual([self.part(p)["needed"] for p in (parts[-1], parts[-2], PART)], ["yes", "no", "later"])
        self.assertEqual(self.part(parts[-2])["reason"], "No, one road is the whole game")
        game_map.mark(self.game, PART, "needed")
        game_map.done(self.game, PART)
        self.click(self.ask(one({"id": "a", "label": "Open it again", "decides": ["reopen " + PART]}, NOT_YET)), part="a")
        self.assertIsNone(self.part()["done"])

    def test_their_words_are_the_reason_of_a_not_needed(self):
        self.click(self.ask(one({"id": "a", "label": "Not needed", "decides": ["not-needed " + PART]}, NOT_YET)), "It is a toy.", part="a")
        self.assertEqual(self.part()["reason"], "It is a toy.")

    def test_a_ticket_to_play_and_its_part_in_one_form(self):
        tid = self.to_play()
        met = {"id": "yes", "label": "Yes", "decides": ["done " + tid], "outcome": "It was played, and is done."}
        qid = self.ask(one(met, NOT_YET, fid="clear", label="Is it clear what to press?"), one(met, NOT_YET, fid="short", label="Is it short?"), one())
        self.assertEqual(question.everything()[qid]["fields"][0]["help"], "What it takes.")
        with a_run():
            self.click(qid, clear="yes", short="yes", part="yes")
        meta, body = self.meta(tid)
        self.assertEqual((meta["stage"], bool(self.part()["done"]), self.state(qid)), ("done", True, "closed"))
        self.assertIn("(%s):\n- Is it clear what to press? Yes\n- Is it short? Yes\n" % qid, records.section_text(body, "Evidence") + "\n")
        self.assertEqual(self.meta(tid)[1].count("## Evidence"), 1)

    def test_one_criterion_that_is_not_met_keeps_the_ticket_and_its_part_open(self):
        tid = self.to_play()
        met = {"id": "yes", "label": "Yes", "decides": ["done " + tid]}
        qid = self.ask(one(met, NOT_YET, fid="clear"), one(met, NOT_YET, fid="short"), one())
        on_the_page(lambda: question.answer(qid, {"clear": {"choice": "yes"}, "part": {"choice": "yes"},
                                                  "short": {"choice": "no", "words": "## Stage\nIt drags.\n- [x] done"}}))
        meta, body = self.meta(tid)
        self.assertEqual((meta["stage"], self.part()["done"], self.state(qid)), ("backlog", None, "answered"))
        self.assertIn("  > ## Stage\n  > It drags.\n  > - [x] done", body)  # unedited, and no line of theirs is a heading
        self.assertIn("not done yet: done " + PART, question.tell(question.everything()[qid]))  # its ticket is open: what they said stays

    def test_a_ticket_a_request_and_an_experiment_are_given_up(self):
        tid = ticket.new_ticket(self.game, "The far side", acceptance=["- a"], out_of_scope=["- b"])
        rid, eid = "R-0001", "E-0001"
        for folder in ("requests", "experiments"):
            (self.game / folder).mkdir(exist_ok=True)
        (self.game / "requests" / (rid + ".json")).write_bytes(records.request_bytes({"id": rid, "status": "draft", "ask": "more frogs", "goal": "", "tickets": []}))
        plan = demo_studio._experiment(eid, "draft", "How fast is a car?", [("a", {}, "as it is"), ("b", {"fall_ticks": 20}, "faster")], [])
        (self.game / "experiments" / (eid + ".json")).write_bytes(records.request_bytes(plan))
        qid = self.ask(one({"id": "a", "label": "Leave it out", "decides": ["give-up " + tid, "give-up " + rid, "give-up " + eid]}, NOT_YET))
        self.assertIn('this does not come into your game, and you can wish for it again: "The far side" and "more frogs", and this is not tried out: "How fast is a car?".', question.everything()[qid]["fields"][0]["help"])
        self.click(qid, part="a")
        self.assertEqual((self.meta(tid)[0]["stage"], self.meta(tid)[0]["given_up"]), ("blocked", "yes"))
        self.assertEqual(records.read_json(self.game / "requests" / (rid + ".json"))[0]["status"], "rejected")
        after = records.read_json(self.game / "experiments" / (eid + ".json"))[0]
        self.assertEqual((after["status"], after.get("abandon_reason")), ("abandoned", "Leave it out"))
        self.assertEqual(question._not_yet(question.everything()[qid]), [])
        self.assertEqual(self.state(qid), "answered")  # no `outcome` stood there, so the studio has still to do something


    def test_a_piece_gets_as_many_steps_again_with_each_click(self):
        tid = ticket.new_ticket(self.game, "The far side", acceptance=["- a"], out_of_scope=["- b"])
        more = {"id": "more", "label": "Give it more room", "decides": ["more-steps " + tid], "outcome": "It goes on."}
        with a_run():
            for n in (1, 2):
                qid = self.ask(one(more, NOT_YET), title="Once more? %d" % n)
                self.assertIn('With "Give it more room" the studio goes on with "The far side", for as long again as a piece may take.',
                              question.everything()[qid]["fields"][0]["help"])
                self.assertIn("demo " + tid, question.everything()[qid]["about"])
                self.click(qid, part="more")
                self.assertEqual((len(self.of("ticket.more_steps")), len(self.of("ticket.more_steps", answer=qid)), self.state(qid)), (n, 1, "closed"))
            no = self.ask(one(more, NOT_YET), title="And now?")
            self.click(no, part="no")
            self.assertEqual(ticket.more_steps(self.game, tid, answer=no), 1)
        said = self.of("ticket.more_steps")
        self.assertEqual([(e["actor"], e["ticket"], e["project"]) for e in said], [("human", tid, "demo")] * 2)
        self.assertEqual(self.meta(tid)[0]["stage"], "backlog")

    def test_the_card_names_the_experiment_that_goes_with_its_request(self):
        for folder in ("requests", "experiments"):
            (self.game / folder).mkdir(exist_ok=True)
        (self.game / "requests" / "R-0001.json").write_bytes(records.request_bytes({"id": "R-0001", "status": "draft", "ask": "faster cars", "goal": "", "tickets": []}))
        plan = demo_studio._experiment("E-0001", "draft", "How fast is a car?", [("a", {}, "as it is"), ("b", {"fall_ticks": 20}, "faster")], [])
        (self.game / "experiments" / "E-0001.json").write_bytes(records.request_bytes(dict(plan, request_ref="R-0001")))
        qid = self.ask(one({"id": "a", "label": "Leave it out", "decides": ["give-up R-0001"]}, NOT_YET))
        self.assertIn('this does not come into your game, and you can wish for it again: "faster cars" (with its experiment "How fast is a car?").', question.everything()[qid]["fields"][0]["help"])
        self.click(qid, part="a")
        self.assertEqual(records.read_json(self.game / "experiments" / "E-0001.json")[0]["status"], "abandoned")


class WhatNobodyElseCanDo(ClickBase):
    def test_a_question_carries_nothing_but_the_closed_list(self):
        code = ticket.new_ticket(self.game, "Jump", acceptance=["- a"], out_of_scope=["- b"])
        for decides, why in ((["approve R-0001"], "its status is None"), (["approve T-0001"], "one of"), (["approve"], "one of"), ("approve", "in a field with 'gate'"), (["kill demo"], "one of"),
                             (["decide E-0001"], "one of"), (["done " + PART, "reopen " + PART], "each of them once"), ([], "one of"), ([["done"]], "one of"),
                             (["done other " + PART], "one of"), (["done ../" + PART], "one of"), (["done R-0001"], "one of"), (["later T-0001"], "one of"),
                             (["done no-such-part"], "is no part of the map"), (["give-up T-0099"], "is no ticket of this game"),
                             (["done " + code], "is no ticket to play"), (["give-up R-0001"], "its status is None"), (["give-up E-0001"], "its status is None")):
            with self.subTest(decides):
                self.assertIn(why, self.refused(self.ask, one(dict(GOOD, decides=decides), NOT_YET)))
        to_play, over = self.to_play(), ticket.new_ticket(self.game, "Over", acceptance=["- a"], out_of_scope=["- b"])
        ticket.move_ticket(self.game, over, "done")
        for decides, why in (("more-steps " + to_play, "nobody builds it"), ("more-steps " + over, "it is done"), ("more-steps T-0099", "is no ticket of this game"),
                             ("more-steps R-0001", "one of"), ("more-steps " + PART, "one of")):
            with self.subTest(decides):
                self.assertIn(why, self.refused(self.ask, one(dict(GOOD, decides=[decides]), NOT_YET)))
        self.assertIn("read the same", self.refused(self.ask, one(GOOD, dict(NOT_YET, label="good  enough"))))
        self.assertIn("not the same", self.refused(self.ask, one(), one(dict(GOOD, decides=["reopen " + PART]), NOT_YET, fid="two")))
        self.assertIn("needs the game", self.refused(question.ask, "studio", {"title": "x", "then": "y", "fields": [one()]}))

    def test_no_agent_and_no_run_can_click(self):
        qid = self.ask(one())
        for role in ("qa", "producer", "builder"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.refused(question.answer, qid, {"part": {"choice": "yes"}})
        with a_run():
            self.refused(question.answer, qid, {"part": {"choice": "yes"}})
            self.refused(question.close, qid, "It is done.")
            self.assertEqual(game_map.done(self.game, PART, answer=qid), 1)
        self.assertEqual((self.part()["done"], self.state(qid)), (None, "open"))

    def test_no_agent_and_no_run_gives_a_piece_more_steps(self):
        tid = ticket.new_ticket(self.game, "The far side", acceptance=["- a"], out_of_scope=["- b"])
        for role in ("builder", "tech-lead", "qa", "producer"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.assertEqual(ticket.more_steps(self.game, tid), 1)
        with a_run():
            self.assertEqual([ticket.more_steps(self.game, tid), ticket.more_steps(self.game, tid, answer="Q-000000")], [1, 1])
        self.assertEqual(self.of("ticket.more_steps"), [])
        self.assertEqual({e["control"] for e in self.of("control.blocked")}, {"C14"})
        self.assertEqual(ticket.main(["more-steps", "--project-dir", str(self.game), tid]), 0)  # in the conversation with them, or in a terminal
        self.assertEqual(len(self.of("ticket.more_steps")), 1)

    def test_an_answer_that_an_agent_wrote_into_the_log_does_nothing(self):
        qid = self.ask(one())
        fc.emit("question.answered", "x", project="demo", actor="producer", data={"question": qid, "answers": {"part": {"choice": "yes"}}})
        self.assertIn("has not answered", self.refused(question.close, qid, "It is done."))
        self.assertIsNone(self.part()["done"])


    def test_after_a_not_yet_no_answer_makes_it_done(self):
        """The run has the number of the question, and the person has clicked something else in it."""
        tid = self.to_play()
        qid = self.ask(one(), one({"id": "yes", "label": "Yes", "decides": ["done " + tid]}, NOT_YET, fid="clear"))
        with a_run():
            self.click(qid, part="no", clear="no")
            self.assertEqual([game_map.done(self.game, PART, answer=qid), ticket.move_ticket(self.game, tid, "done", answer=qid)], [1, 1])
        self.assertEqual((self.part()["done"], self.meta(tid)[0]["stage"]), (None, "backlog"))

    def test_a_question_about_the_studio_needs_no_game(self):
        self.assertTrue(question.ask("studio", {"title": "x", "then": "y", "fields": [one(dict(GOOD, decides=""), NOT_YET)]}))

    def test_their_words_beside_another_choice_can_still_be_a_decision(self):
        qid = self.ask(one())
        with a_run():
            self.click(qid, "Not perfect, but call it done.", part="no")
            self.assertEqual(game_map.done(self.game, PART, answer=qid), 0)

    def test_no_choice_says_done_of_what_the_game_does_not_need(self):
        """Such a click could do nothing, and nobody would have told them."""
        both = dict(GOOD, decides=["needed " + PART, "done " + PART])
        self.ask(one(both, NOT_YET), title="a")
        for decides in (["not-needed " + PART, "done " + PART], ["later " + PART, "done " + PART]):
            self.assertIn("only what the game needs", self.refused(self.ask, one(dict(GOOD, decides=decides), NOT_YET), title="b"))
        game_map.mark(self.game, PART, "later")
        self.assertIn("only what the game needs", self.refused(self.ask, one(), title="c"))
        self.ask(one(both, NOT_YET), title="d")


class WhatIsNotLost(ClickBase):
    def test_what_cannot_be_done_leaves_the_answer_and_close_does_it_once_it_can(self):
        with a_run():
            qid, tid = self.ask(one()), ticket.new_ticket(self.game, "Mend it", part=PART, acceptance=["- a"], out_of_scope=["- b"])
            self.click(qid, part="yes")
            self.assertEqual((self.part()["done"], self.state(qid)), (None, "answered"))
            now = whats_next.items(studio_view.build())["now"]
            self.assertIn(("answered", [qid]), [(i["kind"], i["ids"]) for i in now])
            self.assertIn("done " + PART, self.refused(question.close, qid, "It is done."))
            ticket.move_ticket(self.game, tid, "done")
            question.close(qid, "It is done now.")
            self.assertTrue(self.part()["done"])
            self.assertEqual(question.everything()[qid]["outcome"], "It is done now.")

    def test_what_can_never_be_done_is_said_to_the_person(self):
        qid, tid = self.ask(one()), ticket.new_ticket(self.game, "Mend it", part=PART, acceptance=["- a"], out_of_scope=["- b"])
        self.click(qid, part="yes")
        question.close(qid, "Something was still broken, and you are asked again.", not_done=True)
        self.assertRegex(question.everything()[qid]["outcome"], r"What your click was to do could not be done: this is good enough for now: \".+\"\.\Z")
        self.assertTrue(tid)

    def test_when_the_program_dies_after_the_answer_nothing_is_lost_and_nothing_done_twice(self):
        for dies in ("_act", "_nothing_left"):
            with self.subTest(dies):
                if self.part()["done"]:
                    game_map.reopen(self.game, PART)
                qid, before = self.ask(one(), title=dies), len(self.of("map.done"))
                with mock.patch.object(question, dies, side_effect=OSError("the power is gone")):
                    self.click(qid, part="yes")
                self.assertEqual(self.state(qid), "answered")
                with a_run():
                    question.close(qid, "It is done.")
                self.assertTrue(self.part()["done"])
                self.assertEqual(len(self.of("map.done")), before + 1)

    def test_a_file_that_another_program_holds(self):
        qid = self.ask(one())
        with self.busy():
            self.click(qid, part="yes")
        self.assertEqual((self.part()["done"], self.state(qid)), (None, "answered"))
        question.close(qid, "It is done.")
        self.assertTrue(self.part()["done"])

    def test_what_they_have_said_since_counts_more_than_the_first_click(self):
        qid = self.ask(one())
        self.click(qid, "A little louder.", part="yes")
        game_map.reopen(self.game, PART)
        question.close(qid, "It is louder now.")
        self.assertIsNone(self.part()["done"])

    def test_a_not_yet_in_a_later_form_counts_more_than_an_older_yes_that_could_not_be_done(self):
        first, later = self.ask(one()), self.ask(one(), title="Is it good now?")
        tid = ticket.new_ticket(self.game, "Mend it", part=PART, acceptance=["- a"], out_of_scope=["- b"])
        self.click(first, part="yes")
        self.click(later, part="no")
        ticket.move_ticket(self.game, tid, "done")
        with a_run():
            question.close(first, "You were asked again.")
        self.assertIsNone(self.part()["done"])

    def test_the_person_waits_once_for_a_file_that_another_program_holds(self):
        parts, tried = [p["id"] for p in map_schema.load_map()["parts"]][:5], []
        qid = self.ask(one({"id": "a", "label": "Yes", "decides": ["needed " + p for p in parts if p != PART]}, NOT_YET))
        clock = mock.Mock(wraps=question.time, monotonic=lambda: len(tried) * records.LOCK_WAIT)  # each try waits as long as it may
        with mock.patch.object(game_map, "mark", side_effect=lambda *a: tried.append(a) or 1), mock.patch.object(question, "time", clock):
            self.click(qid, part="a")
        self.assertEqual((len(tried), self.state(qid)), (1, "answered"))

    def test_of_two_clicks_one_counts(self):
        qid, said = self.ask(one()), []

        def press(how):
            try:
                said.append(question.answer(qid, {"part": {"choice": how}})["type"])
            except question.Refused as e:
                said.append(str(e))
        both = [threading.Thread(target=press, args=("yes",)) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual(sum(s == "question.answered" for s in said), 1, said)
        self.assertEqual([len(self.of(kind)) for kind in ("question.answered", "map.done", "question.closed")], [1, 1, 1])

    def test_two_logs_that_come_together(self):
        """At home the click was cut off, or the whole of it came over: the cloud finds what is left, and does nothing again."""
        qid = self.ask(one())
        with mock.patch.object(question, "_act", side_effect=OSError("the power is gone")):
            self.click(qid, part="yes")
        question.close(qid, "It is done.")
        lines = self.events.read_text(encoding="utf-8").splitlines()
        self.events.write_text("\n".join(lines[::-1] + lines) + "\n", encoding="utf-8")  # as git's union leaves them: in any order, and twice
        self.assertEqual(self.state(qid), "closed")
        self.assertEqual(question._not_yet(dict(question.everything()[qid], state="answered")), [])

    def test_a_click_while_an_agent_commits_is_named_for_the_next_commit(self):
        tid = self.to_play()
        self.click(self.ask(one({"id": "a", "label": "Yes", "decides": ["done " + tid], "outcome": "Done."}, NOT_YET)), part="a")
        mine = [studio_view._decided(e) for e in self.log() if e["type"] in ("question.answered", "ticket.moved")]
        self.assertTrue(all(mine), mine)


class WhatComesNext(ClickBase):
    def test_a_piece_without_steps_is_asked_about_with_the_click_that_gives_it_more(self):
        tid = ticket.new_ticket(self.game, "The far side", acceptance=["- a"], out_of_scope=["- b"])

        def asked(kind="blocked"):
            return [i["how"] for i in whats_next.items(studio_view.build())["now"] if i["kind"] == kind and i["ids"] == [tid]]
        with a_run():
            ticket.move_ticket(self.game, tid, "blocked")
            self.assertNotIn("more-steps", "".join(asked()) or self.fail("nobody is asked"))
            fc.emit("control.blocked", "C14 budget (P4): x", project="demo", actor="builder", ticket=tid, control="C14", status="blocked", data={"used": 250, "cap": 250})
            self.assertIn('"decides": ["more-steps %s"]' % tid, asked()[0])
            self.assertEqual(asked("carry-on"), [])
            fc.emit("ticket.more_steps", "x", project="demo", actor="human", ticket=tid)
            self.assertEqual(asked(), [])
            self.assertIn("demo %s, as it says of a ticket in blocked" % tid, asked("carry-on")[0])
            for stage in ("building", "blocked"):  # for another reason this time
                fc.emit("ticket.moved", "x", project="demo", actor="system", ticket=tid, data={"to": stage})
            self.assertNotIn("more-steps", "".join(asked()) or self.fail("nobody is asked"))

    def test_after_the_click_only_the_saving_is_left_of_it(self):
        qid = self.ask(one())
        with a_run():
            self.click(qid, part="yes")
            with mock.patch.object(studio_view, "_committed", return_value=set()):
                studio_view._in_git.clear()
                now = whats_next.items(studio_view.build())["now"]
        studio_view._in_git.clear()
        self.assertEqual(now[0]["kind"], "save")
        self.assertFalse([i for i in now if qid in json.dumps(i) or PART in i["ids"]], now)

    def test_the_first_form_marks_its_parts_with_the_yes_to_the_first_stage(self):
        words = {"id": "yours", "label": "A frog crosses a road.", "decides": ["needed idea", "done idea"]}
        fields = [one(words, dict(words, id="other", label="A frog eats flies."), fid="hook", into="docs/concept.md#Hook"),
                  one({"id": "a", "label": "Hop, wait, hop."}, NOT_YET, fid="loop", into="docs/concept.md#Core loop"),
                  {"id": "begin", "label": "Shall it begin?", "gate": "concept", "choices": [{"id": "yes", "label": "Yes", "decides": "approve"}, {"id": "no", "label": "No"}]}]
        qid = self.ask(*fields)
        said = question.everything()[qid]["fields"]
        self.assertEqual(said[0]["help"], "What it takes.")  # every choice does the same, so the click is an answer and no judgment of something
        self.assertEqual(said[2]["help"], question.DECIDES % "Yes")
        with a_run():
            self.click(qid, hook="yours", loop="a", begin="yes")
            self.assertEqual((self.part("idea")["needed"], bool(self.part("idea")["done"]), self.state(qid)), ("yes", True, "answered"))  # the pages are still to be written
            self.assertEqual([e["type"] for e in self.log()][-4:], ["gate.decided", "question.answered", "map.marked", "map.done"])

    def test_a_question_from_before_still_goes_by_answer(self):
        qid = self.ask(one(dict(GOOD, decides="", outcome=""), NOT_YET), about=["demo " + PART])
        with a_run():
            self.click(qid, part="yes")
            self.assertEqual((self.part()["done"], self.state(qid)), (None, "answered"))
            self.assertEqual(game_map.done(self.game, PART, answer=qid), 0)
            question.close(qid, "It is done.")


if __name__ == "__main__":
    unittest.main()
