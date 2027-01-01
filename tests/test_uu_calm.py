"""The page at one look (C16, C19): its settings are one card of shut lines, and what somebody comes for stands first.
The page's own script runs in node, with a stand-in for the browser (test_p_page_run.py).
"""
import unittest

from test_p_page_run import RUN, PageCase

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


if __name__ == "__main__":
    unittest.main()
