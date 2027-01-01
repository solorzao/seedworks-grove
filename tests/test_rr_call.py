"""Tests for the call to somebody who is not at the page (C16): tools/calls.py, whats_next.py, hooks/emit_event.py and the page."""
import json
import unittest
from unittest import mock

from studio_case import Base, a_run
from test_b_server import TellBase
from test_p_page_run import PageCase
from test_p_whats_next import NextBase

import calls
import drafts
import question
import running
import server
import whats_next


def an_hour_later():
    """The last call was longer ago than that."""
    here = json.loads(calls.file().read_text(encoding="utf-8"))
    here["last"]["at"] = "2026-12-01T00:00:00.000000Z"
    calls.file().write_text(json.dumps(here), encoding="utf-8")


class WhatIsWorthACall(NextBase):
    def setUp(self):
        super().setUp()
        self.slice()
        self.look()  # whoever looks for the first time has missed nothing

    def look(self, now=("something",), rests=False):
        """The words of a new call, "" when there is none."""
        before = calls.last()["id"]
        calls.look(self.view(), list(now), rests)
        after = calls.last()
        return after["text"] if after["id"] != before else ""

    def later(self, **how):
        an_hour_later()
        return self.look(**how)

    def test_the_sketch_and_the_first_piece_are_called_out_once_and_what_only_gets_better_never(self):
        self.ticket("T-0001", "building", title="A first sketch to play", kind="sketch")
        self.assertEqual(self.look(), "")
        self.ticket("T-0001", "done", title="A first sketch to play", kind="sketch")
        self.assertEqual(self.look(), "Demo Game: the sketch can be played now.")
        self.assertEqual(calls.last()["card"], "")
        self.ticket("T-0002", "done")
        self.assertEqual(self.later(), "Demo Game: the first piece of the real game can be played now.")
        self.ticket("T-0003", "done", title="The fox looks better")
        self.assertEqual(self.later(), "")
        self.ticket("T-0004", "done", title="A second sketch", kind="sketch")
        self.assertEqual(self.later(), "Demo Game: another sketch can be played now.")

    def test_two_calls_lie_an_hour_apart_and_nothing_is_lost_by_it(self):
        self.ticket("T-0001", "done", kind="sketch")
        self.assertTrue(self.look())
        self.ticket("T-0002", "done")
        self.assertEqual([self.look(), self.look()], ["", ""])
        self.assertEqual(self.later(), "Demo Game: the first piece of the real game can be played now.")

    def test_what_was_there_before_anybody_looked_is_no_call(self):
        calls.file().unlink()
        self.ticket("T-0001", "done")
        self.assertEqual([self.look(), self.look()], ["", ""])
        calls.file().write_text("{ broken", encoding="utf-8")
        self.assertEqual([self.look(), self.look()], ["", ""], "a damaged one calls out nothing old")

    def test_a_new_place_is_called_by_its_name_once_all_of_it_is_there(self):
        names = ["The village", "The old mill"]
        self.ticket("T-0001", "done")
        self.look()
        for tid, stage in (("T-0002", "done"), ("T-0003", "qa")):
            self.ticket(tid, stage)
            with (self.game / "tickets" / (tid + ".md")).open("a", encoding="utf-8") as f:
                f.write("Its picture: docs/drafts/place-2.svg\n")
        with mock.patch.object(drafts, "places", return_value=names):
            self.assertEqual(self.later(), "")
            file = self.game / "tickets" / "T-0003.md"
            file.write_text(file.read_text(encoding="utf-8").replace("stage: qa", "stage: done"), encoding="utf-8")
            self.assertEqual(self.later(), "Demo Game: the old mill can be played now.")
            self.assertEqual(self.later(), "")

    def test_more_to_play_that_they_wished_for_is_a_call_when_all_of_it_is_there(self):
        self.ticket("T-0001", "done")
        self.look()
        rid, goal = self.new(), "The fox walks on into the forest"
        file = self.game / "requests" / (rid + ".json")
        file.write_text(json.dumps(dict(json.loads(file.read_text(encoding="utf-8")), goal=goal)), encoding="utf-8")
        self.ticket("T-0002", "done", request=rid, part="more-to-play")
        self.ticket("T-0003", "qa", request=rid, part="more-to-play")
        self.assertEqual(self.later(), "")
        self.ticket("T-0003", "done", request=rid, part="more-to-play")
        self.assertEqual(self.later(), 'Demo Game: there is more to play now: "%s"' % goal)

    def test_the_great_moment_is_a_call(self):
        self.ticket("T-0001", "done")
        self.look()
        self.ticket("T-0002", "done")
        file = self.game / "tickets" / "T-0002.md"
        file.write_text(file.read_text(encoding="utf-8") + "\n## Acceptance criteria\n- [x] The great moment: all lamps burn.\n", encoding="utf-8")
        self.assertEqual(self.later(), "Demo Game: its great moment can be played now.")

    def test_that_everything_waits_is_a_call_and_names_the_question(self):
        qid = self.ask("demo T-0009", title="Is the village good enough to go on?")
        for how in (dict(now=("something",), rests=True), dict(now=(), rests=False)):
            self.assertEqual(self.look(**how), "", how)
        said = 'Demo Game: the studio can only go on when you have answered: "Is the village good enough to go on?"'
        self.assertEqual(self.look(now=(), rests=True), said)
        self.assertEqual(calls.last()["card"], "question/demo/" + qid)
        self.assertEqual(self.later(now=(), rests=True), "", "never twice for the same")
        self.ask("demo T-0008", title="And the mill?")
        self.assertEqual(self.later(now=(), rests=True), "", "they were told that all waits, and have not been there since")
        self.answer(qid)
        self.assertIn('"And the mill?"', self.later(now=(), rests=True))

    def test_what_waits_is_said_in_the_words_of_its_card(self):
        """The message said "decide the slice gate"."""
        item = {"game": "demo", "title": "Demo Game", "ts": "", "id": "slice", "text": "slice gate requested: 5 of 5 parts"}
        said = {kind: calls._in_words([], [("x", dict(item, kind=kind, **more))]) for kind, more in (
            ("gate", {}), ("request", {"id": "R-0001", "text": "A longer evening"}), ("trial", {"id": "E-0001", "text": "How fast is the frog?"}))}
        self.assertEqual(said, {
            "gate": "Demo Game: the studio can only go on when you have said yes or no to the first short piece of your game, "
                    "which you can play from start to finish.",
            "request": 'Demo Game: the studio can only go on when you have said yes or no to this: "A longer evening"',
            "trial": 'Demo Game: the studio can only go on when you have answered: "How fast is the frog?"'})
        two = calls._in_words([], [("x", dict(item, kind="question")), ("y", dict(item, kind="question", game="studio", title="The studio"))])
        self.assertEqual(two, "The studio can only go on when you have answered.")

    def test_while_an_agent_works_or_they_hold_the_studio_nothing_waits_for_them_alone(self):
        self.ask("demo T-0009")
        view = self.view()
        for more in ({"working": [{"quiet": False}]}, {"run": {"paused": "2027-01-01T00:00:00.000000Z"}}):
            self.assertEqual(calls.waits(dict(view, **more), [], True), [], more)
        self.assertEqual(len(calls.waits(dict(view, working=[{"quiet": True}]), [], True)), 1)

    def test_something_to_play_and_that_all_waits_are_one_call(self):
        self.ticket("T-0001", "done", kind="sketch")
        self.ask("demo T-0009")
        both = "Demo Game: the sketch can be played now. The studio can only go on when you have answered."
        self.assertEqual(self.look(now=(), rests=True), both)
        self.assertEqual(self.later(now=(), rests=True), "")


class TheConversation(NextBase):
    def list(self):
        code, out, err = self.call(whats_next.main, [])
        self.assertEqual(code, 0, err)
        return out

    def test_the_list_says_once_what_is_worth_a_call_and_only_to_the_conversation_that_runs_the_studio(self):
        self.slice()
        with a_run():
            self.list()
            self.ticket("T-0001", "done", kind="sketch")
            said = self.list()
            first = "Worth a call. First a PushNotification with these words: Demo Game: the sketch can be played now."
            self.assertEqual(said.splitlines()[0], first)
            self.assertNotIn("Worth a call", self.list())
        self.ticket("T-0002", "done")
        an_hour_later()
        self.assertNotIn("Worth a call", self.list())

    def test_what_the_page_has_called_out_goes_to_the_phone_too_while_it_is_still_so(self):
        self.slice()
        calls.look(self.view(), ["something"], False)
        qid = self.ask("demo T-0009")
        calls.look(self.view(), [], True)
        self.assertTrue(calls.last()["text"])
        self.answer(qid)
        self.assertEqual(calls.to_send(self.view(), []), "", "it was answered meanwhile")


class TheBell(NextBase):
    def test_it_wakes_the_conversation_once_for_a_call_that_became_due_while_it_rested_and_not_when_none_reaches_the_phone(self):
        self.slice()
        nothing_to_do = mock.patch.object(whats_next, "items", return_value={"now": [], "waits": []})
        with a_run(), mock.patch.object(running, "window", return_value=lambda: True), nothing_to_do:
            def rings():
                running.note(state=running.RESTING, bell={})
                time = iter(range(0, 10 ** 6, 61))
                return "worth a call" in whats_next.bell(5, sleep=lambda _: None, clock=lambda: next(time))
            self.assertFalse(rings())
            self.ticket("T-0001", "done", kind="sketch")
            calls.look(self.view(), [], False)
            self.ask("demo T-0009")
            calls.to_send(self.view(), [])
            self.assertFalse(rings(), "it has read the last call, and the next is not due")
            an_hour_later()
            self.assertEqual([rings(), rings()], [True, False])
            self.assertTrue(calls.to_send(self.view(), []).endswith('"Shall it be so?"'))
            self.ticket("T-0002", "done")
            an_hour_later()
            calls.answered({"pushSent": False, "disabledReason": "no_transport"})
            self.assertFalse(rings(), "nothing would come of it")
            self.assertIn("the first piece", calls.last()["text"], "the page has it all the same")


class TheMessageToThePhone(Base):
    def setUp(self):
        super().setUp()
        calls.file().parent.mkdir(parents=True, exist_ok=True)
        calls.file().write_text('{"known": []}', encoding="utf-8")

    def sent(self, response, event="PostToolUse"):
        r = self.hook("emit_event.py", {"hook_event_name": event, "tool_name": "PushNotification", "tool_input": {"message": "x"},
                                        "tool_response": response, "cwd": str(self.root), "session_id": "s1"})
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        return calls.last()["phone"]

    def test_the_hook_notes_why_it_did_not_arrive_and_forgets_it_when_one_does(self):
        no = {"message": "x", "pushSent": False, "localSent": False, "disabledReason": "no_transport", "sentAt": "2027-01-01T00:28:12.496Z"}
        self.assertEqual(self.sent(no), "Remote Control inactive")
        self.assertEqual(self.sent(None, "PostToolUseFailure"), "Remote Control inactive", "a call that failed has reached nobody")
        self.assertEqual(self.sent(dict(no, pushSent=True, disabledReason=None)), "")
        self.assertEqual(self.sent("Mobile push not sent (Remote Control inactive)."), "Remote Control inactive")
        self.assertEqual(self.sent(dict(no, disabledReason="user_present")), "Remote Control inactive", "nothing was to be sent")
        self.assertEqual(self.sent("Terminal notification sent. Mobile push requested."), "")


class TheServer(TellBase):
    def test_the_page_gets_the_last_call_also_when_the_list_cannot_be_made(self):
        self.assertEqual(self.studio()["call"], {"id": "", "text": "", "game": "", "card": "", "phone": "", "on": None, "quiet": False})
        question.ask("demo", {"title": "Well?", "then": "x", "fields": [
            {"id": "x", "label": "Say it", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]}]})
        rests = mock.patch.object(running, "status", return_value=dict(running.status(), state="resting"))
        with rests, mock.patch.object(whats_next, "items", side_effect=RuntimeError("boom")):
            self.assertEqual(self.studio()["call"]["text"], "", "nobody knows whether anything can go on")
        with rests, mock.patch.object(whats_next, "items", return_value={"now": [], "waits": []}):
            self.assertIn('when you have answered: "Well?"', self.studio()["call"]["text"])
        with mock.patch.object(calls, "look", side_effect=OSError):
            self.assertIn("Well?", self.studio()["call"]["text"])
        self.assertIs(server.calls, calls)


NOTES = """
const shown = [], opens = []; let asked = 0, answer = "granted";
globalThis.Notification = class {
  constructor(title, how) { this.title = title; Object.assign(this, how); shown.push(this); }
  close() { this.closed = true; }
  static async requestPermission() { asked++; return (Notification.permission = answer); }
};
Notification.permission = "default"; goTo = () => {}; shut = async () => { opens.push("shut"); };
openCard = (key) => opens.push(key); lookAt = (slug) => opens.push("look/" + slug);
const call = (id, more) => {
  studio.call = { id, text: "Demo Game: the old mill can be played now.", game: "demo", card: "", phone: "", ...more };
  callThem();
};
const press = async (key) => { const b = find(drawn("plans"), key); b.on.click({ detail: 0 }); await new Promise((r) => setTimeout(r, 5)); };
"""
PLANS = {"at_once": False, "wishes": False, "begun": []}


class ThePage(PageCase):
    def run_(self, code, **more):
        view = self.studio({}, plans=PLANS, call={"id": "", "text": "", "game": "", "card": "", "phone": ""}, **more)
        return self.ask([view], NOTES + code)[0]

    def test_it_asks_the_browser_only_after_the_click_and_calls_then(self):
        before, after, off = self.run_("""drawn("plans"); call("1"); call("2"); const before = [asked, shown.length];
            await press("calls/set"); call("3"); call("3");
            const now = [asked, shown.map((n) => n.body), said(drawn("plans")).includes("Do not tell me")];
            await press("calls/set"); call("4"); return [before, now, shown.length];""")
        self.assertEqual(before, [0, 0])
        self.assertEqual(after, [1, ["Demo Game: the old mill can be played now."], True])
        self.assertEqual(off, 1)

    def test_what_was_there_before_the_page_was_opened_is_not_called_out(self):
        code = 'await press("calls/set"); lastCall = null; call("1"); const first = shown.length; call("2"); return [first, shown.length];'
        self.assertEqual(self.run_(code), [0, 1])

    def test_many_tabs_send_one_message(self):
        code = 'await press("calls/set"); call("1"); call("2"); lastCall = "1"; call("2"); return [shown.length, shown[0].tag];'
        self.assertEqual(self.run_(code), [1, "2"])

    def test_the_choice_is_kept_in_this_browser_and_the_studio_hears_of_it_for_the_phone(self):
        self.assertEqual(self.run_("""await press("calls/set"); return [localStorage.getItem(CALLS), sent.map(([, body]) => body.do)];"""), ["yes", ["calls-on"]])

    def test_a_click_on_it_leads_to_the_game_or_to_the_card(self):
        waiting = [{"kind": "question", "game": "demo", "title": "Demo", "id": "Q-1", "text": "Well?", "ts": "", "seen": "x"}]
        got = self.run_("""await press("calls/set"); call("1"); call("2"); call("3", { card: "question/demo/Q-1" });
            for (const n of shown) await n.onclick();
            sending = true; await shown[0].onclick(); return [opens, shown.every((n) => n.closed)];""", waiting=waiting)
        three = ["shut"] * 3  # a drawer that shuts afterwards would take the page back to where it was opened from
        self.assertEqual(got, [[*three, "look/demo", *three, "wait/question/demo/Q-1"], True])

    def test_it_says_what_to_do_when_the_browser_was_told_not_to(self):
        words, off, never = self.run_("""answer = "denied"; await press("calls/set"); call("1"); call("2"); const a = said(drawn("plans"));
            await press("calls/set"); const b = said(drawn("plans")); delete globalThis.Notification;
            return [[a, shown.length], b, [said(drawn("plans")), !!find(drawn("plans"), "calls/set")]];""")
        self.assertIn("This browser was told not to show messages", words[0])
        self.assertIn("the sign to the left of the address", words[0])
        self.assertEqual(words[1], 0)
        self.assertNotIn("was told not to", off)
        self.assertIn("cannot show messages", never[0])
        self.assertIs(never[1], False)

    def test_that_the_phone_got_nothing_is_said_until_it_is_put_away(self):
        other, said, away = self.run_("""studio.call.phone = "some_code"; const other = said(drawn("plans"));
            studio.call.phone = "Remote Control inactive"; const a = said(drawn("plans"));
            await press("calls/phone"); return [other, a, said(drawn("plans"))];""")
        self.assertIn("the last one was not sent.", other)
        self.assertNotIn("some_code", other, "a reason that nobody here knows is no word for them")
        self.assertIn("the last one was not sent. Claude Code says: \u201cRemote Control inactive\u201d. "
                      "For your phone, Remote Control has to be active in Claude Code.", said)
        self.assertNotIn("phone", away)

    def test_an_older_server_has_no_such_switch(self):
        self.assertNotIn("Tell me when", self.ask([self.studio({}, plans=PLANS)], "return said(drawn('plans'));")[0])


if __name__ == "__main__":
    unittest.main()
