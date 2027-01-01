"""Tests for the shelf of pictures on the page, "What your game can have": the list in catalog/shelf.json with its pictures, what of it fits a game
(tools/shelf.py), its address on the server, and the click that makes a wish of a picture (C16, C19)."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for folder in ("tools", "dashboard", "tests"):
    sys.path.insert(0, str(REPO / folder))

from test_m_dashboard import RouteBase  # noqa: E402
from test_m_studio_view import ViewBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import godot_run  # noqa: E402
import kit  # noqa: E402
import shelf  # noqa: E402

PICTURES, SHEETS = REPO / "dashboard/static" / shelf.PICTURES, REPO / "docs/kit"
MOST, ALL = 30 * 1024, 1024 * 1024  # bytes: of a picture, and of all of them
PONG = ("Assets/Sim/Pong/PongGame.cs", "Assets/Game/PongView.cs")
# These pictures show a thing with a call that is not one by which it is seen: what the line below each of them says
OTHERWISE = {"hills": ["_space.Hour(17f)"], "places": ["_space.Land(Isle.Cove", "_space.Town(Isle.Harbour)", "_space.SnowAbove"], "animals": ["_dog.Go(place)"], "railway": ["_space.Along(Isle.Line"],
             "tune": ["Plays.Guitar"], "sounds": ["_space.Gull"], "kept": ["_space.House(at"], "points": ["Words.End("]}


class TheList(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = shelf.read()
        cls.things = cls.all["things"]

    def test_each_thing_says_all_that_the_page_shows(self):
        groups = [group["id"] for group in self.all["groups"]]
        for thing in self.things:
            with self.subTest(thing["id"]):
                self.assertEqual(list(thing), ["id", "group", "name", "says", "more", "wish", "picture", "for", "kit", "seen"])
                self.assertRegex(thing["id"], r"\A[a-z][a-z-]*\Z")
                self.assertIn(thing["group"], groups)
                self.assertIn(thing["for"], ("flat", "deep", "both"))
                self.assertTrue(all(thing[key].strip() == thing[key] != "" for key in ("name", "says", "more", "wish")))
        self.assertEqual(len({thing["id"] for thing in self.things}), len(self.things))
        self.assertEqual({thing["group"] for thing in self.things}, set(groups), "no row is empty")

    def test_one_name_stands_once_for_a_game(self):
        for dimensions in ("flat", "deep"):
            names = [thing["name"] for thing in self.things if thing["for"] in ("both", dimensions)]
            self.assertEqual(sorted(names), sorted(set(names)), dimensions)

    def test_its_words_are_for_somebody_who_does_not_program(self):
        for thing in self.things:
            with self.subTest(thing["id"]):
                words = " ".join(thing[key] for key in ("name", "says", "more", "wish"))
                self.assertNotRegex(words, r"(?i)\b(gates?|tickets?|class(es)?|shaders?|code|kit|sprites?|assets?|meshes|mesh|render\w*|HUD|UI|NPCs?|Godot|3D|2D)\b|\.cs\b|_|/")
                self.assertLessEqual(len(thing["name"]), 32)
                self.assertLessEqual(len(thing["says"]), 120)
                self.assertRegex(thing["says"], r"\A[A-Z][^.!?]*[.]\Z", "one sentence")
                self.assertLessEqual(len(thing["more"]), 260)
                self.assertRegex(thing["wish"], r"\AI would like ", "in their own words")

    def test_every_picture_is_there_and_small_and_none_is_left_over(self):
        sizes = {}
        for thing in self.things:
            with self.subTest(thing["id"]):
                raw = (PICTURES / (thing["id"] + ".webp")).read_bytes()
                self.assertEqual((raw[:4], raw[8:12]), (b"RIFF", b"WEBP"))
                self.assertLessEqual(len(raw), MOST)
                sizes[thing["id"]] = len(raw)
        self.assertLessEqual(sum(sizes.values()), ALL)
        self.assertEqual({file.name for file in PICTURES.iterdir()}, {name + ".webp" for name in sizes})

    def test_each_is_cut_from_the_picture_on_a_sheet_that_shows_it(self):
        """Somebody puts a new picture into the middle of a sheet: those behind it move on, and the numbers here name others from then on."""
        sheets = {name: lines.splitlines() for name, lines in re.findall(r"(?ms)^## (\w+)\n.*?```csharp\n(.*?)```", (SHEETS / "README.md").read_text(encoding="utf-8"))}
        for thing in self.things:
            with self.subTest(thing["id"]):
                self.assertRegex(thing["picture"], r"\A(\w+( \d+)+( |\Z))*\Z")
                lines = []
                for sheet, places in re.findall(r"([a-z]+)((?: \d+)+)", thing["picture"]):
                    self.assertTrue((SHEETS / (sheet + ".webp")).is_file(), sheet)
                    self.assertTrue(all(0 < int(at) <= len(sheets[sheet]) for at in places.split()), thing["picture"])
                    lines += [sheets[sheet][int(at) - 1] for at in places.split()]
                for n, line in enumerate(lines):
                    its = OTHERWISE[thing["id"]][n] in line if thing["id"] in OTHERWISE else shelf.has(thing, line, "")
                    self.assertTrue(its, "the line below this picture makes something else. Has it moved on the sheet? " + line)

    def test_every_file_of_the_kit_that_it_names_is_there_and_has_the_calls_by_which_it_is_seen(self):
        for thing in self.things:
            with self.subTest(thing["id"]):
                self.assertTrue(thing["kit"] and thing["seen"])
                text = "\n".join(kit.bare((kit.TEMPLATE / file).read_text(encoding="utf-8")) for file in thing["kit"])
                for word in thing["seen"]:
                    self.assertTrue(shelf.offers(text, word), word)

    def test_every_part_of_the_kit_has_its_place_on_it_or_is_named_as_left_out(self):
        """Whoever makes a new part of the kit that one can see gives it a place on the shelf, so that somebody can wish for it. What one cannot see is named with its reason."""
        there = {rel for rel, _ in kit.files(kit.TEMPLATE) if rel.startswith("Assets/") and not rel.startswith("Assets/Tests/")}
        shown, left = {file for thing in self.things for file in thing["kit"]}, [file for files in self.all["left_out"].values() for file in files]
        self.assertEqual(sorted(there - shown - set(left)), [], "a new part of the kit: give it a thing in catalog/shelf.json, or a place in `left_out` there")
        self.assertEqual(sorted((shown | set(left)) - there), [], "a part that the kit no longer has")
        self.assertEqual(sorted(left), sorted(set(left) - shown), "it stands on the shelf, and is left out nowhere")
        self.assertTrue(all(len(why.split()) > 3 for why in self.all["left_out"]))


class TheCuts(unittest.TestCase):
    """How a picture of the shelf comes out of a sheet: `python tools/kit.py shelf`."""
    def test_a_place_on_a_sheet_is_found_and_cut_around_its_middle(self):
        sheets = {name: (int(across), int(wide), int(high)) for name, across, wide, high in re.findall(r'Sheet\("(\w+)", "[^"]*", (\d+), (\d+), (\d+)', kit.SHOW.read_text(encoding="utf-8"))}
        for thing in shelf.read()["things"]:
            with self.subTest(thing["id"]):
                found, asked = shelf.pieces(thing["picture"]), re.findall(r"\d+", thing["picture"])
                self.assertEqual(len(found), len(asked))
                self.assertEqual(sum(piece["to_wide"] for piece in found), shelf.WIDE if found else 0)
                for piece, at in zip(found, asked):
                    across, wide, high = sheets[Path(piece["sheet"]).stem]
                    left, top = 12 + (int(at) - 1) % across * (wide + 12), 54 + (int(at) - 1) // across * (high + 80)
                    self.assertTrue(left <= piece["x"] and piece["x"] + piece["wide"] <= left + wide and top <= piece["y"] and piece["y"] + piece["high"] <= top + high, piece)
                    self.assertAlmostEqual(2 * piece["x"] + piece["wide"], 2 * left + wide, delta=1)
                    self.assertAlmostEqual(piece["wide"] / piece["high"], piece["to_wide"] / shelf.HIGH, delta=0.02)  # nothing is pressed together

    def test_what_stands_on_no_sheet_is_not_cut(self):
        self.assertRegex(shelf.cut(["railway", "journal", "nothing"]), r"\ANothing on a sheet is named for journal, nothing\. There are: .*\brailway\b")

    @unittest.skipUnless(godot_run.binary(), "there is no Godot here")
    def test_godot_cuts_it_small_enough_for_the_page(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(shelf.cut(["places"], folder), "")
            raw = (Path(folder) / "places.webp").read_bytes()
        self.assertEqual((raw[:4], raw[8:12], len(raw) <= shelf.MOST), (b"RIFF", b"WEBP", True))


class TheCalls(unittest.TestCase):
    """By what one sees that a game has a thing."""
    def sees(self, word, code):
        return shelf.has({"seen": [word]}, code, "")

    def test_a_call_on_anything_and_a_call_as_it_stands_there(self):
        self.assertTrue(self.sees(".Rails", "_space.Rails (Isle.Line);"))
        self.assertFalse(self.sees(".Rails", "void Rails() { } int Rails = 3; _space.RailsLeft(1);"))
        self.assertTrue(self.sees("Land.River", "new Land(200, 7, Land.River(8, 0, 0))"))
        self.assertTrue(self.sees("Show", "if (g.Shone > 0) Show(Lamp, 2400f);"))
        for code in ("Book.Show(g.Journal);", "private void Show(int i) { }", "Shows(1);"):
            self.assertFalse(self.sees("Show", code), code)

    def test_what_is_made_in_each_way_in_which_one_makes_it(self):
        for code in ("x = new Band(Mood.Merry, 7);", "private static readonly Band Song = new(Mood.Merry, 7);", "public Band Song { get; } = new();", "public Band Song { get; } = new Band();"):
            self.assertTrue(self.sees("new Band", code), code)
        self.assertFalse(self.sees("new Band", "public Band Song; Bandage b = new();"))
        for code in ("Houses = new Houses<TownHouse>();", "public Houses<TownHouse> All { get; } = new();"):
            self.assertTrue(self.sees("new Houses", code), code)

    def test_a_value_that_is_set(self):
        self.assertTrue(self.sees(".Called =", '_lise.Called = "";'))
        self.assertFalse(self.sees(".Called =", "if (_lise.Called == name) return;"))


class WhatFits(ViewBase):
    """What of it a game is shown, and what it has already."""
    ISLE = "public partial class IslandView : Stage {\n  Space _space; // here stood _space.Cabin(Isle.Ropeway)\n  void Begin() { _space = new Space(); _space.Rails(Isle.Line); Say(\"_space.Boat(at)\"); }\n}\n"

    def built(self, view):
        """The game is no Pong any more."""
        for name in PONG:
            (self.game / name).unlink()
        (self.game / "Assets/Game/IslandView.cs").write_text(view, encoding="utf-8", newline="\n")

    def shown(self):
        return {thing["id"]: has for thing, has in shelf.of(self.game)}

    def test_while_nothing_is_built_and_chosen_all_of_it_is_shown_and_nothing_is_in_the_game(self):
        """The paddles and the ball are the template's own, and go."""
        self.assertIsNone(shelf.is_deep(self.game))
        everything = {thing["id"] for thing, _ in shelf.of()}
        self.assertEqual(self.shown(), dict.fromkeys(everything, False))

    def test_a_game_in_three_dimensions_has_what_is_made_for_them_and_says_what_is_in_it(self):
        self.built(self.ISLE)
        self.assertTrue(shelf.is_deep(self.game))
        shown = self.shown()
        self.assertEqual(set(shown), {thing["id"] for thing in shelf.read()["things"] if thing["for"] != "flat"})
        self.assertEqual([shown[one] for one in ("railway", "cable-car", "boat")], [True, False, False], "what stands in a remark or in quotes is not in the game")

    def test_a_flat_game_has_only_what_is_made_for_it(self):
        self.built(self.ISLE.replace("_space = new Space(); ", ""))
        self.assertFalse(shelf.is_deep(self.game))
        self.assertEqual(set(self.shown()), {thing["id"] for thing in shelf.read()["things"] if thing["for"] != "deep"})

    def test_what_the_kit_of_an_older_game_lacks_is_not_shown(self):
        self.built(self.ISLE)
        (self.game / "Assets/Game/Kit/Ride.cs").unlink()
        folk = self.game / "Assets/Game/Kit/Folk.cs"
        folk.write_text(re.sub(r"\b(Says|Feels|Gives)\b", "Later", folk.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        shown = self.shown()
        self.assertEqual([one in shown for one in ("window", "railway", "feelings", "folk")], [False, True, False, True])

    def test_the_look_that_was_chosen_tells_the_dimensions_before_anything_is_built(self):
        (self.game / "Assets/STYLE.txt").write_text("water\n", encoding="utf-8")
        self.assertIs(shelf.is_deep(self.game), False)
        (self.game / "docs/drafts").mkdir(parents=True, exist_ok=True)
        (self.game / "docs/drafts/scene.cs").write_text("class Scene {}\n", encoding="utf-8")
        self.assertIs(shelf.is_deep(self.game), True)


class TheRoute(RouteBase):
    def get(self, query=""):
        code, _, raw = self.ask("GET", "/api/shelf" + query)
        return code, json.loads(raw)

    def test_all_of_it_for_somebody_without_a_game_and_what_fits_for_one(self):
        code, got = self.get()
        self.assertEqual((code, [group["id"] for group in got["groups"]]), (200, [group["id"] for group in shelf.read()["groups"]]))
        self.assertEqual(set(got["things"][0]), {"id", "group", "name", "says", "more", "wish", "for", "has", "picture"})
        for name in PONG:
            (self.game / name).unlink()
        flat = self.get("?project=demo")[1]["things"]
        self.assertEqual({one["id"] for one in flat}, {thing["id"] for thing in shelf.read()["things"] if thing["for"] != "deep"})
        self.assertEqual(self.get("?project=nobody"), (404, {"error": "no such game"}))

    def test_a_picture_has_an_address_that_says_how_old_it_is(self):
        one = self.get()[1]["things"][0]
        code, headers, raw = self.ask("GET", one["picture"])
        self.assertEqual((code, headers["Content-Type"], raw), (200, "image/webp", (PICTURES / (one["id"] + ".webp")).read_bytes()))
        self.assertIn("max-age", headers["Cache-Control"])


class ThePage(PageCase):
    def shelf(self, code, has=(), **more):
        """Runs the code with the whole shelf there; `its` is what the section draws."""
        whole = shelf.on_page(REPO / "dashboard/static")
        for one in whole["things"]:
            one["has"] = one["id"] in has
        return self.ask([self.studio(**more)], """const plain = el; el = (...all) => Object.assign(plain(...all), { style: { setProperty() {} }, focus() {}, matches: () => false }); canHave.demo = Object.assign(%s, { asking: true }); const its = () => drawn("can-have"), key = "can-have/demo";
            const tags = (nodes, tag) => [nodes].flat(9).flatMap((n) => n && n.kids ? [...(n.tag === tag ? [n] : []), ...tags(n.kids, tag)] : []); %s""" % (json.dumps(whole), code))[0]

    def test_it_stands_folded_with_three_pictures_as_its_door(self):
        words, pictures, rows = self.shelf("const now = its(); return [said(now), tags(now, 'img').length, tags(now, 'li').length];")
        self.assertIn("What your game can have", words)
        self.assertIn("Look at the pictures", words)
        self.assertEqual((pictures, rows), (3, 0))

    def test_unfolded_it_has_a_row_for_each_group_and_marks_what_is_in_the_game(self):
        words, rows, pictures, marked = self.shelf("opened.add(key); const now = its(); return [said(now), tags(now, 'ul').length, tags(now, 'li').length, tags(now, 'li').filter((one) => tags(one, 'span').some((n) => n.cls === 'liked' && !n.hidden)).map(said)];", has=["railway"])
        whole = shelf.read()
        for one in [group["name"] for group in whole["groups"]] + [thing["name"] for thing, _ in shelf.of()]:
            self.assertIn(one, words)
        self.assertEqual((rows, pictures), (len(whole["groups"]), len(shelf.of())))
        self.assertEqual(len(marked), 1)
        self.assertIn("A railway", marked[0])

    def test_from_the_box_for_a_wish_a_link_leads_to_it(self):
        code = """const link = () => find(drawn("tell"), "tell/shelf"), got = [!!link()]; let went = 0; focusOn = () => { went += 1; };
            link().on.click({}); got.push(opened.has(key), went); toWhom = "studio"; got.push(!!link()); toWhom = "demo"; got.push(!!link()); canHave.demo.things = []; got.push(!!link()); return got;"""
        there, unfolded, went, studio, game, none = self.shelf(code)
        self.assertEqual((there, unfolded, went), (True, True, 1))
        self.assertEqual((studio, game, none), (False, True, False), "only for the game that the shelf is about, and only when there is something to look at")

    def test_a_click_makes_a_wish_and_it_goes_the_way_of_every_wish(self):
        code = """let body = null, where = null; openPanel = (from, title, under, ...rest) => { where = [title, under]; body = rest; };
            opened.add(key); find(its(), "can-have/railway").on.click({ currentTarget: null }); const box = find(body, "can-have/demo/railway"), words = said(body), was = box.value;
            box.value = "A railway with a red engine."; find(body, "can-have/send").on.click({}); return [where, words, was, sent];"""
        where, words, was, sent = self.shelf(code)
        railway = next(thing for thing in shelf.read()["things"] if thing["id"] == "railway")
        self.assertEqual((where, was), (["A railway", None], railway["wish"]))
        self.assertIn(railway["more"], words)
        self.assertEqual(sent, [["/api/wish", {"project": "demo", "kind": "wish", "title": "", "about": "", "text": "A railway with a red engine."}]])

    def test_what_is_in_the_game_already_is_not_wished_for_once_more(self):
        code = """let body = null, where = null; openPanel = (from, title, under, ...rest) => { where = under; body = rest; };
            opened.add(key); find(its(), "can-have/railway").on.click({ currentTarget: null }); return [where, said(body), find(body, "can-have/demo/railway").value];"""
        where, words, was = self.shelf(code, has=["railway"])
        self.assertEqual((where, was), ("This is in your game already.", ""))
        self.assertIn("What should be different, or what would you like more of?", words)

    def test_with_the_keyboard_a_row_is_one_stop_and_the_arrow_keys_go_along_it(self):
        code = """opened.add(key); const row = tags(its(), "ul")[0], tiles = tags(row, "button"), stops = () => tiles.map((b) => b.tabIndex), all = [stops()];
            for (const b of tiles) b.focus = () => b.on.focus();
            const press = (i, key) => { let kept = true; tiles[i].on.keydown({ key, preventDefault() { kept = false; } }); all.push([stops().indexOf(0), kept]); };
            press(0, "ArrowRight"); press(1, "End"); press(tiles.length - 1, "ArrowRight"); press(tiles.length - 1, "Home"); press(0, "ArrowLeft"); press(0, "Tab"); return [all, tiles.length];"""
        (first, *rest), many = self.shelf(code)
        self.assertEqual(first, [0] + [-1] * (many - 1))
        self.assertEqual(rest, [[1, False], [many - 1, False], [many - 1, False], [0, False], [0, False], [0, True]])

    def test_what_the_keyboard_reaches_is_seen_whole_and_nothing_moves_below_the_mouse(self):
        code = """opened.add(key); const row = tags(its(), "ul")[0], tiles = tags(row, "button"), went = []; globalThis.requestAnimationFrame = (f) => f();
            tiles.forEach((b, i) => Object.assign(b, { offsetLeft: 20 + i * 220, offsetWidth: 208 })); Object.assign(row, { offsetLeft: 20, scrollLeft: 0, clientWidth: 500, scrollTo: (to) => went.push(to.left) });
            const reach = (i, keys) => { went.length = 0; tiles[i].matches = (what) => keys && what === ":focus-visible"; tiles[i].on.focus(); return [...went]; };
            return [reach(1, true), reach(2, true), reach(2, false)];"""
        seen, in_part, mouse = self.shelf(code)
        self.assertEqual((seen, in_part, mouse), ([], [435], []))

    IDEA = """let body = null, over_ = null, asked = []; const real = el, whole = canHave.demo; askShelf = (slug) => { asked.push(slug); return Promise.resolve(whole); };
        el = (tag, cls, ...kids) => { const n = real(tag, cls, ...kids); if (cls === "panel-all") over_ = n; return n; }; openPanel = (from, title, under, ...rest) => { body = rest.flat(9); };
        const unfold = async () => { const fold = tags(body, "details")[0]; fold.open = true; fold.on.toggle(); await new Promise((r) => setTimeout(r)); };
        const press = (id) => { over_ = null; find(body, "can-be/" + id).on.click({ currentTarget: null }); return over_; }, mine = () => tags(body, "li").filter((li) => tags(li, "span").some((n) => n.cls === "liked" && !n.hidden)).map(said);
        """

    def test_where_a_new_game_begins_it_is_fetched_only_when_somebody_unfolds_it(self):
        code = self.IDEA + """wishPanel(null, "new-game", "Start a new game"); const shut = [asked.length, tags(body, "img").length, said(body)]; await unfold(); await unfold();
            return [shut, asked, tags(body, "li").length, tags(body, "ul").length, mine()];"""
        (times, pictures, words), asked, tiles, rows, mine = self.shelf(code)
        self.assertEqual((times, pictures), (0, 0))
        self.assertIn("What can be in it?", words)
        self.assertEqual((asked, tiles, rows, mine), ([""], len(shelf.of()), len(shelf.read()["groups"]), []))

    def test_a_click_puts_its_wish_into_the_idea_and_another_one_takes_it_out(self):
        code = self.IDEA + """wishPanel(null, "new-game", "Start a new game"); await unfold(); const box = find(body, "wish/new-game/Start a new game"), got = [];
            const click = (id) => { const shown = press(id), words = said(shown); find([shown], "can-be/take").on.click({}); got.push([words, box.value, mine().length]); };
            box.value = "A fox in the snow."; click("railway"); click("journal"); click("railway"); box.value = ""; click("railway"); click("railway"); return got;"""
        got = self.shelf(code)
        wishes = {thing["id"]: thing["wish"] for thing in shelf.read()["things"]}
        rail, book = wishes["railway"], wishes["journal"]
        self.assertEqual([value for _, value, _ in got], ["A fox in the snow.\n" + rail, "A fox in the snow.\n%s\n%s" % (rail, book), "A fox in the snow.\n" + book, rail, ""])
        self.assertEqual([many for _, _, many in got], [1, 2, 1, 1, 0])
        self.assertIn("Then your idea says: " + rail, got[0][0])
        self.assertIn("Take it out of my idea", got[2][0])
        self.assertIn("For a game in three dimensions.", got[0][0])
        self.assertNotIn("dimensions", got[1][0])

    def test_where_the_idea_is_said_in_claude_code_one_can_look_all_the_same(self):
        code = self.IDEA + """commandPanel("new-game", null); await unfold(); const shown = press("railway"); return [tags(body, "li").length, said(shown), !!find([shown], "can-be/take")];"""
        tiles, words, takes = self.shelf(code)
        self.assertEqual((tiles, takes), (len(shelf.of()), False))
        self.assertNotIn("idea", words)


if __name__ == "__main__":
    unittest.main()
