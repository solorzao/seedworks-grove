"""Tests for the shelf of pictures on the page, "What your game can have": the list in catalog/shelf.json with its pictures, what of it fits a game
(tools/shelf.py), its address on the server, and the click that makes a wish of a picture (C16, C19)."""
import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for folder in ("tools", "dashboard", "tests"):
    sys.path.insert(0, str(REPO / folder))

from test_m_dashboard import RouteBase  # noqa: E402
from test_m_studio_view import ViewBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import kit  # noqa: E402
import shelf  # noqa: E402

PICTURES, SHEETS = REPO / "dashboard/static" / shelf.PICTURES, REPO / "docs/kit"
MOST, ALL = 30 * 1024, 1024 * 1024  # bytes: of a picture, and of all of them
PONG = ("Assets/Sim/Pong/PongGame.cs", "Assets/Game/PongView.cs")


class TheList(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = shelf.read()
        cls.things = cls.all["things"]

    def each(self):
        for thing in self.things:
            with self.subTest(thing.get("id")):
                yield thing

    def test_each_thing_says_all_that_the_page_shows(self):
        groups = [group["id"] for group in self.all["groups"]]
        for thing in self.each():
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
        for thing in self.each():
            words = " ".join(thing[key] for key in ("name", "says", "more", "wish"))
            self.assertNotRegex(words, r"(?i)\b(gates?|tickets?|class(es)?|shaders?|code|kit|sprites?|assets?|meshes|mesh|render\w*|HUD|UI|NPCs?|Godot|3D|2D)\b|\.cs\b|_|/")
            self.assertLessEqual(len(thing["name"]), 32)
            self.assertLessEqual(len(thing["says"]), 120)
            self.assertRegex(thing["says"], r"\A[A-Z][^.!?]*[.]\Z", "one sentence")
            self.assertLessEqual(len(thing["more"]), 260)
            self.assertRegex(thing["wish"], r"\AI would like ", "in their own words")

    def test_every_picture_is_there_and_small_and_none_is_left_over(self):
        sizes = {}
        for thing in self.each():
            raw = (PICTURES / (thing["id"] + ".webp")).read_bytes()
            self.assertEqual((raw[:4], raw[8:12]), (b"RIFF", b"WEBP"))
            self.assertLessEqual(len(raw), MOST)
            sizes[thing["id"]] = len(raw)
        self.assertLessEqual(sum(sizes.values()), ALL)
        self.assertEqual({file.name for file in PICTURES.iterdir()}, {name + ".webp" for name in sizes})

    def test_each_is_cut_from_a_place_on_a_sheet_that_is_there(self):
        readme = (SHEETS / "README.md").read_text(encoding="utf-8")
        for thing in self.each():
            if thing["picture"]:
                sheet, *places = thing["picture"].split()
                lines = re.search(r"(?ms)^## %s\n.*?```csharp\n(.*?)```" % sheet, readme)
                self.assertTrue(lines and (SHEETS / (sheet + ".webp")).is_file(), sheet)
                self.assertTrue(places and all(0 < int(at) <= lines[1].count("\n") for at in places), thing["picture"])

    def test_every_file_of_the_kit_that_it_names_is_there_and_has_the_calls_by_which_it_is_seen(self):
        for thing in self.each():
            self.assertTrue(thing["kit"] and thing["seen"])
            text = "\n".join(kit.bare((kit.TEMPLATE / file).read_text(encoding="utf-8")) for file in thing["kit"])
            for word in thing["seen"]:
                name = re.split(r"[ .]", word)[-1]
                self.assertRegex(text, r"(?<![\w.])%s(?:<\w+>)?\s*\(" % re.escape(name) if word != ">" else r"\bChoices\b", word)


class WhatFits(ViewBase):
    """What of it a game is shown, and what it has already."""
    ISLE = "public partial class IslandView : Stage {\n  Space _space; // here stood _space.Cabin(Isle.Rope)\n  void Begin() { _space = new Space(); _space.Rails(Isle.Line); Say(\"_space.Boat(at)\"); }\n}\n"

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
        shown = self.shown()
        self.assertNotIn("window", shown)
        self.assertIn("railway", shown)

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
        return self.ask([self.studio(**more)], """canHave.demo = Object.assign(%s, { asking: true }); const its = () => drawn("can-have"), key = "can-have/demo";
            const tags = (nodes, tag) => [nodes].flat(9).flatMap((n) => n && n.kids ? [...(n.tag === tag ? [n] : []), ...tags(n.kids, tag)] : []); %s""" % (json.dumps(whole), code))[0]

    def test_it_stands_folded_with_three_pictures_as_its_door(self):
        words, pictures, rows = self.shelf("const now = its(); return [said(now), tags(now, 'img').length, tags(now, 'li').length];")
        self.assertIn("What your game can have", words)
        self.assertIn("Look at the pictures", words)
        self.assertEqual((pictures, rows), (3, 0))

    def test_unfolded_it_has_a_row_for_each_group_and_marks_what_is_in_the_game(self):
        words, rows, pictures, marked = self.shelf("opened.add(key); const now = its(); return [said(now), tags(now, 'ul').length, tags(now, 'li').length, tags(now, 'li').map(said).filter((one) => one.includes('In your game'))];", has=["railway"])
        whole = shelf.read()
        for one in [group["name"] for group in whole["groups"]] + [thing["name"] for thing, _ in shelf.of()]:
            self.assertIn(one, words)
        self.assertEqual((rows, pictures), (len(whole["groups"]), len(shelf.of())))
        self.assertEqual(len(marked), 1)
        self.assertIn("A railway", marked[0])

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


if __name__ == "__main__":
    unittest.main()
