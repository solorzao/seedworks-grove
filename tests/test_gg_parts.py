"""One ticket stands for every part of the map that it builds (C28), and the yes at the second and third gate says "good enough" of the parts
whose work is finished (C19, C28)."""
import json
import os
import re
import unittest
from unittest import mock

from studio_case import a_run
from test_b_server import TellBase
from test_p_whats_next import NextBase
import game_map
import map_schema
import question
import server
import studio_view
import ticket

PAGE = (server.STATIC / "index.html").read_text(encoding="utf-8")
SLICE = ["controls", "core-loop-playable", "one-round", "on-screen-info", "placeholder-look-and-sound"]


class PartsOfATicketTests(NextBase):
    def rows(self):
        return {r["id"]: r["state"] for r in self.view()["game"]["demo"]["map"]["rows"] if r["stage"] == "slice"}

    def new(self, part):
        return self.call(ticket.main, ["new", "--project-dir", str(self.game), "--title", "The whole round", "--part", part])

    def test_a_ticket_may_name_several_parts(self):
        self.assertEqual(self.new("controls,one-round, controls"), (0, "T-0001\n", ""))
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("\npart: controls, one-round\n---\n", text)
        self.assertEqual(map_schema.labels({}, {"T-0001": text}), [("T-0001", "controls"), ("T-0001", "one-round")])

    def test_each_of_them_has_to_be_on_the_map(self):
        for part in ("controls,no-such-part", "controls;one-round", ","):
            with self.assertRaises(SystemExit) as stop:
                self.new(part)
            self.assertIn("The ticket was not created", str(stop.exception))
        self.assertEqual(list((self.game / "tickets").iterdir()), [])
        self.ticket("T-0001", "ready", part="controls, no-such-part")
        self.assertIn("T-0001: part 'no-such-part' is not on the game map (catalog/game-map.json)", map_schema.contract_problems(self.game)[0])

    def test_each_goes_from_in_progress_to_finished_with_the_ticket(self):
        self.mark("slice", done=False)
        self.ticket("T-0001", "building", part=", ".join(SLICE[:3]))
        self.ticket("T-0002", "done", part="controls")  # one with one part, as ever
        self.assertEqual(self.rows(), dict.fromkeys(SLICE[:3], "in progress") | dict.fromkeys(SLICE[3:], "not started"))
        self.ticket("T-0001", "done", part=", ".join(SLICE[:3]))
        self.assertEqual(self.rows(), dict.fromkeys(SLICE[:3], "work finished") | dict.fromkeys(SLICE[3:], "not started"))

    def test_after_the_yes_to_the_plan_nobody_is_asked_about_what_a_ticket_builds(self):
        self.slice()
        self.mark("slice", done=False)
        self.ticket("T-0001", "ready", part=", ".join(SLICE))
        self.assertEqual(self.now(), ["build demo T-0001"])
        self.ticket("T-0001", "ready", part=", ".join(SLICE[1:]))
        self.assertEqual(self.now(), ["build demo T-0001", "start demo controls"])
        self.assertIn("adds the part to its `part:` line", self.one("start")["how"])

    def test_the_plan_is_shown_when_each_part_has_its_ticket(self):
        self.slice(planned=False)
        self.mark("slice", done=False)
        self.ticket("T-0001", "backlog", part=", ".join(SLICE[1:]))
        self.assertIn("No ticket names these parts, which they want: controls. ", self.one("plan")["how"])
        self.ticket("T-0001", "backlog", part=", ".join(SLICE))
        self.assertNotIn("No ticket names", self.one("plan")["how"])

    def test_what_is_open_of_any_of_its_parts_is_known(self):
        """A second playing waits for what mends one of them, and a no to the ticket is a no in each of them."""
        self.slice()
        self.mark("milestone", done=False)
        self.ticket("T-0001", "done", part="controls")
        self.ticket("T-0002", "ready", kind="playtest", part="controls, one-round")
        self.assertIn("play demo T-0002", self.now())
        self.settle("demo T-0002")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertIn("play demo T-0002", self.now())
        self.ticket("T-0003", "ready", part="one-round, on-screen-info")
        self.assertNotIn("play demo T-0002", self.now())
        made = [{"id": "T-0003", "part": "one-round, on-screen-info", "request_ref": ""}]
        self.emit("ticket.moved", ticket="T-0003", data={"to": "blocked", "given_up": True})
        self.assertEqual([whats(p, made) for p in ("one-round", "on-screen-info", "controls")], [["T-0003"], ["T-0003"], []])


def whats(part, tickets):
    import whats_next
    return whats_next._noes("demo", part, tickets, [], "")


class OneCardTests(NextBase):
    def setUp(self):
        super().setUp()
        self.slice()
        self.mark("slice", done=False)

    def test_the_second_decision_is_the_only_card_when_only_their_word_is_missing(self):
        self.ticket("T-0001", "done", part=", ".join(SLICE[:4]))
        self.ticket("T-0002", "building", part=SLICE[4])
        self.assertEqual(self.now(), ["carry-on demo T-0002"])  # no form for the four
        self.ticket("T-0002", "done", part=SLICE[4])
        self.assertEqual(self.now(), ["gate demo slice"])

    def test_an_older_form_about_a_part_is_answered_first(self):
        self.ticket("T-0001", "done", part=", ".join(SLICE))
        qid = self.ask("demo controls")
        self.assertEqual(self.now(), [])
        self.answer(qid, "no")
        question.close(qid, "noted")
        self.assertNotIn("gate demo slice", self.now(), "it is not good enough, and nothing new is there")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertEqual(self.now(), ["gate demo slice"])

    def test_in_the_third_stage_only_the_last_ones_wait_for_the_card(self):
        self.mark("slice")
        self.gate("slice", "approve")
        self.mark("milestone", done=False, only=["menus", "difficulty"])
        self.mark("milestone", needed="no", only=[p for p, s in self.parts.items() if s == "milestone" and p not in ("menus", "difficulty")])
        self.ticket("T-0001", "done", part="menus")
        self.ticket("T-0002", "building", part="difficulty")
        self.assertEqual(self.now(), ["carry-on demo T-0002", "finished demo menus"])
        self.ticket("T-0002", "done", part="difficulty")
        self.assertEqual(self.now(), ["gate demo milestone"])


class YesTests(TellBase, NextBase):
    def setUp(self):
        super().setUp()
        self.slice(planned=False)
        self.mark("slice", done=False)
        self.mark("slice", needed="later", only=[SLICE[3]])
        self.mark("slice", needed="no", only=[SLICE[4]])
        self.ticket("T-0001", "done", part=", ".join(SLICE[:2] + SLICE[3:]))
        self.ticket("T-0002", "blocked", part=SLICE[2])
        self.gate("slice")

    def card(self):
        return next(w for w in studio_view.build()["waiting"] if w["kind"] == "gate")

    def click(self, decision, seen, note=""):
        return self.tell("gate", {"project": "demo", "gate": "slice", "decision": decision, "seen": seen, "note": note})

    def now_marked(self):
        return {p: (e["needed"], e["done"]) for p, e in json.loads((self.game / "game-map.json").read_text(encoding="utf-8"))["parts"].items() if p in SLICE}

    def test_the_card_names_the_parts_and_the_yes_makes_just_these_done(self):
        card, before = self.card(), self.now_marked()
        self.assertEqual(([p["id"] for p in card["parts"]], card["yes"]), (SLICE[:2], "With your yes these are good enough for this stage:"))
        at = len(self.log())
        self.assertEqual(self.click("approve", card["seen"])[0], 200)
        self.assertEqual(self.now_marked(), dict(before, **{p: ("yes", {"stage": "slice", "seq": 2 + n}) for n, p in enumerate(SLICE[:2])}))
        self.assertEqual([(e["type"], e["actor"], e["data"].get("part") or e["data"]["parts"]) for e in self.log()[at:]],
                         [("map.done", "human", SLICE[0]), ("map.done", "human", SLICE[1]), ("gate.decided", "human", SLICE[:2])])
        self.assertEqual(self.click("approve", card["seen"])[0], 409)
        self.assertEqual(len(self.log()), at + 3, "a second click does nothing twice")

    def test_a_no_leaves_them_as_they_are(self):
        for decision in ("reject", "kill"):
            before = self.now_marked()
            self.assertEqual(self.click(decision, self.card()["seen"], "The jump is too slow.")[0], 200)
            self.assertEqual((self.now_marked(), [e for e in self.log() if e["type"] == "map.done"]), (before, []))
            self.gate("slice")

    def test_a_yes_counts_for_the_parts_that_they_have_read(self):
        seen = self.card()["seen"]
        self.ticket("T-0002", "done", part=SLICE[2])
        self.assertEqual(self.click("approve", seen), (409, {"ok": False, "reason": server.GATE_CHANGED}))
        self.assertEqual(len(self.card()["parts"]), 3)

    def test_what_changes_in_the_moment_of_the_click_is_said_in_plain_words(self):
        """The tool refuses a part that has open work again. Its sentence, with a ticket's number in it, is for the studio."""
        seen, decide = self.card()["seen"], server._decide

        def late(*args):
            self.ticket("T-0009", "ready", part=SLICE[0])
            return decide(*args)
        with mock.patch.object(server, "_decide", late):
            self.assertEqual(self.click("approve", seen), (409, {"ok": False, "reason": server.GATE_CHANGED}))
        self.assertEqual([p["id"] for p in self.card()["parts"]], [SLICE[1]])

    def test_a_not_yet_about_a_part_is_not_overruled_by_the_yes_to_the_stage(self):
        """With the switch "begin with plans at once" the card stands beside the form that asks about the parts."""
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.ticket("T-0003", "done", kind="playtest", part=SLICE[0])
        qid = question.ask("demo", {"title": "Is it good enough?", "fields": [{"id": "x", "label": "Well?", "choices": [
            {"id": "yes", "label": "Good enough"}, {"id": "no", "label": "Not yet"}]}], "about": ["demo " + SLICE[0]], "then": "go on"})
        question.answer(qid, {"x": {"choice": "no"}})
        self.emit("ticket.moved", ticket="T-0003", data={"to": "done"})  # they have played, and that is nothing new to play
        self.assertEqual([p["id"] for p in self.card()["parts"]], [SLICE[1]])
        self.assertNotIn("Controls that feel right;", self.call(game_map.main, ["brief", "--project-dir", str(self.game), "--gate", "slice"])[1])
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertEqual([p["id"] for p in self.card()["parts"]], SLICE[:2], "something new is there")

    def test_when_a_part_cannot_be_marked_nothing_is_decided(self):
        """The card waits on, so nobody has to find out what a click was to do."""
        seen = self.card()["seen"]
        with mock.patch.object(server, "_decide", return_value=(409, {"ok": False, "reason": "STOP held"})):
            self.assertEqual(self.click("approve", seen)[0], 409)
        self.assertEqual((self.card()["seen"], [e for e in self.log() if e["type"] == "gate.decided" and e["data"]["gate"] == "slice"]), (seen, []))

    def test_while_a_file_cannot_be_read_the_yes_is_only_about_the_stage(self):
        (self.game / "requests" / "R-0001.json").write_text("[]", encoding="utf-8")
        self.assertEqual((self.card()["parts"], self.card()["yes"]), ([], ""))

    def test_the_other_two_gates_carry_none(self):
        rows = [{"id": "x", "stage": s, "state": map_schema.WORK_FINISHED} for s in map_schema.STAGES]
        self.assertEqual([len(map_schema.carried(rows, s)) for s in map_schema.STAGES], [0, 1, 1, 0])

    def test_the_brief_says_it_too(self):
        code, out, _ = self.call(game_map.main, ["brief", "--project-dir", str(self.game), "--gate", "slice"])
        self.assertEqual((code, out.splitlines()[-1].split(";")[0]), (0, "With your yes these are good enough for this stage: Controls that feel right"))


class CardTests(unittest.TestCase):
    def test_what_their_yes_does_stands_on_the_card_and_under_its_button(self):
        card = PAGE.split("\nfunction gateCard(")[1].split("\n}\n")[0]
        for said in ('el("h3", "", w.yes)', 'yes.map((p) => el("li", "", el("span", "", p.title), button("link", "about/" + p.id,', '" parts are") + " good enough" : "")',
                     'el("div", "note", named, label, note)'):
            self.assertIn(said, card)

    def test_what_the_yes_does_is_not_read_out_of_an_old_brief(self):
        """The producer pastes what `brief` prints, and the parts may be others by the time of the click."""
        left_out = re.compile(re.search(r"last\.brief\.replace\(/(\^With your yes.+?)/m, \"\"\)", PAGE).group(1), re.M)
        for n in (1, 2):
            said = "%s One; Two." % map_schema.with_your_yes([{}] * n)
            self.assertEqual(left_out.sub("", "You decide.\n%s\n\n## Next\n" % said), "You decide.\n\n\n## Next\n")


class SeveralAtOnceTests(NextBase):
    def done(self, *parts):
        return self.call(game_map.main, ["done", "--project-dir", str(self.game), *parts])

    def test_all_are_marked_or_none(self):
        self.mark("slice", done=False)
        self.ticket("T-0001", "done", part="controls, one-round")
        self.ticket("T-0002", "ready", part="on-screen-info")
        before = (self.game / "game-map.json").read_bytes()
        code, out, err = self.done("controls", "on-screen-info")
        self.assertEqual((code, out, "on-screen-info still has open work (T-0002)" in err), (1, "", True))
        self.assertEqual((self.game / "game-map.json").read_bytes(), before)
        self.assertEqual(self.done("controls", "one-round")[:2], (0, "controls: done for the slice stage\none-round: done for the slice stage\n"))
        self.assertEqual(map_schema.contract_problems(self.game)[0], [])

    def test_no_agent_and_no_run_marks_them(self):
        self.mark("slice", done=False)
        self.ticket("T-0001", "done", part="controls, one-round")
        with mock.patch.dict(os.environ, STUDIO_ROLE="producer"):
            self.assertIn("BLOCKED [C28]", self.done("controls", "one-round")[2])
        qid = self.ask("demo controls")
        self.answer(qid)
        with a_run():
            self.assertIn("BLOCKED [C28]", self.done("controls", "one-round")[2])
            self.assertIn('is not about "demo one-round"', self.done("controls", "one-round", "--answer", qid)[2])
        self.assertEqual([e for e in self.log() if e["type"] == "map.done"], [])


if __name__ == "__main__":
    unittest.main()
