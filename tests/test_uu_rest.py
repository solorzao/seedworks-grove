"""Tests for the call when the studio has nothing left to do (C16): tools/calls.py, tools/whats_next.py, dashboard/server.py and the page."""
import shutil
import unittest
from unittest import mock

from studio_case import on_the_page
from test_b_server import TellBase
from test_p_page_run import AGENT, GATE, PageCase
from test_p_running import at
from test_p_whats_next import TICKET
from test_rr_call import NOTES, PLANS
from test_tt_stop import Stands

import calls
import question
import running
import server
import studio_events
import whats_next

LEFT = "The studio has nothing left to do for Demo Game. Say what you would like next, or look at what it suggests."
FAULT = "The harbour cannot be built: its picture is refused, whatever it shows."


class Rests(Stands):
    """A game with one piece in it, and a run that has come to rest after the last word of the person's."""
    def setUp(self):
        super().setUp()
        self.ticket("T-0001", "done", title="The old mill")
        self.emit("ticket.moved", ticket="T-0001", data={"from": "qa", "to": "done"})
        self.look()
        self.mark("slice", needed="later")
        for about in ("demo slice", "demo next"):  # what else it needs, and how it goes on: they let it be for now
            self.settle(about)
        running.note(state=running.RESTING, at=at(0), helpers=0, left=[])

    def answer(self, qid, say="yes"):
        on_the_page(lambda: super(Rests, self).answer(qid, say))

    def look(self, now=(), rests=True):
        before = calls.last()["id"]
        calls.look(self.view(), list(now), rests)
        after = calls.last()
        return after["text"] if after["id"] != before else ""

    def rest(self):
        """Five minutes of it."""
        self.look()
        return self.later(301)


class WhenNothingIsLeft(Rests):
    def test_the_list_of_such_a_game_is_empty_and_nothing_waits(self):
        found = self.items()
        self.assertEqual(([i["key"] for i in found["now"] if i["kind"] != "save"], found["waits"]), ([], []))

    def test_it_is_called_out_after_five_minutes_and_once(self):
        self.assertEqual([self.look(), self.later(200)], ["", ""])
        self.assertEqual(self.later(101), LEFT)
        self.assertEqual([self.look(), self.later(400), self.later(8000)], ["", "", ""])
        self.assertEqual([calls.last()[k] for k in ("game", "card")], ["", ""])

    def test_to_be_woken_for_the_call_is_no_new_rest(self):
        self.assertEqual(self.rest(), LEFT)
        running.note(state=running.WORKING, at=at(0))
        self.look(rests=False)
        running.note(state=running.RESTING, at=at(0))
        self.assertEqual([self.look(), self.later(4000), self.later(4000)], ["", "", ""])

    def test_after_something_new_the_next_rest_is_called_out_again(self):
        self.assertEqual(self.rest(), LEFT)
        self.ticket("T-0002", "done", title="The ferry")
        self.emit("ticket.moved", ticket="T-0002", data={"from": "qa", "to": "done"})
        self.look(now=["x"])
        self.assertEqual(self.look(), "")
        self.assertEqual(self.later(301), "", "once in an hour")
        self.assertEqual(self.later(3600), LEFT)

    def test_while_anything_goes_on_or_waits_it_is_none(self):
        self.look()
        self.assertEqual(self.look(now=["build demo T-0009"]), "")
        self.assertEqual(self.later(301), "", "the five minutes begin anew")
        self.ask("demo shape")
        self.assertIn("when you have", self.later(3600), "that is the call for what waits")

    def test_who_is_still_at_work_does_not_count_as_nothing(self):
        busy = dict(self.view(), working=[dict(AGENT)])
        self.assertEqual(calls.idle(busy, [], True), [])
        self.assertEqual(calls.idle(dict(busy, working=[dict(AGENT, quiet=True)]), [], True), ["demo"])
        running.note(helpers=1)
        self.assertEqual(calls.idle(self.view(), [], True), [], "a program in the background is at work too")
        running.note(at=at(-running.HANGS - 5), bell={"at": at(0), "pid": 0})
        self.assertEqual(calls.idle(self.view(), [], True), ["demo"], "it hangs, and holds nothing back any more")

    def test_a_held_studio_and_one_that_waits_for_a_limit_are_none(self):
        self.assertIsNone(on_the_page(running.pause))
        self.assertEqual(self.rest(), "")
        self.assertIsNone(on_the_page(running.go_on))
        running.note(state=running.FAILED, failing=at(0), stops={"kind": "limit", "until": at(3600), "again": at(600)})
        self.look()
        self.assertIn("used up what your plan allows", self.later(301))

    def test_who_runs_it_by_hand_gets_none(self):
        running.note(state=running.ENDED, at=at(0), why="enough")
        self.assertEqual(calls.idle(self.view(), [], False), [])

    def test_without_a_game_that_goes_on_there_is_nothing_to_say(self):
        on_the_page(lambda: self.gate("slice", "kill"))
        self.assertEqual(calls.idle(self.view(), [], True), [])
        self.assertEqual(calls.idle(dict(self.view(), games=[]), [], True), [])

    def test_do_not_tell_me_and_the_night_hold_for_it_too(self):
        self.look()
        with mock.patch.object(calls, "at_night", return_value=True):
            self.assertEqual(self.later(4000), "")
        self.assertEqual(self.look(), LEFT, "in the morning")
        with mock.patch.object(running, "calls_them", return_value=False):
            self.assertEqual(calls.to_send(self.view(), []), "")

    def test_two_games_are_both_named_and_more_are_your_games(self):
        view = self.view()
        for more, whose in ((["The Keeper's Island"], "Demo Game and The Keeper's Island"), (["The Keeper's Island", "Frogger"], "your games")):
            games = view["games"] + [dict(view["games"][0], slug="g%d" % n, title=title) for n, title in enumerate(more)]
            states = dict(view["game"], **{"g%d" % n: view["game"]["demo"] for n in range(len(more))})
            said = calls.nothing_left(dict(view, games=games, game=states), [], True)[1]
            self.assertTrue(said.startswith("The studio has nothing left to do for %s. Say what" % whose), said)


class WhenAPieceIsStopped(Rests):
    def stop(self, *titles):
        for n, title in enumerate(titles, 2):
            tid = "T-%04d" % n
            self.ticket(tid, "blocked", title=title)
            for a, b in (("ready", "building"), ("building", "blocked")):
                self.emit("ticket.moved", ticket=tid, data={"from": a, "to": b})
            self.settle("demo " + tid)  # not now

    def says(self):
        return calls.nothing_left(self.view(), [], True)[1]

    def test_it_says_so_in_the_words_of_the_page(self):
        self.stop("The harbour: a pier and two boats")
        self.assertEqual(self.says(), 'Demo Game: "The harbour" has stopped, for something is in its way, and nothing else is left to do. Say what you would like next.')
        self.assertEqual(self.rest(), self.says())
        self.emit("control.blocked", ticket="T-0002", control="C14", data={"used": 80})
        self.assertIn('"The harbour" has stopped, for it needs more work than a piece may take, and', self.says())
        page = (server.STATIC / "index.html").read_text(encoding="utf-8")
        for why in calls.WHY_STOPPED.values():
            self.assertIn('"%s"' % why, page)

    def test_a_piece_that_was_never_begun_counts_too_and_comes_after_the_others(self):
        for tid, title in (("T-0002", "The harbour"), ("T-0003", "The tunnel")):
            self.ticket(tid, "blocked", title=title)
        self.emit("ticket.moved", ticket="T-0003", data={"from": "ready", "to": "building"})
        self.emit("ticket.moved", ticket="T-0003", data={"from": "building", "to": "blocked"})
        self.assertIn('"The tunnel" and one more have stopped, and', self.says())

    def test_more_than_one_are_counted(self):
        self.stop("The harbour", "The tunnel", "The bridge")
        self.assertEqual(self.says(), 'Demo Game: "The harbour" and two more have stopped, and nothing else is left to do. Say what you would like next.')

    def test_what_waits_for_a_newer_studio_says_that(self):
        self.stop("The harbour")
        self.assertIsNone(studio_events.fault(FAULT, "tools/x.py stops", ["demo T-0002"]))
        self.assertEqual(self.says(), 'Demo Game: "The harbour" waits for a newer studio, and nothing else is left to do. Say what you would like next.')
        self.stop("The harbour", "The tunnel")
        self.assertIn('"The harbour" and one more have stopped, and', self.says(), "only one of them waits for that")

    def test_what_they_have_given_up_is_not_told(self):
        self.stop("The harbour")
        self.ticket("T-0002", "blocked", title="The harbour", given_up=True)
        self.assertEqual(self.says(), LEFT)

    def test_every_sentence_fits_a_phone(self):
        view = self.view()
        long = "An uncommonly long and winding name of a game or of a piece of it that goes on and on"
        for n in (0, 1, 2, 14):
            for stopped in ("steps", "other"):
                making = [{"id": "T-%04d" % i, "what": long, "stopped": stopped} for i in range(n)]
                tickets = [{"id": one["id"], "title": long, "stage": "blocked", "given_up": False, "request_ref": "", "experiment_ref": ""} for one in making]
                state = dict(view["game"]["demo"], tickets={"list": tickets, "problems": []})
                for titles in ([long], [long, long], [long] * 3):
                    games = [dict(view["games"][0], slug="g%d" % i, title=title, making=making) for i, title in enumerate(titles)]
                    said = calls.nothing_left(dict(view, games=games, game={g["slug"]: state for g in games}), [], True)[1]
                    self.assertLessEqual(len(said), calls.LONGEST, said)
                    self.assertRegex(said, r"(next|suggests)\.$")


class ThePhone(Rests):
    def test_the_bell_rings_once_and_the_list_says_what_to_send(self):
        with mock.patch.object(whats_next, "_me", return_value="run-1"), mock.patch.object(running, "mine", return_value=True), \
                mock.patch.object(running, "calls_them", return_value=None):
            self.assertIn("can be played now", calls.to_send(self.view(), []))
            self.assertIs(calls.rings(self.view(), []), False)
            self.later(200)
            self.assertIs(calls.rings(self.view(), []), False)
            self.assertEqual(self.later(101), LEFT)
            self.assertEqual([calls.rings(self.view(), []) for _ in range(2)], [True, False])
            running.note(state=running.WORKING, at=at(0))  # the bell has woken it
            self.assertEqual(whats_next._call(self.view(), {"now": [], "waits": []}), "Worth a call. First a PushNotification with these words: " + LEFT)
            self.assertEqual(whats_next._call(self.view(), {"now": [], "waits": []}), "")

    def test_what_is_over_by_then_is_not_sent(self):
        self.assertEqual(self.rest(), LEFT)
        self.assertEqual(calls.to_send(self.view(), ["build demo T-0009"]), "")


class TheServer(TellBase):
    def test_the_page_hears_for_which_games_nothing_is_left(self):
        self.assertEqual(self.studio()["idle"], [])
        rests = mock.patch.object(running, "status", return_value=dict(running.status(), state="resting"))
        with rests, mock.patch.object(whats_next, "items", return_value={"now": [], "waits": []}):
            self.assertEqual(self.studio()["idle"], ["demo"])
            question.ask("demo", {"title": "Well?", "then": "x", "fields": [
                {"id": "x", "label": "Say it", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]}]})
            self.assertEqual(self.studio()["idle"], [])
        with rests, mock.patch.object(whats_next, "items", side_effect=RuntimeError("boom")):
            self.assertEqual(self.studio()["idle"], [], "nobody knows")


class ThePage(PageCase):
    SKY = "const { head, line } = standing(); return [said([head]), said([line]), said([skyDo()])];"

    def setUp(self):
        super().setUp()
        for folder in ("experiments", "bugs", "requests", "tickets"):  # the pretend game has damaged files in there
            shutil.rmtree(self.game / folder, ignore_errors=True)
            (self.game / folder).mkdir()
        self.emit("project.created")

    def top(self, run=None, **more):
        view = self.studio(dict({"state": "resting"}, **(run or {})), **dict({"next": [], "idle": ["demo"]}, **more))
        view["games"][0]["title"] = "The Lantern Fox"
        return view

    def test_the_biggest_words_say_it_and_what_one_can_do(self):
        view = self.top()
        view["games"][0]["built"] = True
        head, line, do = self.ask([view], self.SKY)[0]
        self.assertEqual(head, "The studio has nothing left to do")
        self.assertEqual(line, "Say what you would like next for The Lantern Fox, or look at what it suggests.")
        for words in ("Tell the studio", "See what it suggests", "Play the game", "Begin another game"):
            self.assertIn(words, do)

    def test_each_button_does_what_it_says(self):
        view = self.top()
        view["games"][0]["built"] = True
        code = """const did = []; playGame = (from, slug, variant) => did.push(["play", slug, variant || ""]); wishPanel = (from, name) => did.push([name]); openCard = (key) => did.push(["open", key]);
            for (const key of ["sky/play", "sky/another", "sky/suggests"]) find([skyDo()].flat(Infinity).filter(Boolean), key).on.click({ detail: 0, currentTarget: null }); return did;"""
        self.assertEqual(self.ask([view], code)[0], [["play", "demo", ""], ["new-game"], ["open", "next"]])

    def test_a_sketch_is_played_as_one_and_without_either_there_is_no_button(self):
        code = "return said([skyDo()]);"
        sketch = self.top()
        sketch["games"][0].update(built=False, picture="", sketch={"state": "there", "ticket": "T-0001", "since": "", "numbers": [], "late": []})
        none = self.top()
        none["games"][0].update(built=False, sketch=None)
        far = self.top(screen=False)
        far["games"][0]["built"] = True
        got = self.ask([sketch, none, far], code)
        self.assertEqual(["Play the sketch" in got[0], "Play the" in got[1], "Play the" in got[2]], [True, False, False])

    def test_what_it_suggests_stands_on_the_page_then_and_only_then(self):
        code = "const step = nextStep(); return step ? step.what : '';"
        idle, busy = self.ask([self.top(), self.top(idle=[])], code)
        self.assertTrue(idle)
        self.assertEqual(busy, "", "the studio takes the next step itself")

    def stopped(self, *titles, begun=(), steps=()):
        """The page when these pieces are stopped: some were begun before, and of some the steps are used up."""
        for file in (self.game / "tickets").glob("*.md"):
            file.unlink()
        for n, title in enumerate(titles, 2):
            tid = "T-%04d" % n
            (self.game / "tickets" / (tid + ".md")).write_text(TICKET % (tid, title, "blocked", "", "", "code", ""), encoding="utf-8")
            for a, b in (("ready", "building"), ("building", "blocked")) if title in begun else (("ready", "blocked"),):
                self.emit("ticket.moved", ticket=tid, data={"from": a, "to": b})
            if title in steps:
                self.emit("control.blocked", ticket=tid, control="C14", data={"used": 80})
        return self.top()

    def test_what_is_stopped_is_named_with_its_reason(self):
        more = self.stopped("The harbour", "The tunnel", "The bridge", "The mill", begun=["The tunnel"])
        one = self.stopped("The harbour: a pier")
        long = self.stopped("The harbour", begun=["The harbour"], steps=["The harbour"])
        newer = dict(one, faults=[{"text": FAULT, "ts": "", "about": ["demo T-0002"]}])
        got = [line for _, line, _ in self.ask([one, long, newer, more], self.SKY)]
        self.assertEqual(got, [
            "\u201cThe harbour: a pier\u201d of The Lantern Fox is stuck: something is in its way. Say how it goes on, or what you would like next.",
            "\u201cThe harbour\u201d of The Lantern Fox is stuck: it needs more work than a piece may take. Say how it goes on, or what you would like next.",
            "\u201cThe harbour: a pier\u201d of The Lantern Fox waits for a newer studio. Say what you would like until then.",
            "\u201cThe tunnel\u201d, \u201cThe harbour\u201d and 2 more pieces of The Lantern Fox are stuck. Say how they go on, or what you would like next."])
        ahead, = self.ask([more], "return said(drawn('ahead'));")
        self.assertIn("Stuck, and not in your game yet:", ahead)
        for words in ("The harbour", "The tunnel", "The bridge", "Show all 4 stopped pieces"):
            self.assertIn(words, ahead)
        busy, = self.ask([dict(more, idle=[])], "return said(drawn('ahead'));")
        self.assertNotIn("The harbour", busy, "while the studio goes on only what was begun stands there")

    def test_all_that_comes_before_it_stays_first(self):
        cases = [(dict(state="working"), dict(idle=[], working=[AGENT]), "The studio is at work"), (dict(paused="2026-12-31T08:30:00.000Z"), dict(idle=[]), "You hold the studio"),
                 ({}, dict(idle=[], waiting=[GATE]), "1 thing waits for you"), (dict(state="failed", kind="limit"), dict(idle=[]), "Your plan is used up for now"),
                 ({}, dict(idle=[]), "Nothing to do for now")]
        got = self.ask([self.top(run, **more) for run, more, _ in cases], self.SKY)
        for (run, _, head), (is_head, _, below) in zip(cases, got):
            self.assertEqual(is_head, head, run)
            self.assertNotIn("Begin another game", below)

    def test_a_click_on_the_message_leads_to_the_top(self):
        code = NOTES + """await press("calls/set"); call("1"); call("2", { game: "", text: "The studio has nothing left to do." });
            focusOn = () => opens.push("top"); await shown.at(-1).onclick(); return opens.filter((x) => x !== "shut");"""
        view = self.studio({}, plans=PLANS, call={"id": "", "text": "", "game": "", "card": "", "phone": ""})
        self.assertEqual(self.ask([view], code)[0], ["top"])
        self.assertIn('lookAt(slug) : focusOn(byId("hello-h"), true)', self.page)

    def test_an_older_server_says_nothing_of_it(self):
        view = self.top()
        del view["idle"]
        self.assertEqual(self.ask([view], self.SKY)[0][0], "Nothing to do for now")

    def test_the_switch_says_that_it_is_worth_a_message(self):
        view = self.studio({}, plans=PLANS, call={"id": "", "text": "", "game": "", "card": "", "phone": ""})
        before, after = self.ask([view], NOTES + 'const a = said(drawn("plans")); await press("calls/set"); return [a, said(drawn("plans"))];')[0]
        for words in (before, after):
            self.assertIn("when the studio has nothing left to do", words)


if __name__ == "__main__":
    unittest.main()
