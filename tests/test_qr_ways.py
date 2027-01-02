"""Tests for the way from "Show me other ways" to another story, and from a change in the story to the plan (tools/question.py, whats_next.py; C3, C19)."""
import contextlib
import io
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import a_run, on_the_page  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
from test_p_whats_next import PagesBase, ago  # noqa: E402
import factory_common as fc  # noqa: E402
import question  # noqa: E402
import story  # noqa: E402
import studio_events  # noqa: E402
import whats_next  # noqa: E402
import wish  # noqa: E402

LINE = """The Lamp

# The valley

## She sets out
The girl lights her lamp and goes.
Feels: quiet, 1
Piece: T-0001

## The storm
It blows, and everybody shuts the door.
Feels: tense, 3
Piece: T-0002

## The light comes on
The great moment. All the windows are warm.
Feels: glad, 5
"""
DARK = LINE.replace("It blows, and everybody shuts the door.", "The lamp goes out, and she has to ask for fire.")
BARN = LINE.replace("## The light comes on", "## Somebody in the barn\nA lamp burns there already.\nFeels: curious, 3\n\n## The light comes on")


class WaysBase(PagesBase):
    """A planned game that tells a story, with its line."""

    def setUp(self):
        with mock.patch.object(fc, "_now", return_value=ago(hours=2)):
            super().setUp()
        self.told()
        self.write("design.md", "Story", "The girl carries a lamp through the valley.")
        (self.game / "docs/drafts").mkdir(exist_ok=True)
        (self.game / "docs/spec.md").write_text("# Spec: Demo\n\n## 1. Rules\n- One walks.\n", encoding="utf-8")
        self.line = self.game / "docs/story.txt"
        self.line.write_text(LINE, encoding="utf-8")
        with mock.patch.object(fc, "_now", return_value=ago(hours=1)):
            self.slice()
        self.ticket("T-0001", "done", title="The way")
        self.ticket("T-0002", "ready", title="The storm")

    def draft(self, name, text):
        (self.game / "docs/drafts" / (name + ".txt")).write_text(text, encoding="utf-8")

    def ways(self, *names, **more):
        names = names or ("story-1a", "story-1b")
        choices = [{"id": n[-1], "label": "Way %s" % n[-1], "means": "More wind", "story": "docs/drafts/%s.txt" % n, "decides": ["take-story " + n],
                    "outcome": "Your story goes like this now."} for n in names]
        return dict({"title": "Which way shall it go?", "about": ["demo ways"], "then": "draw again after their words",
                     "fields": [{"id": "way", "label": "Which way?", "words": "may", "choices": choices + [
                         {"id": "none", "label": "Leave it as it is", "outcome": "Your story stays as it was."}]}]}, **more)

    def both(self):
        self.draft("story-1a", DARK)
        self.draft("story-1b", BARN)

    def ask_ways(self, *names, **more):
        return question.ask("demo", self.ways(*names, **more), self.game)

    def click(self, qid, choice="a", words=""):
        return on_the_page(lambda: question.answer(qid, {"way": {"choice": choice, "words": words}}))

    def refused(self, call, *args, **more):
        with self.assertRaises(question.Refused) as e:
            call(*args, **more)
        return str(e.exception)

    def changed(self, moment="The storm", when=None, **more):
        """The person changes their story on the page, as tools/story.py writes it down."""
        self.at(when or ago(minutes=3), "story.changed", actor="human", data=dict({"what": {"do": "say"}, "moment": moment, "before": "It blows.", "after": "It snows."}, **more))

    def at(self, when, kind, **more):
        with mock.patch.object(fc, "_now", return_value=when):
            self.emit(kind, **more)

    def item(self, ids):
        return next((i for i in self.items()["now"] if i["key"] == "story demo " + ids), None)


class TheQuestionTests(WaysBase):
    def test_a_click_on_a_way_makes_it_the_story_and_the_question_is_over(self):
        self.both()
        qid = self.ask_ways()
        self.click(qid, "a")
        now = self.line.read_text(encoding="utf-8")
        self.assertIn("she has to ask for fire", now)
        self.assertIn("Piece: T-0002", now)
        self.assertEqual([("human", "story-1a")], [(e["actor"], e["data"]["draft"]) for e in self.log() if e["type"] == "story.taken"])
        self.assertEqual(("closed", "Your story goes like this now."), tuple(question.everything()[qid][k] for k in ("state", "outcome")))

    def test_leaving_it_and_words_alone_change_nothing(self):
        self.both()
        for n, (choice, words, state) in enumerate((("none", "", "closed"), ("", "with an owl in it", "answered"))):
            qid = self.ask_ways(title="Which way? %d" % n)
            self.click(qid, choice, words)
            self.assertEqual((LINE, state), (self.line.read_text(encoding="utf-8"), question.everything()[qid]["state"]))

    def test_words_beside_a_way_leave_the_question_to_the_studio(self):
        self.both()
        qid = self.ask_ways()
        self.click(qid, "b", "but she is not alone")
        self.assertIn("Somebody in the barn", self.line.read_text(encoding="utf-8"))
        self.assertEqual("answered", question.everything()[qid]["state"])
        self.assertIn("done this already", question.tell(question.everything()[qid]))

    def test_what_can_not_be_read_or_changes_nothing_is_never_asked(self):
        self.draft("story-1a", DARK)
        self.assertIn("story-1b.txt is not there", self.refused(self.ask_ways))
        self.draft("story-1b", DARK.replace("## The storm", "### The storm"))
        self.assertRegex(self.refused(self.ask_ways), r"story-1b\.txt: line \d+: ")
        self.draft("story-1b", LINE.replace("Piece: T-0002", "Piece: T-0009\nTalk: Wind"))
        self.assertIn("it is the story that is there already", self.refused(self.ask_ways))
        self.draft("story-1b", DARK + "\n")
        self.assertIn("two of the ways are the same story", self.refused(self.ask_ways))
        self.draft("story-1b", "Nothing\n")
        self.assertIn("there is no moment in it", self.refused(self.ask_ways))

    def test_a_way_and_its_click_belong_together_and_one_choice_leaves_all_as_it_is(self):
        self.both()

        def spec(change):
            one = self.ways()
            change(one["fields"][0])
            return self.refused(question.ask, "demo", one, self.game)
        self.assertIn('"decides": ["take-story story-1a"]', spec(lambda f: f["choices"][0].update(decides=["take-story story-1b"])))
        self.assertIn('"decides": ["take-story story-1a"]', spec(lambda f: f["choices"][0].update(decides=["take-story story-1a", "done first-minute"])))
        self.assertIn("'take-story' needs the draft", spec(lambda f: [c.pop("story", None) for c in f["choices"]]))
        self.assertIn("leaves the story as it is", spec(lambda f: f["choices"].pop()))
        self.assertIn("only a choice with a draft takes one", spec(lambda f: f["choices"][2].update(decides=["take-story story-1a"])))
        self.assertIn("goes to no page", spec(lambda f: f.update(into=question.STORY)))
        self.assertIn("such as \"docs/drafts/story-1a.txt\"", spec(lambda f: f["choices"][0].update(story="docs/story.txt")))
        two = self.ways()
        two["fields"].append(dict(two["fields"][0], id="again"))
        self.assertIn("only one field can have ways", self.refused(question.ask, "demo", two, self.game))

    def test_an_answer_counts_for_the_ways_and_the_story_as_they_were(self):
        self.both()
        qid = self.ask_ways()
        self.line.write_text(LINE.replace("Piece: T-0002", "Piece: T-0002\nReached: stage = 3"), encoding="utf-8")
        self.assertEqual([], question.changed(question.everything()[qid]), "what the studio fills in makes no other story")
        for file, text in ((self.line, LINE.replace("It blows", "It snows")), (self.game / "docs/drafts/story-1b.txt", BARN.replace("already", "still"))):
            before = file.read_text(encoding="utf-8")
            file.write_text(text, encoding="utf-8")
            self.assertIn("has changed since you were asked", self.refused(self.click, qid, "a"))
            file.write_text(before, encoding="utf-8")
        self.changed(when=ago(seconds=-5))
        self.line.write_text(LINE.replace("It blows", "It snows"), encoding="utf-8")
        self.assertIn("has changed since you were asked", self.refused(self.click, qid, "a"), "their own change would be lost")

    def test_their_own_change_leaves_the_plan_on_its_card_and_one_by_anybody_else_does_not(self):
        qid = question.ask("demo", {"title": "Like this?", "about": ["demo plan"], "then": "x", "show": ["docs/story.txt"], "fields": [
            {"id": "plan", "label": "The plan", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]}]}, self.game)
        self.line.write_text(DARK, encoding="utf-8")
        self.assertEqual(["docs/story.txt"], question.changed(question.everything()[qid]))
        self.changed(when=ago(seconds=-5))
        self.assertEqual([], question.changed(question.everything()[qid]))

    def test_a_click_that_could_not_be_done_is_kept_and_done_later_or_given_way_to_what_they_did_since(self):
        self.both()
        qid = self.ask_ways()
        with mock.patch.object(story, "take", side_effect=question.Refused("the file is held")):
            self.click(qid, "a")
        self.assertEqual(LINE, self.line.read_text(encoding="utf-8"))
        self.assertIn("it is not done yet: take-story story-1a", question.tell(question.everything()[qid]))
        question.close(qid, "Your story goes like this now.")
        self.assertIn("ask for fire", self.line.read_text(encoding="utf-8"))

    def test_an_older_click_takes_nothing_from_a_story_that_they_have_changed_since(self):
        self.both()
        qid = self.ask_ways()
        with mock.patch.object(story, "take", side_effect=question.Refused("the file is held")):
            self.click(qid, "a")
        self.changed(when=ago(seconds=-5))
        self.line.write_text(LINE.replace("It blows", "It snows"), encoding="utf-8")
        question.close(qid, "You have changed it yourself since.")
        self.assertIn("It snows", self.line.read_text(encoding="utf-8"))


class NobodyElseTakesItTests(WaysBase):
    """What the story is, is the person's to say (C3, C19)."""

    def test_no_agent_answers_and_none_takes_a_way(self):
        self.both()
        qid = self.ask_ways()
        for role in ("designer", "tech-lead", "builder"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.assertIn("for the person alone", self.refused(question.answer, qid, {"way": {"choice": "a"}}))
                self.assertIn("for the person alone", fc.not_the_person("The way", qid, "demo", "story-1a"))
        with a_run():
            self.assertIn("for the person alone", self.refused(question.answer, qid, {"way": {"choice": "a"}}))
            self.assertIn("is open", fc.not_the_person("The way", qid, "demo", "story-1a"))
        self.assertEqual(LINE, self.line.read_text(encoding="utf-8"))

    def test_the_run_takes_no_other_way_than_the_one_they_clicked_whatever_they_wrote(self):
        self.both()
        qid = self.ask_ways()
        self.click(qid, "b", "a bit like the first one, though")
        with a_run():
            self.assertIn("they clicked something else", fc.not_the_person("The way", qid, "demo", "story-1a"))
            self.assertIsNone(fc.not_the_person("The way", qid, "demo", "story-1b"))


class NobodyMakesItUpTests(unittest.TestCase):
    def test_a_change_of_theirs_cannot_be_written_down_as_a_mere_event(self):
        """The tech-lead goes by it, and asks for no second yes. The same holds for the version of a model that they took."""
        for kind, tool in (("story.changed", "story"), ("story.taken", "story"), ("story.drawn", "story"), ("model.taken", "versions")):
            with mock.patch.object(studio_events, "emit") as emit, contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(studio_events._cli(["emit", "--type", kind, "--actor", "human", "--project", "demo", "--summary", "x"]), 2)
            emit.assert_not_called()
            self.assertIn("Only tools/%s.py writes %s" % (tool, kind), said.getvalue())


class TheWishTests(WaysBase):
    def wished(self, text="I miss a real fright", about="story the-storm"):
        return on_the_page(lambda: wish.make("demo", text, "story", about=about))

    def test_the_designer_draws_ways_and_then_the_person_sees_them(self):
        wid = self.wished()
        got = self.item(wid)
        self.assertEqual('Draw two or three ways in which your story could go at "The storm"', got["text"])
        for piece in ("designer agent, in the background", "wish.py show " + wid, '"Another way for the story"', "docs/drafts/story-1a.txt and docs/drafts/story-1b.txt", "docs/drafts/story-1c.txt"):
            self.assertIn(piece, got["how"])
        self.assertFalse([i for i in self.items()["now"] if i["kind"] == "wish"], "it is named once")
        self.both()
        got = self.item(wid)
        self.assertEqual("Show you two ways in which your story could go", got["text"])
        field = json.loads(re.search(r"with this field: (\{.*\})\. Then", got["how"])[1])
        field["suggest"] = "a"
        about = json.loads(re.search(r'"about": (\[[^]]*\])', got["how"])[1])
        qid = question.ask("demo", {"title": "Which way?", "fields": [field], "about": about, "then": "x"}, self.game)
        self.assertIsNone(self.item(wid), "the person has it")
        wish.take(wid, "Two ways stand on the page.")
        self.click(qid, "a")
        self.assertEqual("closed", question.everything()[qid]["state"])
        self.assertIsNone(self.item(wid))

    def test_nobody_is_sent_while_the_designer_is_at_work_or_they_are_in_the_middle_of_a_change(self):
        wid = self.wished(about="")
        self.assertEqual("Draw two or three ways in which your story could go", self.item(wid)["text"])
        self.changed(when=ago(seconds=10))
        self.assertIsNone(self.item(wid))
        with mock.patch.object(whats_next, "STILL", 0):
            self.assertIsNotNone(self.item(wid))
            view = self.view()
            view["working"] = [{"project": "demo", "role": "designer", "ticket": "", "quiet": False, "since": ago(minutes=1)}]
            self.assertNotIn("story demo " + wid, [i["key"] for i in whats_next.items(view)["now"]])

    def test_what_they_have_seen_is_never_drawn_over(self):
        self.both()
        self.click(self.ask_ways(), "none")
        self.assertIn("docs/drafts/story-2a.txt", self.item(self.wished())["how"])

    def test_ways_out_of_an_older_story_are_drawn_anew_before_they_are_asked_about_again(self):
        self.both()
        qid = self.ask_ways()
        self.line.write_text(LINE.replace("It blows", "It snows"), encoding="utf-8")
        got = next(i for i in self.items()["now"] if i["key"] == "answered demo " + qid)
        self.assertIn("docs/drafts/story-2a.txt", got["how"])
        self.draft("story-2a", DARK)
        self.draft("story-2b", BARN)
        got = next(i for i in self.items()["now"] if i["key"] == "answered demo " + qid)
        self.assertIn("New ones are there: story-2a and story-2b", got["how"])

    def test_a_wish_for_a_story_without_a_line_is_a_wish_like_any_other(self):
        self.line.unlink()
        wid = self.wished()
        self.assertIn("wish demo " + wid, self.now())
        self.assertIn("another way for the story", wish.tell(wish.everything()[wid]))
        self.assertIn("about the story the-storm", wish.tell(wish.everything()[wid]))


class TheChangeTests(WaysBase):
    def follow(self, got):
        """What the conversation does when the tech lead has ended: the line that the item names."""
        ts = re.search(r"--set until=(\S+)", got["how"])[1]
        self.emit("note", actor="tech-lead", summary=whats_next.FOLLOWED, data={"until": ts})

    def test_several_changes_are_one_item_and_it_is_over_when_it_was_followed(self):
        self.changed("She sets out", ago(minutes=4))
        self.changed("The storm", ago(minutes=3))
        got = self.item("changed")
        self.assertEqual("See what your change in the story means for your game", got["text"])
        for piece in ("tech-lead agent, in the background", '"A change in the story"', 'She sets out: before "It blows.", now "It snows."', "sign-off"):
            self.assertIn(piece, got["how"])
        self.follow(got)
        self.assertIsNone(self.item("changed"))

    def test_it_waits_until_they_have_been_still_for_a_minute(self):
        self.changed(when=ago(minutes=5))
        self.changed("She sets out", when=ago(seconds=20))
        self.assertIsNone(self.item("changed"))
        self.assertNotIn("next demo next", self.now())
        with mock.patch.object(whats_next, "STILL", 10):
            self.assertIsNotNone(self.item("changed"))

    def test_what_they_change_while_it_is_followed_up_is_the_next_item(self):
        self.changed(when=ago(minutes=5))
        got = self.item("changed")
        self.changed("She sets out", when=ago(minutes=2))
        self.follow(got)
        got = self.item("changed")
        self.assertIn("She sets out", got["how"])
        self.assertNotIn("The storm: before", got["how"])

    def test_no_piece_that_builds_a_changed_moment_begins_before_that(self):
        self.ticket("T-0003", "ready", title="The bridge")
        self.assertEqual(["T-0002", "T-0003"], self.one("build")["ids"])
        self.changed("The storm")
        self.assertEqual(["T-0003"], self.one("build")["ids"])
        self.changed("A moment that is out")
        self.assertEqual(["T-0003"], self.one("build")["ids"])
        self.follow(self.item("changed"))
        self.assertEqual(["T-0002", "T-0003"], self.one("build")["ids"])

    def test_a_way_that_they_took_is_such_a_change_and_an_agents_line_is_none(self):
        self.at(ago(minutes=3), "story.drawn", actor="tech-lead", data={})
        self.at(ago(minutes=3), "story.changed", actor="tech-lead", data={"moment": "The storm"})
        self.assertIsNone(self.item("changed"))
        self.both()
        self.click(self.ask_ways(), "a")
        with mock.patch.object(whats_next, "STILL", 0):
            self.assertIn("they took story-1a, in which this is different: the-storm (changed)", self.item("changed")["how"])

    def test_what_they_change_one_after_the_other_is_saved_together(self):
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        self.changed(when=ago(seconds=5))
        self.assertNotIn("save", [i["key"] for i in whats_next.items(view)["now"]])
        with mock.patch.object(whats_next, "STILL", 0):
            self.assertIn("save", [i["key"] for i in whats_next.items(view)["now"]])


class TheFirstLineTests(WaysBase):
    def test_a_game_with_a_story_gets_its_line_once(self):
        self.line.unlink()
        got = self.item("line")
        self.assertEqual("Write down your story as a line, so that you can see how it goes on", got["text"])
        self.assertIn('"The story as a line"', got["how"])
        self.emit("note", actor="tech-lead", summary=whats_next.NO_LINE)
        self.assertIsNone(self.item("line"))

    def test_a_game_that_tells_none_never_hears_of_it_and_neither_does_one_without_a_plan(self):
        self.line.unlink()
        page = self.game / "docs/design.md"
        page.write_text(page.read_text(encoding="utf-8").replace("The girl carries a lamp through the valley.", ""), encoding="utf-8")
        self.assertIsNone(self.item("line"))
        self.write("design.md", "Story", "She goes.")
        self.assertIsNotNone(self.item("line"))
        (self.game / "docs/spec.md").unlink()
        (self.game / "docs/spec.md").write_bytes((self.root / "templates/docs/spec.md").read_bytes())
        self.assertIsNone(self.item("line"))


class ThePlanOnThePageTests(PageCase):
    def drawn(self, text):
        (self.game / "docs").mkdir(exist_ok=True)
        if text:
            (self.game / "docs/story.txt").write_text(text, encoding="utf-8")
        return self.ask([self.studio()], 'const node = planStory("demo"); return node && !!find([node], "larger/plan/demo");')[0]

    def test_before_the_yes_to_the_plan_the_story_is_a_line_and_not_the_text_of_its_file(self):
        self.assertIs(self.drawn(LINE), True)
        self.assertRegex(self.page, r'one\.name === "docs/story\.txt" && planStory\([\w.]+\) \|\| textFold\(one\)')

    def test_a_story_that_cannot_be_drawn_stands_there_as_text(self):
        self.assertIsNone(self.drawn(""))


class TheWordsTests(unittest.TestCase):
    def test_each_task_that_the_list_names_stands_in_the_page_of_its_agent(self):
        for agent, tasks in (("designer", ("Another way for the story",)), ("tech-lead", ("The story as a line", "A change in the story"))):
            page = (REPO / ".claude/agents" / (agent + ".md")).read_text(encoding="utf-8")
            for task in tasks:
                self.assertTrue("\n## %s\n" % task in page, task)
        self.assertTrue("\n## Another way for your story\n" in (REPO / ".claude/skills/run-studio/examples.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
