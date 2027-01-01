"""The whole story at one look, and taking hold of a part of it: a moment that changes its place, who is in it, and the words on a way (tools/story.py, C3)."""
import itertools
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
for folder in ("tools", "tests"):
    sys.path.insert(0, str(REPO / folder))

from test_b_server import TellBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
from test_qr_line import LINE  # noqa: E402
from test_qr_tale import TALE  # noqa: E402
import reached  # noqa: E402
import story  # noqa: E402


def names(text):
    return [one["name"] for one in story.read(text)["moments"]]


def places(text):
    found = story.read(text)
    return {one["name"]: found["places"][one["place"]]["name"] for one in found["moments"]}


class AnotherPlace(unittest.TestCase):
    def refused(self, what, text=TALE):
        with self.assertRaises(story.Refused) as caught:
            story.changed(text, what)
        return str(caught.exception)

    def put(self, moment, text=TALE, **where):
        return story.changed(text, dict({"do": "put", "moment": moment}, **where))

    def test_a_moment_goes_to_where_it_is_put_and_all_others_stay_in_their_places(self):
        new = self.put("five-get-on", behind="the-quarrel-breaks-out")
        self.assertEqual([one["name"] for one in story.parsed(new)[0]["line"]], ["The last ride", "The quarrel breaks out", "Five get on", "He takes off his cap", "Thursdays"])
        was, now = places(TALE), places(new)
        self.assertEqual({name for name in was if was[name] != now[name]}, {"Five get on", "Two begin to talk", "One parcel hums"})  # its own ways go with it
        self.assertEqual(story.read(new)["wrong"], [])

    def test_to_put_it_back_leaves_the_file_sign_by_sign(self):
        for text in (TALE, TALE.replace("\n", "\r\n"), TALE.rstrip("\n"), TALE.replace("## He takes", "# The snow\n\n## He takes")):
            line, where = story.parsed(text)[0]["line"], places(text)
            for one, other in itertools.permutations(line, 2):
                at = line.index(one)
                beside = [(side, line[n]["id"]) for side, n in (("before", at + 1), ("behind", at - 1)) if 0 <= n < len(line) and where[line[n]["name"]] == where[one["name"]]]
                for side in ("before", "behind"):
                    with self.subTest(moment=one["id"], side=side, other=other["id"]):
                        new = self.put(one["id"], text, **{side: other["id"]})
                        self.assertEqual(story.read(new)["wrong"], [])
                        self.assertEqual([it["name"] for it in story.read(new)["moments"] if it["end"]], [story.parsed(new)[0]["line"][-1]["name"]])
                        back = dict([beside[0]]) if beside else {"in": where[one["name"]]}
                        self.assertEqual(self.put(one["id"], new, **back), text)

    def test_on_a_way_of_its_own_too(self):
        text = story.changed(TALE, {"do": "after", "moment": "the-forester-heard-it", "name": "She laughs"})
        new = self.put("she-laughs", text, before="the-forester-heard-it")
        self.assertIn("> Stop at the halt\n### She laughs\n### The forester heard it\n", new)
        self.assertEqual(self.put("she-laughs", new, behind="the-forester-heard-it"), text)

    def test_empty_lines_between_the_moments_of_a_way_stay_as_they_were(self):
        tight = story.changed(TALE, {"do": "after", "moment": "the-forester-heard-it", "name": "She laughs"})
        for text in (tight.replace("\n### ", "\n\n### ").replace("\n> ", "\n\n> "), tight.replace("\n> Whistle", "\n\n> Whistle")):
            self.assertEqual(story.read(text)["wrong"], [])
            for one, other, side, back in (("she-laughs", "the-forester-heard-it", "before", "behind"), ("the-forester-heard-it", "she-laughs", "behind", "before")):
                new = self.put(one, text, **{side: other})
                self.assertEqual(new.count("\n\n"), text.count("\n\n"))
                self.assertEqual(self.put(one, new, **{back: other}), text)

    def test_it_does_not_leave_its_way_and_where_it_stands_nothing_changes(self):
        for where in ({"before": "the-old-poster"}, {"behind": "gone"}, {"behind": "five-get-on"}, {"in": "The vineyards"}, {}):
            self.assertIn("only on its own way", self.refused(dict({"do": "put", "moment": "five-get-on"}, **where)))
        self.assertEqual(self.put("five-get-on", behind="the-last-ride"), TALE)


class WhoAndTheWays(AnotherPlace):
    def say(self, moment, text=TALE, **what):
        return story.changed(text, dict({"do": "say", "moment": moment}, **what))

    def test_who_is_in_it_is_written_as_everywhere_else(self):
        new = self.say("thursdays", who="anton, hanne and BRUNO, The lad")
        self.assertEqual(next(one["who"] for one in story.read(new)["moments"] if one["name"] == "Thursdays"), ["Anton", "Hanne", "Bruno", "The lad"])
        self.assertEqual(self.say("thursdays", new, who="Anton"), TALE)
        self.assertEqual(self.say("thursdays", who="Anton; Hanne; Bruno; The lad"), new)
        self.assertNotIn("Who:", self.say("five-get-on", who="").split("## Five get on")[1].split("+ ")[0])

    def test_the_words_on_a_way_are_changed_where_it_leads_to_or_where_it_begins(self):
        new = self.say("the-forester-heard-it", says="Get off at the halt", name="The forester knows")
        self.assertIn("> Get off at the halt\n### The forester knows\n", new)
        self.assertEqual(self.say("the-quarrel-breaks-out", ways=["Get off at the halt", "Whistle, and drive on", "Look behind the shed"]), TALE.replace("> Stop at", "> Get off at"))
        self.assertIn("No way begins with this moment", self.refused({"do": "say", "moment": "thursdays", "says": "Wait"}))
        self.assertIn("not those that you saw", self.refused({"do": "say", "moment": "the-quarrel-breaks-out", "ways": ["One"]}))
        self.assertIn("Say what one does", self.refused({"do": "say", "moment": "the-forester-heard-it", "says": " "}))


class OnThePage(PageCase):
    def told(self, code, text=LINE, **more):
        (self.game / "docs").mkdir(exist_ok=True)
        (self.game / story.FILE).write_text(text, encoding="utf-8")
        return self.ask([self.studio(**more)], code)[0]

    def test_what_one_can_miss_hangs_below_the_moment_where_one_finds_it(self):
        self.assertEqual(self.told("return hangsOf(game().story);", TALE), {"the-old-poster": "the-quarrel-breaks-out"})

    def test_a_way_without_a_moment_has_its_words_also_where_the_row_ends_behind_it(self):
        got = self.told("""const g = game(), says = [], plain = el, laid = (node) => Object.assign(node, { style: { setProperty() {} }, offsetHeight: 60, querySelector: () => ({ offsetHeight: 40, offsetLeft: 0, offsetWidth: 20, offsetTop: 40 }) });
            el = (...given) => laid(plain(...given));
            return [2000, 560].map((W) => { const map = laid(taleMap(g, g.story, () => {}, "story/")); Object.values(map.at).forEach(laid); map.ink = { replaceChildren() {} }; says.length = 0; map.says = (l) => { says.push(l.says); return el("button"); };
            layWide(map, W); return [new Set(Object.values(map.spot).map((s) => s.row)).size > 1, says.slice()]; });""")
        self.assertEqual(got[0][1], got[1][1])
        self.assertTrue(got[0][1] and got[1][0], got)

    def test_nobody_is_told_to_drag_where_nothing_can_go_anywhere(self):
        self.assertEqual(self.told("""const s = game().story; return [mayBeMoved(s), mayBeMoved({ ...s, moments: s.moments.slice(0, 1) })];"""), [True, False])
        self.assertIn("(mayBeMoved(story) ? ", self.page.split("and to change it.")[1][:60])

    def test_that_a_moment_is_back_is_told_and_then_goes_away_again(self):
        got = self.told("""const g = game(), m = g.story.moments[1], later = []; setTimeout = (does, ms) => { later.push([does, ms]); return 0; }; send = (to, what, then) => { then.done(); return Promise.resolve(); };
            putMoment(g.slug, g.story, m, { before: g.story.moments[0].id }, { behind: "x" }); const stays = later.length, one = tale.put.says;
            putMoment(g.slug, g.story, m, { behind: g.story.moments[0].id }); const two = tale.put.says; for (const [does, ms] of later) if (ms === 8000) does(); return [stays, one.includes("comes before"), two.includes("is back"), tale.put];""")
        self.assertEqual(got, [0, True, True, None])

    def test_what_is_gone_hangs_below_what_is_there_now_and_moves_nothing_aside(self):
        got = self.told("""const s = structuredClone(game().story); s.moments.push({ ...momentOf(s, "the-owl-asks"), id: "gone", mark: "gone", x: momentOf(s, "the-storm").x });
            const under = hangsOf(s); return [under, columnsOf(s, under).map((c) => c.alone)];""")
        self.assertEqual(got, [{"gone": "the-storm"}, [True, False, True, False, True]])

    def test_a_row_is_full_and_never_tears_a_parting_apart(self):
        """Sixty moments go over as many rows as they need, and none is wider than the page."""
        got = self.told("""const s = game().story, cols = columnsOf(s, hangsOf(s)), need = cols.map((c) => c.alone ? 148 : 206), many = Array.from({ length: 60 }, (_, i) => ({ alone: i % 7 !== 3, place: Math.floor(i / 9) }));
            const all = many.map((c) => c.alone ? 148 : 206), rows = rowsOf(many, all, 1150);
            return [cols.map((c) => c.alone), rowsOf(cols, need, 1200), rowsOf(cols, need, 560), rows.every(([a, b]) => all.slice(a, b + 1).reduce((x, y) => x + y) <= 1150 && many[a].alone),
                rows.flatMap(([a, b]) => Array.from({ length: b - a + 1 }, (_, i) => a + i)).length];""", TALE)
        self.assertEqual(got[0], [True, True, False, True, False, True, True])
        self.assertEqual(got[1], [[0, 6]])
        self.assertTrue(all(got[0][first] for first, last in got[2]), got[2])
        self.assertEqual(got[3:], [True, 60])

    def test_the_road_is_broader_where_it_feels_stronger_and_pale_where_nothing_is_built(self):
        got = self.told("""const made = []; shape = (tag, set, ...kids) => { made.push([tag, set]); return { textContent: "" }; };
            return ["planned", "building", "there"].map((state) => { made.length = 0; roadOf([[0, 0], [100, 0]], { strong: 1, feels: "quiet" }, { strong: 5, feels: "glad", state });
                const ys = made.at(-1)[1].d.match(/ -?[\\d.]+/g).map(Number); return [made.filter(([tag]) => tag === "stop").map(([, set]) => set.class), Math.max(...ys) - Math.min(...ys)]; });""")
        self.assertEqual([stops for stops, _ in got], [["pale tone-quiet", "pale tone-glad"], ["full tone-quiet", "full tone-glad"], ["full tone-quiet", "full tone-glad"]])
        self.assertEqual(got[0][1], 19)
        self.assertLess(self.told("return broad({ strong: 1 });"), 10)

    def test_the_box_for_a_mistake_speaks_of_the_moment_by_its_name(self):
        text = LINE.replace("Feels: tense, 3", "Mood: tense, 3")
        found = self.told("return game().story.amiss;", text)
        self.assertEqual([one["in"] for one in found], ["The storm"])
        self.assertNotIn("Line ", self.page.split("A part of this story cannot be read.")[1][:300])

    def test_a_click_on_keep_it_sends_who_is_in_it_and_the_words_on_its_way(self):
        got = self.told("""const g = game(), m = momentOf(g.story, "somebody-opens"); tale.open = m.id; tale.doing = "change";
            const form = changeForm(g, m), set = (what, text) => { find([form], "story/demo/somebody-opens/" + what).value = text; };
            set("who", "The miller"); set("says", "Knock twice"); find([form], "story/keep").on.click({ detail: 0 }); return sent[0][1];""")
        self.assertEqual({key: got[key] for key in ("do", "moment", "who", "says")}, {"do": "say", "moment": "somebody-opens", "who": "The miller", "says": "Knock twice"})
        self.assertNotIn("name", got)

    def test_a_way_without_a_moment_has_its_words_where_it_begins(self):
        got = self.told("""const g = game(), m = momentOf(g.story, "the-storm"); tale.open = m.id; tale.doing = "change";
            const form = changeForm(g, m); find([form], "story/demo/the-storm/way-1").value = "Go on alone in the dark"; find([form], "story/keep").on.click({ detail: 0 }); return sent[0][1].ways;""")
        self.assertEqual(got, ["Knock", "Go on alone in the dark"])


class TheLast(TellBase):
    def setUp(self):
        super().setUp()
        (self.game / "docs").mkdir(exist_ok=True)
        self.file = self.game / story.FILE
        self.file.write_text(LINE, encoding="utf-8")

    def click(self, **what):
        return self.tell("story", dict({"project": "demo", "sign": story.of(self.game)["sign"], "moment": "the-storm"}, **what))

    def last(self):
        return story.seen(self.game, events=self.log())["last"]

    def test_what_they_have_changed_last_is_known(self):
        self.assertEqual(self.last(), "")
        self.click(do="put", before="she-sets-out")
        self.assertEqual(self.last(), "the-storm")
        self.click(do="after", name="It clears up")
        self.assertEqual(self.last(), "it-clears-up")
        self.click(do="out", moment="it-clears-up")
        self.assertEqual(self.last(), "")

    def test_a_click_puts_a_moment_elsewhere_in_their_name_and_says_where_it_was(self):
        self.assertEqual(self.click(do="put", before="she-sets-out"), (200, {"ok": True, "moment": "the-storm"}))
        said = self.log()[-1]
        self.assertEqual((said["type"], said["actor"], said["data"]["before"], said["data"]["after"]), ("story.changed", "human", 'after "She sets out"', "the first on its way"))

    def test_what_is_different_about_its_people_and_its_way_stands_in_the_log(self):
        self.click(do="say", moment="somebody-opens", who="The miller", says="Knock twice")
        said = self.log()[-1]["data"]
        self.assertIn("Who is in it: nobody. One goes there so: Knock.", said["before"])
        self.assertIn("Who is in it: The miller. One goes there so: Knock twice.", said["after"])

    def test_words_that_are_no_words_are_not_taken(self):
        for what in ({"who": ["x"]}, {"ways": "x"}, {"ways": [1]}, {"before": 3}):
            self.assertEqual(self.click(do="say", **what)[0], 400)


if __name__ == "__main__":
    unittest.main()
