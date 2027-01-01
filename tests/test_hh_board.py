"""Tests for the further places of a game: drawn before they are built, shown in a row, and built like their pictures (tools/drafts.py, question.py, whats_next.py)."""
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_p_whats_next import PagesBase  # noqa: E402
import drafts  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import whats_next  # noqa: E402

NAMES = ["The village", "The forest", "The mill", "The lake"]
SAYS = {2: "An owl keeps one eye shut.", 3: "The mice hold the door.", 4: "Nothing but ice and stars."}
DRAWN = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" width="960" height="540"><title>%s</title><desc>%s</desc>'
         '<rect width="960" height="540" fill="#%06d"/></svg>')
YES = [{"id": "yes", "label": "Yes, this is my game"}, {"id": "again", "label": "Draw them all again"}]


class PlacesBase(PagesBase):
    """The look is chosen, and the first place is being built."""

    def setUp(self):
        super().setUp()
        self.told()
        self.draw("a", "b", "c")
        self.write("direction.md", "Look", "Night\n\nThe picture: docs/drafts/a.svg")
        self.mark("concept")
        self.gate("concept", "approve")
        self.spec(*NAMES)
        self.ticket("T-0001", "building")

    def spec(self, *names):
        (self.game / "docs/spec.md").write_text("# Spec: Demo\n\n## 1. Rules\n- One walks.\n\n### 1.1 The places\n%s\n\n## 2. The look\n- As in the picture\n" % "\n".join(
            "- **%s**: later" % name for name in names), encoding="utf-8")

    def places(self, *numbers, letter="", says=None):
        for n in numbers:
            (self.game / drafts.FOLDER / ("place-%d%s.svg" % (n, letter))).write_text(DRAWN % (NAMES[n - 1], says or SAYS[n], n), encoding="utf-8")

    def form(self, *numbers, letter="", first=True):
        fields = [{"id": "place-1", "label": "The village", "help": "Here it begins.", "picture": "game"}] if first else []
        fields += [{"id": "place-%d" % n, "picture": "docs/drafts/place-%d%s.svg" % (n, letter)} for n in numbers]
        return {"title": "Is this your whole game? %s" % letter, "about": ["demo places"], "then": "write it down",
                "fields": fields + [{"id": "places", "label": "Like this?", "into": question.PLACES, "choices": [dict(c) for c in YES], "suggest": "yes"}]}

    def ask(self, *numbers, **more):
        return question.ask("demo", self.form(*numbers, **more), self.game)

    def say(self, qid, choice="yes", **words):
        question.answer(qid, dict({"places": {"choice": choice}}, **{"place-" + n[1:]: {"words": said} for n, said in words.items()}))
        question.write(qid)
        question.close(qid, "done")

    def story(self, choice="b"):
        qid = question.ask("demo", {"title": "How shall it go?", "about": ["demo story"], "then": "x", "fields": [{"id": "story", "label": "Which?", "into": question.STORY, "words": "may", "choices": [
            {"id": i, "label": i, "text": "It snows."} for i in "ab"]}]}, self.game)
        question.answer(qid, {"story": {"choice": choice}})
        question.write(qid)
        question.close(qid, "done")

    def stands(self):
        return records.section_text((self.game / "docs/design.md").read_text(encoding="utf-8"), "Places")

    def item(self):
        return next((i for i in self.items()["now"] if i["key"] == "drafts demo places"), None)

    def refused(self, spec):
        with self.assertRaises(question.Refused) as e:
            question.ask("demo", spec, self.game)
        return str(e.exception)


class WhenTheyAreDrawnTests(PlacesBase):
    def test_while_the_first_place_is_built_one_agent_draws_all_the_others(self):
        got = self.item()
        self.assertEqual("Draw the forest, the mill and the lake, so that you see your whole game before it is built", got["text"])
        for piece in ("designer agent, in the background", '"The further places of the game"', "The forest (docs/drafts/place-2.svg)", "The lake (docs/drafts/place-4.svg)", "one agent"):
            self.assertIn(piece, got["how"])
        self.assertIn("## The further places of the game\n", (REPO / ".claude/agents/designer.md").read_text(encoding="utf-8"))

    def test_a_game_with_one_place_or_none_never_hears_of_it(self):
        self.spec("The pond")
        self.assertIsNone(self.item())
        (self.game / "docs/spec.md").write_text("# Spec: Demo\n\n## 1. Rules\n- It hops between places.\n", encoding="utf-8")
        self.assertIsNone(self.item())

    def test_not_before_the_look_and_the_story_are_chosen_and_the_building_has_begun(self):
        story = question.ask("demo", {"title": "How shall it go?", "about": ["demo story"], "then": "x", "fields": [
            {"id": "story", "label": "Which?", "into": question.STORY, "choices": [{"id": i, "label": i, "text": "It snows."} for i in "ab"]}]}, self.game)
        self.assertIsNone(self.item(), "what is drawn goes by the story")
        question.close(story, "not needed", take_back=True)
        self.assertIsNotNone(self.item())
        self.ticket("T-0001", "ready")
        self.assertIsNone(self.item())
        self.ticket("T-0001", "building")
        page = self.game / "docs/direction.md"
        page.write_text(page.read_text(encoding="utf-8").replace("The picture: docs/drafts/a.svg", ""), encoding="utf-8")
        self.assertIsNone(self.item())

    def test_the_picture_of_a_place_is_no_picture_of_the_look(self):
        before = drafts.newest(self.game)
        self.places(2, 3)
        self.assertEqual(before, drafts.newest(self.game))
        self.assertEqual({2: "place-2", 3: "place-3"}, drafts.drawn_places(self.game))

    def test_what_was_cut_off_is_finished_and_then_they_are_shown(self):
        self.places(2, 3)
        self.assertIn("Draw the lake,", self.item()["text"])
        self.places(4)
        got = self.item()
        self.assertEqual("Show you the forest, the mill and the lake before they are built", got["text"])
        fields = json.loads(got["how"][got["how"].index("[{"):].splitlines()[0])
        self.assertEqual(["game"] + ["docs/drafts/place-%d.svg" % n for n in (2, 3, 4)], [f["picture"] for f in fields])


class OnTheCardTests(PlacesBase):
    def setUp(self):
        super().setUp()
        self.places(2, 3, 4)

    def test_the_card_takes_name_and_sentences_out_of_the_pictures(self):
        qid = self.ask(2, 3, 4)
        q = question.everything()[qid]
        self.assertEqual([("The village", "Here it begins.")] + [(NAMES[n - 1], SAYS[n]) for n in (2, 3, 4)], [(f["label"], f["help"]) for f in q["fields"][:-1]])
        self.assertEqual(["docs/drafts/place-%d.svg" % n for n in (2, 3, 4)], question.pictures(q))
        self.assertIn('With "Yes, this is my game"', q["fields"][-1]["help"])
        self.assertIsNone(self.item(), "it waits on the page and holds nothing")

    def test_one_click_puts_all_of_them_onto_their_page_in_the_words_of_the_card(self):
        self.say(self.ask(2, 3, 4))
        self.assertEqual("\n\n".join("%s\n\n%s\n\nThe picture: docs/drafts/place-%d.svg" % (NAMES[n - 1], SAYS[n], n) for n in (2, 3, 4)), self.stands().strip())
        self.assertEqual({n: "place-%d" % n for n in (2, 3, 4)}, drafts.placed(self.game))
        self.assertIsNone(self.item())

    def test_what_they_write_to_one_goes_back_for_that_one_alone(self):
        qid = self.ask(2, 3, 4)
        self.say(qid, _3="The mill has to be nearer")
        self.assertEqual([2, 4], sorted(drafts.placed(self.game)))
        got = self.item()
        self.assertEqual("Draw the mill again, by what you have said", got["text"])
        self.assertIn("The mill (docs/drafts/place-3b.svg)", got["how"])
        self.assertIn("question.py show " + qid, got["how"])
        self.assertIn("The mill has to be nearer", question.tell(question.everything()[qid]))
        self.places(3, letter="b", says="The sails fill the sky.")
        self.assertIn("Show you the mill before it is built", self.item()["text"])
        self.assertNotIn("The village", self.item()["how"])
        self.say(self.ask(3, letter="b", first=False))
        self.assertEqual({2: "place-2", 3: "place-3b", 4: "place-4"}, drafts.placed(self.game))
        self.assertLess(self.stands().index("An owl"), self.stands().index("The sails fill the sky."))
        self.assertLess(self.stands().index("The sails fill the sky."), self.stands().index("Nothing but ice"))

    def test_none_of_them_writes_nothing_and_all_are_drawn_again(self):
        self.say(self.ask(2, 3, 4), "again", _2="Brighter")
        self.assertEqual({}, drafts.placed(self.game))
        self.assertIn("Draw the forest, the mill and the lake again", self.item()["text"])
        self.assertIn("place-2b.svg", self.item()["how"])

    def test_what_they_have_written_there_themselves_stays(self):
        self.say(self.ask(2))
        page = self.game / "docs/design.md"
        page.write_text(page.read_text(encoding="utf-8").rstrip() + "\n\nIt never rains.\n", encoding="utf-8")
        self.say(self.ask(3, first=False, letter=""))
        self.assertEqual([2, 3], sorted(drafts.placed(self.game)))
        self.assertTrue(self.stands().strip().endswith("It never rains."))

    def test_a_picture_that_was_changed_afterwards_takes_no_yes(self):
        qid = self.ask(2, 3, 4)
        self.places(3, says="Something else.")
        with self.assertRaises(question.Refused):
            question.answer(qid, {"places": {"choice": "yes"}})

    def test_a_form_that_would_hold_something_up_or_say_nothing_is_refused(self):
        form = self.form(2, 3, 4)
        form["fields"][1]["must"] = True
        self.assertIn("never in the way", self.refused(form))
        self.assertIn("belong together", self.refused(dict(form, fields=self.form(2)["fields"][:-1])))
        self.assertIn("belong together", self.refused(dict(form, fields=self.form()["fields"][-1:])))
        self.assertIn("it is not there", self.refused(self.form(2, letter="c")))
        self.places(2, says="x" * 600)
        self.assertIn("at most 500 characters", self.refused(self.form(2)))

    def test_the_example_for_the_conversation_can_be_asked(self):
        text = (REPO / ".claude/skills/run-studio/examples.md").read_text(encoding="utf-8").split("## Is this your whole game?")[1]
        spec = json.loads(text.split("```json\n")[1].split("```")[0])
        qid = question.ask("demo", spec, self.game)
        self.assertIn(qid, question.everything())


class ChosenAnewTests(PlacesBase):
    """The person chooses another story, or another look, when the places are drawn already."""

    def setUp(self):
        super().setUp()
        self.story("a")
        self.places(2, 3, 4)

    def test_a_card_that_waits_with_the_older_story_is_taken_back_and_they_are_drawn_anew(self):
        qid = self.ask(2, 3, 4)
        self.assertIsNone(self.item(), "it was asked after the story was chosen")
        self.story()
        got = self.item()
        self.assertEqual("Draw the forest, the mill and the lake anew, by what you have chosen since", got["text"])
        self.assertIn("close %s --take-back" % qid, got["how"])
        self.assertIn("The mill (docs/drafts/place-3b.svg)", got["how"])
        question.close(qid, "another story", take_back=True)
        self.places(2, 3, 4, letter="b")
        self.assertIn("Show you", self.item()["text"])
        self.say(self.ask(2, 3, 4, letter="b"))
        self.assertIsNone(self.item())

    def test_what_they_said_yes_to_is_drawn_anew_and_not_built_by_the_older_story(self):
        self.say(self.ask(2, 3, 4))
        self.assertIsNone(self.item())
        self.ticket("T-0002", "ready", part="more-to-play")
        file = self.game / "tickets/T-0002.md"
        file.write_text(file.read_text(encoding="utf-8") + "- [ ] It looks like docs/drafts/place-2.svg\n", encoding="utf-8")
        self.story()
        self.assertEqual("Draw the mill and the lake anew, by what you have chosen since", self.item()["text"], "the forest is being built")

    def test_another_look_is_chosen_first_and_then_they_are_drawn_in_it(self):
        self.say(self.ask(2, 3, 4))
        self.draw("d", "e", "f")
        look = self.show("d", "e", "f")
        self.assertIsNone(self.item(), "nobody knows yet which look it will be")
        PagesBase.say(self, look, "e")
        self.assertIn("anew", self.item()["text"])

    def test_many_places_are_shown_in_cards_that_can_be_asked(self):
        names = ["Level %d" % n for n in range(1, 16)]
        self.spec(*names)
        for n in range(2, 16):
            (self.game / drafts.FOLDER / ("place-%d.svg" % n)).write_text(DRAWN % (names[n - 1], "A door.", n), encoding="utf-8")
        for first, last in ((2, 11), (12, 15)):
            how = self.item()["how"]
            fields = json.loads(how[how.index("[{"):].splitlines()[0])
            self.assertEqual(["place-%d" % n for n in range(first, last + 1)], [f["id"] for f in fields if f["picture"] != "game"])
            self.say(question.ask("demo", dict(self.form(2), title="Level %d and on?" % first, fields=fields + self.form(2)["fields"][-1:]), self.game))
        self.assertIsNone(self.item())


class WhatIsBuiltOfThemTests(PlacesBase):
    def setUp(self):
        super().setUp()
        self.places(2, 3, 4)
        self.say(self.ask(2, 3, 4))
        self.plan_yes()

    def plan_yes(self):
        qid = question.ask("demo", {"title": "The plan?", "fields": [{"id": "plan", "label": "Well?", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]}],
                                    "about": ["demo plan"], "then": "build"})
        question.answer(qid, {"plan": {"choice": "yes"}})
        question.close(qid, "done")

    def cut(self):
        return next((i for i in self.items()["now"] if i["key"] == "sort demo places"), None)

    def test_no_ticket_before_the_decision_that_opens_the_next_stage(self):
        self.ticket("T-0001", "done")
        self.assertIsNone(self.cut())
        self.mark("slice")
        self.gate("slice", "approve")
        got = self.cut()
        self.assertEqual("Cut the work on the forest, the mill and the lake into pieces", got["text"])
        for piece in ("tech-lead agent", "The forest docs/drafts/place-2.svg", "--part more-to-play", "Two or three"):
            self.assertIn(piece, got["how"].replace("the forest", "The forest"))

    def test_a_place_of_an_older_story_is_not_cut(self):
        self.ticket("T-0001", "done")
        self.mark("slice")
        self.gate("slice", "approve")
        self.assertIsNotNone(self.cut())
        self.story()
        self.assertIsNone(self.cut())
        self.assertIn("anew", self.item()["text"])

    def test_a_place_that_a_ticket_names_is_cut_and_the_others_are_not(self):
        self.ticket("T-0001", "done")
        self.mark("slice")
        self.gate("slice", "approve")
        self.ticket("T-0002", "backlog", part="more-to-play")
        file = self.game / "tickets/T-0002.md"
        file.write_text(file.read_text(encoding="utf-8") + "- [ ] It looks like docs/drafts/place-2.svg\n", encoding="utf-8")
        self.assertEqual("Cut the work on the mill and the lake into pieces", self.cut()["text"])


class OnThePageTests(unittest.TestCase):
    def test_the_page_shows_them_in_a_row_and_the_game_itself_first(self):
        page = (REPO / "dashboard/static/index.html").read_text(encoding="utf-8")
        for piece in ('f.picture === "game" ? lookOnCard(slug, "place")', "function showPlaces(places, at)", "Should anything be different here?"):
            self.assertIn(piece, page)


if __name__ == "__main__":
    unittest.main()
