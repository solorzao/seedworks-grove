"""Seeing before one commits: the gallery where a new game begins, the card with the person's own idea in several styles, the click that takes
a picture and its style together, and the star on the page of a game (C16, C19). No Godot: the pictures here are pretended ones, as
tools/styles.py lays them beside a game.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
from test_p_questions import TalkBase  # noqa: E402
import drafts  # noqa: E402
import older  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import server  # noqa: E402
import star as its_star  # noqa: E402
import studio_view  # noqa: E402
import styles  # noqa: E402
import wish  # noqa: E402

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540"><rect width="%d" height="9"/></svg>'


def pretended(what):
    return b"RIFF\x10\x00\x00\x00WEBPVP8 " + what.encode()


def lay(game, *names, views=styles.VIEWS):
    """Pretended pictures: each holds its own name."""
    (game / styles.MADE).mkdir(parents=True, exist_ok=True)
    for name in names:
        for view in views:
            (game / styles.MADE / ("%s-%s.webp" % (name, view))).write_bytes(pretended(name + " " + view))


def knows_styles(game):
    file = game / studio_view.KNOWS_STYLES
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("// styles", encoding="utf-8")


class Drawn:
    """A game with three drawings, two of them in two styles."""
    def draw(self):
        (self.game / drafts.FOLDER).mkdir(parents=True, exist_ok=True)
        for n, name in enumerate("abc", 1):
            (self.game / drafts.FOLDER / (name + ".svg")).write_text(SVG % n, encoding="utf-8")
        knows_styles(self.game)
        lay(self.game, "a-water", "a-pixel", "b-water", "b-pixel")

    def knows_styles(self):
        file = self.game / studio_view.KNOWS_STYLES
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("// styles", encoding="utf-8")

    def look(self, **changes):
        choices = [dict({"id": n, "label": "Look " + n.upper(), "means": "One sees " + n, "picture": "docs/drafts/%s.svg" % n}, styles=["water", "pixel"]) for n in "ab"]
        return dict({"id": "look", "label": "Which one?", "words": "may", "into": "docs/direction.md#Look", "suggest": "a",
                     "choices": [*choices, {"id": "none", "label": "None of them"}]}, **changes)


class TheClick(Drawn, TalkBase):
    def setUp(self):
        super().setUp()
        self.draw()
        self.knows_styles()

    def asked(self, **changes):
        return self.ask(self.look(**changes), title="How shall it look?", about=["demo look"])

    def page(self):
        return records.section_text((self.game / "docs/direction.md").read_text(encoding="utf-8"), "Look").strip()

    def test_one_click_takes_the_picture_and_its_style_and_the_star_is_there(self):
        qid = self.asked()
        question.answer(qid, {"look": {"choice": "b", "style": "water", "words": "But darker."}})
        self.assertEqual(styles.chosen(self.game), "water")
        self.assertEqual([path.read_bytes() for path in styles.star(self.game)], [pretended("b-water " + view) for view in styles.VIEWS])
        self.assertEqual(self.page(), "Look B\n\nBut darker.\n\nThe picture: docs/drafts/b.svg\nThe style: %s" % styles.styles()["water"]["name"])
        self.assertEqual(question.star_of(question.everything()[qid]), styles.styles()["water"]["name"])
        before = self.page()
        question.write(qid)  # once more does no harm
        self.assertEqual(self.page(), before)

    def test_what_the_page_shows_of_a_choice_is_the_picture_that_they_saw_and_not_its_drawing(self):
        drawn = studio_view._chosen(self.game)
        (self.game / drafts.FOLDER / "scene.cs").write_text("// a scene", encoding="utf-8")
        with mock.patch.object(drafts, "chosen", return_value=self.game / drafts.FOLDER / "scene.cs"):
            scene = studio_view._chosen(self.game)  # nobody can look at that before it is drawn in a style
        question.answer(self.asked(), {"look": {"choice": "b", "style": "water"}})
        self.assertEqual((drawn, scene, studio_view._chosen(self.game)["name"]), (None, None, ""))
        self.assertIn("docs/star/whole.webp", studio_view.seen_on(self.game, "draft", ""))

    def test_words_alone_take_nothing(self):
        for answer in ({"words": "Like an old map."}, {"choice": "none", "words": "Like an old map."}):
            with self.subTest(answer):
                qid = self.asked()
                question.answer(qid, {"look": answer})
                self.assertEqual((styles.chosen(self.game), styles.star(self.game)), ("", []))
                question.write(qid)
                self.assertEqual(self.page(), "Like an old map.")
                question.close(qid, "Others are drawn.")

    def test_a_picture_is_never_taken_without_its_style_nor_in_one_that_was_not_shown(self):
        qid = self.asked()
        for answer in ({"choice": "a"}, {"choice": "a", "style": "comic"}, {"choice": "none", "style": "water"}, {"words": "x", "style": "water"}, {"choice": "a", "style": 7}):
            with self.subTest(answer):
                self.refused(question.answer, qid, {"look": answer})
        self.assertEqual(styles.chosen(self.game), "")

    def test_a_style_whose_pictures_are_not_there_cannot_be_asked_about(self):
        (self.game / styles.MADE / "b-pixel-evening.webp").unlink()
        self.assertIn("docs/drafts/b.svg is not drawn in: pixel", self.refused(self.asked))

    def test_when_a_picture_is_another_one_by_now_the_click_does_nothing(self):
        qid = self.asked()
        (self.game / styles.MADE / "b-pixel-near.webp").write_bytes(pretended("another"))
        self.refused(question.answer, qid, {"look": {"choice": "b", "style": "pixel"}})
        self.assertEqual(styles.chosen(self.game), "")

    def test_no_question_can_name_the_deed_by_itself(self):
        """Else a button that says something else could lay in a style."""
        plain = {"id": "yes", "label": "Yes", "decides": ["take-style a/water"]}
        self.assertIn("one of", self.refused(self.ask, {"id": "x", "label": "Go on?", "choices": [plain, {"id": "no", "label": "No"}]}))

    def test_what_they_took_later_on_the_page_of_the_game_stays(self):
        qid = self.asked()
        with mock.patch.object(styles, "take", side_effect=ValueError("not now")):
            question.answer(qid, {"look": {"choice": "a", "style": "water"}})
        self.assertEqual(styles.chosen(self.game), "")
        lay(self.game, "now-pixel", views="123")
        styles.take(self.game, "pixel")
        question.write(qid)
        question.close(qid, "It will look like that.")
        self.assertEqual(styles.chosen(self.game), "pixel")
        self.assertIn("The style: " + styles.styles()["pixel"]["name"], self.page())


class TheRoutes(Drawn, RouteBase):
    def setUp(self):
        super().setUp()
        (self.game / "docs" / "direction.md").write_bytes((REPO / "templates" / "docs" / "direction.md").read_bytes())

    def told(self, **body):
        code, _, raw = self.ask("POST", "/api/styles", dict({"project": "demo"}, **body))
        return code, json.loads(raw)

    def of_game(self):
        return json.loads(self.ask("GET", "/api/studio")[2])["games"][0]

    def test_the_gallery_has_every_style_of_which_there_is_an_example(self):
        static = self.root / "static"
        (static / "styles").mkdir(parents=True)
        for view in styles.VIEWS:
            (static / "styles" / ("water-%s.webp" % view)).write_bytes(pretended(view))
        with mock.patch.object(server, "STATIC", static):
            got = json.loads(self.ask("GET", "/api/styles")[2])
            self.assertEqual([(one["id"], one["name"], len(one["views"])) for one in got], [("water", styles.styles()["water"]["name"], 3)])
            code, headers, raw = self.ask("GET", got[0]["views"][1])
            self.assertEqual((code, headers["Content-Type"], raw), (200, "image/webp", pretended("evening")))

    def test_what_is_real_is_among_the_first_three_in_the_gallery_and_its_example_comes_with_the_page(self):
        static = self.root / "static"
        (static / "styles").mkdir(parents=True)
        self.assertNotIn("views", studio_view._known_styles(static)["real"])
        for name in styles.styles():
            for view in styles.VIEWS:
                (static / "styles" / ("%s-%s.webp" % (name, view))).write_bytes(pretended(name + view))
        shown = [one["id"] for one in studio_view.gallery(static)]
        self.assertIn("real", shown[:3])
        self.assertEqual(sorted(shown), sorted(styles.styles()))
        self.assertEqual([one.partition("?")[0] for one in studio_view._known_styles(static)["real"]["views"]], ["/styles/real-%s.webp" % view for view in ("whole", "evening", "near")])

    def test_a_picture_in_a_style_has_an_address_and_nothing_else_has_one(self):
        self.draw()
        code, headers, raw = self.ask("GET", "/api/picture?project=demo&style=b-pixel-near")
        self.assertEqual((code, headers["Content-Type"], raw), (200, "image/webp", pretended("b-pixel near")))
        for bad in ("style=b-pixel-far", "style=../styles/b-pixel-near", "style=b-comic-near", "star=whole", "star=..%2Fx"):
            with self.subTest(bad):
                self.assertEqual(self.ask("GET", "/api/picture?project=demo&" + bad)[0], 404)

    def test_a_game_whose_files_know_no_styles_offers_none(self):
        (self.game / studio_view.KNOWS_STYLES).unlink(missing_ok=True)
        self.assertIsNone(self.of_game()["styles"])
        with mock.patch.object(server, "_start_apart") as begun:
            self.assertEqual(self.told(do="show")[0], 409)
        begun.assert_not_called()

    def older_game(self):
        """A game that began before there were styles, in a studio whose new games have them."""
        (self.game / studio_view.KNOWS_STYLES).unlink(missing_ok=True)
        new = self.root / older.TEMPLATE / studio_view.KNOWS_STYLES
        new.parent.mkdir(parents=True, exist_ok=True)
        new.write_text("// styles", encoding="utf-8")

    def test_an_older_game_says_how_it_gets_the_styles_from_the_first_word_to_the_last(self):
        self.older_game()
        offer = {"choice": {"technique": older.GIVES}, "status": "draft", "tickets": []}
        ways = [({}, {}), ({"R-0001": offer}, {}), ({"R-0001": dict(offer, status="approved", tickets=["T-0009"])}, {"T-0009": ("building", False)}),
                ({"R-0001": dict(offer, status="approved", tickets=["T-0009"])}, {"T-0009": ("blocked", True)}), ({"R-0001": dict(offer, status="rejected")}, {}),
                ({"R-0001": {"choice": {"technique": "a wish of theirs"}, "status": "draft", "tickets": []}}, {})]
        got = [studio_view.styles_to_come(self.game, {"requests": {"list": [dict(r, id=rid) for rid, r in requests.items()]},
                                                      "tickets": {"list": [{"id": tid, "stage": stage, "given_up": gone} for tid, (stage, gone) in tickets.items()]}}) for requests, tickets in ways]
        self.assertEqual([(one["state"], one["id"]) for one in got], [("ask", ""), ("waits", "R-0001"), ("comes", "T-0009"), ("ask", ""), ("ask", ""), ("ask", "")])
        knows_styles(self.game)
        self.assertIsNone(studio_view.styles_to_come(self.game, {}))

    def test_one_click_asks_for_the_styles_of_an_older_game_and_the_card_is_there(self):
        self.older_game()
        self.assertEqual(self.of_game()["to_styles"], {"state": "ask", "id": ""})
        code, said = self.told(do="ask")
        self.assertEqual((code, said["ok"]), (200, True), said)
        now = self.of_game()["to_styles"]
        self.assertEqual(now["state"], "waits")
        self.assertIn("a look of your choice", json.loads((self.game / "requests" / (now["id"] + ".json")).read_text(encoding="utf-8"))["ask"])
        self.assertEqual([w["id"] for w in json.loads(self.ask("GET", "/api/studio")[2])["waiting"] if w["kind"] == "request"], [now["id"]])

    def test_a_flat_game_says_whether_it_can_be_wished_for_as_real_as_it_gets(self):
        knows_styles(self.game)
        view = self.game / "Assets/Game/View.cs"
        real = lambda: self.of_game()["styles"]["real"]  # noqa: E731
        self.assertEqual(real(), "ask")
        code, _, raw = self.ask("POST", "/api/wish", {"project": "demo", "kind": "wish", "text": "As real as it gets.", "title": "", "about": wish.REAL})
        self.assertEqual((code, real()), (200, "asked"))
        shown = {"project": "demo", "state": question.OPEN, "asked": "2999", "texts": {question.SCENE: "1"}}
        self.assertEqual(studio_view._with_real({}, self.game, "demo", [], [shown], [])["real"], "", "the scene waits for their word")
        view.write_text("_space = new Space();", encoding="utf-8")
        self.assertEqual(real(), "", "it can be drawn in that look itself")
        view.unlink()
        (self.game / styles.STYLE).write_text("real\n", encoding="utf-8")
        self.assertEqual(real(), "")

    def test_the_click_that_leads_to_no_question_says_so(self):
        self.older_game()
        with mock.patch.object(server, "_decide", return_value=(200, {"ok": True, "lines": ["Nothing to ask"]})):
            code, said = self.told(do="ask")
        self.assertEqual((code, said["ok"]), (409, False))
        self.assertIn("nothing to ask here", said["reason"])
        knows_styles(self.game)
        self.assertEqual(self.told(do="ask")[0], 409)

    def test_what_is_asked_for_is_drawn_once_and_not_twice_at_the_same_time(self):
        knows_styles(self.game)
        with mock.patch.object(server, "_styles", None), mock.patch.object(server, "_until_closed"), \
                mock.patch.object(server, "_start_apart", return_value=(None, self.root / "styles-x.log")) as begun:
            self.assertEqual([self.told(do="show")[0] for _ in range(2)], [200, 409])
            self.assertTrue(self.of_game()["styles"]["making"])
        self.assertEqual([call.args[0] for call in begun.call_args_list], [["styles.py", "again", str(self.game)]])

    def test_only_what_they_have_seen_can_be_taken_and_then_it_is_the_star(self):
        knows_styles(self.game)
        lay(self.game, "now-pixel", views="123")
        lay(self.game, "now-comic", views="23")
        self.assertEqual([one["id"] for one in self.of_game()["styles"]["shown"]], ["pixel"])
        self.assertIsNone(self.of_game()["star"])
        for style in ("comic", "water", "", None, "../x"):
            with self.subTest(style):
                self.assertEqual(self.told(do="take", style=style)[0], 409)
        self.assertEqual(styles.chosen(self.game), "")
        self.assertEqual(self.told(do="take", style="pixel"), (200, {"ok": True}))
        star = self.of_game()["star"]
        self.assertEqual((star["style"], star["name"], len(star["views"]), star["later"]), ("pixel", styles.styles()["pixel"]["name"], 3, False))
        self.assertEqual(self.ask("GET", star["views"][0])[2], pretended("now-pixel 1"))
        taken = [e for e in self.log() if e["type"] == "style.taken"]
        self.assertEqual([(e["actor"], e["data"]["style"], e["data"]["was"]) for e in taken], [("human", "pixel", "")], "one click is written down once")
        self.assertEqual(its_star.faults(self.game), [], "C7 finds it as the person has taken it")

    def test_a_flat_game_does_not_look_like_a_star_of_three_dimensions_yet(self):
        knows_styles(self.game)
        lay(self.game, "now-pixel", views="123")
        self.assertEqual(self.told(do="take", style="pixel")[0], 200)
        (self.game / styles.STYLE).write_text("real\n", encoding="utf-8")
        self.assertTrue(self.of_game()["star"]["later"])
        (self.game / "Assets/Game/View.cs").write_text("_space = new Space();", encoding="utf-8")
        self.assertFalse(self.of_game()["star"]["later"])

    def test_a_click_that_comes_from_no_page_takes_nothing(self):
        knows_styles(self.game)
        lay(self.game, "now-pixel", views="123")
        self.assertEqual(self.ask("POST", "/api/styles", {"project": "demo", "do": "take", "style": "pixel"}, {"Origin": None})[0], 403)
        self.assertEqual(styles.chosen(self.game), "")

    def test_a_style_that_they_like_in_the_gallery_goes_with_the_idea_and_decides_nothing(self):
        code, _, raw = self.ask("POST", "/api/wish", {"project": "", "text": "A frog that jumps.", "kind": "new-game", "title": "", "about": "style pixel"})
        self.assertEqual(code, 200, raw)
        one = next(w for w in wish.everything().values() if w["kind"] == "new-game")
        self.assertIn("they liked this style among the studio's own examples: pixel", wish.tell(one))
        self.assertIn("they choose when they see their own idea", wish.tell(one))
        self.assertEqual(styles.chosen(self.game), "")


class ThePage(PageCase):
    known = {}  # what the page knows of some styles, in place of what lies in the studio

    def card(self, **changes):
        views = self.studio()
        views["styles"].update(self.known)
        choices = [{"id": n, "label": "Look " + n.upper(), "means": "One sees " + n, "picture": "docs/drafts/%s.svg" % n, "styles": ["water", "pixel"]} for n in "ab"]
        fields = [{"id": "look", "label": "Which one?", "help": "", "must": True, "words": "may", "now": "", "suggest": "b",
                   "choices": [*choices, {"id": "none", "label": "None of them", "means": "Say what you miss", "styles": []}]}]
        return dict(views, **changes), json.dumps(fields)

    def drawn(self, code, *more, **look):
        view, fields = self.card()
        fields = [dict(json.loads(fields)[0], **look), *more]
        return self.ask([view], "const f = form('wait/question/demo/Q-1', %s, () => true, 'demo', el('p', '', 'The studio suggests the second.')), "
                                "all = [f.node, f.foot(() => { sent.push(JSON.parse(JSON.stringify(f.said))); })], wait = () => new Promise((done) => setTimeout(done, 5)); %s" % (json.dumps(fields), code))[0]

    def test_the_card_begins_with_what_is_suggested_and_its_button_sends_picture_and_style_together(self):
        code = """const before = said(all); find(all, "take/look").on.click({}); await new Promise((done) => setTimeout(done, 5)); return [before, drafts["wait/question/demo/Q-1"], sent];"""
        words, kept, sent = self.drawn(code)
        for one in ("drawn by the game itself", "Look A", "Look B", "suggested", "Make it look like this", "In the evening", "From close by", "Compare two", "None of them"):
            self.assertIn(one, words)
        self.assertEqual({k: v for k, v in json.loads(kept)["look"].items() if v}, {"choice": "b", "style": "water"})
        self.assertEqual([{k: v for k, v in one["look"].items() if v} for one in sent], [{"choice": "b", "style": "water"}])

    def test_with_another_field_the_button_keeps_both_and_sends_nothing_yet(self):
        more = {"id": "more", "label": "And what else?", "help": "", "must": False, "words": "may", "now": "", "suggest": "", "choices": []}
        words, kept, sent = self.drawn("""find(all, "take/look").on.click({}); await wait(); return [said(all), drafts["wait/question/demo/Q-1"], sent];""", more)
        self.assertEqual({k: v for k, v in json.loads(kept)["look"].items() if v}, {"choice": "b", "style": "water"})
        self.assertEqual(sent, [])
        self.assertIn("It will look like this", words)
        self.assertIn("What you choose and type is kept here until you send it.", words)

    def test_the_pictures_come_before_all_that_there_is_to_read(self):
        words = self.drawn("return said(all);")
        places = [words.index(one) for one in ("Your own idea", "Look A", "Make it look like this", "The studio suggests the second.", "None of them", "This sends what you say here.")]
        self.assertEqual(places, sorted(places))

    def test_each_picture_shows_itself_in_its_best_style_until_one_is_pressed_and_then_all_in_that_one(self):
        two = [{"id": n, "label": "Look " + n.upper(), "means": "One sees " + n, "picture": "docs/drafts/%s.svg" % n, "styles": of} for n, of in (("a", ["water", "pixel"]), ("b", ["pixel", "water"]))]
        got = self.drawn("""const now = () => ["a", "b"].map((n) => /style=([a-z-]+)/.exec(find(all, "easel/look/set-" + n).img.shows)[1]), press = async (key) => { find(all, "easel/look/" + key).on.click({}); await wait(); return now(); };
            return [now(), await press("set-a"), await press("style-pixel"), await press("set-b"), said([find(all, "take/look").up || f.node]).includes("One sees b")];""", choices=two)
        self.assertEqual(got, [["a-water-whole", "b-pixel-whole"], ["a-water-whole", "b-pixel-whole"], ["a-pixel-whole", "b-pixel-whole"], ["a-pixel-whole", "b-pixel-whole"], True])

    def test_a_picture_with_one_style_only_offers_no_others(self):
        two = [{"id": n, "label": "Look " + n.upper(), "means": "One sees " + n, "picture": "docs/drafts/%s.svg" % n, "styles": of} for n, of in (("a", ["water"]), ("b", ["pixel", "water"]))]
        got = self.drawn("""const row = (n) => [n].flat(9).map((one) => one && one.kids ? /strip-of/.test(one.cls) ? one : row(one.kids) : null).flat(9).filter(Boolean);
            const offers = () => [row(all)[0], find(all, "easel/look/two")].map((one) => !one.hidden), alone = offers();
            find(all, "easel/look/set-b").on.click({}); await wait(); return [alone, offers()];""", choices=two, suggest="a")
        self.assertEqual(got, [[False, False], [True, True]])

    REAL = {"id": "real", "label": "As real as it gets", "means": "Not drawn, but built", "picture": "", "styles": []}

    def with_real(self, code, views=("/r1", "/r2", "/r3"), styles=("water", "pixel"), **look):
        """The card of a game with drawings, on which the look that no drawing shows can be chosen too."""
        self.known = {"real": {"name": "As real as it gets", "says": "True stone", **({"views": list(views)} if views else {})}}
        own = [{"id": n, "label": "Look " + n.upper(), "means": "One sees " + n, "picture": "docs/drafts/%s.svg" % n, "styles": list(styles)} for n in "ab"]
        return self.drawn(code, choices=[*own, self.REAL, {"id": "none", "label": "None of them", "means": "Say what you miss", "styles": []}], **look)

    def test_what_is_real_stands_among_their_pictures_with_an_example_that_is_plainly_none_of_theirs(self):
        before, after, pictures, offers, pressed = self.with_real("""const words = () => said(all), easel = (key) => find(all, "easel/look/" + key), before = words(); easel("set-real").on.click({}); await wait();
            const seen = []; const go = (n) => [n].flat(9).forEach((one) => { if (one && one.tag === "img" && !one.hidden) seen.push(one.shows); if (one && one.kids) go(one.kids); }); go(all);
            return [before, words(), seen, [find(all, "answer/look/real") !== null, find(all, "answer/look/none") !== null, easel("two").hidden], find(all, "take/look").kids.length > 0];""")
        mark = "An example of the studio\u2019s, not your game yet"
        self.assertNotIn(mark, before)
        for one in ("As real as it gets", "An example", "Look A", "Look B"):
            self.assertIn(one, before)  # it is seen without a click, and not below at the end
        self.assertLess(before.index("As real as it gets"), before.index("Make it look like this"))
        for one in (mark, "Not drawn, but built", "Show me my game like this", "You decide when you see it."):
            self.assertIn(one, after)
        self.assertNotIn("Make it look like this\n", after)
        self.assertEqual([one for one in pictures if one.startswith("/r")][:1], ["/r1"])
        self.assertTrue({"/r1", "/r2", "/r3"} <= set(pictures))
        self.assertEqual(offers, [False, True, True])

    def test_the_click_on_it_takes_no_picture_and_no_style(self):
        sent = self.with_real("""find(all, "easel/look/set-real").on.click({}); await wait(); find(all, "take/look").on.click({}); await wait(); return sent;""")
        self.assertEqual([{k: v for k, v in one["look"].items() if v} for one in sent], [{"choice": "real"}])

    def test_beside_pictures_without_styles_it_has_its_example_too(self):
        words, shows, large = self.with_real("""for (const one of ["scrollIntoView", "focus"]) Object.defineProperty(Object.prototype, one, { value() {}, writable: true }); const was = easelOf; let big = null; easelOf = (...how) => big = was(...how); const b = find(all, "answer/look/real"), words = said([b]); find(all, "larger/look/real").on.click({}); await wait(); return [words, b.kids[0].src, said([big])];""",
                                             styles=[])
        for one in ("As real as it gets", "An example of the studio\u2019s, not your game yet", "Not drawn, but built"):
            self.assertIn(one, words)
            self.assertIn(one, large)
        self.assertEqual(shows, "/r1")
        self.assertIn("From close by", large)

    def test_without_the_example_it_can_be_chosen_all_the_same(self):
        words, there, tab = self.with_real("""return [said(all), find(all, "answer/look/real") !== null, find(all, "easel/look/set-real")];""", views=())
        self.assertIn("Not drawn, but built", words)
        self.assertEqual((there, tab), (True, None))

    def test_what_they_chose_is_shown_in_its_style_as_soon_as_there_is_a_star(self):
        code = """const game = { slug: "demo", title: "Demo", chosen: { name: "b", at: "1" } }; return [chosenShot(game, "x").src, chosenShot({ ...game, star: { views: ["/star"] } }, "x").src];"""
        drawing, star = self.ask([self.card()[0]], code)[0]
        self.assertIn("/api/draft?project=demo&name=b", drawing)
        self.assertEqual(star, "/star")

    def test_the_star_is_taken_only_after_a_second_question(self):
        source = self.page.split("\nfunction otherStyles(g) {")[1].split("\n}\n")[0]
        self.assertLess(source.index("askTwice(row,"), source.index('do: "take"'))
        self.assertEqual(self.page.count('do: "take", style: style.id'), 1)

    def test_a_game_without_styles_has_no_star_and_one_with_them_says_that_it_takes_a_while(self):
        pixel = {"id": "pixel", "views": {n: "/x" + n for n in "123"}}
        star = {"style": "pixel", "name": "Pixel art", "says": "Square points", "views": ["/a", "/b", "/c"], "now": "/now"}
        states = [(None, None), (None, {"shown": [], "making": False, "trouble": ""}), (None, {"shown": [], "making": True, "trouble": ""}),
                  (star, {"shown": [pixel], "making": False, "trouble": ""}), (None, {"shown": [], "making": False, "trouble": "PROBLEM: it broke"})]
        views = []
        for of, others in states:
            view = self.studio()
            view["games"][0].update(star=of, styles=others)
            views.append(view)
        none, offer, making, seen, trouble = self.ask(views, "const box = starBox(studio.games[0]); return box && said([box]);")
        self.assertIsNone(none)
        self.assertIn("See your game in other styles", offer)
        self.assertIn("That takes a few minutes, and changes nothing.", offer)
        self.assertIn("Your game is being drawn in other styles.", making)
        self.assertNotIn("See your game", making)
        self.assertIn("Your north star", seen)
        self.assertIn("Pixel art", seen)
        self.assertIn("it broke", trouble)

    def test_a_star_that_has_to_be_built_first_says_so(self):
        """After their yes to the scene it said at once that all is drawn like this, and the game stayed flat for days."""
        views = []
        for later in (True, False):
            views.append(self.studio())
            views[-1]["games"][0].update(star={"style": "real", "name": "Realistic", "says": "", "views": ["/a", "/b", "/c"], "now": "/now", "later": later}, styles=None)
        soon, now = self.ask(views, "return said([starBox(studio.games[0])]);")
        self.assertIn("Your game is drawn flat until the studio has built it in three dimensions.", soon)
        self.assertNotIn("All that is built is drawn like this", soon)
        self.assertIn("All that is built is drawn like this.", now)

    def test_an_older_game_has_the_button_then_the_way_to_the_card_and_then_what_it_waits_for(self):
        """It said not one word about looks, and the styles were nowhere to be found."""
        asks = self.studio()
        asks["games"][0].update(star=None, styles=None, to_styles={"state": "ask", "id": ""})
        waits = self.studio()
        waits["games"][0].update(star=None, styles=None, to_styles={"state": "waits", "id": "R-0001"})
        waits["game"]["demo"]["requests"]["list"] = [{"id": "R-0001", "offer": True, "status": "draft", "ask": "Shall it?", "tickets": []}]
        waits["waiting"] = [{"kind": "request", "game": "demo", "id": "R-0001", "title": "Demo", "text": "", "ts": ""}]
        comes = self.studio()
        comes["games"][0].update(star=None, styles=None, to_styles={"state": "comes", "id": "T-0009"})
        asks, waits, comes = self.ask([asks, waits, comes], """const box = starBox(studio.games[0]), one = (key) => find([box], key), words = said([box]), sentTo = [];
            send = (route, body) => sentTo.push([route, body]); openCard = (key) => sentTo.push(key);
            for (const key of ["styles/ask", "styles/first"]) if (one(key)) one(key).on.click({ timeStamp: 1e9 });
            return [words, sentTo];""")
        self.assertIn("Give it another look", asks[0])
        self.assertIn("From pixel art to as real as it gets.", asks[0])
        self.assertIn("Nothing looks different until you choose a look.", asks[0])
        self.assertEqual(asks[1], [["/api/styles", {"project": "demo", "do": "ask"}]])
        self.assertIn("needs your yes to one thing first", waits[0])
        self.assertIn("Shall Demo get what every new game has?", waits[0])
        self.assertEqual(waits[1], ["wait/request/demo/R-0001"])
        self.assertIn("the styles come with it", comes[0])
        self.assertEqual(comes[1], [])

    def test_an_older_game_says_when_its_looks_wait_for_an_answer_to_something_else(self):
        """A question about a number held the piece that brings them, and beside the picture it looked as if the studio were building it."""
        view = self.studio()
        view["games"][0].update(star=None, styles=None, to_styles={"state": "comes", "id": "T-0009"})
        view["questions"] = [{"id": "Q-1", "project": "demo", "state": "open", "title": "Shall it take longer?", "about": ["demo T-0005", "demo T-0009"], "fields": []}]
        view["waiting"] = [{"kind": "question", "game": "demo", "id": "Q-1", "title": "Demo", "text": "", "ts": ""}]
        over = json.loads(json.dumps(view))
        over["questions"][0]["state"] = "closed"
        over["waiting"] = []
        (words, opened), (after, _) = self.ask([view, over], """const box = starBox(studio.games[0]), b = find([box], "styles/first"), opened = []; openCard = (key) => opened.push(key);
            if (b) b.on.click({ timeStamp: 1e9 }); return [said([box]), opened];""")
        self.assertIn("It waits for your answer to one question first: Shall it take longer?", words)
        self.assertEqual(opened, ["wait/question/demo/Q-1"])
        self.assertNotIn("It waits for", after)

    def test_the_click_shows_at_once_what_it_has_done(self):
        """On a busy computer the card came ten seconds after it, and until then the same button stood there as if nothing had been pressed."""
        view = self.studio()
        view["games"][0].update(star=None, styles=None, to_styles={"state": "ask", "id": ""})
        now, drawn, words = self.ask([view], """const drawn = []; redraw = (id) => drawn.push(id); send = (route, body, how) => how.done({});
            find([starBox(studio.games[0])], "styles/ask").on.click({ timeStamp: 1e9 }); return [studio.games[0].to_styles, drawn, said([starBox(studio.games[0])])];""")[0]
        self.assertEqual((now, drawn), ({"state": "waits", "id": ""}, ["show"]))
        self.assertIn("needs your yes to one thing first: it waits on this page.", words)

    def test_a_flat_game_can_be_wished_for_as_real_as_it_gets(self):
        """The styles of a flat game are flat ones. Nothing said that it can look real, nor how."""
        views = []
        for real in ("ask", "asked", ""):
            views.append(self.studio())
            views[-1]["games"][0].update(star=None, styles={"shown": [], "making": False, "trouble": "", "real": real})
        ask, asked, none = self.ask(views, """const box = starBox(studio.games[0]), b = find([box], "styles/real"), sentTo = [];
            send = (route, body) => sentTo.push([route, body]); if (b) b.on.click({ timeStamp: 1e9 }); return [said([box]), sentTo];""")
        self.assertIn("See it as real as it gets", ask[0])
        self.assertIn("Nothing is decided before you see it.", ask[0])
        self.assertEqual([(route, body["project"], body["kind"], body["about"]) for route, body in ask[1]], [("/api/wish", "demo", "wish", wish.REAL)])
        self.assertTrue(wish.ABOUT.fullmatch(wish.REAL))
        self.assertIn("builds one scene of it in three dimensions", asked[0])
        self.assertNotIn("three dimensions", none[0])
        self.assertEqual((asked[1], none[1]), ([], []))


if __name__ == "__main__":
    unittest.main()
