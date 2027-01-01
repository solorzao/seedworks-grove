"""Tests for new versions of a model: from what the person says to the landing (tools/versions.py; C1, C3, C12, C19)."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_a_worktree
from studio_case import a_run, on_the_page

import carry
import factory_common as fc
import question
import records
import studio_view
import ticket
import versions
import whats_next
import wish
import worktree

LOOK = "class Hanne { string skirt = \"long\"; string face = \"stern\"; }\n"
SAID = "Her skirt is too long,\n## and she should look friendlier"


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class Rounds(test_a_worktree.Repos):
    def setUp(self):
        super().setUp()
        test_a_worktree.write(self.game, {"Assets/Game/Hanne.cs": LOOK})
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "pong", "title": "Pong", "path": "games/pong"}]}), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Hanne")
        pictures = mock.patch.object(versions, "_pictures", side_effect=self.pictures)
        pictures.start()
        self.addCleanup(pictures.stop)

    def pictures(self, copy, model, into):
        """In the place of Godot."""
        (into / "turn.webp").write_bytes((copy / "Assets/Game/Hanne.cs").read_bytes())
        return {"turn": {"steps": 24}}, ""

    def run_(self, *words, role=None):
        self.forget()
        said = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role} if role else {}), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = versions.main([str(word) for word in words])
        return code, said.getvalue()

    def does(self, *words, role=None):
        code, said = self.run_(*words, role=role)
        self.assertEqual(code, 0, said)
        return said

    def refuses(self, *words, says, role=None):
        code, said = self.run_(*words, role=role)
        self.assertEqual(code, 1, said)
        self.assertIn(says, said)
        return said

    def says(self, text=SAID, about="model hanne"):
        return on_the_page(lambda: wish.make("pong", text, "model", about=about))

    def begun(self, text=SAID, about="model hanne"):
        """The first round, and the game in its copy."""
        self.does("begin", self.game, about.split()[1].split("/")[0], "--wish", self.says(text, about))
        return self.copy_of(self.now()["ticket"])

    def now(self, model="hanne"):
        return versions.of("pong")[model]

    def keep(self, copy, letter, skirt, says, *more):
        test_a_worktree.write(copy, {"Assets/Game/Hanne.cs": LOOK.replace("long", skirt)})
        return self.does("keep", copy, "hanne", letter, "--says", says, *more, role="builder")

    def two(self):
        copy = self.begun()
        self.keep(copy, "a", "short", "a shorter skirt")
        self.keep(copy, "b", "wide", "a wide skirt")
        return copy

    def asked(self, *some):
        said = self.does("ask", self.game, "hanne", *some)
        return said.split(":")[0]

    def click(self, qid, choice="", words=""):
        self.forget()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as amiss:
            on_the_page(lambda: question.answer(qid, {"version": {"choice": choice, "words": words}}))
        return amiss.getvalue()

    def looks(self, copy):
        return (copy / "Assets/Game/Hanne.cs").read_text(encoding="utf-8")

    def stage(self, tid=None):
        return ticket.stage_now(self.game, tid or self.now()["ticket"])

    def items(self):
        view = on_the_page(studio_view.build)
        return [(i["kind"], i["ids"], i["how"]) for i in whats_next.items(view)["now"] if i["project"] == "pong" and i["kind"] in ("wish", "versions", "carry-on", "answered")]


class FromTheNoteToTheCard(Rounds):
    def test_one_call_makes_the_ticket_with_their_words_and_its_copy_and_answers_them(self):
        wid = self.says()
        self.does("begin", self.game, "hanne", "--wish", wid)
        tid = self.now()["ticket"]
        meta, body = records.split_front_matter(records.read_text(self.game / "tickets" / (tid + ".md")))
        self.assertEqual((meta["kind"], meta["stage"]), ("look", "building"))
        self.assertIn("  > Her skirt is too long,\n  > ## and she should look friendlier", body, "a line of theirs is no heading")
        self.assertEqual(ticket.c1_problems(body), [])
        self.assertEqual(self.looks(self.copy_of(tid)), LOOK)
        self.assertEqual(wish.everything()[wid]["state"], wish.TAKEN)

    def test_their_pins_and_the_side_with_them_stand_in_the_ticket(self):
        wid = self.says()
        notes = self.game / ".studio/models/hanne/notes"
        notes.mkdir(parents=True)
        (notes / (wid + ".webp")).write_bytes(b"x")
        lines = self.events.read_text(encoding="utf-8").splitlines()
        event = json.loads(lines[-1])
        event["data"]["pins"] = [{"step": 5, "x": 0.4, "y": 0.2, "says": "too\nlong here"}]
        self.events.write_text("\n".join(lines[:-1] + [json.dumps(event)]) + "\n", encoding="utf-8")
        self.does("begin", self.game, "hanne", "--wish", wid)
        body = records.read_text(self.game / "tickets" / (self.now()["ticket"] + ".md"))
        self.assertIn("Pin 1: too long here", body)
        self.assertIn(wid + ".webp", body)

    def test_the_ticket_says_where_the_code_of_the_model_stands(self):
        test_a_worktree.write(self.game, {".studio/models/models.json": json.dumps({"models": [{"id": "hanne", "name": "Old Hanne", "from": "Assets/Game/Hanne.cs:1"}]})})
        self.begun()
        body = records.read_text(self.game / "tickets/T-0003.md")
        self.assertIn("Its code stands at Assets/Game/Hanne.cs:1.", body)
        self.assertIn("New versions of Old Hanne", body)

    def test_an_agent_begins_no_round_and_no_wish_about_another_model_begins_one(self):
        wid = self.says()
        self.refuses("begin", self.game, "hanne", "--wish", wid, role="builder", says="only the conversation")
        self.refuses("begin", self.game, "boat", "--wish", wid, says="no wish of this game about boat")

    def test_a_round_that_was_cut_off_goes_on_with_the_same_ticket(self):
        wid = self.says()
        with mock.patch.object(worktree, "create", side_effect=worktree.Stop("the computer went off")):
            self.refuses("begin", self.game, "hanne", "--wish", wid, says="went off")
        self.does("begin", self.game, "hanne", "--wish", wid)
        self.assertEqual((self.now()["ticket"], self.now()["round"], self.stage()), ("T-0003", 1, "building"))

    def test_each_version_begins_where_the_first_one_did_and_none_is_lost(self):
        copy = self.two()
        self.assertEqual(self.looks(copy), LOOK)
        self.assertEqual(self.git("status", "--porcelain", at=copy), "")
        kept = self.now()["versions"]
        self.assertEqual([(v["version"], v["says"]) for v in kept], [("1a", "a shorter skirt"), ("1b", "a wide skirt")])
        for v, skirt in zip(kept, ("short", "wide")):
            self.assertIn(skirt, self.git("show", v["commit"] + ":games/pong/Assets/Game/Hanne.cs"))
            self.assertEqual(self.git("merge-base", "--is-ancestor", v["commit"], "ticket/pong-T-0003"), "", "the branch holds it, and goes wherever the branch goes")
        about = json.loads((self.game / ".studio/models/hanne/1b/version.json").read_text(encoding="utf-8"))
        self.assertEqual(about, {"version": "1b", "says": "a wide skirt", "from": "", "ticket": "T-0003", "turn": {"steps": 24}})
        self.assertIn("1a  a shorter skirt", self.does("versions", self.game))

    def test_a_keep_that_is_cut_off_leaves_nothing_half_kept_and_goes_on_at_the_next_try(self):
        copy, real = self.begun(), worktree.save
        for letter, skirt, whole in (("a", "short", 0), ("b", "wide", 1)):  # at its first commit, and at the one that takes it back
            left = [whole]

            def cut_off(*words, **more):
                if not left[0]:
                    raise worktree.Stop("the computer went off")
                left[0] -= 1
                return real(*words, **more)
            test_a_worktree.write(copy, {"Assets/Game/Hanne.cs": LOOK.replace("long", skirt)})
            with self.subTest(letter), mock.patch.object(worktree, "save", side_effect=cut_off):
                self.refuses("keep", copy, "hanne", letter, "--says", skirt, says="went off", role="builder")
            self.assertFalse((self.game / ".studio/models/hanne" / ("1" + letter)).exists())
            if whole:  # what was saved lies under the next one, and is no part of it
                self.git("reset", "-q", "--hard", at=copy)
            self.keep(copy, letter, skirt, skirt)
            self.assertEqual(self.looks(copy), LOOK)
            kept = self.now()["versions"][-1]["commit"]
            self.assertEqual(self.git("show", kept + "^:games/pong/Assets/Game/Hanne.cs") + "\n", LOOK, "a version is all its difference from the game")
            self.assertIn(skirt, self.git("show", kept + ":games/pong/Assets/Game/Hanne.cs"))

    def test_the_next_one_can_begin_at_an_earlier_one(self):
        copy = self.begun()
        self.keep(copy, "a", "short", "a shorter skirt", "--from", "1a")
        self.assertIn("short", self.looks(copy))
        self.keep(copy, "b", "short and red", "a shorter skirt, and red")
        self.assertEqual(self.now()["versions"][1]["from"], "1a")

    def test_the_same_twice_and_nothing_at_all_are_no_versions(self):
        copy = self.begun()
        self.refuses("keep", copy, "hanne", "a", "--says", "nothing", says="the same as the game", role="builder")
        self.keep(copy, "a", "short", "a shorter skirt")
        test_a_worktree.write(copy, {"Assets/Game/Hanne.cs": LOOK.replace("long", "short")})
        self.refuses("keep", copy, "hanne", "b", "--says", "the same", says="hanne/1a", role="builder")

    def test_what_is_no_look_is_not_kept_and_does_not_land(self):
        copy = self.begun()
        test_a_worktree.write(copy, {"Assets/Sim/World.cs": "class World { int faster; }\n"})
        said = self.refuses("keep", copy, "hanne", "a", "--says", "faster", says="Assets/Sim/World.cs", role="builder")
        self.assertIn("only how something looks", said)
        self.no("save", self.now()["ticket"], "-m", "faster", role="builder", says="BLOCKED [C3]")
        self.git("checkout", "--", "Assets/Sim/World.cs", at=copy)
        self.keep(copy, "a", "short", "a shorter skirt")
        self.click(self.asked(), "v1a")
        test_a_worktree.write(copy, {"Assets/Sim/World.cs": "class World { int faster; }\n"})
        self.git("add", "-A", at=copy)
        self.git("commit", "-q", "-m", "past the tool", at=copy)
        self.move(self.now()["ticket"], "qa")
        self.no("verify", self.now()["ticket"], role="qa", says="only how something looks")

    def test_a_version_with_which_the_game_does_not_begin_is_shown_to_nobody(self):
        copy = self.begun()
        test_a_worktree.write(copy, {"Assets/Game/Hanne.cs": "class {"})
        with mock.patch.object(versions, "_pictures", side_effect=versions.Refused("the game does not begin with it")):
            self.refuses("keep", copy, "hanne", "a", "--says", "broken", says="does not begin", role="builder")
        self.assertEqual(self.now()["versions"], [])
        self.assertEqual(self.looks(copy), "class {", "what the builder wrote is still there to be mended")
        self.assertFalse((self.game / ".studio/models/hanne/1a").exists())

    def test_the_list_names_the_round_then_the_builder_then_the_card(self):
        wid = self.says()
        found = self.items()
        self.assertEqual([i[:2] for i in found], [("wish", [wid])])
        self.assertIn(" hanne --wish " + wid, found[0][2])
        self.does("begin", self.game, "hanne", "--wish", wid)
        self.assertEqual([i[:2] for i in self.items()], [("carry-on", ["T-0003"])])
        self.assertIn("New versions of a model", self.items()[0][2])
        self.keep(self.copy_of("T-0003"), "a", "short", "a shorter skirt")
        self.assertEqual([i[:2] for i in self.items()], [("versions", ["T-0003"])])
        self.asked()
        self.assertEqual(self.items(), [], "it waits for them, and holds nothing else up")

    def test_two_models_do_not_wait_for_each_other(self):
        self.two()
        self.begun("The boat is too small", "model boat")
        self.assertEqual((self.now()["ticket"], self.now("boat")["ticket"]), ("T-0003", "T-0004"))
        self.click(self.asked(), "v1a")
        self.assertEqual((self.stage("T-0003"), self.stage("T-0004")), ("review", "building"))


class ThePictures(unittest.TestCase):
    """What `models.make` gives, without a Godot."""

    def take_them(self, made, **more):
        import models
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "game").mkdir()
            (Path(folder) / "into").mkdir()

            def make(game, ids, into, report):
                (Path(into) / "hanne").mkdir()
                (Path(into) / "hanne/turn.webp").write_bytes(b"new")
                report("Not all of it was made: it took too long")
                return {"models": made}
            with mock.patch.object(models, "make", side_effect=more.get("fails") or make), mock.patch.object(fc, "godot_bin", return_value=more.get("godot", "godot")):
                return versions._pictures(Path(folder) / "game", "hanne", Path(folder) / "into"), sorted(p.name for p in (Path(folder) / "into").iterdir())

    def test_they_lie_beside_what_is_known_of_them(self):
        one = {"id": "hanne", "turn": {"steps": 24}, "poses": None, "sound": None, "size": "1.7 m tall"}
        self.assertEqual(self.take_them([{"id": "boat", "turn": {}}, one]), (({"turn": {"steps": 24}, "size": "1.7 m tall"}, ""), ["turn.webp"]))

    def test_what_the_builder_has_looked_at_is_not_drawn_again_unless_something_was_written_since(self):
        import models
        with tempfile.TemporaryDirectory() as folder:
            game, into = Path(folder) / "game", Path(folder) / "into"
            test_a_worktree.write(game, {"Assets/Game/Hanne.cs": LOOK, ".studio/models/hanne/turn.webp": "seen"})
            into.mkdir()
            test_a_worktree.write(game, {".studio/models/models.json": json.dumps({"of": models.print_of(game), "models": [{"id": "hanne", "turn": {"steps": 24}}]})})
            os.utime(game / "Assets/Game/Hanne.cs", (1, 1))
            with mock.patch.object(models, "make", side_effect=AssertionError("drawn again")), mock.patch.object(fc, "godot_bin", return_value="godot"):
                self.assertEqual(versions._pictures(game, "hanne", into), ({"turn": {"steps": 24}}, ""))
                self.assertEqual((into / "turn.webp").read_bytes(), b"seen")
                test_a_worktree.write(game, {"Assets/Game/Hanne.cs": LOOK.replace("long", "short")})
                with self.assertRaisesRegex(AssertionError, "drawn again"):
                    versions._pictures(game, "hanne", into)

    def test_nobody_is_asked_about_what_has_no_picture_is_gone_or_does_not_run(self):
        import godot_run
        with self.assertRaisesRegex(versions.Refused, "(?s)do not see.*took too long"):
            self.take_them([{"id": "hanne", "turn": None}])
        with self.assertRaisesRegex(versions.Refused, "no hanne any more"):
            self.take_them([{"id": "boat", "turn": {}}])
        with self.assertRaisesRegex(versions.Refused, "(?s)not kept.*the build failed.*still in the copy.*CS1002"):
            self.take_them([], fails=godot_run.Problem("the build failed", "Hanne.cs(1): CS1002"))

    def test_without_godot_it_is_kept_and_says_that_there_are_no_pictures(self):
        (seen, lacks), files = self.take_them([], godot=None)
        self.assertEqual((seen, files), ({}, []))
        self.assertIn("no Godot on this computer", lacks)


class TheyTakeOne(Rounds):
    def test_the_click_lays_it_into_the_copy_and_it_lands_as_every_ticket_does(self):
        copy = self.two()
        qid = self.asked()
        self.assertEqual(self.click(qid, "v1b"), "")
        self.assertIn("wide", self.looks(copy))
        self.assertEqual((self.stage(), question.everything()[qid]["state"], self.now()["taken"]), ("review", question.CLOSED, "1b"))
        self.assertIn("The person took hanne/1b: a wide skirt", records.read_text(copy / "tickets/T-0003.md"))
        self.assertEqual([i[:2] for i in self.items()], [("carry-on", ["T-0003"])])
        self.move("T-0003", "qa")
        self.yes("verify", "T-0003", role="qa")
        self.yes("land", "T-0003")
        self.assertIn("wide", self.looks(self.game))
        self.assertEqual(self.stage(), "done")

    def test_an_agent_takes_none_and_neither_does_the_studio_without_their_click(self):
        self.two()
        self.refuses("take", self.game, "hanne/1a", role="builder", says="BLOCKED [C19]")
        self.refuses("take", self.game, "hanne/1a", role="tech-lead", says="BLOCKED [C19]")
        with a_run():
            self.refuses("take", self.game, "hanne/1a", says="BLOCKED [C19]")
            qid = self.asked()
            self.refuses("take", self.game, "hanne/1a", "--answer", qid, says="is open")
            self.click(qid, versions.STAYS)
            self.refuses("take", self.game, "hanne/1a", "--answer", qid, says="BLOCKED [C19]")
        self.assertEqual(self.looks(self.game), LOOK)

    def test_words_beside_the_click_are_the_next_round_from_that_version(self):
        copy = self.two()
        qid = self.asked()
        self.click(qid, "v1b", "like this, and red")
        self.assertEqual((self.stage(), self.now()["taken"], question.everything()[qid]["state"]), ("building", "", question.ANSWERED))
        self.assertIn("models.py begin games/pong hanne --answer", question.tell(question.everything()[qid]))
        self.does("begin", self.game, "hanne", "--answer", qid)
        one = self.now()
        self.assertEqual((one["ticket"], one["round"], one["from"]), ("T-0003", 2, "1b"))
        self.assertIn("wide", self.looks(copy))
        self.assertIn("  > like this, and red", records.read_text(copy / "tickets/T-0003.md"))
        self.assertEqual(question.everything()[qid]["state"], question.CLOSED)
        self.keep(copy, "a", "wide and red", "wide as before, and red")
        self.click(self.asked(), "v2a")
        self.assertIn("wide and red", self.looks(copy))

    def test_words_that_ask_for_nothing_are_acted_on_by_the_version_that_they_clicked_and_no_other(self):
        copy = self.two()
        with a_run():
            qid = self.asked()
            self.click(qid, "v1b", "how lovely")
            self.refuses("take", self.game, "hanne/1a", "--answer", qid, says="BLOCKED [C19]")
            self.does("take", self.game, "hanne/1b", "--answer", qid)
        self.assertIn("wide", self.looks(copy))

    def test_one_that_was_taken_and_sent_back_is_no_part_of_the_versions_of_the_next_round(self):
        copy = self.two()
        self.click(self.asked(), "v1a")
        self.move("T-0003", "building")
        self.does("begin", self.game, "hanne", "--wish", self.says("And red", "model hanne/1a"))
        self.assertIn("short", self.looks(copy))
        self.keep(copy, "a", "short and red", "as before, and red")
        kept = self.now()["versions"][-1]
        self.assertEqual((kept["version"], kept["from"]), ("2a", "1a"))
        self.assertEqual(self.git("show", kept["commit"] + "^:games/pong/Assets/Game/Hanne.cs") + "\n", LOOK)
        self.click(self.asked(), "v2a")
        self.assertEqual((self.stage(), self.looks(copy)), ("review", LOOK.replace("long", "short and red")))

    def test_only_words_begin_at_the_game_or_at_the_one_that_they_name(self):
        copy = self.two()
        qid = self.asked()
        self.click(qid, "", "the first one, but red")
        self.does("begin", self.game, "hanne", "--answer", qid, "--from", "1a")
        self.assertIn("short", self.looks(copy))

    def test_leave_it_as_it_is_gives_the_ticket_up_and_a_version_can_be_taken_later(self):
        copy = self.two()
        self.click(self.asked(), versions.STAYS)
        self.assertTrue(ticket.given_up(records.split_front_matter(records.read_text(self.game / "tickets/T-0003.md"))[0]))
        self.assertFalse(copy.exists())
        self.assertEqual(self.looks(self.game), LOOK)
        for v in self.now()["versions"]:
            self.assertIn("ticket/pong-T-0003", self.git("branch", "--contains", v["commit"]), "git throws away what no branch holds")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "what they decided")
        test_a_worktree.write(self.game, {"Assets/Game/View.cs": "class View { int later; }\n"})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "the game has gone on")
        self.assertEqual(self.click(self.asked("1a"), "v1a"), "")
        self.assertEqual((self.now()["ticket"], self.stage()), ("T-0004", "review"))
        copy = self.copy_of("T-0004")
        self.assertIn("short", self.looks(copy))
        self.assertIn("later", (copy / "Assets/Game/View.cs").read_text(encoding="utf-8"))

    def test_one_that_does_not_fit_onto_the_game_any_more_is_made_once_more(self):
        self.two()
        test_a_worktree.write(self.game, {"Assets/Game/Hanne.cs": LOOK.replace("long", "none at all")})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "somebody else was here")
        self.click(self.asked(), "v1a")
        copy, one = self.copy_of("T-0003"), self.now()
        self.assertEqual((one["taken"], one["laid"], self.stage()), ("1a", False, "building"))
        self.assertIn("none at all", self.looks(copy))
        kind, ids, how = self.items()[0]
        self.assertEqual((kind, ids), ("carry-on", ["T-0003"]))
        self.assertIn(versions.version_of("pong", "hanne/1a")["commit"][:12], how)

    def test_what_they_say_while_one_is_on_its_way_waits_for_the_landing(self):
        self.two()
        self.click(self.asked(), "v1a")
        wid = self.says("And a red scarf")
        self.refuses("begin", self.game, "hanne", "--wish", wid, says="on its way into the game")
        self.assertEqual([i[:2] for i in self.items()], [("carry-on", ["T-0003"])])

    def test_every_version_goes_to_another_computer_with_the_branch(self):
        self.two()
        there = self.tmp / "there.git"
        self.git("init", "-q", "--bare", str(there))
        self.git("remote", "add", "origin", str(there))
        self.git("push", "-q", "-u", "origin", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "the log")
        with contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(said):
            self.assertEqual(carry.main(["push", "--project-dir", str(self.game)]), 0, said.getvalue())
        for v in self.now()["versions"]:
            self.git("cat-file", "-e", v["commit"], at=there)


class WhatTheCardSays(Rounds):
    def test_each_choice_shows_a_version_and_takes_just_that_one(self):
        self.two()
        qid = self.asked()
        field = question.everything()[qid]["fields"][0]
        self.assertEqual([(c["model"], c["decides"]) for c in field["choices"]], [
            ("hanne/1a", ["take-model hanne/1a"]), ("hanne/1b", ["take-model hanne/1b"]), ("", ["give-up T-0003"])])
        self.assertEqual(field["choices"][0]["means"], "A shorter skirt")

    def test_a_choice_that_shows_one_and_takes_another_is_refused(self):
        self.two()
        choices = [{"id": "a", "label": "This", "model": "hanne/1a", "decides": ["take-model hanne/1b"]}, {"id": "b", "label": "That"}]
        with self.assertRaisesRegex(question.Refused, "take-model hanne/1a"):
            question.ask("pong", {"title": "Which?", "then": "x", "fields": [{"id": "x", "label": "Which?", "choices": choices}]}, self.game)

    def test_one_that_was_never_kept_cannot_be_taken(self):
        choices = [{"id": "a", "label": "This", "model": "hanne/7a", "decides": ["take-model hanne/7a"]}, {"id": "b", "label": "That"}]
        with self.assertRaisesRegex(question.Refused, "no version that was kept"):
            question.ask("pong", {"title": "Which?", "then": "x", "fields": [{"id": "x", "label": "Which?", "choices": choices}]}, self.game)


if __name__ == "__main__":
    unittest.main()
