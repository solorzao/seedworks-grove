"""The person is asked only about their game (C3, C16, C19): what the guards say while the studio works by itself, which questions
tools/question.py refuses, and a fault of the studio itself (tools/studio_events.py `fault`), on the page and in tools/whats_next.py."""
import json
import re
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
for folder in ("hooks", "tools", "tests"):
    sys.path.insert(0, str(REPO / folder))

from studio_case import Base, a_run  # noqa: E402
from test_ee_click import GOOD, NOT_YET, PART, ClickBase, one  # noqa: E402
from test_p_questions import TalkBase  # noqa: E402
from test_p_whats_next import NextBase  # noqa: E402
import protect_tests  # noqa: E402
import question  # noqa: E402
import shell_guard  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402

ASIDE = "The ride to the harbour waits. The studio cannot begin it yet."
WHY = "tools/grow.py stops at scripts/Walk.cs, which a game with a land does not have"

# The nine of one morning, in short: (the title, what stood in the text, the choice that was offered)
NINE = (
    ("May the studio go on working at the first ride?", "It cannot get there, because the studio has a limit for each piece of work.", "Raise it"),
    ("One number that you have to change yourself", "I tried to raise it, and Claude Code refused.", "I have changed it"),
    ("Shall the harbour ride be built in these four pieces?", "You asked for smaller pieces that each fit within 150 steps.", "Yes, these four"),
    ("One click, so that the building can begin?", "The page has a card for it, and you find it at the top.", "Yes, I have clicked \u201cBring it in\u201d"),
    ("The newer studio is not here yet", "Look for the card, and click the button \u201cBring it in\u201d on it.", "I have clicked it"),
    ("May I mend one line instead?", "One line in one tool of the studio.", "Yes, mend it"),
    ("Your yes is here, and the sentence has not arrived", "I have tried to mend it, and the guard of the studio refused.", "I cannot find it"),
    ("Two other ways to begin with the harbour", "Ask them to type into the window of Claude Code: You may mend the line.", "Somebody types it"),
    ("Waiting for the sentence", "You may mend the one line in tools/grow.py.", "I have typed it"),
)
# What is theirs: their game, and the studio as a whole
THEIRS = (
    ("Shall the harbour ride come in four pieces?", "The way down, the bridge, the boats and the harbour itself.", "Yes, these four"),
    ("How tall shall the tower be?", "Each piece may take up to three steps before it falls.", "Three steps"),
    ("Is the way up too long?", "The girl climbs 150 steps to the lighthouse. There is no limit for her.", "No, it is good"),
    ("Does it run smoothly on your computer?", "The number in the corner is how many pictures a second it makes.", "Yes"),
    ("How do you want to have the finished version?", "- Open a terminal in the studio's folder and type: python tools/program.py make games/demo", "I have it"),
    ("Is this good enough: start, pause, end and settings?", "The pause has settings for the sound and the speed.", "Good enough"),
    ("Shall the plans of your games wait for your yes?", "You can change that on the page at any time.", "Yes, show me each one"),
    ("A newer studio is there. Shall it come now?", "It takes a minute, and your games stay as they are.", "Yes, now"),
    ("Shall the game have this typeface?", "It costs 12 dollars, once.", "Yes, buy it"),
    ("Shall the old harbour be removed for good?", "Nobody sees it any more.", "Yes, remove it"),
)


class GuardTests(Base):
    def test_what_no_click_opens_is_never_sent_to_the_person(self):
        """A guard said "ask the person", and no yes on the page could open it. Nine questions came of that, and the game stood still."""
        files = [("protect_tests.py", "Edit", {"file_path": str(self.root / name)}) for name in (
            "hooks/run_guard.py", "tools/grow.py", "dashboard/server.py", ".claude/settings.json", ".git/config")]
        commands = [("shell_guard.py", "Bash", {"command": line}) for line in ("git revert --no-edit HEAD", "git config core.hooksPath x")]
        for script, tool, given in files + commands:
            with self.subTest(script, given=given), a_run():
                r = self.hook(script, {"session_id": "run-1", "cwd": str(self.root), "tool_name": tool, "tool_input": given})
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(shell_guard.NO_YES, r.stderr)
                self.assertNotIn("question.py", r.stderr)

    def test_both_guards_say_the_same_and_its_command_can_be_typed(self):
        self.assertEqual(protect_tests.NO_YES, shell_guard.NO_YES)
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": str(self.game)}]}), encoding="utf-8")
        line = re.search(r"`python tools/studio_events\.py (.+)`", shell_guard.NO_YES).group(1).replace("<slug>", "demo")
        with a_run():
            r = self.hook("shell_guard.py", {"session_id": "run-1", "cwd": str(self.root), "tool_name": "Bash",
                                             "tool_input": {"command": "python tools/studio_events.py " + line}})
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            self.assertEqual(studio_events._cli(shlex.split(line)), 0)
        self.assertEqual([e["data"]["about"] for e in self.log() if e["type"] == "studio.fault"], [["demo T-0001"]])


class FaultTests(NextBase):
    def fault(self, *about, aside=ASIDE, why=WHY):
        with a_run():
            return studio_events.fault(aside, why, about)

    def shown(self):
        return [one["text"] for one in studio_view.build()["faults"]]

    def test_the_page_says_in_one_line_what_waits_and_since_when(self):
        self.assertEqual(self.shown(), [])
        self.assertIsNone(self.fault("demo T-0001"))
        line, = studio_view.build()["faults"]
        self.assertEqual((line["text"], line["ts"]), (ASIDE, self.log()[-1]["ts"]))
        self.assertNotIn("grow.py", json.dumps(line), "what went wrong is for whoever mends the studio")
        self.assertIn("stands there already", self.fault("demo T-0001"))
        self.assertEqual(len(self.shown()), 1)

    def test_the_line_asks_nothing_and_has_no_button(self):
        page = (REPO / "dashboard" / "static" / "index.html").read_text(encoding="utf-8")
        drawn = page.split('\nsection("faults"')[1].split("\nsection(")[0]
        self.assertIn("You need not do anything", drawn)
        self.assertNotRegex(drawn, r'"button"|"a"|\bact\(|\?["\u201d]')
        self.assertLess(page.index('id="faults"'), page.index('id="newer"'), "the one button that helps stands right below it")

    def test_it_goes_away_by_itself_when_the_studio_is_newer(self):
        self.fault()
        self.emit("studio.updated", project="studio")
        self.assertEqual(self.shown(), [])
        self.fault()  # the newer one has it still
        self.assertEqual(self.shown(), [ASIDE])
        with mock.patch.object(studio_events, "_version", return_value="brought in by hand"):
            self.assertEqual(self.shown(), [])

    def test_only_the_conversation_writes_it_and_only_with_a_sentence_for_the_person(self):
        with mock.patch.dict("os.environ", STUDIO_ROLE="builder"):
            self.assertIn("only the conversation", studio_events.fault(ASIDE, WHY))
        for aside, why, about in (("", WHY, ()), ("x" * 301, WHY, ()), (ASIDE, " ", ()), ("tools/grow.py does not work.", WHY, ()), ("T-0001 waits.", WHY, ()),
                                  ("The guard of the studio refused.", WHY, ()), (ASIDE, WHY, ("T-0001",)), (ASIDE, WHY, ("nogame T-0001",))):
            with self.subTest(aside[:40], about=about):
                self.assertTrue(studio_events.fault(aside, why, about))
        self.assertNotEqual(studio_events._cli(["emit", "--type", "studio.fault", "--summary", ASIDE]), 0)
        self.assertEqual([e for e in self.log() if e["type"] == "studio.fault"], [])

    def test_a_piece_that_waits_is_neither_named_nor_asked_about_and_goes_on_after_the_newer_studio(self):
        self.slice()
        self.ticket("T-0001", "blocked")
        self.ticket("T-0002", "ready", title="Boats")
        def of_it():
            return [key for key in self.now() if key.endswith("T-0001")]
        self.assertEqual(of_it(), ["blocked demo T-0001"])
        self.fault("demo T-0001")
        self.assertEqual(of_it(), [])
        self.assertIn("build demo T-0002", self.now(), "everything else goes on")
        self.emit("studio.updated", project="studio")
        self.assertEqual(of_it(), ["carry-on demo T-0001"])
        self.assertIn("waited for a newer studio", self.one("carry-on")["text"])
        self.emit("ticket.moved", ticket="T-0001", data={"to": "building"})
        self.emit("ticket.moved", ticket="T-0001", data={"to": "blocked"})
        self.assertNotIn("carry-on demo T-0001", self.now(), "it is blocked again, and for another reason")

    def test_the_game_does_not_stand_still_for_it_and_they_are_asked_only_about_the_rest(self):
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        self.ticket("T-0001", "blocked")
        self.fault("demo T-0001")
        self.assertEqual(self.now(), ["next demo next"])
        how = self.one("next")["how"]
        self.assertIn("Ask nothing about T-0001", how)
        self.assertNotIn("demo T-0001", how.split('"about"')[1])


class AskTests(TalkBase):
    def form(self, title, text, label):
        return dict(title=title, text=text, fields=[{"id": "a", "label": "Shall it be so?", "choices": [{"id": "yes", "label": label}, {"id": "no", "label": "No"}]}])

    def ask(self, form):
        return question.ask("demo", dict(form, about=["demo plan"], then="Do it."), self.game)

    def test_the_nine_questions_of_that_morning_are_refused_and_the_tool_says_what_to_do_instead(self):
        for form in NINE:
            with self.subTest(form[0]):
                self.assertIn("studio_events.py fault", self.refused(self.ask, self.form(*form)))

    def test_what_is_theirs_can_be_asked_their_game_and_the_studio_as_a_whole(self):
        for form in THEIRS:
            with self.subTest(form[0]):
                self.assertRegex(self.ask(self.form(*form)), question.QUESTION_ID)

    def test_their_own_words_and_a_story_for_their_page_are_never_counted(self):
        form = self.form("Is this your game?", "So I have understood it.", "Yes")
        form["fields"][0]["choices"][0].update(own="A robot whose guard of the studio sleeps, and the window of Claude Code")
        self.assertEqual(question.about_the_studio(form), "")

    def test_more_steps_are_theirs_where_the_click_itself_gives_them(self):
        form = self.form("May the forest get more room?", "The studio has a limit for each piece, and this one has used it up.", "Yes, more")
        self.assertTrue(question.about_the_studio(form))
        form["fields"][0]["choices"][0]["decides"] = ["more-steps T-0001"]
        self.assertEqual(question.about_the_studio(form), "")


class DeedTests(ClickBase):
    def no(self, why, *fields):
        self.assertIn(why, self.refused(self.ask, *fields))

    def choice(self, *decides):
        return {"id": "yes", "label": "Yes", "decides": list(decides), "outcome": "It is written down."}

    def test_a_yes_that_would_not_go_through_now_is_not_asked_for(self):
        """They said yes, and the tool could not do it: a second form about the same came an hour later."""
        self.no("would not go through now", one(self.choice("reopen " + PART), NOT_YET))  # it is not done
        tid = self.to_play()
        self.no("open work", one())
        self.click(self.ask(one(self.choice("done " + PART, "done " + tid), NOT_YET)), part="yes")  # the same click ends the work
        self.assertTrue(self.part()["done"])
        self.no("would not go through now", one(self.choice("not-needed " + PART), NOT_YET))

    def test_nobody_is_asked_to_end_a_part_while_a_piece_of_it_cannot_be_read(self):
        (self.game / "tickets" / "T-0007.md").write_text("<<<<<<< ours\n", encoding="utf-8")
        self.no("nobody can read", one())


class NothingCameTests(ClickBase):
    def setUp(self):
        super().setUp()
        self.tid = self.to_play()
        self.about = ["demo " + self.tid]

    def ask_it(self, title):
        return self.ask({"id": "a", "label": "Shall it go on?", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}], "words": "may"},
                        title=title, about=self.about)

    def first(self, **how):
        qid = self.ask_it("May it go on?")
        self.click(qid, a="yes")
        question.close(qid, "The studio could not do it.", **how)
        return qid

    def test_the_same_is_not_asked_again_when_nothing_came_of_the_answer(self):
        """"One line more", "has not arrived", "two other ways": four answers to one thing that stood as it had stood."""
        for n, how in enumerate(({}, {"not_done": True})):
            with self.subTest(how):
                if n:
                    studio_events.emit("studio.updated", "s", project="studio")
                qid = self.first(**how)
                said = self.refused(self.ask_it, "Another way: may it go on like this?")
                self.assertIn(qid, said)
                self.assertIn("nothing came of it", said)

    def test_it_is_asked_again_when_something_is_new(self):
        file = self.game / "tickets" / (self.tid + ".md")
        for what, do in (("the piece", lambda: file.write_text(file.read_text(encoding="utf-8") + "\nAnother way.\n", encoding="utf-8")),
                         ("something landed", lambda: studio_events.emit("ticket.moved", "s", project="demo", ticket="T-0099", data={"to": "done"})),
                         ("the studio", lambda: studio_events.emit("studio.updated", "s", project="studio"))):
            with self.subTest(what):
                self.first()
                self.refused(self.ask_it, "Once more?")
                do()
                qid = self.ask_it("Now that %s is new, may it go on?" % what)
                self.click(qid, a="yes")
                question.close(qid, "Done.")
                studio_events.emit("studio.updated", "s", project="studio")

    def test_another_piece_is_asked_about_as_ever(self):
        self.first()
        other = self.to_play("Play the second minute")
        self.about = ["demo " + other]
        self.assertRegex(self.ask_it("May this one go on?"), question.QUESTION_ID)


if __name__ == "__main__":
    unittest.main()
