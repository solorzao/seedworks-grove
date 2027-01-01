"""Tests for the realistic look, which is always to be found: beside three drawings, in every scene, and for whoever liked it when they sent their idea
(tools/question.py, styles.py, whats_next.py, sketch.py and the pages of the agents)."""
import contextlib
import io
import json
import os
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import test_a_worktree
import test_p_whats_next
import test_ss_hold
import test_ss_show
from studio_case import REPO
from studio_case import on_the_page

import drafts
import factory_common
import godot_run
import question
import sketch
import star
import styles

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
            starts.append((self.projects[-1], [Path(one["to"]).name for one in jobs]))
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


class WhatTheListSays(test_p_whats_next.PagesBase):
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
