"""The story of a game on its page: the line with its branches, the moment that is opened, and what a click there does (C3, C19).
The page's own script runs in node with a stand-in for the browser, and the clicks go to the real server.
"""
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for folder in ("hooks", "tools", "tests"):
    sys.path.insert(0, str(REPO / folder))

from test_b_server import TellBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import shell_guard  # noqa: E402
import shell_words  # noqa: E402
import story  # noqa: E402

LINE = """The Lamp

A girl carries the last light home.

# The valley

## She sets out
The girl lights her lamp and goes.
Who: The girl
Feels: quiet, 1
Asks: Who put out the lamps?
+ The owl
### The owl asks
It wants to know where the light comes from.
+ The mouse
### The mouse asks
It wants to sit beside the light.
#### NOT HERE

## The storm
It blows, and everybody shuts the door.
Feels: tense, 3
> Knock
### Somebody opens
It is the miller.
> Go on alone

# The village

## The light comes on
The great moment. All the windows are warm.
Feels: glad, 5
Answers: Who put out the lamps?
""".replace("#### NOT HERE\n", "").replace("The great moment. All", "The great moment.\nAll")


class TestTheLine(PageCase):
    def told(self, code, text=LINE, **more):
        (self.game / "docs").mkdir(exist_ok=True)
        if text:
            (self.game / story.FILE).write_text(text, encoding="utf-8")
        return self.ask([self.studio(**more)], code)[0]

    def test_a_game_without_a_story_has_no_line_and_nothing_asks_for_one(self):
        self.assertIsNone(self.told('return drawn("story");', text=""))

    def test_the_story_is_on_the_page_of_its_game(self):
        got = self.told('const d = sections.find((s) => s.id === "story").pick(); return [d.slug, d.story.title, d.story.moments.length];')
        self.assertEqual(got, ["demo", "The Lamp", 6])

    def test_each_moment_is_a_button_that_says_its_name_its_people_its_feeling_and_whether_it_is_in_the_game(self):
        names = self.told("""const said_ = [], g = game(); const was = el;
            el = (...a) => { const n = was(...a); n.setAttribute = (k, v) => { if (k === "aria-label") said_.push(v); }; return n; };
            for (const m of g.story.moments) stationOf(g, m, "", () => {}, "x/"); return said_;""")
        self.assertEqual(names[0], "She sets out. The girl. it feels quiet. planned")
        self.assertIn("the great moment", names[-1])
        self.assertEqual(len(names), 6)

    def test_a_moment_may_have_any_name(self):
        """Every object of JavaScript has a "constructor", and a moment of that name left the whole page undrawn."""
        self.assertEqual(self.told('return Object.keys(taleMap(game(), game().story, () => {}, "x/").at).includes("constructor");',
                                   LINE.replace("## The storm", "## Constructor")), True)

    def test_the_bracket_round_ways_in_any_order_ends_where_they_come_together(self):
        self.assertEqual(self.told('return waysOf(game().story, "she-sets-out").sort();'), ["the-mouse-asks", "the-owl-asks"])

    def test_on_a_card_only_what_is_different_is_drawn_with_the_moment_before_and_the_one_after(self):
        got = self.told("""const s = structuredClone(game().story); momentOf(s, "the-storm").mark = "changed"; const a = aroundIt(s);
            return [a.moments.map((m) => [m.id, m.x]), a.lines.every((l) => momentOf(a, l.from) && momentOf(a, l.to)), a.size.across,
                a.places.map((p) => [p.name, p.from, p.to])];""")
        around = [["the-owl-asks", 0], ["the-mouse-asks", 0], ["the-storm", 1], ["somebody-opens", 2]]
        self.assertEqual(got, [around, True, 3, [["The valley", 0, 2]]])

    def test_a_change_goes_out_only_with_a_click_and_holds_what_is_different_and_nothing_else(self):
        got = self.told("""const g = game(), m = momentOf(g.story, "the-storm"); tale.open = m.id; tale.doing = "change";
            const form = changeForm(g, m), before = sent.length, name = find([form], "story/demo/the-storm/name");
            find([form], "story/keep").on.click({ detail: 0 }); const same = sent.length;
            name.value = "The great storm"; find([form], "story/keep").on.click({ detail: 0 }); return [before, same, sent];""")
        self.assertEqual(got[:2], [0, 0])
        sign = story.of(self.game)["sign"]  # of the file as it lies there: on Windows its lines end otherwise
        self.assertEqual(got[2], [["/api/story", {"project": "demo", "sign": sign, "moment": "the-storm", "do": "say", "name": "The great storm"}]])

    def test_in_another_way_what_stays_as_it_is_is_not_called_planned(self):
        """The draft knows nothing of what is built."""
        got = self.told("""const g = game(), way = structuredClone(g.story);
            for (const id of ["she-sets-out", "the-storm"]) momentOf(g.story, id).state = "there";
            momentOf(way, "the-storm").mark = "changed"; asFarAs(g, way);
            return ["she-sets-out", "the-storm", "the-owl-asks"].map((id) => momentOf(way, id).state);""")
        self.assertEqual(got, ["there", "planned", "planned"])  # what would be different is built anew
        code = self.page.split("\nfunction wayLine(")[1].split("\n}\n")[0]
        self.assertLess(code.index("asFarAs(g, story);"), code.index("aroundIt(story)"))

    def test_to_take_a_moment_out_is_asked_once_more(self):
        got = self.told("""const g = game(), m = momentOf(g.story, "the-storm"); tale.open = m.id; tale.doing = "";
            const acts = actsOf(g, g.story, m);
            let asked = ""; askTwice = (row, question, yes) => { asked = question; yes.on.click({ detail: 0 }); };
            const before = sent.length; find([acts], "story/out").on.click({ detail: 0 }); return [asked, before, sent];""")
        self.assertIn("The ways that begin there go with it.", got[0])
        self.assertEqual((got[1], got[2][0][1]["do"]), (0, "out"))

    def test_show_me_other_ways_is_a_wish_about_the_moment_and_needs_no_words(self):
        got = self.told("""const g = game(), m = momentOf(g.story, "the-storm");
            for (const one of [m, null]) find([askForm(g, one)], "story/ask").on.click({ detail: 0 }); return sent;""")
        self.assertEqual([(route, body["kind"], body["about"], body["text"]) for route, body in got],
                         [("/api/wish", "story", "story the-storm", "Show me other ways."), ("/api/wish", "story", "", "Show me other ways.")])

    def test_what_is_in_the_game_says_beforehand_that_it_is_built_anew(self):
        got = self.told("""return ["planned", "there", "building"].map((state) => said(builtAnew({ state }, "When you keep a change,")) || "");""")
        self.assertEqual(got[0], "")
        self.assertIn("the studio builds it anew", got[1])
        self.assertIn("takes your change along", got[2])

    def test_a_story_that_cannot_be_read_everywhere_says_so(self):
        self.assertIn('mendBox("A part of this story cannot be read."', self.page)


class TestTheClick(TellBase):
    def setUp(self):
        super().setUp()
        (self.game / "docs").mkdir(exist_ok=True)
        self.file = self.game / story.FILE
        self.file.write_text(LINE, encoding="utf-8")

    def click(self, **what):
        sign = story.sign_of(self.file.read_text(encoding="utf-8"))
        return self.tell("story", dict({"project": "demo", "sign": sign, "moment": "the-storm"}, **what))

    def test_what_they_write_stands_in_the_story_at_once_in_their_name(self):
        self.assertEqual(self.click(do="say", name="The calm", text="Nothing stirs."), (200, {"ok": True, "moment": "the-calm"}))
        theirs = LINE.replace("## The storm", "## The calm").replace("It blows, and everybody shuts the door.", "Nothing stirs.")
        self.assertEqual(self.file.read_text(encoding="utf-8"), theirs)
        last = self.log()[-1]
        self.assertEqual((last["type"], last["actor"], last["data"]["moment"]), ("story.changed", "human", "The storm"))

    def test_a_new_moment_is_named_in_the_answer(self):
        self.assertEqual(self.click(do="after", name="It clears up", text="Stars."), (200, {"ok": True, "moment": "it-clears-up"}))

    def test_a_story_that_has_changed_since_they_saw_it_is_not_changed(self):
        code, said = self.click(do="out", sign="0" * 64)
        self.assertEqual((code, said["ok"]), (409, False))
        self.assertIn("changed since you saw it", said["reason"])
        self.assertEqual((self.file.read_text(encoding="utf-8"), self.log()), (LINE, []))

    def test_what_the_story_cannot_take_is_refused_with_a_sentence(self):
        code, said = self.click(do="say", name="She sets out")
        self.assertEqual(code, 409)
        self.assertIn("There is already a moment called", said["reason"])


class TestWhoMayClick(unittest.TestCase):
    def test_each_address_that_the_guard_knows_has_its_no(self):
        """The address of the story stood in one list and not in the other, and an agent's command to it went through."""
        known = re.search(r"/api/\(([a-z|]+)\)", shell_words.API.pattern).group(1).split("|")
        self.assertIn("story", known)
        self.assertEqual(sorted(known), sorted(shell_guard.CALLS))


if __name__ == "__main__":
    unittest.main()
