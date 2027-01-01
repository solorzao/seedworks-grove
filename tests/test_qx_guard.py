"""Who decides: how the story goes and which version of a model goes into the game are the person's alone (C3, C19)."""
import contextlib
import io
import os
import re
import unittest
from unittest import mock

import test_n_shell_guard
import test_qr_rounds
import test_qr_shelf
import test_qr_tale
import test_qr_ways
from studio_case import a_run

import factory_common as fc
import question
import story
import versions
import worktree


class WhatGoesIntoTheGame(test_qr_rounds.Rounds):
    def test_a_version_that_nobody_took_has_no_yes_and_does_not_land(self):
        copy = self.two()
        test_qr_rounds.test_a_worktree.write(copy, {"Assets/Game/Hanne.cs": test_qr_rounds.LOOK.replace("long", "short")})
        self.yes("save", "T-0003", "-m", "the best one", role="builder")
        self.move("T-0003", "qa")
        self.no("verify", "T-0003", role="qa", says=("BLOCKED [C19]", "the person has taken no version yet", "models.py ask"))
        with mock.patch.object(worktree, "taken_by_them"):
            self.yes("verify", "T-0003", role="qa")  # a yes from before there was this rule
        self.no("land", "T-0003", says=("BLOCKED [C19]",))

    def test_a_line_that_an_agents_program_wrote_into_the_log_takes_no_version(self):
        self.two()
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"):
            fc.emit("model.taken", "hanne/1a: a shorter skirt", project="pong", actor="human", ticket="T-0003", data={"model": "hanne", "version": "1a", "laid": "x"})
        self.assertEqual(self.now()["taken"], "")
        self.click(self.asked(), "v1a")
        self.assertEqual(self.now()["taken"], "1a")

    def test_a_story_that_was_changed_in_a_tickets_copy_is_not_saved_there(self):
        """A program of an agent's own can write into its copy, and a landing would bring that into the game."""
        line = self.game / "docs" / "story.txt"
        line.write_text(test_qr_tale.TALE, encoding="utf-8")
        story.change(self.game, {"do": "out", "moment": "the-old-poster"})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "the story")
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        for role in ("tech-lead", "designer", "builder", "qa"):
            (copy / "docs" / "story.txt").write_text(test_qr_tale.TALE, encoding="utf-8")
            code, said = self.tool("save", "T-0001", "-m", "a better story", role=role)
            self.assertEqual(code, 1, role + said)
            self.assertIn("BLOCKED [C3]", said)


class WhatTheyClicked(test_qr_ways.WaysBase):
    def test_a_way_that_was_written_anew_after_they_saw_it_is_not_taken_by_hand_either(self):
        self.both()
        qid = self.ask_ways()
        self.draft("story-1a", test_qr_ways.LINE.replace("It blows", "A dragon comes"))
        with mock.patch.object(question, "changed", return_value=[]), contextlib.redirect_stderr(io.StringIO()):  # it was written anew in the moment of the click
            self.click(qid, "a")
        with a_run(), self.assertRaisesRegex(story.Refused, "not what the person has seen"):
            story.take(self.game, "story-1a", answer=qid)
        self.assertEqual(self.line.read_text(encoding="utf-8"), test_qr_ways.LINE)

    def test_a_story_that_they_have_changed_since_their_click_is_not_laid_over_by_hand(self):
        self.both()
        qid = self.ask_ways()
        with mock.patch.object(story, "take", side_effect=question.Refused("the file is held")), contextlib.redirect_stderr(io.StringIO()):
            self.click(qid, "a")
        story.change(self.game, {"do": "say", "moment": "the-storm", "text": "It snows."})
        with a_run(), self.assertRaisesRegex(story.Refused, "not what the person has seen"):
            story.take(self.game, "story-1a", answer=qid)
        self.assertIn("It snows.", self.line.read_text(encoding="utf-8"))


class WhatAChoiceSays(unittest.TestCase):
    def test_a_choice_that_takes_a_version_shows_it(self):
        def problems(**more):
            return question.problems_of({"title": "Which one?", "then": "x", "fields": [{"id": "v", "label": "Which one?", "choices": [
                dict({"id": "a", "label": "Leave her as she is"}, **more), {"id": "b", "label": "Another one"}]}]})
        self.assertIn("'model' of the choice 'a'", " ".join(problems(decides=["take-model hanne/1a"])))
        self.assertIn("'model' of the choice 'a'", " ".join(problems(decides=["take-model hanne/1a", "give-up T-0003"], model="hanne/1a")))
        self.assertEqual(problems(decides=["take-model hanne/1a"], model="hanne/1a"), [])


class WhatAnAgentMayLookAt(test_n_shell_guard.ShellCase):
    def test_a_program_that_loads_the_dashboard_is_told_who_asks(self):
        """What is called there without its page would count as the person's click."""
        for command in ("python -c \"import sys; sys.path.insert(0, 'dashboard'); import server; server.story.change('games/pong', {})\"",
                        "cd dashboard && python -c \"import server\"", "python -c \"from dashboard import server\""):
            with self.subTest(command=command):
                self.assertIn("STUDIO_ROLE=qa python", self.run_it("qa", "studio", command)[0])

    def test_every_address_that_takes_a_click_is_known_to_the_guard(self):
        """One that stood only in the dashboard would be open to every agent's command."""
        source = (test_n_shell_guard.REPO / "dashboard" / "server.py").read_text(encoding="utf-8")
        takes = re.findall(r'"/api/([a-z]+)": self\.', source)
        self.assertGreater(len(takes), 9)
        self.assertEqual(sorted(takes), sorted(test_n_shell_guard.shell_guard.CALLS))

    def test_who_only_reads_the_story_or_the_models_from_the_page_is_not_stopped(self):
        for command in ("curl -s 'http://127.0.0.1:8788/api/%s?project=pong&draft=story-1a'", "irm 'http://127.0.0.1:8788/api/%s?project=pong'"):
            for name in ("story", "models"):
                with self.subTest(command=command, name=name):
                    self.assertEqual(self.run_it("qa", "powershell" if command[:3] == "irm" else "studio", command % name), ("through", ""))
        for name in ("story", "models"):
            self.assertIn(self.run_it("qa", "studio", "curl -d x http://127.0.0.1:8788/api/" + name)[0], ("C3", "C19"))
        self.assertEqual(self.run_it("qa", "studio", "curl -d x 'http://127.0.0.1:8788/api/wish?project=pong'")[0], "C19")


class WhatThePageTakes(test_qr_shelf.Room, test_qr_shelf.RouteBase):
    def test_a_click_has_no_question_behind_its_address(self):
        """The guard of the shell lets an address with one through: there one only reads."""
        for more in ("?", "?project=demo"):
            self.assertEqual(self.ask("POST", "/api/story" + more, {})[0], 404)
            self.assertEqual(self.ask("POST", "/api/models" + more, {})[0], 404)
        self.assertEqual(self.ask("POST", "/api/story", {"x": 1})[0], 400)

    def test_a_pin_that_lies_far_outside_is_no_pin(self):
        self.lay()
        said = {"project": "demo", "kind": "model", "about": "model hanne", "text": "x", "pins": [dict(test_qr_shelf.PIN, x=10 ** 400)]}
        self.assertEqual(self.ask("POST", "/api/wish", said)[0], 400)


if __name__ == "__main__":
    unittest.main()
