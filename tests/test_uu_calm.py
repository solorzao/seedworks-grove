"""The page at one look (C16, C19): its settings are one card of shut lines, and what somebody comes for stands first.
The page's own script runs in node, with a stand-in for the browser (test_p_page_run.py).
"""
import json
import re
import shutil
import unittest

import test_p_page_run
from test_p_page_run import AGENT, GATE, NEXT, PAGE, RUN, PageCase

PLANS = {"at_once": False, "wishes": False, "begun": []}
CALL = {"id": "", "text": "", "game": "", "card": "", "phone": "", "on": None, "quiet": False}
AWAKE = {"how": "on", "state": ""}
LINES = """const lines = (some = drawn('plans')) => some.filter((n) => n.className === 'setting'), head = (n) => n.kids[0].kids, stands = (n) => head(n)[1];
    const line = (key) => lines().find((n) => n.kids[0].dataset.key === key);"""


class TestTheSettings(PageCase):
    def one(self, code, **more):
        return self.ask([self.studio({}, **{"plans": PLANS, "awake": AWAKE, "call": CALL, **more})], LINES + code)[0]

    def test_they_are_one_card_of_shut_lines_and_each_says_how_it_stands(self):
        """Three of them stood wide open, a thousand points high, before whoever only wanted to look in."""
        title, now, keys = self.one("""globalThis.Notification = { permission: 'default' }; const d = drawn('plans'); return [said(d[0]), lines(d).map((n) => [!!n.open, said(head(n)[0]), said(stands(n))]),
            lines(d).map((n) => ['plans/set', 'plans/means', 'wishes/set', 'awake/set', 'calls/set'].filter((key) => find([n], key)))];""")
        self.assertEqual((title, now), ("How the studio works with you", [
            [False, "Your yes to a plan", "It waits for my yes"], [False, "Your yes to your own wishes", "It asks me once more"],
            [False, "Keep this computer awake", "On"], [False, "Tell me when there is something to play or to answer", "Off"]]))
        self.assertEqual(keys, [["plans/set", "plans/means"], ["wishes/set"], ["awake/set"], ["calls/set"]], "each has its button, and what it means")

    def test_the_other_way_shows_on_the_line_too(self):
        now = self.one("""wantsCalls = true; globalThis.Notification = { permission: 'granted' }; return lines().map((n) => said(stands(n)));""",
                       plans={**PLANS, "at_once": True, "wishes": True}, awake={"how": "on-battery", "state": "holds"}, call={**CALL, "quiet": True})
        self.assertEqual(now, ["It begins at once", "It begins at once", "On, also on battery", "On, not at night"])
        self.assertEqual(self.one("return said(stands(line('awake/line')));", awake={"how": "off", "state": ""}), "Off")
        self.assertEqual(self.one("return lines().length;", awake=None, call=None), 2, "an older server knows nothing of the others")

    def test_what_needs_their_eyes_stands_on_the_shut_line(self):
        look = "const s = stands(line('%s')); return [said(s), s.cls];"
        for state, words in (("battery", "Off while on battery"), ("cannot", "It may fall asleep"), ("off", "Off, so it may fall asleep")):
            with self.subTest(state):
                self.assertEqual(self.one(look % "awake/line", awake={"how": "off" if state == "off" else "on", "state": state}), [words, "bad"])
        self.assertEqual(self.one(look % "awake/line", awake={"how": "on", "state": "holds"}), ["On", ""])
        refused = "wantsCalls = true; globalThis.Notification = { permission: 'denied' }; "
        self.assertEqual(self.one(refused + look % "calls/line"), ["The browser refuses it", "bad"])
        phone = {**CALL, "phone": "Remote Control inactive"}
        self.assertEqual(self.one(look % "calls/line", call=phone), ["Not on your phone", "bad"])
        self.assertEqual(self.one("globalThis.Notification = { permission: 'default' }; find(drawn('plans'), 'calls/phone').on.click({ detail: 0 }); " + look % "calls/line", call=phone), ["Off", ""], "they want to hear no more of it")

    def test_what_somebody_opened_stays_open_when_the_page_draws_it_anew(self):
        now = self.one("""const first = line('awake/line'); first.open = true; first.on.toggle(); const then = lines().map((n) => !!n.open);
            const again = line('awake/line'); again.open = false; again.on.toggle(); return [then, lines().map((n) => !!n.open)];""")
        self.assertEqual(now, [[False, False, True, False], [False] * 4])

    def test_whoever_is_led_to_a_setting_finds_it_open(self):
        """"Change this" leads to the button that keeps the computer awake. The button is in a shut line."""
        led, back = self.one("""const top = { dataset: { key: 'awake/line' }, contains: (n) => n === top, closest: () => fold, focus() {} }, fold = { open: false, firstChild: top, querySelector: () => top }, seen = [];
            const set = { closest: (what) => what === '.setting' || !fold.open ? fold : null, focus() { seen.push(fold.open); } };
            reallyFocus(set); const led = [fold.open, opened.has(lines()[2].kids[0].dataset.key), seen];
            fold.open = false; opened.clear(); reallyFocus(top); return [led, [fold.open, opened.size]];""")
        self.assertEqual(led, [True, True, [True]])
        self.assertEqual(back, [False, 0], "whoever comes back to the line itself finds it as they left it")

    def test_what_is_shut_is_not_opened_by_a_control_that_went(self):
        """Where a control goes that had the focus, the one before it gets that. It is never one in a shut line."""
        self.assertIn('"[data-key]:not(details:not([open]) > :not(summary) *)"', self.page)


class TestTheSky(PageCase):
    """Whoever looks in for half a minute finds the same things in the same order, however the studio stands."""
    SKY = test_p_page_run.TestSomebodyComesBack.AT.replace("const words = ", "const told = ") + """const plain = el; el = (...of) => Object.assign(plain(...of), { style: any }); shape = () => ({ textContent: "", setAttribute() {} });
      const words = () => drawn("hello").flatMap((n) => n.kids || []).find((n) => n.cls === "words").kids, what = (n) => n.cls !== "sky-do" ? n.tag === "h1" ? "head" : n.cls : find([n], "sky/game") || find([n], "sky/look") ? "game" : n.kids[0].dataset.key || "type";
      here(at(9), at(8)); studio.news = [done("T-0001", 7)]; Object.assign(studio.games[0], { picture: at(7), album: [{ id: "now", ts: at(7), at: at(7) }] }); """
    SAID = [{"at": RUN["at"], "text": "The harbour is built."}, {"at": RUN["at"], "text": "Testing found three faults. " * 9}]

    def sky(self, run, code, **more):
        return self.ask([self.studio({**run, "said": self.SAID}, news=[], **more)], self.SKY + code)[0]

    def test_at_what_it_is_then_whether_something_waits_then_the_game_and_what_is_new(self):
        order = "return words().map(what);"
        self.assertEqual(self.sky(dict(state="working"), order, working=[AGENT]),
                         ["greet", "head", "f", "none-waits", "f new", "game", "sky/news", "sky/tell", "f says", "link small", "before"])
        self.assertEqual(self.sky(dict(state="silent", gone=True), order), ["greet", "head", "f", "type", "none-waits", "f new", "game", "sky/news", "sky/tell"])
        self.assertEqual(self.sky(dict(state="asking"), order, waiting=[GATE]), ["greet", "head", "f", "f new", "game", "sky/news", "sky/tell"])

    def test_that_nothing_waits_is_said_and_never_when_nobody_can_know_it(self):
        rest = "return said([restWords()]);"
        for run, more, words in ((dict(state="working"), {}, "Nothing waits for you."), (dict(state="working", paused=RUN["at"]), {}, "Nothing else waits for you."), (dict(state="failed"), {}, "Nothing else waits for you."),
                                 (dict(state="asking"), dict(waiting=[GATE]), ""), (dict(state="resting"), dict(next=[]), ""), (dict(state="working"), dict(unsure=True), ""), (dict(state="working"), dict(games=[], game={}), "")):
            with self.subTest(run=run, more=list(more)):
                self.assertEqual(self.ask([self.studio(run, **more)], rest), [words])

    def test_how_many_things_wait_stands_out_where_something_else_comes_first(self):
        stands_out = "const line = standing().line.flat(9).filter((n) => n && n.cls === 'for-you'); return line.map((n) => n.textContent);"
        runs = [dict(state="asking"), dict(state="failed"), dict(state="silent", gone=True), dict(state="resting", paused=RUN["at"])]
        self.assertEqual(self.ask([self.studio(run, waiting=[GATE, GATE]) for run in runs], stands_out), [["2 things wait for you below."]] * len(runs))

    def test_a_way_leads_to_the_game_wherever_its_picture_does_not_stand_on_top(self):
        code = """studio.news = [done("Q-1", 7, "question.closed")]; %s; return !!find(words(), "sky/look");"""
        self.assertEqual([self.sky(dict(state="asking"), code % more, waiting=[GATE]) for more in ("", "studio.games[0].album = []")], [True, False])
        self.assertFalse(self.sky(dict(state="working"), code % ""), "it stands right below")
        self.assertEqual(self.sky(dict(state="asking"), """return words().map(what).filter((k) => k === "game").length;""", waiting=[GATE]), 1, "one is enough")

    def test_on_a_phone_it_leads_to_the_open_card_that_shows_the_picture_instead(self):
        """The large picture is not shown there a second time, and the button led nowhere."""
        seen = self.ask([self.studio({})], """Object.assign(studio.games[0], { picture: "2026-12-31T08:00:00Z", album: [{ id: "now", ts: "2026-12-31T08:00:00Z", at: "2026-12-31T08:00:00Z" }] }); const went = [], node = (name, shown) => ({ name, getClientRects: () => shown ? [1] : [], scrollIntoView: () => went.push(name) }), card = node("card", true);
          focusOn = (n) => went.push("focus " + n.name); goTo = () => null; const got = [];
          for (const shown of [true, false]) { document = { getElementById: (id) => node(id, shown || id !== "show-h"), querySelector: () => card }; lookAt("demo"); got.push(went.splice(0)); } return got;""")[0]
        self.assertEqual(seen, [["focus show-h", "show-h"], ["focus now-h", "card"]])

    def test_a_long_answer_and_the_last_words_are_cut_and_can_be_read_whole(self):
        long = "The mood stays as it is. " * 20
        wish = {"id": "W-000001", "project": "demo", "kind": "wish", "text": "Louder", "title": "", "about": "", "state": "taken", "made": RUN["at"], "answer": long, "answered": RUN["at"], "taken": RUN["at"]}
        answer, whole, last = self.ask([self.studio(dict(state="working", said=self.SAID), wishes=[wish])],
                                       """const d = drawn("tell"); return [!!find(d, "more/answer/W-000001"), said(d).includes(studio.wishes[0].answer.trim()), !!find([saysWords()].flat(9).filter(Boolean), "more/says/" + studio.run.said[1].at)];""")[0]
        self.assertEqual((answer, whole, last), (True, True, True))


class TestWhereThePartsStand(PageCase):
    """The left side was empty for 2,500 points below the picture, while the right one went on and on."""
    DOM = """const moved = [], all = new Map(), columns = %s.map((ids) => { const column = { kids: [], insertBefore(n, next) { moved.push(n.id); const from = n.parentNode.kids; from.splice(from.indexOf(n), 1);
          n.parentNode = column; column.kids.splice(next ? column.kids.indexOf(next) : column.kids.length, 0, n); } };
        for (const id of ids) { const n = { id, parentNode: column, over: false, get nextElementSibling() { const row = this.parentNode.kids; return row[row.indexOf(this) + 1] || null; }, querySelectorAll: () => [], contains: () => false, matches: () => n.over };
          column.kids.push(n); all.set(id, n); } return column; });
      document = { getElementById: (id) => all.get(id), activeElement: {}, hasFocus: () => true }; fitMore = () => null; lastLook = new Date().toISOString();
      const stand = (one, first = newsFirst) => { oneColumn = { matches: one }; newsFirst = first; moved.length = 0; arrange(); return columns.map((c) => c.kids.map((n) => n.id)); }; """

    def setUp(self):
        super().setUp()
        self.script = self.script.replace("\nconst oneColumn = ", "\nlet oneColumn = ")
        main = self.page.split("<main>")[1].split("</main>")[0]
        self.parts = [re.findall(r'<(?:section|nav) id="([\w-]+)"', part) for part in re.split(r'<div class="(?:path|grove|path wide)">', main)[1:]]
        self.calm, self.waits = self.studio(dict(state="working")), self.studio(dict(state="working"), waiting=[GATE])

    def stand(self, code):
        return self.ask([self.calm, self.waits], self.DOM % json.dumps(self.parts) + code)

    def test_nothing_waits_and_the_grove_stands_below_the_picture(self):
        (left, right, wide), (left_waits, right_waits, wide_waits) = self.stand("return stand(false, true);")
        self.assertEqual(left, ["show", "waiting", "next", "pulse", "games"])
        self.assertEqual(left_waits, ["waiting", "next", "show", "pulse"])
        rest = ["ahead", "tell", "begun", "plans", "faults", "newer"]
        self.assertEqual(right, ["playing", "tried", "news", *rest])
        self.assertEqual(right_waits, [*right, "games"], "beside long cards the right side has the room")
        self.assertEqual(wide[0], "story")
        self.assertEqual(wide, wide_waits)

    def test_what_is_only_suggested_does_not_push_the_game_down(self):
        """The studio had nothing left to do, and its person came back to an old answer, a bench and a suggestion, with the game out of sight."""
        for folder in ("experiments", "bugs", "requests", "tickets"):  # the pretend game has damaged files in there
            shutil.rmtree(self.game / folder, ignore_errors=True)
            (self.game / folder).mkdir()
        self.emit("project.created")
        idle, nobody = self.studio(dict(state="resting"), idle=["demo"], next=[]), self.studio(dict(state="none"))
        orders = self.ask([idle, nobody], self.DOM % json.dumps(self.parts) + "return [!!nextStep(), stand(false)[0].slice(0, 3)];")
        self.assertEqual(orders, [[True, ["show", "waiting", "next"]], [True, ["waiting", "next", "show"]]], "where nobody works by itself the next step is theirs")

    def test_on_a_phone_what_waits_then_what_can_be_played_then_what_is_new(self):
        calm, waits = ([id for column in columns for id in column] for columns in self.stand("return stand(true, true);"))
        rest = ["ahead", "tell", "begun", "games", "plans", "faults", "newer", "pulse", "story"]
        self.assertEqual(calm[:15], ["show", "playing", "tried", "news", "waiting", "next", *rest])
        self.assertEqual(waits[:15], ["waiting", "next", "show", "playing", "tried", "news", *rest])

    def test_what_was_put_away_goes_to_the_end_and_comes_back_to_the_front(self):
        wide, phone, again = self.stand("return [stand(false, false)[1].pop(), stand(true, false)[1].slice(3, 5), stand(false, true)[1].indexOf('news')];")[0]
        self.assertEqual((wide, phone, again), ("news", ["games", "news"], 2))

    def test_no_part_gets_lost_and_a_second_look_moves_nothing(self):
        every = sorted(id for part in self.parts for id in part)
        for walks in self.stand("return [[false, true], [true, true], [false, false], [true, false], [false, true]].map(([one, first]) => { const columns = stand(one, first); stand(one, first); return [columns.flat(), moved.slice()]; });"):
            for ids, again in walks:
                self.assertEqual((sorted(ids), again), (every, []))

    def test_where_somebody_may_be_writing_is_never_moved(self):
        """A box that is moved loses the focus, and on a phone the keyboard goes."""
        for moved in self.stand("const seen = []; for (const one of [false, true, false]) for (const first of [true, false]) { stand(one, first); seen.push(...moved); } return seen;"):
            self.assertEqual({"waiting", "next", "ahead", "tell", "plans"} & set(moved), set())
            self.assertIn("games", moved)

    def test_what_is_under_the_hand_waits_until_that_has_gone(self):
        """A question comes in while somebody is about to press a line of the grove."""
        stays, goes, later = self.ask([self.calm], self.DOM % json.dumps(self.parts) + """stand(false, true); all.get("games").over = true; studio.waiting = [s.waits]; const stays = stand(false)[0];
          all.get("games").over = false; const goes = stand(false); all.get("games").over = true; studio.waiting = []; lastLook = "2026-12-31T08:00:00.000Z"; return [stays, goes, stand(false)[0]];""".replace("s.waits", json.dumps(GATE)))[0]
        self.assertEqual(stays, ["waiting", "next", "show", "pulse", "games"], "the others are put around it")
        self.assertEqual((goes[0], goes[1][-1]), (["waiting", "next", "show", "pulse"], "games"))
        self.assertEqual(later[-1], "games", "a pointer that was forgotten there is no hand")

    def test_the_keys_go_through_them_as_one_sees_them(self):
        """What lies below both sides came before the whole right one."""
        main = self.page.split("<main>")[1].split("</main>")[0]
        self.assertEqual(re.findall(r'<div class="([^"]+)">', main), ["path", "grove", "path wide"])



class TestLongLists(PageCase):
    """A game grows in many small pieces. The page says which are at work, what comes next and how many more, and never all of them."""
    def pieces(self, run, stages, **more):
        view = self.studio(run, **more)
        view["game"]["demo"]["tickets"] = {"problems": [], "by_stage": {stage: stages.count(stage) for stage in stages}, "list": [
            {"id": "T-%04d" % i, "title": "Piece %d" % i, "stage": stage, "kind": "code", "request_ref": "", "experiment_ref": "", "given_up": False} for i, stage in enumerate(stages, 1)]}
        return view

    def test_three_that_are_being_made_and_how_many_more(self):
        view = self.studio({})
        view["games"][0]["making"] = [{"id": "T-%04d" % i, "what": "Piece %d" % i, "stage": "building", "since": "", "moved": "", "back": "", "stopped": "", "minutes": None} for i in range(1, 7)]
        words, = self.ask([view], "return said(drawn('ahead'));")
        self.assertIn("Piece 3", words)
        self.assertNotIn("Piece 4", words)
        self.assertIn("And 3 more.", words)

    def test_what_comes_next_goes_by_the_studios_own_list_and_then_by_what_is_ready(self):
        view = self.pieces({}, ["done", "backlog", "ready", "ready", "building", "blocked", "ready", "backlog"], next=[dict(NEXT[0], ids=["T-0007"], text='Begin with "Piece 7"')])
        ids, words = self.ask([view], "return [comesNext('demo'), said(pieces('demo', comesNext('demo')))];")[0]
        self.assertEqual(ids, ["T-0007", "T-0003", "T-0004", "T-0002", "T-0008"])
        self.assertEqual(words, "\u201cPiece 7\u201d, \u201cPiece 3\u201d, \u201cPiece 4\u201d and 2 more")
        self.assertIn('d.next.length ? el("p", "small num to-come", "Next: ", pieces(d.slug, d.next), ".") : null,', PAGE.read_text(encoding="utf-8"))  # in the drawer with the work
        view["game"]["demo"]["stopped"] = True
        self.assertEqual(self.ask([view], "return comesNext('demo');"), [[]], "nothing comes in a game that was stopped")

    def test_a_card_names_five_pieces_at_most_and_shows_a_plan_to_its_end(self):
        code = "const rows = (n) => Array.from({ length: n }, (_, i) => ['T-' + i, 'Piece ' + i, '']), lines = (...what) => inLines(...what).kids.map((li) => li.textContent); return [lines(rows(5)).length, lines(rows(7)), lines(rows(9), true).length];"
        five, seven, plan = self.ask([self.studio({})], code)[0]
        self.assertEqual((five, seven, plan), (5, ["Piece 0", "Piece 1", "Piece 2", "Piece 3", "And 3 more."], 9))

    def test_where_a_step_is_suggested_it_is_the_one_yellow_button(self):
        """"See what it suggests" and "Look at the game" were both yellow under "The studio has nothing left to do"."""
        code = """nextStep = () => (%s); const yellow = [], go = (n) => { if (!n || typeof n !== 'object') return; if (/ first$/.test(n.cls || '')) yellow.push(n.textContent); (n.kids || []).forEach(go); };
            skyDo().flat(Infinity).forEach(go); return [yellow, wayOn()];"""
        idle = self.studio({"state": "resting"}, next=[], idle=["demo"])
        self.assertEqual([self.ask([idle], code % step)[0] for step in ("{}", "null")], [[["See what it suggests"], True], [[], False]])
        page = PAGE.read_text(encoding="utf-8")
        for key in ("sky/game", "sky/sketch"):
            self.assertIn('button(wayOn() ? "btn small" : "btn small first", "%s",' % key, page)


if __name__ == "__main__":
    unittest.main()
