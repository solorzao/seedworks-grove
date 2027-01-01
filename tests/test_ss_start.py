"""Tests for the way from an idea to its look: the drawings in several styles, what the sketch wears until the person has chosen, and what the studio's list says
about it (tools/drafts.py, worktree.py, whats_next.py, sketch.py, the designer's page and its scene)."""
import contextlib
import io
import json
import os
import re
import shutil
import unittest
from unittest import mock

import test_a_worktree
import test_p_whats_next
import test_ss_hold
from studio_case import REPO

import drafts
import grow
import letters
import question
import sketch
import star
import styles
import whats_next
import wish
import worktree

SCENE = "namespace Game.Runtime { public partial class Scene : Stage { } }\n"


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class WhatTheSketchWears(test_ss_hold.Stars):
    """A sketch is made while the person still looks at the pictures."""
    def setUp(self):
        super().setUp()
        self.tid = "T-0009"
        (self.game / "tickets" / (self.tid + ".md")).write_text("---\nid: %s\ntitle: A sketch\nstage: building\nkind: sketch\n---\n" % self.tid, encoding="utf-8")
        self.copy = sketch.copy_of(self.game, self.tid) or self.game.parent / ".worktrees" / ("pong-" + self.tid) / "games/pong"
        test_a_worktree.write(self.copy, {"Assets/Game/Kit/Style.cs": "class Style {}\n", "Game.csproj": "<Project>\n</Project>\n", "game.json": '{"slug": "pong"}'})
        self.forget()

    def worn(self, folder=None):
        file = (folder or self.copy) / styles.STYLE
        return file.read_text(encoding="utf-8").split("\n")[:-1] if file.is_file() else None

    def test_it_waits_for_no_choice_and_wears_the_first_style_of_the_suggested_picture(self):
        self.ask()
        self.assertEqual(drafts.style_of(self.game), ("water", False))
        told = drafts.dress(self.game, self.copy)
        self.assertEqual(self.worn(), ["water", "suggested: yes"])
        self.assertIn("the studio suggests", told[0])
        self.assertEqual(drafts.dress(self.game, self.copy), [], "the second time nothing is new")

    def test_what_is_only_suggested_is_no_star(self):
        self.ask()
        drafts.dress(self.game, self.copy)
        self.assertIsNone(self.worn(self.game))
        self.assertFalse((self.game / styles.STAR).exists())
        self.assertEqual(styles.chosen(self.game), "")
        self.assertNotIn("style.taken", [e["type"] for e in self.log()])

    def test_the_game_that_grows_out_of_a_sketch_leaves_the_suggestion_behind(self):
        self.assertIn(styles.STYLE, grow.LEFT)

    def test_before_anybody_has_asked_it_wears_none(self):
        self.assertEqual(drafts.style_of(self.game), ("", False))
        drafts.dress(self.game, self.copy)
        self.assertIsNone(self.worn())

    def test_it_wears_what_they_have_asked_for_themselves_from_its_first_picture(self):
        """Somebody had asked for a game as real as it gets, and played a toy world half an hour later: nobody had shown them pictures yet, so the sketch wore no style."""
        with mock.patch.object(sketch, "liked", return_value="real"):
            self.assertEqual(drafts.style_of(self.game), ("real", False))
            told = drafts.dress(self.game, self.copy)
            self.assertEqual(self.worn(), ["real", "suggested: yes"])
            self.assertIn("the person has asked for", told[0])
            self.assertIsNone(self.worn(self.game))
            self.assertIn("It wears this style from the start: As real as it gets (real), which the person has asked for", sketch._worn(self.game)[0])
            self.assertIn("three dimensions", sketch._worn(self.game)[0])
            qid = self.ask()
            self.assertEqual(drafts.style_of(self.game), ("water", False), "what stands first on the card that they look at")
            self.click(qid, "b", "pixel")
            self.assertEqual(self.worn()[0], "pixel")
        self.assertIn("which the person has taken", sketch._worn(self.game)[0])

    def test_who_wants_none_of_these_keeps_what_they_have_asked_for(self):
        qid = question.ask("pong", {"title": "How shall your game look?", "then": "Build it.", "fields": [{
            "id": "look", "label": "Which picture is it?", "into": "docs/direction.md#Look", "words": "may", "suggest": "a",
            "choices": [{"id": "a", "label": "Picture a", "picture": "docs/drafts/a.svg", "styles": ["water", "pixel"]}, {"id": "none", "label": "None of these"}]}]}, game_dir=self.game)
        self.click(qid, "none", "", "I want it as real as it gets.")
        self.assertEqual(drafts.style_of(self.game), ("real", False))

    def test_the_click_dresses_the_sketch_that_is_being_made(self):
        qid = self.ask()
        drafts.dress(self.game, self.copy)
        self.assertEqual(self.click(qid, "b", "pixel"), "")
        self.assertEqual(self.worn()[0], "pixel")
        self.assertFalse([line for line in self.worn() if star.SUGGESTED in line])
        self.assertEqual(self.worn(), self.worn(self.game))

    def test_after_none_of_these_it_wears_none_of_them_anew(self):
        qid = question.ask("pong", {"title": "How shall your game look?", "then": "Build it.", "fields": [{
            "id": "look", "label": "Which picture is it?", "into": "docs/direction.md#Look", "words": "may", "suggest": "a",
            "choices": [{"id": "a", "label": "Picture a", "picture": "docs/drafts/a.svg", "styles": ["water", "pixel"]}, {"id": "none", "label": "None of these"}]}]}, game_dir=self.game)
        self.assertEqual(drafts.style_of(self.game), ("water", False))
        self.click(qid, "none", "", "darker, please")
        self.assertEqual(drafts.style_of(self.game), ("", False))

    def test_a_kit_without_styles_is_left_as_it_is(self):
        (self.copy / "Assets/Game/Kit/Style.cs").unlink()
        self.ask()
        drafts.dress(self.game, self.copy)
        self.assertIsNone(self.worn())

    def test_the_letters_of_the_style_come_before_those_of_the_drawing(self):
        drawing = self.game / "docs/drafts/a.svg"
        for name, style in styles.styles().items():
            if style["letters"]:
                self.assertEqual(drafts.font_of(drawing, name), style["letters"])
                self.assertIn(style["letters"], letters.shelf())

    def test_a_style_that_this_studio_does_not_know_dresses_nothing_and_stops_nothing(self):
        self.ask()
        known = {name: its for name, its in styles.styles().items() if name != "water"}
        with mock.patch.object(styles, "styles", return_value=known):
            self.assertEqual(drafts.style_of(self.game), ("", False))
            drafts.dress(self.game, self.copy)
        self.assertIsNone(self.worn())

    def test_a_game_without_a_style_needs_no_catalog_of_them(self):
        """Every copy of every ticket asks for the letters. For a catalog that cannot be read none got a copy any more."""
        drawing = self.game / "docs/drafts/a.svg"
        drawing.write_text(drawing.read_text(encoding="utf-8").replace("<svg ", '<svg font-family="storybook" ', 1), encoding="utf-8")
        with mock.patch.object(styles, "styles", side_effect=OSError("it is not there")):
            self.assertEqual(styles.chosen(self.game), "")
            self.assertEqual(drafts.font_of(drawing, styles.chosen(self.game)), "storybook")

    def test_a_scene_is_a_picture_that_one_can_choose(self):
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE, "docs/direction.md": "## Look\nThe style: Toy world\nThe picture: docs/drafts/scene.cs\n"})
        self.assertEqual(drafts.chosen(self.game), self.game / "docs/drafts/scene.cs")
        self.assertIsNone(drafts.font_of(drafts.chosen(self.game)), "a scene names no letters, and nobody reads it for some")


class TheBuilderAsksForThePicture(test_p_whats_next.PagesBase):
    """tools/drafts.py chosen --wait, in the middle of the quarter of an hour that a sketch has."""
    def setUp(self):
        super().setUp()
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE})

    def drawn(self):
        made = self.game / styles.MADE / "scene-toy-whole.webp"
        made.parent.mkdir(parents=True, exist_ok=True)
        made.write_bytes(b"x")
        return made

    def asked(self, wait):
        said = io.StringIO()
        with mock.patch.object(drafts.time, "sleep", side_effect=AssertionError("it waits")), contextlib.redirect_stdout(said):
            return drafts.tell_chosen(self.game, wait), said.getvalue()

    def test_a_scene_is_the_same_in_every_style_so_nobody_waits_for_the_click(self):
        self.drawn()
        code, said = self.asked(240)
        self.assertEqual(code, 0)
        self.assertIn("scene.cs", said)
        self.assertIn("they are asked about next", said)

    def test_a_scene_on_which_somebody_is_still_at_work_is_none_yet(self):
        """The designer begins with the studio's example, and its valley would become their game."""
        self.assertEqual(drafts.clicked(self.game), (None, None, False))
        made = self.drawn()
        os.utime(made, (1, 1))
        self.assertEqual(drafts.clicked(self.game), (None, None, False))
        self.assertEqual(self.asked(0)[0], 1)


class ASceneIsNotTheGame(test_p_whats_next.PagesBase):
    """docs/drafts/scene.cs is code that only the studio's own project knows."""
    def test_a_new_game_builds_nothing_that_lies_in_its_docs(self):
        self.assertIn('<Compile Remove="docs/**" />', (REPO / "templates/godot-game/Game.csproj").read_text(encoding="utf-8"))

    def test_a_game_that_would_build_it_gets_three_drawings_and_hears_why(self):
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE, "Game.csproj": '<Project>\n<Compile Remove="SimTests/**" />\n</Project>\n'})
        with mock.patch.object(styles, "draw", side_effect=AssertionError("nothing is drawn")):
            files, wrong = styles.show(self.game, ["scene"], ["toy"])
        self.assertEqual(files, [])
        self.assertIn("begun before there were scenes", wrong[0])


class WhatTheListSays(test_p_whats_next.PagesBase):
    def setUp(self):
        super().setUp()
        self.told()

    def item(self):
        return self.one("drafts")

    def drawn(self, name, *names):
        for style in names:
            for view in styles.VIEWS:
                file = self.game / styles.MADE / ("%s-%s-%s.webp" % (name, style, view))
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"x")

    def scene(self, text=SCENE):
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": text})

    def test_the_designer_hears_of_the_scene_while_nothing_is_drawn(self):
        self.assertIn("a.svg, b.svg and c.svg in docs/drafts, or only scene.cs when the game has three dimensions", self.item()["how"])

    def test_pictures_without_styles_are_drawn_in_them_before_anybody_is_asked(self):
        self.draw("a", "b", "c")
        self.drawn("a", "water", "paper")
        how = self.item()["how"]
        self.assertIn("a is drawn in water, paper", how.replace("paper, water", "water, paper"))
        self.assertIn(" b c --in", how)
        self.assertNotIn(" a b c --in", how)

    def test_a_style_with_a_view_missing_is_not_offered(self):
        self.draw("a", "b", "c")
        self.drawn("a", "water")
        (self.game / styles.MADE / "a-water-near.webp").unlink()
        self.assertNotIn("a is drawn in", self.item()["how"])

    def test_a_drawing_that_was_mended_since_is_drawn_again(self):
        self.draw("a", "b", "c")
        self.drawn("a", "water")
        later = os.stat(self.game / styles.MADE / "a-water-near.webp").st_mtime + 60
        os.utime(self.game / "docs/drafts/a.svg", (later, later))
        self.assertNotIn("a is drawn in", self.item()["how"])

    def test_one_scene_is_enough_to_ask(self):
        self.scene()
        self.drawn("scene", "toy", "real")
        its = self.item()
        self.assertIn("in which style", its["text"])
        self.assertIn("scene is drawn in", its["how"])
        self.assertIn('"styles"', its["how"])

    def test_a_scene_that_they_wanted_none_of_is_built_anew_and_shown_again_only_when_it_is_another(self):
        self.scene()
        self.drawn("scene", "toy", "real")
        qid = question.ask("demo", {"title": "Is it this?", "about": ["demo look"], "then": "write it down", "fields": [
            {"id": "look", "label": "Which one?", "choices": [{"id": "scene", "label": "The lake", "picture": "docs/drafts/scene.cs", "styles": ["toy", "real"]}, {"id": "none", "label": "None of these"}],
             "suggest": "scene", "words": "may", "into": "docs/direction.md#Look"}]}, self.game)
        self.say(qid, "none", "I want mountains.")
        self.assertIn("Build another scene", self.item()["text"])
        self.scene(SCENE + "// mountains\n")
        self.assertIn("in which style", self.item()["text"])


class WhatTheyLiked(test_p_whats_next.PagesBase):
    def test_a_style_out_of_the_gallery_reaches_the_designer_and_is_no_choice(self):
        its = [{"project": "demo", "fields": [{"choices": [{"id": "yes", "wish": "W-0001"}]}]}]
        with mock.patch.object(wish, "everything", return_value={"W-0001": {"id": "W-0001", "about": "style pixel"}, "W-0002": {"id": "W-0002", "about": "style wood"}}):
            self.assertEqual(sketch.liked(its, "demo"), "pixel")
            self.assertEqual(sketch.liked(its, "another"), "")
            self.assertEqual(sketch.liked([], "demo"), "")
        with mock.patch.object(wish, "everything", return_value={"W-0001": {"id": "W-0001", "about": "style nothing-of-ours"}}):
            self.assertEqual(sketch.liked(its, "demo"), "")
        self.assertEqual(styles.chosen(self.game), "")

    def test_a_style_that_they_name_in_their_own_words_counts_as_much(self):
        its = [{"project": "demo", "fields": [{"choices": [{"id": "yes", "wish": "W-0001"}]}]}]

        def liked(text, about="", *answers):
            told = [{"project": "demo", "answered": "2027-01-01T10:0%d" % n, "fields": [{"id": "a", "choices": []}], "answers": {"a": {"words": words}}} for n, words in enumerate(answers)]
            with mock.patch.object(wish, "everything", return_value={"W-0001": {"id": "W-0001", "about": about, "text": text}}):
                return sketch.liked(its + told, "demo")
        self.assertEqual(liked("A game that looks as real as it gets, in the mountains."), "real")
        self.assertEqual(liked("A game about a snail."), "")
        self.assertEqual(liked("A game that looks as real as it gets.", "style pixel"), "pixel", "a click among the examples is the clearer word")
        self.assertEqual(liked("A game about a snail.", "", "I want it as real as it gets.", "Her name is Mia."), "real")
        self.assertEqual(liked("A pixel art game.", "", "Rather like a comic book look."), "comic")
        self.assertEqual(liked("A realistic look, please.", "", "No, not so realistic."), "")

    def test_what_names_a_style_and_what_does_not(self):
        self.assertEqual(set(styles.NAMED), set(styles.styles()))
        for text, name in (
                ("I want a game that looks as real as it gets, like a walk in the mountains. I look after an old hut.", "real"), ("An ultrarealistic racing game", "real"),
                ("Photo-realistic graphics, please.", "real"), ("Make it realistic.", "real"), ("It should look like a film", "real"), ("A wood that looks real", "real"),
                ("Es soll fotorealistisch aussehen", "real"), ("as real as it gets, not like a comic", "real"), ("a pixel art platformer", "pixel"), ("An 8-bit shooter", "pixel"),
                ("It should look like an old console game", "pixel"), ("a watercolor adventure about a snail", "water"), ("low-poly island", "facets"), ("drawn like a comic", "comic"),
                ("It looks like an old woodcut", "wood"), ("It looks as if cut out of cardboard", "paper"), ("a diorama of a harbour", "model"), ("neon lines in the dark", "neon"),
                ("as in a children\u2019s book style", "book"), ("a toy world", "toy"),
                # what the game is about is no look, and neither is what they do not want
                ("a farm game with realistic weather", ""), ("a racing game with realistic physics and cartoon graphics", ""), ("Neon city at night, you deliver parcels", ""),
                ("You look after a toy shop", ""), ("a comic story about a cow", ""), ("You find the story book in the cellar", ""), ("You take photos of birds.", ""),
                ("You realise that the style of the letters is hers", ""), ("a surrealistic look", ""), ("not pixel art", ""), ("It doesn\u2019t need to look realistic", ""),
                ("less realistic graphics", ""), ("anything but pixel art", ""), ("pixel art or watercolour, I don't know", ""), ("", "")):
            with self.subTest(text=text):
                self.assertEqual(styles.named(text), name)
        self.assertEqual([styles.named(text, "real") for text in ("more mountains", "pixel art after all", "not so realistic, please", "a comic or pixel art look")], ["real", "pixel", "", ""])

    def test_a_style_for_one_kind_of_game_says_so_and_what_to_do_where_it_does_not_fit(self):
        said = sketch.liked_in_words("paper")
        self.assertIn("two dimensions", said)
        self.assertIn("one sentence", said)
        self.assertNotIn("made for", sketch.liked_in_words("water"))


class WhatThePagesSay(unittest.TestCase):
    def page(self, name):
        return (REPO / ".claude" / name).read_text(encoding="utf-8")

    def test_the_designer_knows_the_styles_the_lamps_and_the_scene(self):
        page = self.page("agents/designer.md")
        for words in ("data-lamps=", "data-near=", "python tools/styles.py list --flat", "templates/scene/Scene.cs", "docs/drafts/scene.cs", "styles.py show <game> scene"):
            self.assertIn(words, page)
        self.assertNotIn("no brush strokes", page.lower())

    def test_the_example_of_the_look_is_a_question_that_gives_styles_to_each_picture(self):
        page = self.page("skills/run-studio/examples.md")
        block = next(b for b in re.findall(r"```json\n(.*?)```", page, re.S) if "docs/drafts/a.svg" in b)
        form, known = json.loads(block), styles.styles()
        choices = form["fields"][0]["choices"]
        self.assertEqual(len({c["styles"][0] for c in choices if c.get("picture")}), 3, "three pictures, three first styles")
        for choice in choices:
            self.assertEqual("picture" in choice, "styles" in choice)
            for style in choice.get("styles", ()):
                self.assertIn(known[style]["for"], ("flat", "both"))

    def test_whoever_builds_and_judges_is_told_to_open_the_star_beside_the_game(self):
        for name in ("builder", "qa"):
            self.assertIn("python tools/styles.py beside <copy>", self.page("agents/%s.md" % name))

    def test_the_scene_has_the_three_views_and_neither_chance_nor_a_clock(self):
        text = (REPO / "templates/scene/Scene.cs").read_text(encoding="utf-8")
        self.assertIn("class Scene : Stage", text)
        self.assertIn("StudioStyles.View", text)
        for view in ("evening", "near"):
            self.assertIn('"%s"' % view, text)
        self.assertNotRegex(text, r"\b(DateTime|Random|Randf|Stopwatch|GetTicksMsec)\b")


if __name__ == "__main__":
    unittest.main()
