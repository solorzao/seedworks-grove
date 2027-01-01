"""Tests for a game that tells a story: the person chooses how it goes, and reads what is said in it (tools/question.py, whats_next.py, studio_view.py)."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import a_run, on_the_page  # noqa: E402
from test_p_questions import TalkBase, field  # noqa: E402
from test_p_whats_next import PagesBase  # noqa: E402
import godot_run  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import sketch  # noqa: E402
import studio_view  # noqa: E402

LENT = "An old badger says that the wind did it. He looks at his paws.\n\nIt was not the wind."
LATE = "Everybody in the valley waited for somebody else."
TOLD = [{"id": "a", "label": "The light that was lent", "means": "Quiet, and a little sad", "text": LENT},
        {"id": "b", "label": "Nobody went first", "means": "Warm", "text": LATE}]


def stories(**changes):
    return dict({"id": "story", "label": "How shall the story go?", "words": "may", "into": question.STORY, "suggest": "a", "choices": [dict(c) for c in TOLD]}, **changes)


class StoryOnThePageTests(TalkBase):
    def stands(self):
        return question._as_said(records.section_text((self.game / "docs/design.md").read_text(encoding="utf-8"), "Story")).strip()

    def click(self, choice, words=None, title="How shall the story go?"):
        qid = self.ask(stories(), title=title, about=["demo story"])
        question.answer(qid, {"story": dict({"choice": choice}, **({} if words is None else {"words": words}))})
        question.write(qid)
        question.close(qid, "It goes like that.")

    def test_a_click_puts_the_whole_story_with_its_name_and_their_words_onto_their_page(self):
        self.click("a", "With the end of the second.")
        self.assertEqual("The light that was lent\n\n%s\n\nWith the end of the second." % LENT, self.stands())

    def test_another_click_takes_its_place_and_keeps_what_they_added(self):
        self.click("a", "And it snows.")
        self.click("b", title="Once more")
        self.assertEqual("Nobody went first\n\n%s\n\nAnd it snows." % LATE, self.stands())

    def test_their_own_words_alone_are_the_story(self):
        self.click("", "The fox put it out herself.")
        self.assertEqual("The fox put it out herself.", self.stands())

    def test_an_older_page_gets_the_heading_with_the_answer_and_not_before(self):
        page = self.game / "docs/design.md"
        for end in ("\n", "\r\n"):
            old = ("# Design: Demo%s%s## Mechanics%sOne hops.%s" % ((end,) * 4)).encode()
            page.write_bytes(old)
            self.assertNotIn("heading", self.cli(question, "list")[1])
            qid = self.ask(stories(), title="In an older game " + repr(end))
            self.assertEqual(("", old), (self.field_of(qid)["now"], page.read_bytes()))
            question.answer(qid, {"story": {"choice": "b"}})
            question.write(qid)
            self.assertEqual(old + end.join(["", "## Story", "Nobody went first", "", LATE, ""]).encode(), page.read_bytes())
            self.assertEqual([(page, False)], question.write(qid))
            question.close(qid, "It stands there.")

    def test_an_answer_about_something_else_gives_an_older_page_no_such_heading(self):
        (self.game / "docs/design.md").write_text("# Design: Demo\n\n## Mechanics\n", encoding="utf-8")
        question.write(self.told(("rules", "docs/design.md#Mechanics", "One hops.")))
        self.assertNotIn("Story", (self.game / "docs/design.md").read_text(encoding="utf-8"))

    def test_only_a_story_may_have_a_text_that_the_studio_wrote(self):
        for into in ("docs/concept.md#Hook", "docs/design.md#Mechanics", ""):
            self.assertIn("only ever taken from the wish", self.refused(self.ask, stories(into=into)))

    def test_every_new_game_has_the_heading_and_it_counts_as_empty(self):
        self.assertEqual("", self.field_of(self.ask(field("story", question.STORY, must=False)))["now"])


class StoryInTheListTests(PagesBase):
    def ask(self):
        return question.ask("demo", {"title": "How shall the story go?", "about": ["demo story"], "then": "write it down", "fields": [stories()]}, self.game)

    def test_the_stories_are_told_beside_the_pictures_and_only_once(self):
        self.told()
        how = self.one("drafts")["how"]
        for piece in ("Three ways the story could go", '"about": ["demo story"]', question.STORY, "Nothing but the plan waits"):
            self.assertIn(piece, how)
        self.assertIn("## Three ways the story could go\n", (REPO / ".claude/agents/designer.md").read_text(encoding="utf-8"))
        qid = self.ask()
        self.assertNotIn("Three ways", self.one("drafts")["how"])
        question.answer(qid, {"story": {"choice": "a"}})
        question.write(qid)
        question.close(qid, "done")
        self.assertNotIn("Three ways", self.one("drafts")["how"])

    def test_a_run_that_ended_before_the_story_was_asked_hears_of_it_with_the_pictures(self):
        self.told()
        self.draw("a", "b", "c")
        self.assertIn("Three ways the story could go", self.one("drafts")["how"])
        self.ask()
        self.assertNotIn("Three ways", self.one("drafts")["how"])

    def test_the_plan_waits_for_the_story_and_the_sketch_does_not(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        qid = self.ask()
        self.assertEqual(["drafts demo look", "sketch demo sketch"], self.now())
        self.ticket("T-0001", "done", title="A first sketch to play", kind="sketch")
        self.assertNotIn("plan demo plan", self.now())
        question.answer(qid, {"story": {"choice": "a"}})
        self.assertNotIn("plan demo plan", self.now(), "their words are not on their page yet")
        question.write(qid)
        question.close(qid, "done")
        self.assertIn("plan demo plan", self.now())

    def test_a_studio_that_does_not_wait_for_a_yes_plans_with_the_suggested_story_when_nobody_chooses(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.ticket("T-0001", "done", title="A first sketch to play", kind="sketch")
        qid = self.ask()
        with a_run(), mock.patch.object(sketch, "WAITED", 0):
            self.assertNotIn("plan demo plan", self.now(), "a studio that asks first waits")
            on_the_page(lambda: running.set_plans(True))
            how = self.one("plan")["how"]
            for piece in ("the one that %s suggests" % qid, "this is assumed", "Nothing of it goes onto their page"):
                self.assertIn(piece, how)
        with a_run():
            self.assertNotIn("plan demo plan", self.now(), "they may be reading it")
        question.answer(qid, {"story": {"choice": "b"}})
        with a_run(), mock.patch.object(sketch, "WAITED", 0):
            self.assertNotIn("plan demo plan", self.now(), "they have chosen, and it is not on their page yet")
            question.write(qid)
            question.close(qid, "done")
            self.assertNotIn("assumed", self.one("plan")["how"])


class WhatIsSaidTests(PagesBase):
    SAID = "# The Lantern Fox\n\n## The badger waits\nBadger: Oh. A light.\n"

    def talk(self):
        return studio_view.build()["games"][0]["talk"]

    def test_the_page_gets_what_is_said_in_the_game(self):
        self.assertEqual("", self.talk())
        (self.game / "Assets").mkdir(exist_ok=True)
        (self.game / godot_run.TALK).write_text(self.SAID, encoding="utf-8")
        self.assertEqual(self.SAID, self.talk())
        (self.game / godot_run.TALK).write_bytes(b"\xff\xfe\x00")
        self.assertIsInstance(self.talk(), str)

    def test_the_page_shows_it_word_for_word_takes_changes_as_a_wish_and_cuts_no_story_short(self):
        page = (REPO / "dashboard/static/index.html").read_text(encoding="utf-8")
        fold = page[page.index("function talkFold(g)"):].split("\n}\n")[0]
        for piece in ("if (!g.talk) return null;", "# What is said in your game", "wishPanel(", '"Change a line"'):
            self.assertIn(piece, fold)
        self.assertIn("sketchBox(g, d.above), talkFold(g), ", page)
        self.assertIn(' + "/" + c.id) : el("p", "", c.text)) : b', page)  # only a wish of their own may be folded

    def test_the_rules_find_the_text_wherever_they_are_built(self):
        for file in ("templates/godot-game/Game.csproj", "templates/godot-game/SimTests/SimTests.csproj", "tools/sketch_runner/Runner.csproj"):
            line = re.findall(r"<EmbeddedResource [^\n]*Talk\.txt[^\n]*", (REPO / file).read_text(encoding="utf-8"))
            self.assertEqual(1, len(line), file)
            self.assertIn('LogicalName="Text/Talk" Condition="Exists(', line[0])

    def test_a_story_that_nobody_can_lose_is_no_fault_of_a_sketch(self):
        rounds = {0: [(900, True, 10)] * 3, 1: [(700, True, 20)] * 3, 2: [(600, True, 30)] * 3}
        self.assertIn("Nobody ever loses", " ".join(sketch.odd(rounds)))
        self.assertEqual([], sketch.odd(rounds, True))
        never = {hand: [(900, False, 10 * hand)] * 3 for hand in range(3)}
        self.assertIn("Nobody ever wins", " ".join(sketch.odd(never, True)))

    def test_a_changed_line_builds_the_rules_of_a_sketch_anew(self):
        rules = self.game / "Assets/Sim"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / "Sketch.cs").write_text("class Sketch { }", encoding="utf-8")
        (self.game / godot_run.TALK).write_text(self.SAID, encoding="utf-8")
        self.assertIn(self.game / godot_run.TALK, sketch._files(rules))


if __name__ == "__main__":
    unittest.main()
