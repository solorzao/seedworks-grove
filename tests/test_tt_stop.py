"""Tests for the call when the studio stands (C16, C19): tools/calls.py, tools/running.py, hooks/keep_going.py and the page."""
import datetime
import json
import unittest
from unittest import mock

from studio_case import a_run, on_the_page
from test_p_page_run import PageCase
from test_p_running import RUN, at
from test_p_whats_next import NextBase
from test_rr_call import NOTES, PLANS

import calls
import factory_common as fc
import keep_going
import running
import whats_next

LIMIT = "You've hit your session limit \u00b7 resets 6pm (Europe/Berlin)"


class Stands(NextBase):
    def setUp(self):
        super().setUp()
        self.slice()
        night = mock.patch.object(calls, "at_night", return_value=False)  # whatever the clock says while these run
        night.start()
        self.addCleanup(night.stop)
        run = a_run()
        run.__enter__()
        self.addCleanup(run.__exit__, None, None, None)
        self.look()

    def look(self):
        before = calls.last()["id"]
        calls.look(self.view(), ["something"], False)
        after = calls.last()
        return after["text"] if after["id"] != before else ""

    def later(self, seconds=121):
        """The same look, so much later for what the studio has noted of calls."""
        here = json.loads(calls.file().read_text(encoding="utf-8"))

        def back(ts):
            return at(-running.age(ts) - seconds)
        here["stand"] = dict(here["stand"], since=back(here["stand"]["since"])) if here.get("stand") else {}
        here["stood"] = back(here["stood"]) if here.get("stood") else ""
        if here.get("last"):
            here["last"]["at"] = back(here["last"]["at"])
        calls.file().write_text(json.dumps(here), encoding="utf-8")
        return self.look()

    def asks(self, tool="Bash", until=""):
        running.asks("run-1", "", "c-%s" % tool, "Push the work", until, tool)
        running.note(state=running.ASKING)

    def fails(self, kind, **more):
        running.note(state=running.FAILED, failing=at(0), stops={"kind": kind, **more})


class WhatIsCalledOut(Stands):
    def test_a_yes_that_the_window_waits_for_is_called_out_after_two_minutes_and_once(self):
        self.asks()
        self.assertEqual([self.look(), self.later(60)], ["", ""])
        self.assertEqual(self.later(), "The studio waits in its window for your yes: may it run a command? One click there, and it goes on.")
        self.assertEqual([self.later(), self.later(4000)], ["", ""])

    def test_a_yes_that_came_soon_and_a_question_that_ends_by_itself_are_none(self):
        self.asks()
        self.look()
        running.went_on("run-1", "", "c-Bash", yes=True)
        self.assertEqual(self.later(), "")
        self.asks("Edit")
        self.assertEqual(self.look(), "", "the next one has its own two minutes")
        running.went_on("run-1", "", "c-Edit", yes=True)
        self.asks(until=at(60))
        self.assertEqual([self.look(), self.later()], ["", ""])

    def test_the_next_question_is_called_out_an_hour_after_the_last(self):
        self.asks()
        self.look()
        self.assertTrue(self.later())
        running.went_on("run-1", "", "c-Bash", yes=True)
        self.look()
        self.asks("WebFetch")
        self.look()
        self.assertEqual(self.later(), "")
        self.assertIn("may it read a page of the internet?", self.later(3600))

    def test_it_does_not_wait_for_the_hour_after_something_new_to_play(self):
        self.ticket("T-0001", "done")
        self.assertIn("can be played", self.look())
        self.asks()
        self.look()
        self.assertIn("for your yes", self.later())

    def test_a_limit_says_when_it_goes_on_and_that_there_is_nothing_to_do(self):
        ends = datetime.datetime.now().astimezone() + datetime.timedelta(hours=3)
        self.fails("limit", until=at(3 * 3600), again=at(600))
        self.look()
        said = self.later()
        self.assertIn("It goes on by itself at %d" % (ends.hour % 12 or 12), said)
        self.assertIn("you need not do anything", said)
        running.note(at=at(600))  # the next try has failed as well
        self.assertEqual(self.later(4000), "", "it is the same limit")

    def test_what_only_they_can_end_says_what_to_do(self):
        for kind, words in (("login", "Type /login"), ("pay", "nothing left to spend"), ("", "type /run-studio")):
            self.fails(kind)
            self.look()
            self.assertIn(words, self.later(3700), kind)

    def test_an_error_that_may_pass_is_called_out_after_half_an_hour(self):
        self.fails("error", again=at(600))
        self.look()
        self.assertEqual(self.later(1000), "")
        for ago in (1700, 1900):  # a try in between has failed as well, so its stand has only begun again
            running.note(state=running.WORKING)
            self.look()
            self.fails("error", again=at(600))
            running.note(failing=at(-ago))
            self.look()
            said = self.later()
            self.assertEqual(said.startswith("The studio has stood for half an hour"), ago > 1800, said)
        self.assertIn("It tries again by itself at ", said)

    def test_a_window_that_closes_after_a_long_silence_was_called_out_is_called_out_too(self):
        running.note(state=running.WORKING, at=at(-3600))
        with mock.patch.object(running, "heard", return_value=at(-3600)):
            self.look()
            self.assertIn("Nothing is heard of the studio", self.later())
            self.look()
            with mock.patch.object(running, "_gone", return_value=True):
                self.look()
                self.assertIn("its window was closed", self.later(3700))

    def test_a_window_that_was_closed_is_called_out_and_a_run_that_was_ended_is_not(self):
        running.note(state=running.ENDED, at=at(0), why=running.CLOSED)
        self.assertEqual([running.status()[k] for k in ("state", "gone")], ["silent", True])
        self.look()
        self.assertIn("its window was closed", self.later())
        running.note(why="enough")
        self.look()
        self.assertEqual(self.later(4000), "")

    def test_while_they_hold_it_nothing_is_missing(self):
        self.asks()
        self.look()
        self.assertIsNone(on_the_page(running.pause))
        self.assertEqual(self.later(), "")

    def test_every_sentence_fits_a_phone(self):
        for kind in ("limit", "login", "pay", "error", ""):
            self.fails(kind, until=at(40 * 3600), again=at(600))
            running.note(failing=at(-3600))
            self.assertLessEqual(len(calls.stands(self.view())[1]), calls.LONGEST, kind)


class NotAtNight(Stands):
    def night(self, yes):
        return mock.patch.object(calls, "at_night", return_value=yes)

    def test_what_came_in_the_night_is_said_once_in_the_morning(self):
        with self.night(True):
            self.ticket("T-0001", "done", kind="sketch")
            self.assertEqual([self.look(), self.look()], ["", ""])
            self.ticket("T-0002", "done")
            self.assertEqual(self.look(), "")
        self.assertEqual(self.look(), "Demo Game: the first piece of the real game can be played now.")
        self.assertEqual(self.later(4000), "")

    def test_a_studio_that_stands_since_the_night_is_said_at_eight(self):
        self.asks()
        with self.night(True):
            self.look()
            self.assertEqual(self.later(3600), "")
        self.assertIn("for your yes", self.look())

    def test_the_night_goes_by_the_clock_and_only_when_they_chose_it(self):
        mock.patch.stopall()
        hours = []
        for quiet in (False, True):
            on_the_page(lambda: running.set_quiet(quiet))
            for hour in (21, 22, 3, 7, 8):
                with mock.patch.object(calls, "datetime", mock.Mock(datetime=mock.Mock(now=lambda: datetime.datetime(2027, 1, 1, hour)))):
                    hours.append(calls.at_night())
        self.assertEqual(hours, [False] * 5 + [False, True, True, True, False])

    def test_a_call_from_just_before_the_night_still_reaches_the_phone_in_the_morning(self):
        on_the_page(lambda: running.set_quiet(True))
        for hours, fresh in ((0.5, True), (3, False), (10.5, True), (11.5, False)):
            self.assertIs(calls._fresh({"at": at(-hours * 3600)}), fresh, hours)


class ThePhone(Stands):
    def call_out(self):
        self.ticket("T-0001", "done", kind="sketch")
        self.assertTrue(self.look())

    def test_do_not_tell_me_silences_the_phone_too(self):
        self.call_out()
        self.assertIsNone(on_the_page(lambda: running.set_calls(False)))
        self.assertIs(calls.last()["on"], False)
        self.assertEqual((calls.to_send(self.view(), ["x"]), calls.rings(self.view(), ["x"])), ("", False))
        self.assertIsNone(on_the_page(lambda: running.set_calls(True)))
        self.assertIn("the sketch", calls.to_send(self.view(), ["x"]))

    def test_neither_is_for_an_agent_to_say(self):
        for how in (running.set_calls, running.set_quiet):
            self.assertTrue(how(how is running.set_quiet))
        self.assertEqual((running.calls_them(), running.quiet_at_night()), (None, False))

    def test_a_run_that_begins_forgets_why_the_last_message_did_not_arrive(self):
        self.call_out()
        calls.answered({"pushSent": False, "disabledReason": "no_transport"})
        self.assertFalse(calls.rings(self.view(), ["x"]))
        self.assertIsNone(running.begin())
        self.assertEqual(calls.last()["phone"], "")
        self.assertTrue(calls.rings(self.view(), ["x"]))

    def test_an_agent_that_asks_while_the_conversation_rests_wakes_it_for_the_phone(self):
        running.note(state=running.RESTING)
        running.asks("run-1", "a1", "c", "Push", "", "Bash")
        running.note(state=running.ASKING, was=running.RESTING)
        self.look()
        self.later()
        self.assertTrue(calls.rings(self.view(), ["x"]))
        self.assertIn("may it run a command?", calls.to_send(self.view(), ["x"]))


class WhyItFailed(unittest.TestCase):
    def test_what_claude_code_says_is_told_apart(self):
        for error, said, kind in (("rate_limit", LIMIT, "limit"), ("rate_limit", "You've hit your weekly limit \u00b7 resets Jan 5, 6pm", "limit"),
                                  ("rate_limit", "You've hit your Opus limit", "limit"), ("rate_limit", "API Error: 429 rate_limit_error", "error"),
                                  ("rate_limit", "API Error: Server is temporarily limiting requests (not your usage limit)", "error"),
                                  ("billing_error", "x", "pay"), ("rate_limit", "You've hit your monthly spend limit", "pay"),
                                  ("authentication_failed", "x", "login"), ("unknown", "Please run /login", "login"), ("server_error", "Overloaded", "error")):
            self.assertEqual(keep_going.kind_of(error, said), kind, said)

    def test_the_end_of_a_limit_is_read_as_the_clock_of_this_computer_has_it(self):
        now = datetime.datetime(2027, 1, 1, 15, 20)
        for said, then in ((LIMIT, (2027, 1, 1, 18, 0)), ("resets 3:30am", (2027, 1, 2, 3, 30)), ("resets 12am", (2027, 1, 2, 0, 0)),
                           ("resets Jan 5, 6pm", (2027, 1, 5, 18, 0)), ("resets Jan 5 at 6pm", (2027, 1, 5, 18, 0)), ("It is lifted at 6 pm.", (2027, 1, 1, 18, 0)),
                           ("resets 3:15pm", (2027, 1, 1, 15, 15))):
            utc = datetime.datetime(*then).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            self.assertEqual(keep_going.limit_ends(said, now), utc, said)
        for said in ("You've hit your limit", "resets Jan 32, 6pm", "resets soon"):
            self.assertEqual(keep_going.limit_ends(said, now), "", said)

    def test_it_is_tried_again_a_minute_after_the_limit_is_over_and_not_an_hour(self):
        for failing, until, pause in ((at(-7200), at(900), 960), (at(-7200), at(9000), 3600), (at(0), "", 600), (at(0), at(-30), 60)):
            self.assertAlmostEqual(keep_going.pause_of(running, failing, until), pause, delta=3)


class TheHook(NextBase):
    def test_it_notes_the_kind_the_end_and_the_next_try(self):
        with a_run(RUN), mock.patch.object(keep_going, "wait", return_value=None) as wait, mock.patch.object(keep_going, "awake", mock.MagicMock()):
            call = {"hook_event_name": "StopFailure", "session_id": RUN, "error": "rate_limit", "last_assistant_message": LIMIT}
            with mock.patch.object(keep_going.sys, "stdin", mock.Mock(buffer=mock.Mock(read=lambda: json.dumps(call).encode()))):
                keep_going.main()
            self.assertTrue(wait.called)
            stops = running.read()["stops"]
            self.assertEqual((stops["kind"], stops["until"]), ("limit", keep_going.limit_ends(LIMIT)))
            self.assertEqual([running.status()[k] for k in ("state", "kind", "until")], ["failed", "limit", stops["until"]])

    def test_a_long_turn_that_ran_nothing_goes_on_failing_and_is_no_new_stand(self):
        for ran in (False, True):
            with a_run(RUN), mock.patch.object(keep_going, "wait", return_value=None), mock.patch.object(keep_going, "awake", mock.MagicMock()):
                since = at(-7200)
                fc._mark(RUN).unlink()  # left when the run began
                running.note(state=running.WORKING, at=at(-900), failing=since)
                if ran:
                    fc.note_guards(RUN)
                call = {"hook_event_name": "StopFailure", "session_id": RUN, "error": "server_error", "last_assistant_message": "API Error: timed out"}
                with mock.patch.object(keep_going.sys, "stdin", mock.Mock(buffer=mock.Mock(read=lambda: json.dumps(call).encode()))):
                    keep_going.main()
                self.assertEqual(running.read()["failing"] == since, not ran)

    def test_another_conversation_in_the_same_window_is_no_window_that_was_closed(self):
        for reason, state in (("clear", "ended"), ("other", "silent")):
            with a_run(RUN):
                call = {"hook_event_name": "SessionEnd", "session_id": RUN, "reason": reason}
                with mock.patch.object(keep_going.sys, "stdin", mock.Mock(buffer=mock.Mock(read=lambda: json.dumps(call).encode()))):
                    keep_going.main()
                self.assertEqual(running.status()["state"], state)


SITS = """const sits = (there, ago) => { document = { visibilityState: there ? "visible" : "hidden", hasFocus: () => there }; touched = Date.now() - ago * 1000; };"""
CALL = {"id": "", "text": "", "game": "", "card": "", "phone": "", "on": None, "quiet": False}


class ThePage(PageCase):
    def run_(self, code, run=None, **more):
        return self.ask([self.studio(run or {}, plans=PLANS, call=dict(CALL, **more))], NOTES + SITS + code)[0]

    def test_it_says_what_is_the_matter_and_what_to_do(self):
        sky = "const { head, line } = standing(); return [said([head]), said([line]), !!runStands().type];"
        soon = at(3 * 3600)
        for run, head, words, types in (
                (dict(state="asking", tool="Bash", why="Push"), "The studio waits for your yes", "may it run a command? One click there", False),
                (dict(state="failed", kind="limit", until=soon), "Your plan is used up for now", "You need not do anything.", False),
                (dict(state="failed", kind="login"), "The studio needs you for a moment", "Type /login in its window", True),
                (dict(state="failed", kind="pay"), "The studio needs you for a moment", "nothing left to spend", True),
                (dict(state="failed", kind="error", until=soon, why="Overloaded"), "The studio stands still for now", "It tries again by itself ", True),
                (dict(state="failed", kind=""), "The studio has stopped", "Nothing wakes it by itself.", True)):
            got = self.run_(sky, run)
            self.assertEqual((got[0], got[2]), (head, types))
            self.assertIn(words, got[1])
        self.assertNotIn("goes on by itself", self.run_(sky, dict(state="failed", kind="limit", until=soon, paused=at(-60)))[1])

    def test_no_message_comes_while_they_sit_at_the_page_and_one_does_when_it_lies_open_before_nobody(self):
        got = self.run_("""await press("calls/set"); call("1"); sits(true, 0); call("2"); const there = shown.length;
            sits(true, 130); call("3"); sits(false, 0); call("4"); return [there, shown.length];""")
        self.assertEqual(got, [0, 2])

    def test_a_message_kept_back_from_somebody_who_had_left_already_comes_two_minutes_later(self):
        got = self.run_("""await press("calls/set"); call("1"); const counts = [], now = Date.now();
            const waits = (touch, front) => {
                const before = shown.length; sits(true, 60); call("c" + counts.length); callLater();
                const kept = shown.length - before, last = touched; sits(front, 0); touched = touch ? now + 1000 : last;
                Date.now = () => now + 200000; callLater(); callLater(); Date.now = () => now;
                counts.push([kept, shown.length - before]);
            };
            waits(false, true); waits(true, true); waits(false, false); return counts;""")
        self.assertEqual(got, [[0, 1], [0, 0], [0, 0]])

    def test_a_page_that_gets_no_answer_any_more_says_so_once(self):
        code = """await press("calls/set"); sits(false, 0); callLost(); const first = shown.length; lostAt = Date.now() - 130000; callLost(); callLost();
            const lost = shown.map((n) => n.body); callThem(); callLost(); return [first, lost, lostAt > 0 && lostAt < Infinity];"""
        first, lost, again = self.run_(code, dict(state="working"))
        self.assertEqual((first, len(lost), again), (0, 1, True))
        self.assertIn("If it is closed, open it in the studio folder and type /run-studio.", lost[0])
        self.assertEqual(self.run_(code, dict(state="failed", kind="limit"))[1], [])
        for ends, calls_ in ((at(3600), 0), (at(-60), 0), (at(-900), 1)):  # a window that was closed while its limit held
            self.assertEqual(len(self.run_(code, dict(state="failed", kind="limit", until=ends))[1]), calls_, ends)

    def test_the_choice_goes_to_the_studio_for_the_phone_and_no_message_comes_after_a_no(self):
        on, off, other = self.run_("""const did = []; send = (route, body) => did.push(body.do); await press("calls/set"); call("1"); call("2"); const on = shown.length;
            const quiet = find(drawn("plans"), "calls/quiet"); quiet.on.click({ detail: 0 }); await press("calls/set"); const off = did.slice();
            wantsCalls = true; studio.call = { ...studio.call, on: false }; call("3", { on: false }); return [on, off, [shown.length, said(drawn("plans")).includes("Do not tell me")]];""")
        self.assertEqual((on, off, other), (1, ["calls-on", "quiet-on", "calls-off"], [1, False]))

    def test_the_quiet_hours_are_said_once_they_are_chosen(self):
        words = self.run_("""await press("calls/set"); return said(drawn("plans"));""", quiet=True)
        self.assertIn("Between 10 pm and 8 am it stays silent, on your phone too.", words)
        self.assertIn("At any hour again", words)


if __name__ == "__main__":
    unittest.main()
