"""Tests for the realistic look, which is always to be found: beside three drawings, in every scene, and for whoever liked it when they sent their idea
(tools/question.py, styles.py, whats_next.py, sketch.py and the pages of the agents)."""
import contextlib
import io
import json
import os
import re
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_a_worktree
import test_p_page_run
import test_p_whats_next
import test_ss_hold
import test_ss_show
from studio_case import REPO
from studio_case import on_the_page

import drafts
import factory_common
import godot_run
import older
import question
import sketch
import star
import styles
import wish

SCENE = "namespace Game.Runtime { public partial class Scene : Stage { } }\n"
OLDER = '<Project>\n<Compile Remove="SimTests/**" />\n</Project>\n'


class BesideThreeDrawings(test_ss_hold.Stars):
    def form(self, choices=None, **field):
        drawn = [{"id": one, "label": "Picture " + one, "picture": "docs/drafts/%s.svg" % one, "styles": ["water", "pixel"]} for one in "ab"]
        return {"title": "How shall your game look?", "then": "Build it.", "about": ["pong look"], "fields": [dict({
            "id": "look", "label": "Which picture is it?", "into": "docs/direction.md#Look", "words": "may", "suggest": "a",
            "choices": drawn + [{"id": "none", "label": "None of these"}] if choices is None else choices}, **field)]}

    def asked(self, *args, **field):
        self.forget()
        qid = question.ask("pong", self.form(*args, **field), game_dir=self.game)
        return question.everything()[qid]

    def scene(self, *names):
        """(the one choice of a scene in these styles, which are drawn)"""
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE})
        for name in names:
            self.drawn(name, ["scene"])
        return [{"id": "scene", "label": "The lake", "picture": "docs/drafts/scene.cs", "styles": list(names)}, {"id": "none", "label": "None of these"}]

    def test_it_is_offered_without_an_agent_that_remembers_it(self):
        choices = self.asked()["fields"][0]["choices"]
        self.assertEqual([c["id"] for c in choices], ["a", "b", "real", "none"])
        self.assertEqual((choices[2]["label"], choices[2]["picture"], choices[2]["styles"]), ("As real as it gets", "", []))
        self.assertIn("built in three dimensions", choices[2]["means"])

    def test_without_none_it_is_the_last(self):
        drawn = [{"id": one, "label": "Picture " + one, "picture": "docs/drafts/%s.svg" % one} for one in "ab"]
        self.assertEqual([c["id"] for c in self.asked(drawn)["fields"][0]["choices"]], ["a", "b", "real"])

    def test_whoever_names_it_keeps_their_words_and_it_is_there_once(self):
        named = self.form()["fields"][0]["choices"]
        named.insert(2, {"id": "real", "label": "So echt wie es geht"})
        choices = self.asked(named)["fields"][0]["choices"]
        self.assertEqual([c["id"] for c in choices], ["a", "b", "real", "none"])
        self.assertEqual(choices[2]["label"], "So echt wie es geht")
        self.assertIn("three dimensions", choices[2]["means"])
        named.append(named.pop(2))
        with self.assertRaisesRegex(question.Refused, "every choice has a picture, or none has"):
            self.asked(named)

    def test_a_click_on_it_is_no_look_and_takes_nothing(self):
        qid = self.asked()["id"]
        page = (self.game / "docs/direction.md").read_text(encoding="utf-8")
        self.assertEqual(self.click(qid, "real", "", "With wet stones."), "")
        self.assertEqual(question.everything()[qid]["state"], question.ANSWERED, "somebody still has to act on it")
        self.assertNotIn("style.taken", [e["type"] for e in self.log()])
        self.assertEqual((styles.chosen(self.game), star.faults(self.game), drafts.chosen(self.game)), ("", [], None))
        question.write(qid)
        now = (self.game / "docs/direction.md").read_text(encoding="utf-8")
        self.assertIn("With wet stones.", now)
        self.assertNotIn("As real as it gets", now)
        self.assertNotIn("The picture:", now)
        self.assertNotEqual(page, now)
        self.assertIn("they are asked about that", question.tell(question.everything()[qid]))

    def test_it_has_no_style_to_take_with_it(self):
        qid = self.asked()["id"]
        with self.assertRaises(question.Refused):
            on_the_page(lambda: question.answer(qid, {"look": {"choice": "real", "style": "water"}}))

    def test_it_is_suggested_only_to_somebody_who_likes_it(self):
        with self.assertRaisesRegex(question.Refused, "only suggested to somebody who has said that they like it"):
            self.asked(suggest="real")
        with mock.patch.object(sketch, "liked", return_value="real"):
            self.assertEqual(self.asked(suggest="real")["fields"][0]["suggest"], "real")

    def test_its_words_take_no_room_from_those_of_the_card(self):
        form = self.form()
        room = question.MOST_IN_THEM - sum(len(str(t).split()) for f in form["fields"] for t in (f["label"], *(c["label"] for c in f["choices"])))
        for more, fits in ((room, True), (room + 1, False)):
            form["fields"][0]["help"] = "word " * more
            with self.subTest(more=more):
                self.assertEqual(question._too_much(question._with_real(form, self.game)) == [], fits)

    def keeps_its_star(self, choice):
        """Neither of the choices without a picture takes anything, and their words are written down all the same."""
        self.taken("water", "b")
        qid = self.asked()["id"]
        self.click(qid, choice, "", "With wet stones.")
        question.write(qid)
        self.assertEqual(styles.chosen(self.game), "water")
        self.assertEqual(star.faults(self.game), [])
        self.assertIn("With wet stones.", (self.game / "docs/direction.md").read_text(encoding="utf-8"))

    def test_a_game_that_has_its_star_keeps_it_until_they_say_yes_to_the_scene(self):
        self.keeps_its_star("real")

    def test_a_game_that_has_its_star_keeps_it_when_they_want_none_of_others(self):
        self.keeps_its_star("none")

    def test_a_game_that_can_have_no_scene_is_promised_none(self):
        (self.game / "Game.csproj").write_text(OLDER, encoding="utf-8")
        self.assertEqual([c["id"] for c in self.asked()["fields"][0]["choices"]], ["a", "b", "none"])

    def test_other_questions_get_no_such_choice(self):
        for field in ({"into": "", "choices": [{"id": "a", "label": "Red"}, {"id": "b", "label": "Blue"}]}, {"choices": [{"id": "a", "label": "Red"}, {"id": "b", "label": "Blue"}]}):
            self.assertEqual([c["id"] for c in question._with_real(self.form(**field), self.game)["fields"][0]["choices"]], ["a", "b"])
        for broken in (None, {}, {"fields": 3}, {"fields": [3, {"choices": [3]}]}):
            self.assertEqual(question._with_real(broken, self.game), broken)

    def test_a_scene_is_not_shown_without_it(self):
        with self.assertRaises(question.Refused) as said:
            self.asked(self.scene("water", "toy"), suggest="scene")
        self.assertIn('python tools/styles.py show <game> scene --in real, and then "styles": ["water", "toy", "real"]', str(said.exception))
        choices = self.asked(self.scene("water", "toy", "real"), suggest="scene")["fields"][0]["choices"]
        self.assertEqual([c["id"] for c in choices], ["scene", "none"], "it is among its styles, and no choice beside them")

    def test_a_scene_has_no_second_way_to_it(self):
        choices = self.scene("water", "real")
        choices.insert(1, dict(question.AS_REAL))
        with self.assertRaisesRegex(question.Refused, "no choice of that name beside it"):
            self.asked(choices, suggest="scene")

    def test_a_question_that_stands_on_the_page_already_stays_there_and_can_be_answered(self):
        """The log is read by the same rules by which a question is asked. One that an earlier studio has asked must not vanish under the person's hands."""
        choices = self.scene("water", "toy")
        with mock.patch.object(question, "REAL", "toy"):
            qid = self.asked(choices, suggest="scene")["id"]
        self.assertEqual(question.everything()[qid]["fields"][0]["choices"][0]["styles"], ["water", "toy"])
        self.assertEqual(self.click(qid, "scene", "toy"), "")
        self.assertEqual(styles.chosen(self.game), "toy")


class WhoBuildsTheSketch(test_ss_hold.Stars):
    def test_it_goes_on_as_it_is_until_they_have_seen_the_scene(self):
        self.click(self.ask(), "real", "")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            drafts.tell_chosen(self.game, 0)
        self.assertIn("wants it as real as it gets", said.getvalue())
        self.assertNotIn("wants none of the pictures", said.getvalue())
        self.assertEqual(drafts.style_of(self.game), ("", False))


class DrawnInIt(test_ss_hold.Stars):
    """tools/styles.py show, without Godot: what is asked of it, and in which project."""
    def setUp(self):
        super().setUp()
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE})

    def show(self, *words):
        """([(the project, [the names of the pictures of one start])], what was printed)"""
        starts = []

        @contextlib.contextmanager
        def project(godot, scene=None):
            self.projects.append("scene" if scene is not None else "drawings")
            yield Path(self.tmp)

        def run(command, *_, watch, **__):
            jobs = json.loads(Path(command[-1].partition("=")[2]).read_text(encoding="utf-8"))
            for one in jobs:
                Path(one["to"]).write_bytes(b"drawn")
                watch("@ made " + one["to"])
            starts.append((self.projects[-1], [Path(one["to"]).name for one in jobs if not one.get("timed")]))  # no picture comes of a look that is timed
            return SimpleNamespace(code=0, out="".join("@ made %s\n" % one["to"] for one in jobs), seconds=1)
        self.projects, said = [], io.StringIO()
        with mock.patch.object(styles, "_project", project), mock.patch.object(godot_run, "run", run), mock.patch.object(godot_run, "verdict", lambda *_: None), \
                mock.patch.object(factory_common, "on_its_own", test_ss_show.here), \
                mock.patch.object(godot_run, "binary", lambda: "godot"), mock.patch.object(godot_run, "_screen", lambda: []), contextlib.redirect_stdout(said):
            self.assertEqual(styles.main(["show", str(self.game), *words]), 0)
        return starts, said.getvalue()

    def drawn_in(self, starts):
        return list(dict.fromkeys(m[1] for _, names in starts for m in map(re.compile(r"scene-(\w+)-").match, names) if m))

    def test_what_the_person_chooses_from_has_it_whether_anybody_asked_or_not(self):
        starts, said = self.show("scene", "--in", "water,toy")
        self.assertEqual(self.drawn_in(starts), ["water", "toy", "real"])
        self.assertIn("Drawn along: real", said)

    def test_it_is_drawn_once_when_it_was_asked_for(self):
        starts, said = self.show("scene", "--in", "real,toy")
        self.assertEqual(self.drawn_in(starts), ["real", "toy"])
        self.assertNotIn("Drawn along", said)

    def test_an_early_look_stays_one_quick_picture(self):
        for words in (("--in", "toy", "--views", "whole"), ("--in", "toy"), ("--in", "water,toy", "--views", "whole")):
            starts, said = self.show("scene", *words)
            self.assertNotIn("real", self.drawn_in(starts), words)
            self.assertNotIn("Drawn along", said)

    def test_a_drawing_cannot_be_drawn_in_it(self):
        starts, said = self.show("a", "--in", "water,pixel")
        self.assertEqual({name for _, names in starts for name in names if "real" in name}, set())
        self.assertNotIn("Drawn along", said)

    def test_a_scene_alone_builds_one_project_which_lays_the_sheet_too(self):
        starts, _ = self.show("scene", "--in", "toy", "--views", "whole")
        self.assertEqual(self.projects, ["scene"])
        self.assertEqual(starts, [("scene", ["scene-toy-whole.webp"]), ("scene", ["styles.png"])])

    def test_drawings_lay_it_in_theirs(self):
        self.show("a", "--in", "comic", "--views", "evening")
        self.assertEqual(self.projects, ["drawings"])
        starts, _ = self.show("a", "scene", "--in", "comic", "--views", "whole")
        self.assertEqual(self.projects, ["scene", "drawings"])
        self.assertEqual(starts[-1], ("drawings", ["a-comic-whole.webp", "styles.png"]))


class Listed(test_p_whats_next.PagesBase):
    def setUp(self):
        super().setUp()
        self.told()

    def drawn(self, *names):
        for name in names:
            for view in styles.VIEWS:
                file = self.game / styles.MADE / ("scene-%s-%s.webp" % (name, view))
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"x")

    def scene(self, *names):
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE})
        self.drawn(*names)

    def wanted(self, words="With wet stones."):
        """They were shown three drawings, and clicked `real`."""
        self.draw("a", "b", "c")
        qid = self.show("a", "b", "c")
        self.say(qid, "real", words)
        return qid


class WhatTheListSays(Listed):
    def test_after_the_click_the_designer_builds_the_scene_and_gets_their_words(self):
        qid = self.wanted()
        its = self.one("drafts")
        self.assertIn("as real as it gets", its["text"])
        for words in ("docs/drafts/scene.cs", "real comes first", "question.py show %s has their words" % qid, "asked about it"):
            self.assertIn(words, its["how"])
        self.assertNotIn(".svg", its["how"])

    def test_when_it_is_drawn_they_are_asked_about_it_with_real_first(self):
        self.wanted()
        self.scene("real", "toy")
        its = self.one("drafts")
        self.assertIn("in which style", its["text"])
        self.assertIn("here as the first, for that is what they want", its["how"])
        self.assertNotIn("is flat", its["how"])

    def test_what_was_flat_by_then_gets_a_ticket_after_their_yes(self):
        self.wanted()
        self.sketch("done")
        self.scene("real", "toy")
        how = self.one("drafts")["how"]
        self.assertIn("after their yes to the scene the tech-lead agent writes the ticket that gives the game its view in three dimensions", how)
        self.assertIn("The rules stay as they are", how)

    def test_who_wanted_none_of_them_gets_three_others_and_no_scene(self):
        self.draw("a", "b", "c")
        self.say(self.show("a", "b", "c"), "none")
        self.assertIn("three other pictures", self.one("drafts")["text"])

    def test_a_scene_waits_for_it_before_anybody_is_asked(self):
        self.scene("toy", "water")
        self.assertIn(" scene --in real. ", self.one("drafts")["how"])
        self.drawn("real")
        how = self.one("drafts")["how"]
        self.assertNotIn("--in real", how)
        self.assertIn("real is among them each time. First stands the one that the designer suggests", how)

    def test_who_liked_a_style_for_three_dimensions_gets_a_scene_from_the_start(self):
        for name in ("real", "model"):
            with self.subTest(name), mock.patch.object(sketch, "liked", return_value=name):
                its = self.one("drafts")
                self.assertIn("one scene", its["text"])
                self.assertIn("%s comes first among its styles" % name, its["how"])
                self.assertNotIn(".svg", its["how"])
        for name in ("water", "book", ""):
            with self.subTest(name), mock.patch.object(sketch, "liked", return_value=name):
                self.assertIn("a.svg, b.svg and c.svg", self.one("drafts")["how"])

    def test_a_game_that_can_have_no_scene_gets_drawings_also_then(self):
        (self.game / "Game.csproj").write_text(OLDER, encoding="utf-8")
        with mock.patch.object(sketch, "liked", return_value="real"):
            self.assertIn("a.svg, b.svg and c.svg", self.one("drafts")["how"])


class AGameThatIsThere(Listed):
    """Their game was begun long ago and is half built, and now they want it as real as it gets, or in another look."""
    def setUp(self):
        super().setUp()
        self.draw("a", "b", "c")
        self.say(self.show("a", "b", "c"), "b")
        self.slice()
        self.ticket("T-0001", "done")
        self.ticket("T-0002", "ready")

    def drafts(self):
        return [item for item in self.items()["now"] if item["kind"] == "drafts"]

    def clicked(self):
        """The button on the page of their game, which is drawn flat."""
        return on_the_page(lambda: wish.make("demo", "I want to see my game as real as it gets.", about="style real"))

    def take(self, style="pixel"):
        """The click on the page of their game, when they have seen it in other styles."""
        self.emit("style.taken", actor="human", data={"style": style, "picture": "", "was": "", "answer": "", "sign": "x"})

    def test_nobody_is_asked_about_the_look_again_by_itself(self):
        self.assertEqual(self.drafts(), [])

    def test_their_click_has_a_scene_built_of_what_is_in_the_game_already(self):
        wid = self.clicked()
        its = self.one("drafts")
        self.assertEqual(its["text"], "Build one scene of your game, as real as it gets")
        for words in ("The designer agent", "docs/drafts/scene.cs", "real comes first", ".studio/look.png", "wish.py show %s has their words" % wid):
            self.assertIn(words, its["how"])
        wish.take(wid, "One scene of it is being built.")
        self.assertEqual(len(self.drafts()), 1, "the answer to the wish is not the scene")

    def see(self, choice, words=""):
        """They are shown the scene that was built for them, and say this. Each time it is another scene. Gives back what the list said before they were asked."""
        test_a_worktree.write(self.game, {"docs/drafts/scene.cs": SCENE + "// %s\n" % words})
        self.drawn("real", "toy")
        its = self.one("drafts")
        qid = question.ask("demo", {"title": "Shall it look like this?", "about": ["demo look"], "then": "Write it down.", "fields": [
            {"id": "look", "label": "Like this?", "into": "docs/direction.md#Look", "words": "may", "suggest": "scene", "choices": [
                {"id": "scene", "label": "The hill", "picture": "docs/drafts/scene.cs", "styles": ["real", "toy"]}, {"id": "none", "label": "No"}]}]}, self.game)
        self.assertEqual(self.drafts(), [])
        if choice == "none":
            self.say(qid, choice, words)
        else:  # a look that they take is written at once
            on_the_page(lambda: question.answer(qid, {"look": {"choice": choice, "style": "real"}}))
            question.close(qid, "done")
        return its

    def test_who_wants_none_of_the_scene_keeps_the_game_as_it_is_and_can_ask_again(self):
        """Their no wiped the picture that they had chosen long ago, and the studio went on to build one scene after another."""
        page = self.game / "docs/direction.md"
        before = page.read_text(encoding="utf-8")
        self.assertIn("The picture: docs/drafts/b.svg", before)
        self.clicked()
        self.see("none")
        self.assertEqual((self.drafts(), styles.chosen(self.game), page.read_text(encoding="utf-8")), ([], "", before))
        self.clicked()
        its = self.one("drafts")
        self.assertIn("as real as it gets", its["text"])
        self.assertIn("another one in its place", its["how"])
        self.see("none", "The water may be wilder.")
        self.assertEqual(self.drafts(), [])
        self.assertIn("## Look\nLook b\n\nThe water may be wilder.\n\nThe picture: docs/drafts/b.svg\n", page.read_text(encoding="utf-8"))

    def test_a_game_that_never_chose_a_look_gets_no_others_either_when_they_want_none_of_it(self):
        shutil.copy(REPO / "templates/docs/direction.md", self.game / "docs/direction.md")
        self.assertIsNone(drafts.chosen(self.game))
        self.clicked()
        self.see("none")
        self.assertEqual(self.drafts(), [])
        self.assertNotIn("get others", self.one("build")["how"])

    def test_their_no_to_older_drawings_does_not_answer_it(self):
        self.draw("d", "e", "f")
        earlier = self.show("d", "e", "f")
        self.clicked()
        self.say(earlier, "none")
        self.assertIn("as real as it gets", self.one("drafts")["text"])

    def test_the_way_to_the_scene_speaks_of_nothing_that_the_game_has_already(self):
        """It is no new game: nobody is asked about its story, and no drawings take the place of a scene that cannot be drawn."""
        self.clicked()
        how = self.one("drafts")["how"]
        for words in ("story", "three pictures"):
            self.assertNotIn(words, how)
        how = self.see("scene")["how"]
        for words in ("story", "three pictures"):
            self.assertNotIn(words, how)
        self.assertIn('its text says what that means: "The rules of your game stay, and all that you see is built anew."', how)
        self.assertEqual((self.drafts(), styles.chosen(self.game)), ([], "real"))

    def test_they_are_asked_about_the_scene_once_with_real_first_and_their_yes_gives_the_game_three_dimensions(self):
        self.clicked()
        self.scene("real", "toy")
        its = self.one("drafts")
        self.assertIn("Ask you in which style", its["text"])
        self.assertIn("here as the first, for that is what they want", its["how"])
        self.assertIn("after their yes to the scene the tech-lead agent writes the ticket that gives the game its view in three dimensions", its["how"])
        qid = question.ask("demo", {"title": "Shall it look like this?", "about": ["demo look"], "then": "Write it down.", "fields": [
            {"id": "look", "label": "Like this?", "into": "docs/direction.md#Look", "words": "may", "suggest": "scene", "choices": [
                {"id": "scene", "label": "The hill", "picture": "docs/drafts/scene.cs", "styles": ["real", "toy"]}, {"id": "none", "label": "No"}]}]}, self.game)
        self.assertEqual(self.drafts(), [])
        self.say(qid, "none")
        self.assertEqual(self.drafts(), [], "their no is an answer")

    def test_a_scene_that_was_built_for_them_is_shown_also_without_a_click_on_the_page(self):
        """They have said it in words of their own, and the designer was sent."""
        self.scene("real", "toy")
        self.assertIn("Ask you in which style", self.one("drafts")["text"])
        (self.game / "Assets/Game").mkdir(parents=True, exist_ok=True)
        (self.game / "Assets/Game/HillView.cs").write_text("_space = new Space();", encoding="utf-8")
        self.assertNotIn("view in three dimensions", self.one("drafts")["how"], "it has one")

    def test_a_look_that_they_take_on_the_page_of_their_game_is_their_newer_word(self):
        """After the click on pixel art the studio still wanted to build a scene for the click before it."""
        self.draw("d", "e", "f")
        self.say(self.show("d", "e", "f"), "real")
        self.assertIn("as real as it gets", self.one("drafts")["text"])
        self.assertIn("as real as it gets", self.one("build")["how"])
        self.take()
        self.assertEqual(self.drafts(), [])
        self.assertNotIn("as real as it gets", self.one("build")["how"])

    def test_what_the_page_has_promised_them_is_built_also_when_they_take_another_look_meanwhile(self):
        wid = self.clicked()
        self.take()
        self.assertEqual(len(self.drafts()), 1, "the page still says that it is being built")
        wish.take(wid, "One scene of it is being built.")
        self.assertEqual(len(self.drafts()), 1)
        self.take("water")
        self.assertEqual(self.drafts(), [], "they have read that answer, and have chosen")


class TheWay(test_p_whats_next.PagesBase):
    """What whoever takes up "I want my game as pixel art" is told."""
    def said(self, text="I want my game as pixel art.", *kind, about="", project="demo"):
        wid = on_the_page(lambda: wish.make(project, text, *kind, about=about))
        return wish.tell(wish.everything()[wid])

    def way(self):
        return "\n".join(styles.way(self.game))

    def test_every_wish_about_a_game_that_is_there_names_it(self):
        self.assertRegex(self.said(), r"no request: python tools/styles\.py way \S*demo ")
        self.assertIn("styles.py way", self.said("It is dark.", "played"))
        self.assertNotIn("styles.py way", self.said("Another end.", "story"))
        idea = self.said("A frog.", "new-game", "Frog", about="style real", project="studio")
        self.assertNotIn("styles.py way", idea)
        self.assertIn("among the studio's own examples: real", idea)

    def test_the_click_on_the_flat_game_says_that_a_scene_comes_first(self):
        said = self.said("I want to see my game as real as it gets.", about="style real")
        self.assertIn("they want to see their game in this style: real", said)
        self.assertIn("whats_next.py has the scene that is built for them", said)
        self.assertNotIn("the studio's own examples", said)

    def test_a_game_without_styles_gets_them_first_and_is_asked_once(self):
        (self.game / older.LOOKS).unlink(missing_ok=True)
        self.assertIn("older.py ask --project-dir", self.way())
        for how, which, says in (("waits", "R-0003", "asks the person for their yes to that already, with R-0003"), ("comes", "T-0009", "T-0009 has their yes")):
            with self.subTest(how), mock.patch.object(older, "how_far", return_value=(how, which)):
                self.assertIn(says, self.way())
                self.assertNotIn("older.py ask", self.way())

    def test_a_question_that_holds_the_piece_with_the_styles_is_named(self):
        (self.game / older.LOOKS).unlink(missing_ok=True)
        with mock.patch.object(older, "how_far", return_value=("comes", "T-0009")):
            self.assertNotIn("as soon as they have answered", self.way())
            qid = question.ask("demo", {"title": "Well?", "about": ["demo T-0009"], "then": "do it", "fields": [
                {"id": "go", "label": "Well?", "choices": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]}]})
            self.assertIn("as soon as they have answered %s on the page" % qid, self.way())

    def test_a_flat_game_sees_itself_in_flat_styles_and_a_scene_for_the_others(self):
        test_a_worktree.write(self.game, {older.LOOKS: "class Style { }\n"})
        way = self.way()
        self.assertRegex(way, r"styles\.py again \S*demo --in pixel")
        self.assertNotIn("They have taken a look", way)
        self.assertIn("pixel", way)
        self.assertRegex(way, r"so [a-z, ]*\breal\b[a-z, ]* cannot be laid over it")
        self.assertIn("docs/drafts/scene.cs", way)
        test_a_worktree.write(self.game, {"Assets/Game/View.cs": "_space = new Space();"})
        self.assertNotIn("scene.cs", self.way())
        self.assertRegex(self.way(), r"there are: [a-z, ]*\breal\b")
        test_a_worktree.write(self.game, {styles.STYLE: "pixel\n"})
        self.assertTrue(self.way().startswith("They have taken a look for it: %s. " % styles.styles()["pixel"]["name"]))


class AmongTheOthers(test_p_page_run.PageCase):
    """"Where is the realistic option?" is asked first by somebody who has a game, and looks at it in other styles. No dress makes a flat game real: the studio's own example stands there."""
    PIXEL, COMIC = ({"id": name, "views": {n: "/%s%s" % (name, n) for n in "123"}} for name in ("pixel", "comic"))
    MARK, SAME = "An example of the studio\u2019s, not your game yet", "Its rules stay, and all that you see is built anew."
    WORDS = """const makes = el; el = (...of) => { const n = makes(...of); n.attrs = {}; n.setAttribute = (name, value) => { n.attrs[name] = value; }; return n; };
        const g = studio.games[0], node = otherStyles(g), at = (key) => find([node], "now/" + key), wait = () => new Promise((done) => setTimeout(done, 5)), words = () => said([node]);
        const seen = () => { const out = [], go = (n) => [n].flat(9).forEach((one) => { if (one && one.tag === "img" && !one.hidden) out.push(one.shows); if (one && one.kids) go(one.kids); }); go(node); return out; };
        const press = async (key) => { at(key).on.click({}); await wait(); };"""

    def view(self, real, *shown):
        view = self.studio()
        view["styles"].update(real={"name": "As real as it gets", "says": "True stone.", "views": ["/r1", "/r2", "/r3"]})
        view["games"][0].update(star=None, styles={"shown": list(shown), "making": False, "trouble": "", "real": real})
        return view

    def shown(self, code, real="ask"):
        return self.ask([self.view(real, self.PIXEL, self.COMIC)], self.WORDS + code)[0]

    def test_it_is_the_second_one_with_an_example_that_is_plainly_not_their_game(self):
        first, order, after, pictures = self.shown("""const first = words(), order = ["pixel", "real", "comic"].map((one) => at("style-" + one)).map((b) => [said([b]), b.attrs["aria-label"]]); await press("style-real");
            return [first, order, words(), seen()];""")
        self.assertNotIn(self.MARK, first, "their own game is what stands large")
        self.assertEqual([["An example" in one for one in both] for both in order], [[False, False], [True, True], [False, False]])
        self.assertLess(first.index("As real as it gets"), first.index(styles.styles()["comic"]["name"]))
        for one in (self.MARK, "True stone.", self.SAME, "Show me my game like this", "You decide when you see it.", "In the evening", "From close by"):
            self.assertIn(one, after)
        for one in ("Take this one", "Early on", "Near the end"):
            self.assertNotIn(one, after)
        self.assertTrue({"/r1", "/r2", "/r3"} <= set(pictures))

    def test_their_own_moments_come_back_with_their_own_names(self):
        whole, close, words, pictures = self.shown("""await press("view-3"); await press("style-real"); const whole = seen(); await press("view-3"); const close = seen(); await press("style-pixel"); return [whole, close, words(), seen()];""")
        self.assertEqual([[one.count("/r" + n) for n in "123"] for one in (whole, close)], [[3, 1, 1], [1, 1, 3]], "large, under its name, and among the three to look at")
        for one in ("Early on", "Later", "Near the end", "Take this one"):
            self.assertIn(one, words)
        for one in (self.MARK, "From close by", "Show me my game like this"):
            self.assertNotIn(one, words)
        self.assertEqual(pictures.count("/pixel3"), 3, "they are at the same moment of their game as before")

    def test_two_beside_each_other_are_two_of_their_own_game_unless_they_press_the_example(self):
        """Another place and other people beside one's own game say nothing about a style."""
        own, example = self.shown("""const large = () => seen().slice(0, 2); await press("two"); const own = large(); await press("two"); await press("style-real"); await press("two"); return [own, large()];""")
        self.assertEqual(own, ["/pixel1", "/comic1"])
        self.assertEqual(sorted(example), ["/comic1", "/r1"])

    def test_their_click_asks_for_it_once_and_takes_nothing(self):
        sent = self.shown("""await press("style-real"); find([node], "styles/like-this").on.click({}); await wait(); return sent;""")
        self.assertEqual([[route, {k: v for k, v in body.items() if k != "text"}] for route, body in sent], [["/api/wish", {"project": "demo", "kind": "wish", "title": "", "about": wish.REAL}]])
        words, button = self.shown("""await press("style-real"); return [words(), find([node], "styles/like-this")];""", real="asked")
        self.assertIn(self.SAME + " The studio builds one scene of your game like that and shows it to you. Nothing is decided before you see it.", words)
        self.assertIsNone(button)

    def test_when_the_page_has_heard_it_they_are_still_at_the_picture_that_they_pressed(self):
        words, same = self.shown("""await press("style-real"); g.styles = { ...g.styles, real: "asked" }; const next = otherStyles(g); return [said([next]), next === node];""")
        self.assertFalse(same)
        self.assertIn("The studio builds one scene of your game like that", words)

    def test_a_game_that_is_built_in_three_dimensions_has_no_example_among_its_own(self):
        self.assertNotIn("As real as it gets", self.shown("return words();", real=""))

    def test_it_is_found_also_while_the_row_of_styles_is_closed_and_never_stands_there_twice(self):
        """The line below the closed row goes as soon as the row is open, for it is among the others then. Without others it stays."""
        code = """const box = starBox(studio.games[0]), of = find([box], "styles/real"); return [/\\bas-real\\b/.test(box.kids.flat(9).find((one) => one && one.kids && find([one], "styles/real")).cls), said([box])];"""
        (goes, words), (stays, alone) = self.ask([self.view("ask", self.PIXEL, self.COMIC), self.view("ask")], code)
        self.assertEqual((goes, stays), (True, False))
        self.assertIn(".star-box details[open] ~ .as-real { display: none; }", self.page)
        for said in (words, alone):
            self.assertIn("See it as real as it gets", said)
            self.assertIn(self.SAME, said)


class WhatThePagesSay(unittest.TestCase):
    def page(self, name):
        return (REPO / ".claude" / name).read_text(encoding="utf-8")

    def test_the_words_about_a_liked_style_promise_a_scene_and_no_excuse(self):
        for name in styles.fits(True):
            said, alone = sketch.liked_in_words(name), styles.styles()[name]["for"] == "deep"
            self.assertEqual("docs/drafts/scene.cs" in said, alone, name)
            self.assertEqual("suggest the nearest" in said, not alone, name)

    def test_the_designer_builds_a_scene_for_it_and_leaves_it_out_of_none(self):
        page = self.page("agents/designer.md")
        self.assertNotIn("A flat game cannot look like a photograph", page)
        deep = [name for name, one in styles.styles().items() if one["for"] == "deep"]
        self.assertIn("made for three dimensions only (%s)" % ", ".join("`%s`" % name for name in sorted(deep, key=["real", *styles.styles()].index)), page)
        self.assertIn("`real` is one of them each time", page)

    def test_the_example_says_what_follows_on_it(self):
        page = self.page("skills/run-studio/examples.md")
        form = json.loads(next(b for b in re.findall(r"```json\n(.*?)```", page, re.S) if "docs/drafts/a.svg" in b))
        self.assertIn("On real", form["then"])
        self.assertIn("names stand above the large picture", page)


if __name__ == "__main__":
    unittest.main()
