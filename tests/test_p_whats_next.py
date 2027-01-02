"""Tests for tools/whats_next.py: what the studio can go on with, and the bell that wakes it (C16, C19).

The list is worked out from a pretend studio with one game, and the bell runs with a clock of its own, so nothing here waits.
"""
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from studio_case import a_run, answered, on_the_page
from test_m_studio_view import ViewBase
import experiment
import factory_common as fc
import map_schema
import question
import records
import running
import sketch
import studio_events
import studio_view
import ticket
import whats_next
import wish
import worktree

TICKET = "---\nid: %s\ntitle: %s\nstage: %s\nspec_ref: \nrequest_ref: %s\nexperiment_ref: %s\nkind: %s\npart: %s\n---\n\n# it\n"
YES = [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]
ME = "me-1"
REPO = Path(__file__).resolve().parent.parent


def ago(**span):
    return (datetime.now(timezone.utc) - timedelta(**span)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class NextBase(ViewBase):
    def setUp(self):
        super().setUp()
        for folder in ("experiments", "bugs", "requests", "tickets"):
            shutil.rmtree(self.game / folder, ignore_errors=True)
            (self.game / folder).mkdir()
        self.emit("project.created")
        self.parts = {p["id"]: p["stage"] for p in map_schema.load_map()["parts"]}
        self.marks = {}

    # ---- the pretend game
    def ticket(self, tid, stage, title="Jump", kind="code", request="", experiment="", part="", **more):
        text = TICKET % (tid, title, stage, request, experiment, kind, part)
        if more.get("given_up"):
            text = text.replace("\npart:", "\ngiven_up: yes\npart:")
        (self.game / "tickets" / (tid + ".md")).write_text(text, encoding="utf-8")

    def mark(self, stage, needed="yes", done=True, only=None):
        """The person's word about every part of a stage, or about these."""
        for part in only or [p for p, s in self.parts.items() if s == stage]:
            self.marks[part] = {"needed": needed, "reason": "too small" if needed == "no" else "",
                                "done": {"stage": stage, "seq": 1} if done and needed == "yes" else None}
        (self.game / "game-map.json").write_text(json.dumps({"map_version": 1, "parts": dict(
            {p: {"needed": "later", "reason": "", "done": None} for p in self.parts}, **self.marks)}), encoding="utf-8")

    def ask(self, *about, project="demo", title="Shall it be so?"):
        return question.ask(project, {"title": title, "fields": [{"id": "plan", "label": "Well?", "choices": YES}], "about": list(about), "then": "do it"})

    def answer(self, qid, say="yes"):
        question.answer(qid, {"plan": {"choice": say, "words": ""}})

    def settle(self, *about):
        qid = self.ask(*about)
        self.answer(qid)
        question.close(qid, "done")

    def slice(self, planned=True):
        """The first gate is approved, and the plan has its yes."""
        self.mark("concept")
        self.gate("concept", "approve")
        if planned:
            self.settle("demo plan")

    def approved(self, **more):
        """A request with its yes and the tickets that the tool makes: T-0001 to build, T-0002 to play."""
        rid = self.new(**more)
        self.fill(rid)
        code, _, err = self.cli("approve", "--project-dir", str(self.game), rid)
        self.assertEqual(code, 0, err)
        return rid

    # ---- the list
    def view(self):
        view = studio_view.build()
        events = studio_view.sound_events()
        view.setdefault("questions", list(question.read(events).values()))
        view.setdefault("wishes", list(reversed(wish.read(events).values())))
        view.setdefault("run", running.status())
        return view

    def items(self):
        return whats_next.items(self.view())

    def now(self):
        return [i["key"] for i in self.items()["now"] if i["kind"] != "save"]

    def one(self, kind):
        return next(i for i in self.items()["now"] if i["kind"] == kind)


class ListTests(NextBase):
    def test_a_new_game_begins_with_what_it_is_to_be(self):
        self.assertEqual(self.now(), ["concept demo concept"])
        self.assertIn("core-loop", self.one("concept")["how"])

    def test_an_item_says_in_plain_words_what_and_to_the_conversation_how(self):
        self.slice()
        self.ticket("T-0001", "ready")
        got = self.one("build")
        self.assertEqual({k: got[k] for k in ("key", "kind", "project", "title", "ids", "text")}, {
            "key": "build demo T-0001", "kind": "build", "project": "demo", "title": "Demo Game", "ids": ["T-0001"], "text": 'Build the piece "Jump"'})
        self.assertRegex(got["how"], r"\AThe skill build with (\S+|\"[^\"]+\") T-0001\nThe rest: run-studio, build\Z")

    def test_where_one_long_title_of_a_ticket_ends_and_the_next_begins_can_be_seen(self):
        self.slice()
        self.ticket("T-0001", "building", title="Harder as the round goes on: ships follow closer, and each wreck dims the lamp")
        self.ticket("T-0002", "building", title="The horn is heard.")
        self.assertEqual(self.one("carry-on")["text"], 'Go on with "Harder as the round goes on" and one more')

    def test_no_text_for_the_person_names_a_number_and_every_how_names_its_paragraph(self):
        self.slice()
        for n, stage in enumerate(("ready", "backlog", "blocked", "building"), 1):
            self.ticket("T-%04d" % n, stage, title="Part %s" % "abcd"[n - 1])
        self.answer(self.ask())
        wish.make("demo", "a red ball")
        for i in self.items()["now"]:
            self.assertNotRegex(i["text"], r"[TREQW]-[0-9a-f]{4}|\.md|\.json")
            self.assertTrue(i["how"].endswith("run-studio, " + i["kind"]), i)

    def test_a_decision_that_no_commit_holds_comes_first(self):
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        first = whats_next.items(view)["now"][0]
        self.assertEqual((first["key"], first["project"], first["ids"]), ("save", "", []))

    def test_what_a_commit_cannot_hold_yet_is_nothing_to_save(self):
        """Git took the line out of the log. The next kept event brings it back, and until then a commit saves nothing."""
        view = self.view()
        for unsaved, out in ((1, 1), (0, 0), (None, 0)):
            view["studio"].update(unsaved=unsaved, taken_out=out)
            self.assertNotIn("save", [i["key"] for i in whats_next.items(view)["now"]])

    def test_an_answer_is_named_until_the_question_is_closed(self):
        qid = self.ask("demo concept")
        self.assertEqual(self.now(), [])
        self.answer(qid)
        self.assertEqual(self.now(), ["answered demo " + qid])
        self.assertIn("python tools/question.py show " + qid, self.one("answered")["how"])
        question.close(qid, "written down")
        self.assertEqual(self.now(), ["concept demo concept"])

    def test_an_open_question_whose_texts_have_changed_is_asked_again(self):
        """It takes no answer any more, and what it is about is on no list while it is open. So nobody would ever ask anew."""
        page = self.game / "docs" / "spec.md"
        page.parent.mkdir(exist_ok=True)
        page.write_text("Three rivers.\n", encoding="utf-8")
        spec = {"title": "Is this the plan?", "fields": [{"id": "plan", "label": "Well?", "choices": YES}], "about": ["demo concept"], "then": "do it", "show": ["docs/spec.md"]}
        qid = question.ask("demo", spec, self.game)
        self.assertEqual(self.now(), [])
        page.write_text("Four rivers.\n", encoding="utf-8")
        self.assertEqual((self.now(), self.one("answered")["text"]), (["answered demo " + qid], 'Ask you again: "Is this the plan?"'))
        self.assertIn("python tools/question.py show " + qid, self.one("answered")["how"])
        question.close(qid, "asked anew", take_back=True)
        question.ask("demo", spec, self.game)
        self.assertEqual(self.now(), [])

    def test_a_wish_is_named_until_it_is_taken_up_and_the_oldest_comes_first(self):
        first, second = wish.make("demo", "a red ball"), wish.make("studio", "a frog that eats", "new-game", "Frog")
        self.assertEqual(self.now()[:2], ["wish demo " + first, "wish studio " + second])
        self.assertEqual([i["text"] for i in self.items()["now"] if i["kind"] == "wish"], ['Take up what you said: "a red ball"', "Begin your new game Frog"])
        wish.take(first, "you get a request")
        self.ask("studio " + second, project="studio")
        self.assertEqual(self.now(), ["concept demo concept"])

    def test_a_bundle_of_f9_is_named_until_somebody_reports_it(self):
        self.mark("concept", done=False)
        for name in ("20261231-101010", "20261231-111111", "half"):
            (self.game / "bugs" / name).mkdir()
        for name in ("20261231-101010", "20261231-111111"):
            (self.game / "bugs" / name / "meta.json").write_text("{}", encoding="utf-8")
        self.emit("bug.reported", "20261231-101010: it stuck", actor="human", data={"bundle": "20261231-101010"})
        self.assertEqual([k for k in self.now() if k.startswith("bug")], ["bug demo 20261231-111111"])

    def test_what_they_marked_in_the_sketch_is_a_word_about_it_and_no_fault_of_the_game(self):
        """The page says that the studio looks at it, and it lies in the copy of the sketch, not in the game."""
        self.ticket("T-0001", "done", title="A first sketch to play", kind="sketch")
        copy = self.game.parent / ".worktrees" / "demo-T-0001" / self.game.name
        (copy / "bugs" / "20270101-101010").mkdir(parents=True)
        for file in ("game.json", "bugs/20270101-101010/meta.json"):
            (copy / file).write_text("{}", encoding="utf-8")
        marked = self.one("bug")
        self.assertEqual((marked["key"], marked["text"]), ("bug demo 20270101-101010", "Look at what you marked while you played the sketch of your game"))
        self.assertIn(fc.typed(copy, fc.TOOLS_DIR.parent) + "/bugs/20270101-101010", marked["how"])
        self.assertNotIn("The skill bug", marked["how"])
        line = re.search(r"emit (--type note .*)", marked["how"]).group(1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIn(studio_events._cli(["emit", *shlex.split(line)]), (0, None))
        self.assertNotIn("bug", [i["kind"] for i in self.items()["now"]])

    def test_the_kinds_come_in_the_order_of_the_contract(self):
        self.slice()
        for n, stage in enumerate(("blocked", "backlog", "ready", "qa"), 1):
            self.ticket("T-%04d" % n, stage)
        qid = self.ask()
        self.answer(qid)
        wid = wish.make("demo", "more")
        self.assertEqual(self.now(), ["answered demo " + qid, "wish demo " + wid, "carry-on demo T-0004", "build demo T-0003", "sort demo T-0002",
                                      "blocked demo T-0001", "parts demo slice"])

    def test_the_checks_for_the_first_gate_run_while_the_person_answers(self):
        """The brief waited up to three minutes for them, on a game that nobody had changed since it was made."""
        def said(name):
            return (Path(whats_next.__file__).resolve().parent.parent / ".claude" / name).read_text(encoding="utf-8")
        new_game, gate, producer = said("skills/new-game/SKILL.md"), said("skills/gate/SKILL.md"), said("agents/producer.md")
        self.assertIn("In a run start `python tools/checks.py <game> --godot` in the background", new_game.split("\n4. ")[1].split("\n5. ")[0])
        self.assertIn("step 4 in `/new-game`", gate.split("\n2. ")[1].split("\n3. ")[0])
        # Godot's own editor writes project.godot when somebody looks into the game, and C7 and C8 read that file
        for piece in ("nothing of the game has changed since but `docs/`, `requests/`, `experiments/`, `tickets/` and `game-map.json`",
                      "--controls C25,C27,C28`"):
            self.assertIn(piece, producer)

    def test_the_keys_stay_the_same_while_nothing_changes(self):
        self.slice()
        for n in range(1, 6):
            self.ticket("T-%04d" % n, "ready")
        self.assertEqual(self.now(), self.now())
        self.assertEqual(self.one("build")["text"], 'Build "Jump" and two more')


class PagesBase(NextBase):
    """A new game whose pages say what it is, and pictures of it."""
    PICTURE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540"><rect width="960" height="540" fill="#%s"/></svg>'

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "templates" / "docs", self.game / "docs", dirs_exist_ok=True)
        self.write("concept.md", "Hook", "A frog on a road.")

    def write(self, page, heading, words):
        path = self.game / "docs" / page
        before, head, after = path.read_text(encoding="utf-8").partition("\n## %s\n" % heading)
        path.write_text(before + head + words + "\n" + after, encoding="utf-8")

    def told(self):
        """The first form is answered and written."""
        self.write("concept.md", "Core loop", "Hop, wait, hop.")

    def draw(self, *names):
        (self.game / "docs" / "drafts").mkdir(exist_ok=True)
        for n, name in enumerate(names):
            (self.game / "docs" / "drafts" / (name + ".svg")).write_text(self.PICTURE % ("%03d" % n), encoding="utf-8")

    def show(self, *names):
        choices = [{"id": name, "label": "Look " + name, "picture": "docs/drafts/%s.svg" % name} for name in names]
        return question.ask("demo", {"title": "Which one is it?", "about": ["demo look"], "then": "write it down", "fields": [
            {"id": "look", "label": "Which one?", "choices": choices + [{"id": "none", "label": "None of these"}], "suggest": names[1], "words": "may",
             "into": "docs/direction.md#Look"}]}, self.game)

    def say(self, qid, choice, words=""):
        question.answer(qid, {"look": {"choice": choice, "words": words}})
        question.write(qid)
        question.close(qid, "done")

    def sketch(self, stage, tid="T-0001", **more):
        self.ticket(tid, stage, title="A first sketch to play", kind="sketch", **more)


class FirstFormTests(PagesBase):
    """The first form holds the decision about the first stage, so after the yes no card comes, but the plan."""
    FIRST = ["demo concept", "demo idea", "demo core-loop"]

    def setUp(self):
        super().setUp()
        shutil.copytree(REPO / "templates" / "docs", self.game / "docs", dirs_exist_ok=True)  # no page says anything yet
        self.ticket("T-0001", "blocked", title="A sketch", kind="sketch", given_up=True)  # the plan waits for one that is being made
        self.emit("agent.started", actor="designer", data={"agent_id": "a1", "session_id": "s"})  # and these tests are not about the pictures

    def form(self, say="yes", loop="Hop.", title="What is it?"):
        """It is asked and answered."""
        qid = question.ask("demo", {"title": title, "about": self.FIRST, "then": "write it down", "fields": [
            {"id": "hook", "label": "What is it?", "into": "docs/concept.md#Hook"}, {"id": "loop", "label": "And then?", "into": "docs/concept.md#Core loop"},
            {"id": "begin", "label": "Shall it begin?", "gate": "concept", "words": "may", "choices": [
                {"id": "yes", "label": "Yes", "decides": "approve"}, {"id": "no", "label": "Not yet"}]}]}, self.game)
        question.answer(qid, {"hook": {"words": "A frog."}, "loop": {"words": loop}, "begin": {"choice": say}})
        return qid

    def small(self, *parts, into="docs/design.md#Mechanics", words="Three lives."):
        qid = question.ask("demo", {"title": "One thing more", "about": ["demo concept", *("demo " + p for p in parts)], "then": "write it down", "fields": [
            {"id": "x", "label": "How does it end?", "into": into}]}, self.game)
        while_open = self.now()
        question.answer(qid, {"x": {"words": words}})
        question.write(qid)
        question.close(qid, "done")
        return while_open

    def finish(self, qid, *leave, **marks):
        question.write(qid, leave)
        self.mark("concept", **marks)
        question.close(qid, "done")

    def test_after_the_yes_comes_the_plan_and_no_gate(self):
        self.assertIn('"gate": "concept"', self.one("concept")["how"])
        qid = self.form()
        self.assertEqual(self.now(), ["answered demo " + qid], "their pages do not say yet what the game is")
        question.write(qid)
        self.assertEqual(self.now(), ["answered demo " + qid, "plan demo plan"])
        self.mark("concept")
        question.close(qid, "done")
        self.assertEqual(self.now(), ["plan demo plan"])

    def test_what_is_missing_is_one_small_question_and_the_plan_does_not_wait(self):
        self.finish(self.form(), only=["idea", "core-loop"])
        self.assertEqual(self.now(), ["concept demo concept", "plan demo plan"])
        how = self.one("concept")["how"]
        for said in ('no field with "gate"', "The plan does not wait for it", "Open: win-lose-score, size-and-platform, kill-criteria",
                     '"about": ["demo concept", "demo win-lose-score"'):
            self.assertIn(said, how)
        self.assertEqual(self.small("win-lose-score"), ["plan demo plan"])
        self.assertEqual(self.now(), ["plan demo plan"], "it is asked once")

    def test_the_plan_waits_while_nobody_has_said_what_the_game_is(self):
        self.finish(self.form(loop="I don't know"), "loop", only=["idea"])
        for _ in range(2):  # also after another answer that says nothing
            self.assertEqual(self.now(), ["concept demo concept"])
            self.assertIn("The plan waits for it", self.one("concept")["how"])
            qid = self.ask("demo concept")
            self.assertEqual(self.now(), [])
            self.answer(qid)
            question.close(qid, "done")
        self.small("core-loop", into="docs/concept.md#Core loop", words="Hop.")
        self.assertEqual(self.now(), ["plan demo plan"])

    def test_after_not_yet_the_form_comes_again_with_the_decision(self):
        self.finish(self.form("no"), only=["idea"])
        self.assertEqual(self.now(), ["concept demo concept"])
        self.assertIn('"gate": "concept"', self.one("concept")["how"])
        self.finish(self.form(title="And now?"), only=["idea"])
        self.assertEqual(self.now(), ["concept demo concept", "plan demo plan"], "what was asked before the yes counts for nothing here")

    def test_a_stage_that_is_decided_on_its_card_goes_on_as_before(self):
        """An older form, /gate by hand, and a stage that was sent back."""
        self.mark("concept")
        self.assertEqual(self.now(), ["gate demo concept"])
        self.gate("concept")
        self.assertEqual(self.now(), [])
        self.gate("concept", "reject")
        self.assertEqual(self.now(), ["sent-back demo concept"])
        self.mark("concept", done=False, only=["idea"])
        self.settle("demo concept")
        self.assertEqual(self.now(), ["concept demo concept"])
        self.assertNotIn('"gate": "concept"', self.one("concept")["how"], "such a field would be refused: the stage has its decision")
        self.gate("concept", "approve")
        self.assertEqual(self.now(), ["plan demo plan"])


class DraftsTests(PagesBase):
    """The person sees three pictures of their game a few minutes after the idea, and clicks the one that it is to look like."""

    def look(self):
        return [(i["key"], i["text"]) for i in self.items()["now"] if i["kind"] == "drafts"]

    DRAW = [("drafts demo look", "Draw three pictures of how your game may look")]
    ASK = [("drafts demo look", "Ask you which of three pictures your game is to look like")]
    AGAIN = [("drafts demo look", "Draw three other pictures of how your game may look")]

    def test_the_pictures_come_and_go_through_a_whole_course(self):
        self.assertEqual(self.look(), [], "the idea alone does not say what one sees")
        self.told()
        self.assertEqual(self.look(), self.DRAW)
        self.assertIn("a.svg, b.svg and c.svg in docs/drafts", self.one("drafts")["how"])
        self.emit("agent.started", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.assertEqual(self.look(), [], "the designer is at work on it")
        self.emit("agent.stopped", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.draw("a", "b")
        self.assertIn(": c.svg in docs/drafts", self.one("drafts")["how"])
        self.draw("a", "b", "c")
        self.assertEqual(self.look(), self.ASK)
        self.assertIn('"about": ["demo look"]', self.one("drafts")["how"])
        qid = self.show("a", "b", "c")
        self.assertEqual(self.look(), [])
        self.say(qid, "none", "More like a night by the sea.")
        self.assertEqual(self.look(), self.AGAIN)
        self.assertIn("d.svg, e.svg and f.svg in docs/drafts", self.one("drafts")["how"])
        self.assertIn("None of the last three was right", self.one("drafts")["how"])
        self.assertIn("python tools/question.py show " + qid, self.one("drafts")["how"])
        self.draw("d", "e", "f")
        self.assertEqual(self.look(), self.ASK)
        self.say(self.show("d", "e", "f"), "e")
        self.assertEqual(self.look(), [])

    def test_none_was_right_is_only_said_when_they_said_so(self):
        self.told()
        self.draw("a", "b", "c")
        self.say(self.show("a", "b", "c"), "b")
        (self.game / "docs" / "drafts" / "b.svg").unlink()
        how = self.one("drafts")["how"]
        self.assertIn("They have chosen docs/drafts/b.svg, and that file is gone", how)
        self.assertNotIn("None of the last three", how)
        self.draw("b")
        page = self.game / "docs" / "direction.md"
        page.write_text(page.read_text(encoding="utf-8").replace("The picture: docs/drafts/b.svg", ""), encoding="utf-8")
        self.assertIn('docs/drafts/b.svg, and it does not stand under "Look"', self.one("drafts")["how"])
        self.draw("d", "e", "f")
        with mock.patch.object(question, "answer_problems", lambda asked, answers, new=False, was=question.answer_problems: was(asked, answers)):  # words alone counted once
            self.say(self.show("d", "e", "f"), "", "More sea")
        self.assertIn("They have chosen none of the last three", self.one("drafts")["how"])

    def test_a_question_that_was_taken_back_is_asked_anew_with_the_same_pictures(self):
        self.told()
        self.draw("a", "b", "c")
        question.close(self.show("a", "b", "c"), "one was mended", take_back=True)
        self.assertEqual(self.look(), self.ASK)

    def test_a_question_without_pictures_in_between_brings_none_back_that_they_have_refused(self):
        self.told()
        self.draw("a", "b", "c")
        self.say(self.show("a", "b", "c"), "none")
        qid = question.ask("demo", {"title": "What is missing?", "about": ["demo look"], "then": "draw", "fields": [
            {"id": "what", "label": "What?", "words": "must"}]}, self.game)
        question.answer(qid, {"what": {"words": "The sea."}})
        question.close(qid, "it goes to the designer")
        self.assertEqual(self.look(), self.AGAIN)
        self.assertIn("d.svg, e.svg and f.svg in docs/drafts", self.one("drafts")["how"])
        self.assertIn("python tools/question.py show " + qid, self.one("drafts")["how"])

    def test_it_stands_beside_the_first_gate_and_the_plan(self):
        self.told()
        self.mark("concept")
        self.assertEqual(self.now(), ["drafts demo look", "sketch demo sketch", "gate demo concept"])
        self.sketch("done")
        self.assertEqual(self.now(), ["drafts demo look", "gate demo concept"])
        self.gate("concept", "approve")
        self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"])

    def test_a_game_that_is_further_along_is_not_asked_by_itself(self):
        self.told()
        self.slice()
        self.ticket("T-0001", "building")
        self.assertEqual(self.look(), [], "it was begun before there were such pictures")
        self.draw("a", "b", "c")
        self.assertEqual(self.look(), self.ASK)
        self.ticket("T-0001", "done")
        self.assertEqual(self.look(), [])

    def test_none_of_these_brings_others_also_when_something_of_the_game_is_built(self):
        self.told()
        self.slice()
        self.ticket("T-0001", "done")
        self.ticket("T-0002", "ready")
        self.draw("a", "b", "c")
        qid = self.show("a", "b", "c")
        self.assertIn("the picture that you have suggested", self.one("build")["how"])
        self.say(qid, "none")
        self.assertEqual(self.look(), self.AGAIN)
        self.assertIn("what is drawn goes by how the game looks now", self.one("build")["how"])
        self.draw("d", "e", "f")
        self.assertEqual(self.look(), self.ASK)
        self.assertIn("writes a ticket that gives what is there this look", self.one("drafts")["how"])
        qid = self.show("d", "e", "f")
        self.assertIn("what is drawn goes by how the game looks now", self.one("build")["how"])
        self.say(qid, "d")
        self.assertEqual(self.look(), [])
        self.assertNotIn("how the game looks now", self.one("build")["how"])

    def test_who_has_chosen_one_gets_no_others_when_the_page_about_the_look_is_written_anew(self):
        self.told()
        self.slice()
        self.draw("a", "b", "c")
        self.say(self.show("a", "b", "c"), "b")
        self.ticket("T-0001", "done")
        page = self.game / "docs" / "direction.md"
        page.write_text("# Direction\n\n## Look\nDark blue, with a bright frog.\n", encoding="utf-8")
        self.assertEqual(self.look(), [], "they have wanted one of them")

    def test_a_plan_that_is_older_than_the_pictures_gets_the_look_that_they_choose(self):
        self.told()
        self.draw("a", "b", "c")
        self.assertNotIn("The plan was written before", self.one("drafts")["how"], "there is none")
        spec = self.game / "docs" / "spec.md"
        spec.write_text("# Spec\n\n## 1. A round\nThe frog hops.\n", encoding="utf-8")
        how = self.one("drafts")["how"]
        self.assertIn("The plan was written before there were pictures", how)
        self.assertLess(how.index("the tech-lead agent gives"), how.index("question.py ask"), "else they are asked about the plan twice")
        self.emit("agent.started", actor="tech-lead", data={"agent_id": "a1", "session_id": "s"})
        self.assertNotIn("The plan was written before", self.one("drafts")["how"], "it is at work on it, or writes the first plan just now")
        self.emit("agent.stopped", actor="tech-lead", data={"agent_id": "a1", "session_id": "s"})
        spec.write_text("# Spec\n\n## 1. A round\nThe frog hops.\n\n### 1.1 The look\nA night.\n", encoding="utf-8")
        self.assertNotIn("The plan was written before", self.one("drafts")["how"])

    def test_what_is_built_before_the_click_goes_by_the_picture_that_was_suggested(self):
        self.told()
        self.slice()
        self.ticket("T-0001", "ready")
        self.assertNotIn("docs/drafts", self.one("build")["how"])
        self.draw("a", "b", "c")
        qid = self.show("a", "b", "c")
        self.assertIn("the picture that you have suggested, docs/drafts/b.svg", self.one("build")["how"])
        self.say(qid, "c")
        self.assertNotIn("docs/drafts", self.one("build")["how"])

    def test_a_game_from_before_learns_to_draw_its_pictures_before_it_is_built(self):
        self.told()
        self.slice()
        self.ticket("T-0001", "ready")
        self.draw("a", "b", "c")
        self.assertNotIn("new_game.py art", self.one("build")["how"])
        (self.game / "Assets" / "Game" / "Art.cs").unlink()
        self.assertIn("first python tools/new_game.py art", self.one("build")["how"])
        shutil.rmtree(self.game / "docs" / "drafts")
        self.assertNotIn("new_game.py art", self.one("build")["how"], "it has no pictures, so it needs nothing")


class SketchTests(PagesBase):
    """Something to play a quarter of an hour after the idea, and the plan is written from it. `sketch.py` itself has test_u_sketch."""

    def moved(self, to, tid="T-0001"):
        self.emit("ticket.moved", ticket=tid, actor="builder" if to != "done" else "human", data={"from": "ready", "to": to})
        self.sketch(to, tid)

    def copied(self, tid="T-0001"):
        copy = self.game.parent / ".worktrees" / ("demo-" + tid)
        inside = next(copy.joinpath(*self.game.parts[n:]) for n in range(len(self.game.parts)) if self.game.parts[n - 1] == self.game.parent.parent.name)
        inside.mkdir(parents=True)
        (inside / "game.json").write_text('{"slug": "demo"}', encoding="utf-8")
        return inside

    def made(self):
        return [(i["key"], i["text"]) for i in self.items()["now"] if i["kind"] == "sketch"]

    MAKE = [("sketch demo sketch", "Make a quick sketch of your game that you can play")]
    GO_ON = [("sketch demo sketch", "Go on with the sketch of your game")]
    SEE = [("sketch demo sketch", "Look at the sketch of your game, so that you can play it")]

    def test_from_the_first_form_to_the_yes_to_the_plan(self):
        self.assertEqual(self.made(), [], "the idea alone does not say what one does in it")
        self.told()
        self.assertEqual(self.now(), ["drafts demo look", "sketch demo sketch", "concept demo concept"], "it waits for no gate")
        how = self.one("sketch")["how"]
        for piece in ("python tools/sketch.py new --project-dir", "Commit that", "python tools/worktree.py create", "in the background",
                      ".claude/skills/build/sketch.md", "Go on with the next item meanwhile"):
            self.assertIn(piece, how)
        self.assertEqual(self.made(), self.MAKE)
        self.sketch("ready")
        self.assertEqual(self.made(), self.MAKE, "cut off between its ticket and its copy")
        self.assertNotIn("sketch.py new", self.one("sketch")["how"])
        self.emit("agent.started", actor="builder", data={"agent_id": "a1", "session_id": "s"})
        self.assertEqual(self.made(), [], "a builder has just begun, and has not named the ticket yet")
        self.moved("building")
        self.emit("tool.used", actor="builder", ticket="T-0001", data={"agent_id": "a1", "session_id": "s"})
        self.mark("concept")
        self.gate("concept", "approve")
        self.assertEqual(self.now(), ["drafts demo look"], "the plan waits for the sketch, and nobody asks how it goes on")
        self.moved("review")
        self.emit("agent.stopped", actor="builder", ticket="T-0001", data={"agent_id": "a1", "session_id": "s"})
        self.assertEqual((self.made(), "plan demo plan" in self.now()), (self.SEE, False))
        for piece in ("looks.png", "T-0001 done", "once more the builder agent"):
            self.assertIn(piece, self.one("sketch")["how"])
        self.copied()
        self.moved("done")
        self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"], "it does not wait for what the person says of it")
        how = self.one("plan")["how"]
        self.assertIn("demo-T-0001", how)
        self.assertIn('"about": ["demo plan"] and "play": "sketch"', how)
        self.ticket("T-0002", "backlog")
        self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"])
        self.settle("demo plan")
        self.assertEqual(self.now(), ["drafts demo look", "sort demo T-0002", "parts demo slice"])

    def test_the_plan_is_written_while_the_sketch_is_drawn_and_shown_when_it_can_be_played(self):
        self.told()
        self.moved("building")
        self.emit("ticket.tried", ticket="T-0001", actor="builder")
        self.assertNotIn("plan demo plan", self.now(), "they have not said yet whether the game goes on")
        self.mark("concept")
        self.gate("concept", "approve")
        how = self.one("plan")["how"]
        self.assertIn("ask nothing yet", how)
        self.assertNotIn("question.py ask", how)
        self.emit("agent.started", actor="tech-lead", data={"agent_id": "a2", "session_id": "s"})
        self.assertNotIn("plan demo plan", self.now())
        with mock.patch.object(whats_next, "_spec_begun", lambda folder: True):
            self.ticket("T-0002", "backlog")
            self.emit("ticket.created", ticket="T-0002")
            self.emit("agent.stopped", actor="tech-lead", data={"agent_id": "a2", "session_id": "s"})
            self.assertNotIn("plan demo plan", self.now(), "the plan is there, and nothing can be played yet")
            self.copied()
            self.moved("review")
            self.assertNotIn("plan demo plan", self.now())
            self.moved("done")
            how = self.one("plan")["how"]
            self.assertIn('and "play": "sketch"', how)
            self.assertNotIn("newer than the plan", how, "the tech lead has read the rules as they are")
            self.emit("ticket.tried", ticket="T-0001", actor="builder")
            self.assertIn("newer than the plan", self.one("plan")["how"], "its rules were changed after that")

    def test_while_they_read_the_plan_the_tests_of_its_first_ticket_are_written_and_nothing_is_built(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.copied()
        self.moved("done")
        self.ticket("T-0002", "ready")
        self.ticket("T-0003", "backlog")
        with mock.patch("grow.comes_from", lambda game, fields: {"ticket": "T-0001"} if fields["id"] == "T-0002" else None):
            self.assertNotIn("build demo T-0002", self.now(), "no plan was written yet")
            qid = self.ask("demo plan", "demo T-0002", "demo T-0003")
            self.assertEqual(self.now(), ["drafts demo look", "build demo T-0002"])
            item = self.one("build")
            self.assertEqual("Write the tests of the first piece while you read the plan", item["text"])
            for piece in ("worktree.py create", "qa agent in the background", "no stage building, and no builder"):
                self.assertIn(piece, item["how"])
            self.copied("T-0002")
            self.assertNotIn("worktree.py create", self.one("build")["how"])
            self.emit("ticket.saved", ticket="T-0002", actor="qa")
            self.assertEqual(self.now(), ["drafts demo look"], "they are there")
            with mock.patch.object(whats_next, "_other_by_now", lambda folder, tid: True):
                how = self.one("build")["how"]
                self.assertIn("worktree.py update", how)
                self.assertIn("what is different in the plan", how)
            self.answer(qid)
            question.close(qid, "done")
            self.assertIn("The tests of T-0002 are written already: to building, and then step 4", self.one("build")["how"])
            with mock.patch.object(whats_next, "_other_by_now", lambda folder, tid: True):
                self.assertIn("the plan has changed since, so first python tools/worktree.py update", self.one("build")["how"])

    def test_the_tests_of_the_first_ticket_begin_as_soon_as_it_is_ready_and_do_not_wait_for_the_question(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.moved("building")
        self.emit("ticket.tried", ticket="T-0001", actor="builder")
        self.copied()
        self.ticket("T-0002", "backlog")
        self.ticket("T-0003", "backlog")
        lead = {"agent_id": "a2", "session_id": "s"}
        with mock.patch("grow.comes_from", lambda game, fields: {"ticket": "T-0001"} if fields["id"] == "T-0002" else None), \
                mock.patch.object(whats_next, "_spec_begun", lambda folder: True), mock.patch.object(whats_next, "BEGINS", 0):
            self.emit("agent.started", actor="tech-lead", data=lead)
            self.ticket("T-0002", "ready")
            self.emit("ticket.moved", ticket="T-0002", actor="tech-lead", data={"from": "backlog", "to": "ready"})
            self.assertNotIn("build demo T-0002", self.now(), "the sketch is still being drawn, so there is nothing yet out of which it could grow")
            self.moved("done")
            self.assertEqual(self.now(), ["drafts demo look", "build demo T-0002"], "the tech lead writes the next ones, and nobody has been asked yet")
            how = self.one("build")["how"]
            for piece in ("Commit what the tech-lead agent has written until now", "worktree.py create", "qa agent in the background", "no stage building, and no builder"):
                self.assertIn(piece, how)
            self.emit("agent.stopped", actor="tech-lead", data=lead)
            self.assertEqual(self.now(), ["drafts demo look", "build demo T-0002", "plan demo plan"])
            self.assertIn("first do the item plan", self.one("build")["how"])
            self.emit("agent.started", actor="tech-lead", data=dict(lead, agent_id="a3"))
            self.assertNotIn("build demo T-0002", self.now(), "it changes the plan")
            self.emit("agent.stopped", actor="tech-lead", data=dict(lead, agent_id="a3"))
            self.emit("ticket.tried", ticket="T-0001", actor="builder")
            self.assertNotIn("build demo T-0002", self.now(), "the sketch is newer than the plan")
            self.emit("agent.stopped", actor="tech-lead", project="other", data=dict(lead, agent_id="a5"))
            self.assertNotIn("build demo T-0002", self.now(), "that was the plan of another game")
            self.emit("agent.stopped", actor="tech-lead", data=dict(lead, agent_id="a4"))
            qid = self.ask("demo plan", "demo T-0002", "demo T-0003")
            self.assertIn("while you read the plan", self.one("build")["text"])
            self.answer(qid, "no")
            question.close(qid, "done")
            self.assertNotIn("build demo T-0002", self.now(), "they want another plan")

    def test_one_that_was_cut_off_goes_on_and_is_no_work_on_the_game(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.sketch("building")
        self.assertEqual(self.now(), ["drafts demo look", "sketch demo sketch"], "no carry-on, and no yes to a plan")
        self.assertEqual(self.made(), self.GO_ON)
        self.assertIn("T-0001 was cut off", self.one("sketch")["how"])

    def test_a_question_about_it_holds_it_and_never_the_plan(self):
        """The same thing has failed twice, and the studio has asked. Whichever name the question has for the sketch, the plan goes on."""
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        for about in ("demo sketch", "demo T-0001"):
            self.sketch("building")
            qid = self.ask(about)
            self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"], about)
            self.answer(qid)
            question.close(qid, "done")
            self.assertEqual(self.made(), self.GO_ON, about)

    def test_no_sketch_is_asked_about_again_once_they_have_said_what_becomes_of_it(self):
        """It has failed before it had a ticket, so there is nothing to give up: the plan would wait for it for good."""
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.settle("demo sketch")
        self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"])

    def test_one_whose_copy_lies_on_another_computer_gets_a_copy_again(self):
        self.told()
        self.moved("building")
        self.assertIn("worktree.py create", self.one("sketch")["how"])
        self.copied()
        self.assertNotIn("worktree.py create", self.one("sketch")["how"])

    def test_it_is_sent_back_once_and_no_more(self):
        self.told()
        self.moved("review")
        self.assertIn("Only when something keeps somebody from playing it to the end or from reading it: once more the builder agent", self.one("sketch")["how"])
        self.moved("building")
        self.moved("review")
        how = self.one("sketch")["how"]
        self.assertIn("sent back once already", how)
        self.assertNotIn("the builder agent", how)

    def test_what_one_can_play_and_read_is_theirs_at_once(self):
        """One could be played 18 minutes after the idea, and 40 minutes later nobody had it yet: somebody wanted a picture of a late moment, and after
        that a second builder for a market stall that hides two people."""
        self.told()
        self.moved("review")
        how = self.one("sketch")["how"]
        for piece in ("one picture that is there is enough, also from before its last change", "What one can play to the end and read is theirs at once: python tools/ticket.py move",
                      "the builder's answer and what is not beautiful yet, for the plan is written from it"):
            self.assertIn(piece, how)
        self.assertNotIn("liked", how, "that is theirs to say")

    def test_after_ten_minutes_it_is_handed_over_with_what_was_seen(self):
        self.told()
        self.sketch("review")
        self.assertNotIn("Hand it over now", self.one("sketch")["how"], "the log does not say since when it stands there")
        self.moved("review")
        came, age = max(e["ts"] for e in studio_view.sound_events() if e["type"] == "ticket.moved"), running.age
        self.assertNotIn("Hand it over now", self.one("sketch")["how"], "it has just come")
        with mock.patch.object(running, "age", lambda ts: whats_next.LOOKED_AT + 1 if ts == came else age(ts)):
            how = self.one("sketch")["how"]
            self.assertTrue(how.startswith("Hand it over now, with what you have seen of it: it has stood in review for more than ten minutes"), how)
            self.assertIn("T-0001 done", how)
            self.moved("building")
            self.assertNotIn("Hand it over now", self.one("sketch")["how"], "a builder has it")
            self.moved("review")
            self.assertNotIn("Hand it over now", self.one("sketch")["how"], "it has come anew")

    def test_a_blocked_one_holds_no_plan_up_and_one_that_was_given_up_is_not_made_again(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.moved("blocked")
        self.assertEqual(self.now(), ["drafts demo look", "blocked demo T-0001", "plan demo plan"])
        self.assertIn("When a fresh builder agent can", self.one("blocked")["how"])
        self.assertNotIn('"play": "sketch"', self.one("plan")["how"])
        self.moved("building")
        self.assertNotIn("plan demo plan", self.now())
        self.moved("blocked")
        self.assertNotIn("When a fresh builder agent can", self.one("blocked")["how"])
        self.settle("demo T-0001")
        self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"], "they have said something about it")
        self.sketch("blocked", given_up=True)
        self.assertEqual(self.now(), ["drafts demo look", "plan demo plan"])

    def test_a_second_one_changes_the_plan_that_is_there(self):
        """They have played the first and said that it is not their game at all."""
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.sketch("done")
        self.ticket("T-0002", "backlog")
        self.emit("ticket.created", ticket="T-0002")
        self.assertIn("plan demo plan", self.now())
        self.sketch("ready", "T-0003")
        self.assertEqual(self.made(), self.MAKE)
        self.assertNotIn("plan demo plan", self.now())
        self.copied("T-0003")
        self.moved("done", "T-0003")
        with mock.patch.object(whats_next, "_spec_begun", lambda folder: True):
            self.assertIn("newer than the plan", self.one("plan")["how"])

    def test_a_second_one_that_does_not_come_is_named_with_the_plan_that_goes_by_the_first(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        self.copied()
        self.moved("done")
        self.assertNotIn("second", self.one("plan")["text"])
        wish.make("demo", "The frog is far too slow, by 100%.", "played")
        self.emit("ticket.created", ticket="T-0002")
        self.moved("blocked", "T-0002")
        self.assertEqual(self.one("blocked")["text"], 'See what stands in the way of the second sketch of your game, which was to change this: '
                                                      '"The frog is far too slow, by 100%."')
        plan = self.one("plan")
        self.assertEqual(plan["text"], "Write the plan of your game. The second sketch did not come, so it goes by the first")
        self.assertIn('T-0002 is blocked, the second sketch, which was to change this: "The frog is far too slow, by 100%."', plan["how"])
        self.assertIn("demo-T-0001", plan["how"])
        self.sketch("blocked", "T-0002", given_up=True)
        self.assertNotIn("second", self.one("plan")["text"], "they have left it out themselves")

    def test_a_game_that_was_begun_before_there_were_sketches_gets_none(self):
        self.told()
        self.mark("concept")
        self.gate("concept", "approve")
        with mock.patch.object(whats_next, "_spec_begun", lambda folder: True):
            self.ticket("T-0001", "backlog")
            self.assertEqual((self.made(), "plan demo plan" in self.now()), ([], True), "its plan is written")
            self.settle("demo plan")
            for stage in ("ready", "building", "done", "blocked"):
                self.ticket("T-0001", stage)
                self.assertEqual(self.made(), [], stage)

    def test_a_sketch_is_nothing_new_in_the_game(self):
        """"Not now" holds until something is new in the game, and a sketch is no part of it."""
        self.told()
        self.slice()
        self.ticket("T-0002", "blocked")
        self.settle("demo T-0002")
        self.assertNotIn("blocked demo T-0002", self.now())
        self.moved("done")
        self.assertNotIn("blocked demo T-0002", self.now())

    def test_with_the_yes_to_the_second_gate_its_copy_goes(self):
        self.told()
        self.slice()
        self.copied()
        self.moved("done")
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        self.assertNotIn("worktree.py remove", whats_next.items(view)["now"][0]["how"])
        self.gate("slice", "approve")
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        self.assertRegex(whats_next.items(view)["now"][0]["how"], r"python tools/worktree\.py remove --project-dir \S+ T-0001")
        self.copied("T-0003")
        self.sketch("done", "T-0003")
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        how = whats_next.items(view)["now"][0]["how"]
        for tid in ("T-0001", "T-0003"):  # the first one was not their game at all
            self.assertRegex(how, r"worktree\.py remove --project-dir \S+ %s" % tid)


class TicketTests(NextBase):
    def setUp(self):
        super().setUp()
        self.slice()
        self.mark("slice", needed="later")

    def test_what_a_question_is_about_is_not_named_while_it_is_open(self):
        self.ticket("T-0001", "blocked")
        self.ticket("T-0002", "blocked", title="Run")
        self.assertEqual(self.now()[:2], ["blocked demo T-0001", "blocked demo T-0002"])
        self.ask("demo T-0001")
        self.assertEqual(self.now()[:1], ["blocked demo T-0002"])

    def test_a_blocked_ticket_that_the_person_leaves_as_it_is_is_not_asked_about_again_at_once(self):
        def move(tid, stage):
            self.ticket(tid, stage)
            self.emit("ticket.moved", ticket=tid, data={"to": stage})
        named = lambda: "blocked demo T-0001" in self.now()
        move("T-0001", "blocked")
        self.assertTrue(named())
        self.settle("demo T-0001")
        self.assertFalse(named())
        move("T-0002", "done")  # something new is in the game
        self.assertTrue(named())
        self.settle("demo T-0001")
        move("T-0001", "building")
        move("T-0001", "blocked")  # for another reason, it may be
        self.assertTrue(named())

    def test_a_ticket_that_the_person_gave_up_or_that_went_with_its_request_is_not_asked_about(self):
        self.ticket("T-0001", "blocked", given_up=True)
        rid = self.new()
        self.put(rid, dict(self.fill(rid), status="rejected"))
        self.ticket("T-0002", "blocked", request=rid)
        self.assertEqual(self.now(), ["parts demo slice"])

    def test_a_blocked_ticket_is_asked_about_once_until_something_is_new(self):
        self.ticket("T-0001", "blocked")
        self.emit("ticket.moved", ticket="T-0001", data={"from": "qa", "to": "blocked"})
        self.assertIn("blocked demo T-0001", self.now())
        self.settle("demo slice")
        self.settle("demo T-0001")  # not now
        self.assertEqual(self.now(), ["next demo next"])
        self.assertIn('"demo T-0001"', self.one("next")["how"])
        self.emit("ticket.moved", ticket="T-0001", data={"from": "building", "to": "blocked"})
        self.assertIn("blocked demo T-0001", self.now())
        self.settle("demo T-0001")
        self.assertNotIn("blocked demo T-0001", self.now())
        self.ticket("T-0002", "done")
        self.emit("ticket.moved", ticket="T-0002", data={"from": "qa", "to": "done"})
        self.assertIn("blocked demo T-0001", self.now())

    def test_one_outcome_that_has_to_wait_does_not_take_the_others_with_it(self):
        """A ticket carries up to three of a wish. All of them waited for the one, and went when it was given up."""
        self.ticket("T-0001", "blocked")
        self.assertNotIn("a ticket of its own", self.one("blocked")["how"])
        (self.game / "tickets" / "T-0001.md").unlink()
        three = [{"outcome": "The %s is heard." % what, "check": "sim-test", "evidence": "SoundTests.%s" % what} for what in ("Horn", "Bell", "Gull")]
        rid = self.new()
        self.fill(rid, done_when=three)
        self.assertEqual(self.cli("approve", "--project-dir", str(self.game), rid)[0], 0)
        (all_,) = self.read(rid)["tickets"]
        self.call(ticket.move_ticket, self.game, all_, "blocked")
        self.assertIn("more than one outcome of %s and only one is in the way" % rid, self.one("blocked")["how"])
        # and what it says can be done: the outcome that waits leaves the ticket, is given up, and every check is content
        path = self.game / "tickets" / (all_ + ".md")
        text = path.read_text(encoding="utf-8")
        line = next(one for one in text.splitlines() if "The Gull is heard" in one)
        path.write_text(text.replace(line + "\n", ""), encoding="utf-8")
        tid, _, err = self.call(ticket.new_ticket, self.game, "The gull", request_ref=rid, kind="sim-test", acceptance=[line], out_of_scope=["- The rest."])
        self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "blocked", give_up=True)[0], 0, err)
        self.assertEqual(self.call(ticket.move_ticket, self.game, all_, "ready")[0], 0)
        self.assertEqual(self.cli("check", "--project-dir", str(self.game))[:2], (0, "requests ok\n"))

    def test_nothing_names_a_ticket_that_was_given_up_in_an_answer_though_its_copy_stays(self):
        self.ticket("T-0001", "blocked", given_up=True)
        (self.copy("T-0001") / "tickets").mkdir(parents=True)
        (self.copy("T-0001") / "tickets" / "T-0001.md").write_text(TICKET % ("T-0001", "Jump", "building", "", "", "code", ""), encoding="utf-8")
        self.settle("demo T-0001")
        self.settle("demo slice")
        self.assertEqual(self.now(), ["next demo next"])
        self.assertNotIn("T-0001", self.one("next")["how"])
        page = (Path(whats_next.__file__).parent.parent / ".claude" / "skills" / "run-studio" / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(page, r"\n\*\*blocked\*\*: .*its copy goes, as `/build` says, never with `--force`")

    def test_a_plan_that_the_game_refused_is_mended_and_one_that_fits_no_more_is_asked_about(self):
        exp = self.experiment("E-0001", "draft")
        self.assertNotIn("experiment demo E-0001", self.now())
        plan = {"experiment": "E-0001", "plan": records.fingerprint(exp), "reason": "variant a: too slow", "changed": False}
        self.emit("experiment.refused", data=plan)
        got = self.one("experiment")
        self.assertEqual((got["key"], got["text"]), ("experiment demo E-0001", 'Mend the plan of the experiment "How fast?", which your game did not take'))
        self.assertRegex(got["how"], r"At their yes: variant a: too slow\. .*experiment\.py check --project-dir \S+ E-0001")
        self.emit("experiment.refused", data=dict(plan, changed=True))
        self.assertTrue(self.one("experiment")["text"].startswith("Ask you what becomes of the experiment"))
        self.settle("demo E-0001")
        self.assertNotIn("experiment demo E-0001", self.now())

    def test_tickets_of_a_pick_and_those_to_play_are_neither_built_nor_sorted(self):
        for n, (kind, stage) in enumerate((k, s) for k in ("tuning", "playtest") for s in ("ready", "backlog", "building")):
            self.ticket("T-%04d" % (n + 1), stage, kind=kind)
        self.assertFalse([k for k in self.now() if k.split()[0] in ("build", "sort", "carry-on")])

    def at_work(self, role="builder", tid="T-0001"):
        studio_events.emit("tool.used", "Bash", project="demo", ticket=tid, actor=role, data={"agent_id": "a1", "session_id": "s", "tool_name": "Bash"})

    def test_a_ticket_that_an_agent_is_at_work_on_is_left_alone(self):
        self.ticket("T-0001", "building")
        self.ticket("T-0002", "building")
        self.at_work()
        self.assertEqual(self.now()[0], "carry-on demo T-0002")

    def test_an_agent_that_has_just_begun_leaves_no_ticket_alone_though_it_has_not_named_it_yet(self):
        self.ticket("T-0001", "review")
        self.emit("agent.started", actor="reviewer", data={"agent_id": "a2", "session_id": "s"})
        self.assertNotIn("carry-on demo T-0001", self.now())
        with mock.patch.object(whats_next, "BEGINS", 0):
            self.assertIn("carry-on demo T-0001", self.now())

    def test_what_the_tech_lead_has_moved_is_built_when_it_is_through_with_all_of_them(self):
        for tid in ("T-0001", "T-0002"):
            self.ticket(tid, "ready")
        self.at_work("tech-lead", tid="T-0003")
        self.emit("ticket.moved", ticket="T-0002", data={"from": "backlog", "to": "ready"})
        self.assertIn("build demo T-0001", self.now())
        self.emit("agent.stopped", actor="tech-lead", data={"agent_id": "a1", "session_id": "s"})
        self.assertIn("build demo T-0001 T-0002", self.now())

    def test_what_the_tech_lead_has_blocked_is_asked_about_when_it_is_through(self):
        """What is in the way stands in a commit, and that is made when the tech lead has ended."""
        self.at_work("tech-lead", tid="T-0003")
        self.ticket("T-0001", "blocked")
        self.emit("ticket.moved", ticket="T-0001", data={"from": "backlog", "to": "blocked"})
        self.assertNotIn("blocked demo T-0001", self.now())
        self.emit("agent.stopped", actor="tech-lead", data={"agent_id": "a1", "session_id": "s"})
        self.assertIn("blocked demo T-0001", self.now())

    def test_an_agent_that_was_cut_off_holds_no_ticket(self):
        self.ticket("T-0001", "building")
        view = self.view()
        view["working"] = [{"role": "builder", "project": "demo", "ticket": "T-0001", "quiet": True}]
        self.assertEqual(whats_next.items(view)["now"][0]["key"], "carry-on demo T-0001")
        view["working"][0]["quiet"] = False
        self.assertNotIn("carry-on", [i["kind"] for i in whats_next.items(view)["now"]])

    def test_what_was_at_work_in_a_window_that_was_closed_hard_is_taken_up_at_once(self):
        """No hook says of its agents that they ended, and for a quarter of an hour they counted as at work: the new run left their tickets lying."""
        self.ticket("T-0001", "building")
        self.ticket("T-0002", "building")
        busy = lambda: [a["ticket"] for a in self.view()["working"] if not a["quiet"]]  # noqa: E731
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude:
            with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)), a_run("s"):
                self.at_work()
            studio_events.emit("tool.used", "Bash", project="demo", ticket="T-0002", actor="qa", data={"agent_id": "b1", "session_id": "by-hand"})
            self.assertEqual(sorted(busy()), ["T-0001", "T-0002"])
            claude.kill()
            claude.wait()
        self.assertEqual(busy(), ["T-0002"])
        running.note(state=running.ENDED)
        self.assertEqual(busy(), ["T-0002"])
        self.assertEqual(self.now()[0], "carry-on demo T-0001")
        with a_run("s2"):
            self.assertEqual(busy(), ["T-0002"])
            self.assertFalse(fc._mark("s").exists())
            self.assertEqual(self.now()[0], "carry-on demo T-0001")
            self.at_work()  # opened again, that one is at work like any other
            self.assertEqual(sorted(busy()), ["T-0001", "T-0002"])

    def test_the_backlog_is_not_sorted_twice_at_once(self):
        self.ticket("T-0001", "backlog")
        self.ticket("T-0002", "backlog")
        self.assertEqual(self.now()[0], "sort demo T-0001 T-0002")
        self.at_work("tech-lead")
        self.assertEqual(self.now(), ["parts demo slice"])

    def test_the_first_ticket_does_not_wait_until_all_are_sorted(self):
        """The backlog of a stage took five minutes, and nobody built meanwhile. A copy is made of what is committed, so the first goes alone."""
        self.ticket("T-0001", "backlog")
        self.assertNotIn("alone", self.one("sort")["how"])
        self.ticket("T-0002", "backlog")
        self.assertIn("one of them alone", self.one("sort")["how"])
        self.ticket("T-0001", "ready")
        self.assertEqual(self.now()[:2], ["build demo T-0001", "sort demo T-0002"])
        self.ticket("T-0003", "backlog")
        self.assertNotIn("alone", self.one("sort")["how"])

    def test_what_changes_the_whole_game_is_built_first_and_alone(self):
        """It stood behind the largest ticket, and eight others behind it."""
        rid = self.approved()
        offer = mock.patch.object(whats_next.older, "is_offer", lambda req: bool(req) and req["id"] == rid)
        offer.start()
        self.addCleanup(offer.stop)
        self.ticket("T-0001", "backlog", title="Sliders", request=rid)
        self.ticket("T-0004", "backlog", title="The forest")
        self.ticket("T-0005", "ready", title="The tower")
        self.assertEqual([key for key in self.now() if key.split()[0] in ("build", "sort")], ["sort demo T-0001 T-0004"])
        self.assertIn("First T-0001 alone, for it changes the whole game", self.one("sort")["how"])
        self.ticket("T-0001", "ready", request=rid)
        self.assertEqual(self.one("build")["ids"], ["T-0001"])
        self.ticket("T-0006", "building")
        self.assertNotIn("build", [i["kind"] for i in self.items()["now"]], "what is begun ends first")
        self.ticket("T-0006", "done")
        self.ticket("T-0001", "building", request=rid)
        self.assertEqual(self.one("build")["ids"], ["T-0005"])
        self.assertIn("T-0001 changes the whole game: until it is in the game nothing else is built, and only tests are written", self.one("build")["how"])
        self.ticket("T-0001", "done", request=rid)
        self.assertNotIn("whole game", self.one("build")["how"] + self.one("sort")["how"])

    def test_a_ticket_in_a_damaged_file_is_nobodys_to_build(self):
        self.ticket("T-0001", "ready")
        path = self.game / "tickets" / "T-0001.md"
        path.write_text(path.read_text(encoding="utf-8").replace("stage: ready", "<<<<<<< HEAD\nstage: ready\n=======\nstage: done\n>>>>>>> x"), encoding="utf-8")
        self.assertEqual(self.now(), ["next demo next"])

    def test_a_ticket_to_play_of_which_everything_was_given_up_is_no_dead_end(self):
        """Nobody can play it, and it held its part of the map open for ever."""
        rid = self.approved()
        self.ticket("T-0001", "ready", request=rid)
        self.assertNotIn("blocked demo T-0002", self.now())
        self.ticket("T-0001", "blocked", request=rid, given_up=True)
        self.assertIn("blocked demo T-0002", self.now())
        self.settle("demo T-0002")
        self.assertNotIn("blocked demo T-0002", self.now())  # "not now": the same question does not come back at once
        self.ticket("T-0002", "blocked", request=rid, given_up=True, kind="playtest")
        self.assertNotIn("blocked demo T-0002", self.now())

    def test_to_have_played_one_ticket_is_nothing_new_to_play_for_another(self):
        for tid, kind in (("T-0001", "code"), ("T-0002", "playtest"), ("T-0003", "playtest")):
            self.ticket(tid, "done" if kind == "code" else "ready", kind=kind)
        self.assertIn("play demo T-0002 T-0003", self.now())
        self.settle("demo T-0002", "demo T-0003")
        self.ticket("T-0002", "done", kind="playtest")  # of the other they have said "not yet"
        self.emit("ticket.moved", ticket="T-0002", data={"from": "ready", "to": "done"})
        self.assertNotIn("play demo T-0003", self.now())

    def test_what_is_built_is_played_once_and_again_only_when_something_new_is_there(self):
        self.ticket("T-0001", "ready")
        self.ticket("T-0002", "ready", title="Is it fun", kind="playtest")
        self.assertNotIn("play demo T-0002", self.now())
        self.ticket("T-0001", "done")
        self.emit("ticket.moved", ticket="T-0001", data={"from": "qa", "to": "done"})
        self.assertIn("play demo T-0002", self.now())
        self.assertIn('"about": ["demo T-0002"]', self.one("play")["how"])
        self.settle("demo T-0002")
        self.assertNotIn("play demo T-0002", self.now())
        self.ticket("T-0003", "done")
        self.emit("ticket.moved", ticket="T-0003", data={"from": "qa", "to": "done"})
        self.assertIn("play demo T-0002", self.now())

    def test_what_was_not_good_enough_is_played_again_when_it_was_mended_and_not_after_something_else(self):
        self.ticket("T-0001", "done", part="controls")
        self.ticket("T-0002", "ready", title="Is it fun", kind="playtest", part="controls")
        self.settle("demo T-0002")  # "not yet"
        self.ticket("T-0003", "ready", part="controls")  # what they want changed
        self.ticket("T-0004", "done", part="one-round")
        self.emit("ticket.moved", ticket="T-0004", data={"from": "qa", "to": "done"})
        self.assertNotIn("play demo T-0002", self.now())
        self.ticket("T-0003", "done", part="controls")
        self.emit("ticket.moved", ticket="T-0003", data={"from": "qa", "to": "done"})
        self.assertIn("play demo T-0002", self.now())

    def test_a_playing_that_names_no_part_waits_only_for_what_came_after_the_answer(self):
        """All work without a part counted as one part: a wish about something else held it back for as long as it was open."""
        self.slice()
        self.ticket("T-0001", "done")
        self.ticket("T-0002", "backlog", kind="playtest")
        other = self.new("a red ball")  # it is there already when they answer
        self.settle("demo T-0002")
        mend = self.new("jump higher")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertNotIn("play demo T-0002", self.now())
        self.put(mend, dict(self.read(mend), status="approved"))
        for stage, named in (("ready", False), ("done", True)):
            self.ticket("T-0003", stage, request=mend)
            self.assertEqual("play demo T-0002" in self.now(), named, stage)
        self.assertEqual(self.read(other)["status"], "draft")
        self.ticket("T-0004", "ready")
        self.emit("ticket.created", ticket="T-0004")  # for a fault that they have found
        self.assertNotIn("play demo T-0002", self.now())

    def test_a_part_is_asked_about_in_the_same_form_as_its_last_ticket_to_play(self):
        self.mark("slice", done=False, only=["controls", "one-round"])
        self.ticket("T-0001", "done", part="controls")
        self.ticket("T-0002", "ready", title="Is it fun", kind="playtest", part="controls")
        self.assertIn('"about": ["demo T-0002"]', self.one("play")["how"])  # in the second stage the card of the gate asks that
        self.gate("slice", "approve")
        self.assertIn('"about": ["demo T-0002", "demo controls"]', self.one("play")["how"])
        self.ticket("T-0003", "ready", part="controls", request="R-0009")
        self.assertIn('"about": ["demo T-0002"]', self.one("play")["how"])

    def test_a_part_of_a_later_stage_is_not_called_done_beside_its_ticket_to_play(self):
        later = next(p for p, stage in self.parts.items() if stage == "milestone")
        self.mark("milestone", done=False, only=[later])
        self.ticket("T-0001", "done", part=later)
        self.ticket("T-0002", "ready", title="Is it fun", kind="playtest", part=later)
        self.assertIn('"about": ["demo T-0002"]', self.one("play")["how"])

    def test_a_game_with_a_real_piece_is_offered_what_every_new_game_has(self):
        key = "request demo what-new-games-have"
        with mock.patch.object(whats_next.older, "to_offer", return_value=list(whats_next.older.OFFERS)):
            self.ticket("T-0001", "done", kind="sketch")
            self.ticket("T-0002", "building")
            self.assertNotIn(key, self.now(), "it gets this with its first piece")
            self.ticket("T-0002", "done")
            self.assertIn(key, self.now())
            text = self.one("request")["text"]
            places = [text.index(what) for _, _, what, _ in whats_next.older.OFFERS]  # the look first, for that is what they ask for most, and then all the rest that the game lacks
            self.assertEqual(places, sorted(places))
            self.assertLess(text.index("a look of your choice"), text.index("a pause with settings"))
        self.assertNotIn(key, self.now(), "it has all, or they were asked")

    def test_a_draft_of_a_request_is_finished_and_one_that_is_ready_waits_for_the_person(self):
        rid = self.new()
        self.assertIn("request demo " + rid, self.now())
        self.fill(rid)
        got = self.items()
        self.assertNotIn("request", [i["kind"] for i in got["now"]])
        self.assertEqual([(i["key"], i["title"], i["how"]) for i in got["waits"]], [("request demo " + rid, "Demo Game", "")])

    def test_a_draft_that_they_leave_for_now_is_named_again_when_something_new_is_in_the_game(self):
        """It was on the list again at once, and they were asked the same once more. An answer that says more is worked in at once, though."""
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        rid = self.new()
        self.experiment("E-0001", "draft", variants=[])
        both = ["request demo " + rid, "experiment demo E-0001"]
        self.settle("demo " + rid, "demo E-0001")
        self.assertEqual(self.now(), both)
        qid = question.ask("demo", {"title": "And this?", "about": ["demo " + rid, "demo E-0001"], "then": "do it", "fields": [
            {"id": "go", "label": "Well?", "choices": [{"id": "now", "label": "Now"}, {"id": "later", "label": "Leave it for now"}]}]})
        question.answer(qid, {"go": {"choice": "later", "words": ""}})
        question.close(qid, "it stays as it is")
        self.assertEqual(self.now(), ["next demo next"])
        self.assertIn("They have left %s and E-0001 for now" % rid, self.one("next")["how"])
        self.assertIn("such as %s" % rid.lower(), self.one("next")["how"])
        self.assertIn('"demo %s", "demo E-0001"' % rid, self.one("next")["how"])
        self.ticket("T-0001", "done")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertEqual(self.now(), both)

    def test_what_is_left_for_now_in_a_form_about_more_does_not_leave_the_rest(self):
        """They said "go on" about their wish and "later" about something else in the same form: the wish was left too, and the game stood still."""
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        rid = self.new()
        self.ticket("T-0009", "blocked")
        choices = [{"id": "now", "label": "Go on with it"}, {"id": "later", "label": "Leave it for now"}]
        for field, wish_, other, named in (("wish", "now", "later", True), (rid.lower(), "now", "later", True),
                                           (rid.lower(), "later", "now", False), ("wish", "later", "later", False)):
            qid = question.ask("demo", {"title": "And now?", "about": ["demo next", "demo T-0009", "demo " + rid], "then": "do it", "fields": [
                {"id": field, "label": "Your wish?", "choices": choices}, {"id": "piece", "label": "The piece?", "choices": choices}]})
            question.answer(qid, {field: {"choice": wish_, "words": ""}, "piece": {"choice": other, "words": ""}})
            question.close(qid, "done")
            self.assertEqual("request demo " + rid in self.now(), named, (field, wish_, other))

    def test_a_wish_that_has_to_wait_comes_back_by_itself(self):
        """It was named all the time, and rang the bell again and again although nothing could be done about it."""
        self.slice()
        self.ticket("T-0001", "ready")
        self.ticket("T-0002", "ready")
        rid = self.new()
        self.put(rid, dict(self.read(rid), waits_for=["T-0001", "T-0002"]))
        item = "request demo " + rid
        self.assertNotIn(item, self.now())
        self.ticket("T-0001", "done")
        self.assertNotIn(item, self.now())
        self.ticket("T-0002", "blocked")
        self.assertNotIn(item, self.now())
        self.ticket("T-0002", "blocked", given_up=True)
        self.assertIn(item, self.now())
        self.experiment("E-0001", "ran", shortlist=["a"], request_ref=rid)
        self.assertNotIn(item, self.now())
        self.experiment("E-0001", "decided", shortlist=["a"], decision={"choice": "none", "reason": "r"}, request_ref=rid)
        self.assertIn(item, self.now())

    def test_a_wish_that_waits_for_what_another_request_builds_now_waits_for_that(self):
        """It came back at once, for a ticket that was put aside when its request was replaced. What replaced it was not built yet."""
        self.slice()
        old, new, waits = self.approved(), self.new(), self.new()
        self.put(waits, dict(self.read(waits), waits_for=["T-0001"]))
        self.assertNotIn("request demo " + waits, self.now())
        self.fill(new, supersedes=old)
        self.assertEqual(self.cli("approve", "--project-dir", str(self.game), new)[0], 0)
        listed = lambda: next(r for r in self.view()["game"]["demo"]["requests"]["list"] if r["id"] == waits)
        self.assertEqual((listed()["waits_for"], listed()["waited_for"]), (["T-0003"], ["T-0001"]))
        self.assertNotIn("request demo " + waits, self.now())
        self.ticket("T-0003", "done", request=new)
        self.assertIn("request demo " + waits, self.now())

    def test_a_wish_that_waits_for_something_put_off_is_named_when_nothing_else_is(self):
        """The game had nothing open then, as the list said, and the wish was forgotten."""
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        rid = self.new()
        self.put(rid, dict(self.read(rid), waits_for=["T-0001"]))
        self.ticket("T-0001", "blocked")
        self.settle("demo T-0001")
        how = self.one("next")["how"]
        self.assertIn("%s waits for T-0001" % rid, how)
        self.assertIn('"demo %s"' % rid, how)
        exp = self.experiment("E-0001", "approved", request_ref=rid)
        self.ticket("T-0001", "done", kind="playtest")
        self.tuning(exp, paddle_speed=800)
        self.settle("demo E-0001")
        how = self.one("next")["how"]
        self.assertIn("%s waits for E-0001" % rid, how)
        self.assertNotIn("nothing waits", how)

    def test_with_a_no_to_a_wish_goes_the_plan_of_an_experiment_that_was_opened_for_it(self):
        """The page went on asking "Shall this be tried?" about something that they did not want."""
        for more in ([], ["--reason", "not now"], None):
            rid = self.new()
            self.fill(rid)
            for eid, status in (("E-0001", "draft"), ("E-0002", "approved")):
                self.experiment(eid, status, request_ref=rid)
            self.experiment("E-0003", "draft")
            self.assertIn("trial demo E-0001", [i["key"] for i in self.items()["waits"]])
            with a_run() if more is None else contextlib.nullcontext():
                more = ["--answer", answered("demo", "demo " + rid)] if more is None else more
                self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid, *more)[0], 0)
            got = [i["key"] for i in self.items()["waits"]]
            self.assertEqual([k for k in got if "E-" in k], ["trial demo E-0003"])
            self.assertEqual([x["status"] for x in self.view()["game"]["demo"]["experiments"]["list"]], ["draft", "approved", "abandoned"])

    def test_a_wish_whose_ticket_was_given_up_says_so_when_it_comes_back(self):
        """Else a proposal comes for "only when there are cars", in a game that gets no cars."""
        self.slice()
        self.ticket("T-0001", "done")
        self.ticket("T-0002", "blocked", given_up=True)
        rid = self.new()
        self.put(rid, dict(self.read(rid), waits_for=["T-0001", "T-0002"]))
        self.assertIn("It waited for T-0002, which was given up", self.one("request")["how"])
        self.put(rid, dict(self.read(rid), waits_for=["T-0001"]))
        self.assertNotIn("It waited for", self.one("request")["how"])

    def test_a_wish_that_a_pick_has_answered_is_not_written_out_as_if_nothing_had_happened(self):
        """They had picked how fast it is, and the page said that the studio writes out their wish "faster" for a yes or no."""
        rid = self.new(ask="faster")
        for choice, says in (("a", "They have picked a in E-0001 for it"), ("none", "They have picked none in E-0001 for it")):
            self.experiment("E-0001", "decided", shortlist=["a"], decision={"choice": choice, "reason": "r"}, request_ref=rid)
            got = self.one("request")
            self.assertEqual(got["text"], 'See what is left of your wish "faster" after what you have picked')
            self.assertIn(says, got["how"])
            self.assertIn('"about": ["demo %s"]' % rid, got["how"])

    def test_what_was_not_good_enough_is_not_forgotten_after_a_no_to_what_was_to_mend_it(self):
        """The list said that nothing was open, and the ticket kept its part and its stage open for ever."""
        self.slice()
        self.mark("slice")
        self.mark("slice", done=False, only=["controls"])
        self.ticket("T-0001", "done", part="controls")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.ticket("T-0002", "backlog", kind="playtest", part="controls")
        self.assertIn("play demo T-0002", self.now())
        self.settle("demo T-0002", "demo controls")
        rid = self.new()
        self.fill(rid, part="controls")
        self.assertEqual(self.cli("reject", "--project-dir", str(self.game), rid)[0], 0)
        self.assertEqual(self.now(), ["next demo next"])
        how = self.one("next")["how"]
        self.assertIn("They were not content with T-0002", how)
        self.assertIn('"demo T-0002"', how)
        self.assertNotIn("Nothing is open", how)

    def test_a_wish_that_waits_for_a_playing_does_not_hold_it_back(self):
        """Each waited for the other after a first \"not yet\"."""
        self.slice()
        self.ticket("T-0001", "done", part="controls")
        self.ticket("T-0002", "backlog", kind="playtest", part="controls")
        self.settle("demo T-0002")
        rid = self.new()
        self.put(rid, dict(self.read(rid), part="controls"))
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertNotIn("play demo T-0002", self.now())
        self.put(rid, dict(self.read(rid), waits_for=["T-0002"]))
        self.assertIn("play demo T-0002", self.now())

    def test_an_experiment_is_finished_run_and_put_into_the_game(self):
        self.ticket("T-0001", "ready", kind="tuning", experiment="E-0003")
        self.experiment("E-0001", "draft")
        self.experiment("E-0002", "approved")
        exp = self.experiment("E-0003", "decided", shortlist=["a"], decision={"choice": "a", "reason": "r"}, ticket="T-0001")
        self.experiment("E-0004", "decided", shortlist=["a"], decision={"choice": "none", "reason": "r"})
        self.experiment("E-0005", "ran", shortlist=["a"])
        view = self.view()
        for x in view["game"]["demo"]["experiments"]["list"]:
            self.assertEqual(x["problem"], "")
            x["ready"] = False
        self.assertEqual([i["key"] for i in whats_next.items(view)["now"]][-4:], ["pick demo E-0003", "try demo E-0002", "experiment demo E-0001", "parts demo slice"])
        self.assertIn("The skill run-experiment", next(i for i in whats_next.items(view)["now"] if i["kind"] == "experiment")["how"])
        view["game"]["demo"]["experiments"]["list"][-1]["ready"] = True
        self.assertNotIn("experiment demo E-0001", [i["key"] for i in whats_next.items(view)["now"]])

    def test_a_yes_and_a_pick_that_count_no_more_are_told_to_the_person_once(self):
        self.ticket("T-0001", "ready", kind="tuning", experiment="E-0002")
        self.experiment("E-0001", "approved")
        exp = self.experiment("E-0002", "decided", shortlist=["a"], decision={"choice": "a", "reason": "r"}, ticket="T-0001")
        self.experiment("E-0003", "draft")
        self.tuning(exp, paddle_speed=800)  # other numbers went into the game

        def named():
            view = self.view()
            next(x for x in view["game"]["demo"]["experiments"]["list"] if x["id"] == "E-0003")["ready"] = False
            return [i for i in whats_next.items(view)["now"] if i["kind"] in ("pick", "try", "experiment")]
        self.assertEqual([i["key"] for i in named()], ["pick demo E-0002", "try demo E-0001", "experiment demo E-0003"])
        for i in named():
            self.assertTrue(i["text"].startswith("Ask you what becomes of the experiment") and "question.py ask" in i["how"], i)
            self.assertRegex(i["how"], r'The choice to give it up has "decides": \["give-up %s"\]' % i["ids"][0])
        self.assertIn('"about": ["demo E-0002", "demo T-0001"]', named()[0]["how"])
        self.settle("demo E-0001", "demo E-0002", "demo E-0003")
        self.assertEqual(named(), [])

    def test_an_experiment_that_fits_no_more_and_the_wish_it_was_opened_for_are_one_question(self):
        rid = self.new()
        exp = self.experiment("E-0001", "draft", request_ref=rid)
        self.tuning(exp, paddle_speed=800)
        how = self.one("experiment")["how"]
        self.assertIn('"about": ["demo E-0001", "demo %s"]' % rid, how)
        self.assertIn("what becomes of %s then" % rid, how)
        self.assertIn("in the field %s" % rid.lower(), how)
        self.put(rid, dict(self.read(rid), status="rejected"))
        self.assertNotIn(rid, self.one("experiment")["how"])

    def test_a_pick_that_did_not_count_does_not_hide_that_the_game_refused_the_plan(self):
        """Both stand in the log as experiment.refused, and the page offered the plan again that the game had not taken."""
        self.slice()
        exp = self.experiment("E-0001", "draft")
        self.emit("experiment.refused", data={"experiment": "E-0001", "plan": experiment._fingerprint(exp), "reason": "too fast", "changed": False})
        self.assertEqual(self.call(experiment.decide, self.game, "E-0001", "a", "I like it", "0" * 12)[0], 1)
        self.assertIn("Mend the plan", self.one("experiment")["text"])

    def test_a_run_that_was_cut_off_before_its_versions_were_chosen_goes_on(self):
        """The page can offer nothing to play or to pick then, and says that the studio has still to choose."""
        self.experiment("E-0001", "ran", shortlist=[])
        self.assertIn("experiment.py shortlist", self.one("try")["how"])
        self.experiment("E-0001", "ran", shortlist=["a"])
        self.assertNotIn("try demo E-0001", self.now())

    def test_a_pick_that_was_put_in_and_not_checked_yet_is_carried_to_its_end(self):
        self.ticket("T-0001", "building", kind="tuning", experiment="E-0001")
        self.experiment("E-0001", "decided", shortlist=["a"], decision={"choice": "a", "reason": "r"}, ticket="T-0001")
        view = self.view()
        view["game"]["demo"]["experiments"]["list"][0].update(applied=True, changed=True)
        self.assertIn("pick demo E-0001", [i["key"] for i in whats_next.items(view)["now"]])
        view["game"]["demo"]["tickets"]["list"][0]["stage"] = "done"
        self.assertNotIn("pick demo E-0001", [i["key"] for i in whats_next.items(view)["now"]])


class LineTests(NextBase):
    """Tickets that were begun on one another (`worktree.py create --after`): who is named when, so that nobody is woken for nothing."""
    def setUp(self):
        super().setUp()
        self.slice()
        for tid in ("T-0001", "T-0002", "T-0003"):
            self.ticket(tid, "building", title=tid)

    def begun(self, tid, after=""):
        self.emit("ticket.copied", ticket=tid, data={"goes_on": False, **({"after": after} if after else {})})

    def qa_saved(self, tid):
        self.emit("ticket.saved", ticket=tid, actor="qa")

    def on(self):
        """(the tickets to go on with, how)."""
        found = [i for i in self.items()["now"] if i["kind"] == "carry-on"]
        return (found[0]["ids"], found[0]["how"]) if found else ([], "")

    def test_a_ticket_whose_tests_are_there_waits_until_the_one_before_it_is_handed_over(self):
        self.begun("T-0001")
        self.qa_saved("T-0001")
        self.begun("T-0002", "T-0001")
        self.begun("T-0003", "T-0002")
        ids, how = self.on()
        self.assertEqual(ids, ["T-0001", "T-0002", "T-0003"], "the tests of each can be written")
        self.assertIn("T-0002 was begun on T-0001, which is not in the game yet. Now it gets its tests", how)
        self.qa_saved("T-0002")
        self.qa_saved("T-0003")
        self.assertEqual(self.on()[0], ["T-0001"])
        for stage in worktree.MAY_LAND:
            self.ticket("T-0001", stage)
            ids, how = self.on()
            self.assertEqual(ids, ["T-0001", "T-0002"])
            self.assertIn("T-0002 was begun on T-0001, which is handed over: first `worktree.py update`, then its builder", how)
        self.ticket("T-0001", "building")
        self.assertEqual(self.on()[0], ["T-0001"], "it was sent back")

    def test_the_builder_of_the_next_one_begins_when_the_rules_of_this_one_are_green(self):
        self.ticket("T-0003", "backlog")
        self.begun("T-0001")
        self.begun("T-0002", "T-0001")
        self.qa_saved("T-0002")
        self.emit("ticket.saved", ticket="T-0001", actor="builder", data={"message": "T-0001: half of it", "commit": "a" * 40})
        self.assertEqual(self.on()[0], ["T-0001"])
        self.emit("ticket.saved", ticket="T-0001", actor="builder", data={"message": "T-0001: " + worktree.GREEN, "commit": "a" * 40})
        ids, how = self.on()
        self.assertEqual(ids, ["T-0001", "T-0002"])
        self.assertIn("its rules are green. When the files of T-0002 are its own: first `worktree.py update`, then its builder. Else it waits", how)
        self.emit("ticket.moved", ticket="T-0001", data={"from": "qa", "to": "building"})
        self.assertEqual(self.on()[0], ["T-0001"], "it was sent back")

    def test_what_changes_the_whole_game_does_not_wait_for_a_ticket_that_waits_for_it(self):
        """It was blocked, the person has answered, and the next one has its tests already: each would wait for the other."""
        rid = self.approved()
        offer = mock.patch.object(whats_next.older, "is_offer", lambda req: bool(req) and req["id"] == rid)
        offer.start()
        self.addCleanup(offer.stop)
        self.ticket("T-0004", "ready", request=rid, kind="godot-test")  # the one that the request made
        self.ticket("T-0001", "ready")
        self.ticket("T-0003", "done")
        self.begun("T-0002", "T-0004")
        self.qa_saved("T-0002")
        self.assertEqual(self.one("build")["ids"], ["T-0004"])

    def test_one_that_is_handed_over_itself_is_looked_at_at_once_and_then_waits_until_the_one_before_it_is_in_the_game(self):
        """Two finished tickets stood still for 16 and 18 minutes."""
        self.begun("T-0001")
        self.begun("T-0002", "T-0001")
        self.qa_saved("T-0002")
        self.ticket("T-0003", "backlog")
        self.ticket("T-0002", "review")
        for stage in ("building", "qa"):
            self.ticket("T-0001", stage)
            ids, how = self.on()
            self.assertEqual(ids, ["T-0001", "T-0002"])
            self.assertIn("which is not in the game yet: first `worktree.py update`, then its step 5 without `verify`", how)
        self.ticket("T-0002", "qa")
        self.assertEqual(self.on()[0], ["T-0001"])
        self.emit("ticket.landed", ticket="T-0001")
        self.ticket("T-0001", "done")
        ids, how = self.on()
        self.assertEqual(ids, ["T-0002"])
        self.assertIn("T-0002 was begun on T-0001, which is in the game: first `worktree.py update`", how)

    def test_what_was_begun_on_a_blocked_ticket_waits_with_it_and_goes_on_when_that_was_given_up(self):
        self.begun("T-0002", "T-0001")
        self.qa_saved("T-0002")
        self.ticket("T-0003", "backlog")
        self.ticket("T-0001", "blocked")
        self.assertEqual(self.on()[0], [])
        self.assertIn(". T-0002 waits with it", self.one("blocked")["how"])
        self.ticket("T-0001", "blocked", given_up=True)
        ids, how = self.on()
        self.assertEqual(ids, ["T-0002"])
        self.assertIn("which was given up. `worktree.py update` says what becomes of it", how)

    def test_a_whole_line_waits_for_its_first_ticket_when_that_is_blocked_or_given_up(self):
        self.begun("T-0002", "T-0001")
        self.begun("T-0003", "T-0002")
        self.qa_saved("T-0002")
        self.qa_saved("T-0003")
        self.ticket("T-0002", "review")
        self.ticket("T-0001", "blocked")
        self.assertEqual(self.on()[0], [])
        self.assertIn(". T-0002 waits with it. T-0003 waits with it", self.one("blocked")["how"])
        self.ticket("T-0001", "blocked", given_up=True)
        self.assertEqual(self.on()[0], ["T-0002"], "what T-0003 stands on still has the work that was given up")
        self.emit("ticket.landed", ticket="T-0002")
        self.ticket("T-0002", "done")
        self.assertEqual(self.on()[0], ["T-0003"])

    def test_the_tests_of_the_next_one_begin_while_this_one_is_built(self):
        self.ticket("T-0002", "ready")
        self.ticket("T-0003", "ready")
        self.begun("T-0001")
        self.assertNotIn("--after", self.one("build")["how"], "its own tests are not there")
        self.qa_saved("T-0001")
        self.assertRegex(self.one("build")["how"], r"One that has to wait for T-0001 gets its copy and its tests now: python tools/worktree\.py create --project-dir "
                                                   r"(?!%).+ <its id> --after T-0001\n")
        self.ticket("T-0002", "building")
        self.begun("T-0002", "T-0001")
        self.qa_saved("T-0002")
        self.assertIn("--after T-0002\n", self.one("build")["how"])
        self.ticket("T-0003", "building")
        self.begun("T-0003", "T-0002")
        self.qa_saved("T-0003")
        self.ticket("T-0004", "ready")
        self.assertNotIn("build", [i["kind"] for i in self.items()["now"]], "three are in the line, and a fourth begins when one has landed")


class StageTests(NextBase):
    def test_nothing_is_built_before_the_person_has_said_yes_to_the_plan(self):
        self.slice(planned=False)
        self.assertEqual((self.now(), self.one("plan")["text"]), (["plan demo plan"], "Write the plan of your game"))
        self.ticket("T-0001", "backlog")
        self.ticket("T-0002", "ready")  # the tech lead moves them there itself
        self.assertEqual((self.now(), self.one("plan")["text"]), (["plan demo plan"], "Show you the plan of your game"))
        qid = self.ask("demo plan")
        self.assertEqual(self.now(), [])
        self.answer(qid, "no")
        self.assertEqual(self.now(), ["answered demo " + qid])  # what they said may be no yes
        again = self.ask("demo plan", title="And now?")
        question.close(qid, "changed")
        self.assertEqual(self.now(), [])
        self.answer(again)
        question.close(again, "it is built")
        self.assertEqual(self.now()[:2], ["build demo T-0002", "sort demo T-0001"])

    def test_with_the_plan_they_read_which_numbers_were_chosen_for_them(self):
        """How fast and how hard it is stood in the rules alone, and nobody told them that it can be tried out."""
        self.slice(planned=False)
        for _ in range(2):  # before it is written, and when it is there
            self.assertRegex(self.one("plan")["how"], r"which numbers in it they will feel, .* tried out later\n")
            self.ticket("T-0001", "backlog")

    def test_a_yes_that_was_typed_in_an_ordinary_conversation_is_not_asked_for_again(self):
        """It was written nowhere, and a run that began in the evening waited all night for a yes that it had."""
        self.slice(planned=False)
        self.ticket("T-0001", "backlog")
        self.assertIn("plan demo plan", self.now())
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s-1"):  # as step 8 of /gate says
            fc.note_guards("s-1")
            self.settle("demo plan")
        with a_run():
            self.assertEqual(self.now()[0], "sort demo T-0001")

    def test_an_answer_that_was_no_yes_is_none_when_its_question_is_closed(self):
        """Else a conversation that forgets to ask anew would have everything built that the person wanted to be different."""
        self.slice(planned=False)
        self.ticket("T-0001", "ready")
        qid = self.ask("demo plan")
        self.answer(qid, "no")
        question.close(qid, "changed")
        self.assertEqual(self.now(), ["plan demo plan"])
        self.assertIn("python tools/question.py show " + qid, self.one("plan")["how"])
        self.ticket("T-0002", "done")  # nor does work that was begun make a yes of it
        self.assertEqual(self.now(), ["plan demo plan"])
        self.settle("demo plan")
        self.assertIn("build demo T-0001", self.now())

    def test_a_yes_holds_longer_than_the_page_lists_its_question(self):
        self.slice()
        self.ticket("T-0001", "ready")

        def named():
            return [i["key"] for i in whats_next.items(dict(self.view(), questions=[]))["now"]]  # closed more than a week ago
        self.assertIn("build demo T-0001", named())
        self.emit("project.created")  # a new game with the old name has no yes yet
        self.mark("concept")
        self.gate("concept", "approve")
        self.assertIn("plan demo plan", named())
        self.assertNotIn("build demo T-0001", named())

    def test_a_game_that_is_being_built_already_has_its_plan(self):
        self.slice(planned=False)
        self.ticket("T-0001", "done")
        self.ticket("T-0002", "ready")
        self.assertIn("build demo T-0002", self.now())

    def test_a_version_that_was_picked_in_the_first_stage_is_no_yes_to_a_plan(self):
        """Its ticket is done before there is any plan, and everything else would be built then without a word of the person's."""
        self.slice(planned=False)
        self.experiment("E-0001", "decided", ticket="T-0001", decision={"choice": "a", "reason": "it felt right"})
        self.ticket("T-0001", "done", kind="tuning", experiment="E-0001")
        self.ticket("T-0002", "ready")
        self.assertIn("plan demo plan", self.now())
        self.assertNotIn("build demo T-0002", self.now())
        with a_run():
            code, _, err = self.call(ticket.main, ["move", "--project-dir", str(self.game), "T-0002", "building"])
        self.assertEqual((code, "has not said yes to its plan" in err), (1, True), err)

    def test_the_ticket_of_a_fault_is_no_plan(self):
        """The person found a fault, or something broken, before the plan was written. They would be asked for a yes to a plan that is not there."""
        self.slice(planned=False)
        self.ticket("T-0001", "backlog", title="The wall is broken")
        empty = "# Spec: {{title}}\n\n## 1. Simulation model\n<!-- List every field. -->\n"
        (self.root / "templates" / "docs" / "spec.md").write_text(empty, encoding="utf-8")
        spec = self.game / "docs" / "spec.md"
        spec.parent.mkdir(exist_ok=True)
        spec.write_text(empty.replace("{{title}}", "Demo Game"), encoding="utf-8")
        self.assertEqual(self.one("plan")["text"], "Write the plan of your game")
        spec.write_text(empty + "The ball falls.\n", encoding="utf-8")
        self.assertEqual(self.one("plan")["text"], "Show you the plan of your game")
        self.assertIn("cut off", self.one("plan")["how"])

    def test_the_first_stage_ends_in_its_gate(self):
        self.mark("concept")
        self.assertEqual(self.now(), ["gate demo concept"])
        self.gate("concept")
        got = self.items()
        self.assertEqual(([i["key"] for i in got["now"]], [i["key"] for i in got["waits"]]), ([], ["gate demo concept"]))

    def test_a_wish_that_got_its_yes_in_the_first_stage_does_not_hold_the_stage_up(self):
        """Nothing is built before the plan, and there is no plan before the gate. So its tickets waited for the gate, and the gate for them."""
        self.mark("concept")
        self.approved()
        self.assertEqual(self.now(), ["gate demo concept"])
        self.gate("concept", "approve")
        self.assertEqual((self.now(), self.one("plan")["text"]), (["plan demo plan"], "Write the plan of your game"))
        self.settle("demo plan")
        self.assertIn("sort demo T-0001", self.now())

    def test_after_a_no_to_a_part_the_same_is_not_put_before_them_again(self):
        self.slice()
        self.mark("slice")
        self.mark("slice", done=False, only=["controls"])
        self.assertNotIn("They said no", self.one("start")["how"])
        rid = self.new()
        self.put(rid, dict(self.fill(rid), part="controls"))
        self.assertEqual(self.now(), [])
        self.cli("reject", "--project-dir", str(self.game), rid)
        self.assertIn("They said no to %s: first ask what they want of controls instead" % rid, self.one("start")["how"])
        self.settle("demo controls")
        self.assertNotIn("They said no", self.one("start")["how"])
        self.ticket("T-0001", "blocked", part="controls", given_up=True)
        self.emit("ticket.moved", ticket="T-0001", data={"to": "blocked", "given_up": True})
        self.assertIn("They said no to T-0001", self.one("start")["how"])

    def test_what_they_said_with_that_no_is_named_so_that_nobody_asks_for_it_again(self):
        self.slice()
        self.mark("slice")
        self.mark("slice", done=False, only=["controls"])
        rid = self.new()
        self.put(rid, dict(self.fill(rid), part="controls"))
        self.cli("reject", "--project-dir", str(self.game), rid, "--reason", "Not now,\n100% sure")
        self.assertIn('They said no to %s with the words "Not now, 100%% sure": first ask' % rid, self.one("start")["how"])

    def test_a_note_that_came_with_a_yes_is_named_where_the_next_stage_begins(self):
        self.mark("concept")
        self.gate("concept", "approve", note="Only one river, please.")
        self.assertIn('"Only one river, please."', self.one("plan")["how"])
        self.assertRegex(self.one("plan")["how"], r"[^.]\. With their yes .* about that one\. Nothing is built before the yes")
        self.settle("demo plan")
        self.mark("slice", needed="later")
        self.mark("slice", done=False, only=["controls"])
        self.assertEqual(["Only one river" in self.one(kind)["how"] for kind in ("parts", "start")], [True, False])
        self.settle("demo slice")
        self.assertIn("Only one river", self.one("start")["how"])
        self.gate("slice", "approve")
        self.assertNotIn("before they said", self.one("parts")["how"])

    def test_a_note_beside_each_of_the_four_yeses_is_named_afterwards(self):
        """A stage without anything to decide or to begin went to its gate, and nobody read the note. After the last one nobody ever did."""
        self.settle("demo plan")
        for n, stage in enumerate(map_schema.STAGES):
            self.mark(stage)
            self.assertEqual(self.one("gate")["text"], "Get everything together, so that you can say yes or no to " + (
                "the idea of your game", "the first short piece of your game, which you can play from start to finish",
                "your whole game while it is still rough", "your finished game before other people get it")[n])
            if n:
                self.assertIn('"Note %d"' % (n - 1), self.one("gate")["how"])
            self.gate(stage, "approve", note="Note %d" % n)
        self.assertEqual(self.now(), ["next demo next"])
        self.assertIn('With their yes to the last stage they said: "Note 3"', self.one("next")["how"])
        self.settle("demo next")
        self.ticket("T-0001", "done")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertNotIn("Note", self.one("next")["how"])

    def test_what_the_game_has_already_is_asked_about_in_the_same_form_as_what_is_to_be_begun(self):
        """That each river is faster was in the first version. It took a card of its own, in front of six requests that waited."""
        self.slice()
        self.mark("slice")
        self.mark("slice", done=False, only=["controls"])
        self.assertIn("the same form asks whether it is done like this", self.one("start")["how"])
        self.assertEqual(self.one("start")["text"], 'Begin with: "Controls that feel right"', "without the signs two such titles read as one endless sentence")

    def test_what_every_new_game_has_is_one_click_and_a_game_from_before_is_asked_as_ever(self):
        self.slice()
        self.mark("slice")
        self.gate("slice", "approve")
        files = [self.game / "Assets" / "Game" / name for name in ("Frame.cs", "Best.cs")]
        for path in files:
            path.rename(path.with_suffix(".away"))
        for said in ("already", "Nothing has to be built"):
            self.assertNotIn(said, self.one("parts")["how"])
        for path in files:
            path.with_suffix(".away").rename(path)
        whole = 'Nothing has to be built for %s: one field with the choice "What is there is enough"'
        self.assertIn("In the game already is a part of first-minute, menus, music-and-sound and saved-progress", self.one("parts")["how"])
        self.assertIn(whole % "menus and saved-progress", self.one("parts")["how"])
        self.mark("milestone", needed="no")
        self.mark("milestone", done=False, only=["menus"])
        self.assertIn(whole % "menus", self.one("start")["how"])

    def test_a_part_of_an_earlier_stage_that_they_want_after_all_is_begun(self):
        self.slice()
        self.mark("slice")
        self.mark("slice", needed="later", only=["controls"])
        self.gate("slice", "approve")
        self.mark("milestone")
        self.assertEqual(self.now(), ["gate demo milestone"])
        self.mark("slice", done=False, only=["controls"])
        self.assertEqual(self.now(), ["start demo controls"])

    def test_a_stage_goes_from_its_parts_to_its_gate(self):
        self.slice()
        self.assertEqual(self.now(), ["parts demo slice"])
        self.settle("demo slice")
        self.assertEqual(self.now(), ["next demo next"])  # they may leave a part undecided, and are not asked the same again at once
        self.mark("slice", done=False, only=["controls", "one-round"])
        self.assertEqual(self.now(), ["start demo controls one-round"])
        self.ticket("T-0001", "building", part="controls")
        self.assertEqual(self.now(), ["carry-on demo T-0001", "start demo one-round"])
        self.ticket("T-0001", "done", part="controls")
        self.mark("slice", only=["one-round"])
        self.assertEqual(self.now(), ["gate demo slice"])  # its card asks whether the controls are good enough
        self.settle("demo controls")
        self.assertEqual(self.now(), ["next demo next"])  # "not yet": the same question does not come back before something new is there
        self.mark("slice", only=["controls"])
        self.assertEqual(self.now(), ["gate demo slice"])

    def test_the_gate_waits_for_open_work_that_belongs_to_no_part(self):
        self.slice()
        self.mark("slice")
        self.assertEqual(self.now(), ["gate demo slice"])
        self.ticket("T-0001", "blocked")
        self.ask("demo T-0001")
        self.assertEqual(self.now(), [])
        self.ticket("T-0001", "done")
        self.assertEqual(self.now(), ["gate demo slice"])
        self.fill(self.new())
        self.assertEqual(self.now(), [])

    def test_a_stage_that_was_sent_back_is_gone_through_once(self):
        self.slice()
        self.mark("slice")
        self.gate("slice", "reject", note="too fast\nand too loud")
        self.assertEqual(self.now(), ["sent-back demo slice"])
        self.assertIn("too fast and too loud", self.one("sent-back")["how"])
        qid = self.ask("demo slice")
        self.assertEqual(self.now(), [])
        self.answer(qid)
        rid = self.new()
        question.close(qid, "a request")
        self.assertEqual(self.now(), ["request demo " + rid])

    def test_after_a_no_the_same_gate_comes_only_when_something_has_changed(self):
        """Every part was still marked done, so the same decision would have been asked for at once."""
        self.slice()
        self.mark("slice")
        self.gate("slice", "reject", note="too fast")
        self.settle("demo slice")
        self.assertEqual(self.now(), ["next demo next"], "they have said something about it, and nothing was made of that")
        self.assertIn('They have sent this stage back with the words "too fast", and nothing in the game has changed since', self.one("next")["how"])
        rid = self.new()
        self.fill(rid)
        self.assertEqual(self.now(), [], "a draft waits for them")
        self.cli("reject", "--project-dir", str(self.game), rid)
        self.assertEqual(self.now(), ["next demo next"])
        self.settle("demo next")
        self.assertEqual(self.now(), [], "asked once")
        self.ticket("T-0001", "done")
        self.emit("ticket.moved", ticket="T-0001", data={"to": "done"})
        self.assertEqual(self.now(), ["gate demo slice"])
        self.gate("slice", "reject")
        self.settle("demo slice")
        self.assertEqual(self.now(), ["next demo next"])
        self.emit("map.done", "sound: done for the slice stage", actor="human", data={"part": "sound"})
        self.assertEqual(self.now(), ["gate demo slice"], "their own word about a part")

    def test_after_a_no_to_the_idea_their_answer_is_the_change(self):
        """Nothing is built in the first stage: what they say goes onto their pages."""
        self.mark("concept")
        self.gate("concept", "reject", note="more rivers")
        self.assertEqual(self.now(), ["sent-back demo concept"])
        self.settle("demo concept")
        self.assertEqual(self.now(), ["gate demo concept"])

    def test_what_was_made_of_a_wish_does_not_answer_the_note_at_the_gate(self):
        """A wish and a bug are taken up first. The note would be forgotten if what comes of them counted."""
        self.slice()
        self.mark("slice")
        wid = wish.make("demo", "a red ball")
        self.gate("slice", "reject", note="too fast")
        self.fill(self.new())
        self.assertIn("sent-back demo slice", self.now())
        wish.take(wid, "you get a request")
        self.assertIn("sent-back demo slice", self.now())
        self.emit("bug.reported", "20261231-101010: it stuck", actor="human", data={"bundle": "20261231-101010"})
        self.ticket("T-0001", "done", title="Fix 20261231-101010: it stuck")
        self.emit("ticket.created", ticket="T-0001")
        self.assertIn("sent-back demo slice", self.now())
        self.fill(self.new())
        self.assertNotIn("sent-back demo slice", self.now())

    def test_a_note_at_the_gate_is_not_forgotten_when_much_else_has_happened(self):
        """After fifty lines of other work the note was off the list, and the same gate was asked for again."""
        self.slice()
        self.mark("slice")
        self.gate("slice", "reject", note="too fast")
        for n in range(studio_view.RECENT + 5):
            self.emit("ticket.moved", ticket="T-0001", data={"to": "ready"})
        self.assertEqual(self.now(), ["sent-back demo slice"])

    def test_a_stopped_game_has_only_the_persons_words(self):
        self.slice()
        self.ticket("T-0001", "building")
        self.gate("slice", "kill")
        self.assertEqual(self.now(), [])
        qid = self.ask()
        self.answer(qid)
        wid = wish.make("demo", "bring it back")
        self.assertEqual(self.now(), ["answered demo " + qid, "wish demo " + wid])

    def test_a_held_studio_only_saves(self):
        self.answer(self.ask())
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        view["run"]["paused"] = ago(seconds=1)
        self.assertEqual([i["key"] for i in whats_next.items(view)["now"]], ["save"])

    def test_a_game_whose_history_or_files_cannot_be_read_gets_no_stage(self):
        self.mark("concept")
        (self.game / "requests" / "R-0001.json").write_text("{", encoding="utf-8")
        self.assertEqual((self.now(), self.one("next")["text"]), (["next demo next"], "Find out what holds your game back"))
        self.assertRegex(self.one("next")["how"], r"\AThis holds it back: R-0001.* Mend it\.")

    def test_a_game_with_nothing_to_go_on_with_is_asked_about_once_after_each_word_of_the_persons(self):
        """Else a game in which every part was put off, or found not good enough without a reason, is never named again."""
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        got = self.one("next")
        self.assertEqual((self.now(), got["text"], got["ids"]), (["next demo next"], "Ask you how your game goes on", ["next"]))
        self.assertIn('"about": ["demo next", "demo controls", ', got["how"])
        qid = self.ask("demo next")
        self.assertEqual(self.now(), [])
        self.answer(qid)
        self.assertEqual(self.now(), ["answered demo " + qid])
        self.emit("map.marked", "controls: later", actor="human", data={"part": "controls", "needed": "later", "answer": qid})
        question.close(qid, "it rests")
        self.assertEqual(self.now(), [])  # what was written down out of that answer is no word of its own
        self.settle("demo core-loop-playable")
        self.assertEqual(self.now(), ["next demo next"])
        self.settle("demo next")
        self.emit("map.marked", "controls: later", actor="human", data={"part": "controls", "needed": "later"})
        self.assertEqual(self.now(), ["next demo next"])
        self.settle("demo next")
        self.ticket("T-0001", "done")
        self.emit("ticket.moved", ticket="T-0001", data={"from": "qa", "to": "done"})
        self.assertEqual(self.now(), ["next demo next"])

    def test_nobody_is_asked_how_it_goes_on_while_a_card_waits_or_an_agent_is_at_work(self):
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        view = self.view()
        view["working"] = [{"role": "producer", "project": "demo", "ticket": "", "quiet": False}]
        self.assertEqual(whats_next.items(view)["now"], [])
        view["working"][0]["quiet"] = True
        self.assertEqual([i["kind"] for i in whats_next.items(view)["now"]], ["next"])
        self.fill(self.new())
        self.assertEqual(self.now(), [])

    def test_a_game_that_is_through_all_its_stages_is_asked_about_once(self):
        for stage in map_schema.STAGES:
            self.mark(stage)
            self.gate(stage, "approve")
        self.settle("demo plan")
        self.assertEqual(self.now(), ["next demo next"])
        self.settle("demo next")
        self.assertEqual(self.now(), [])

    def test_an_experiment_that_is_broken_is_named_where_nothing_else_is(self):
        self.slice()
        self.mark("slice", needed="later")
        self.settle("demo slice")
        self.experiment("E-0001", "approved", variants=[])
        self.assertIn("This holds it back: E-0001: ", self.one("next")["how"])

    def test_one_broken_game_leaves_the_others_alone(self):
        view = self.view()
        view["game"] = {"broken": {"stopped": False, "tickets": None}, "demo": view["game"]["demo"]}
        self.assertEqual([i["key"] for i in whats_next.items(view)["now"]], ["concept demo concept"])


class LookTests(NextBase):
    """Somebody who has never made a game does not know what to ask for. So the studio looks at it itself when it is built, and says what it sees."""
    LOOK = "look demo suggestions"

    def built(self):
        """The first short piece is in the game, the person has played it, and there is a picture of it."""
        self.slice()
        self.mark("slice")
        self.ticket("T-0001", "done", title="Hop")
        self.landed("T-0001")
        self.picture()

    def picture(self):
        (self.game / ".studio").mkdir(exist_ok=True)
        (self.game / ".studio" / "look.png").write_bytes(b"a picture")

    def landed(self, tid):
        self.emit("ticket.moved", ticket=tid, data={"from": "qa", "to": "done"})

    def suggest(self, say="yes"):
        """What the designer has found is asked about and answered."""
        qid = self.ask("demo suggestions", title="What would do your game good?")
        self.assertNotIn(self.LOOK, self.now())
        self.answer(qid, say)
        self.assertNotIn(self.LOOK, self.now())
        question.close(qid, "a yes becomes a request")
        return qid

    def test_it_comes_with_the_first_round_while_much_is_still_open_and_once(self):
        self.built()
        self.ticket("T-0002", "ready")
        self.ticket("T-0003", "building")
        self.assertEqual(self.now(), ["carry-on demo T-0003", "build demo T-0002", self.LOOK])
        self.assertIn("no building waits for this", self.one("look")["how"])
        self.suggest()
        self.ticket("T-0003", "done")
        self.landed("T-0003")
        self.assertEqual(self.now(), ["build demo T-0002"], "a piece is no place")

    def test_it_comes_once_more_for_each_place_that_is_whole(self):
        self.built()
        self.suggest()
        for tid in ("T-0002", "T-0003", "T-0004"):
            self.ticket(tid, "ready")
        for tid in ("T-0002", "T-0003"):  # two pieces of one place
            with open(self.game / "tickets" / (tid + ".md"), "a", encoding="utf-8") as f:
                f.write("Its picture: docs/drafts/place-2.svg\n")
        file = self.game / "tickets" / "T-0002.md"
        file.write_text(file.read_text(encoding="utf-8").replace("stage: ready", "stage: done"), encoding="utf-8")
        self.landed("T-0002")
        self.assertNotIn(self.LOOK, self.now(), "half of it is there")
        file = self.game / "tickets" / "T-0003.md"
        file.write_text(file.read_text(encoding="utf-8").replace("stage: ready", "stage: done"), encoding="utf-8")
        self.landed("T-0003")
        self.assertIn(self.LOOK, self.now())

    def test_a_wish_about_a_place_that_was_looked_at_brings_no_second_look_while_the_game_grows(self):
        """Else each small thing that they wish there holds the card of the next decision back, and brings them one more form."""
        self.built()
        self.suggest()

        def place(tid):
            file = self.game / "tickets" / (tid + ".md")
            file.write_text(re.sub("(?m)^stage: .*", "stage: done", file.read_text(encoding="utf-8")) + "Its picture: docs/drafts/place-2.svg\n", encoding="utf-8")
            self.landed(tid)
        self.ticket("T-0002", "ready")
        self.ticket("T-0003", "ready")
        place("T-0003")
        self.assertIn(self.LOOK, self.now())
        self.suggest()
        self.approved()
        place("T-0004")
        self.assertNotIn(self.LOOK, self.now())
        self.ticket("T-0006", "ready")
        place("T-0006")
        self.assertIn(self.LOOK, self.now(), "what was planned for the place is")

    def test_its_points_stand_on_the_card_of_the_decision(self):
        self.built()
        self.assertEqual(self.now(), [self.LOOK], "the card waits for it")
        qid = self.ask("demo suggestions", title="What would do your game good?")
        self.assertEqual(self.now(), ["gate demo slice"])
        self.assertIn("The brief also names the points of the look with fresh eyes, in a sentence each: python tools/question.py show " + qid, self.one("gate")["how"])

    def test_it_comes_once_for_each_state_of_the_game_and_before_the_gate(self):
        self.built()
        self.assertEqual(self.now(), [self.LOOK])
        self.assertIn("in the background", self.one("look")["how"])
        self.assertIn('"about": ["demo suggestions"]', self.one("look")["how"])
        qid = self.suggest()
        self.assertEqual(self.now(), ["gate demo slice"])
        self.another()
        self.assertEqual(self.now(), [self.LOOK])
        self.assertIn("what they have said to earlier points: python tools/question.py show %s." % qid, self.one("look")["how"])

    def test_a_look_that_found_nothing_is_a_look_too(self):
        self.built()
        words = shlex.split(self.one("look")["how"].split("python tools/studio_events.py ")[1].split("\n")[0])
        self.emit("note", "critique written: docs/critique-loop.md", actor="designer")
        self.assertIn(self.LOOK, self.now(), "the other tasks of the designer are no look")
        self.assertEqual(self.call(studio_events._cli, words)[0], 0)
        self.assertEqual(self.now(), ["gate demo slice"])
        self.landed("T-0001")
        self.assertIn(self.LOOK, self.now())

    def test_a_question_that_was_taken_back_has_told_the_person_nothing(self):
        self.built()
        question.close(self.ask("demo suggestions"), "one point is out of date", take_back=True)
        self.assertEqual(self.now(), [self.LOOK])
        self.suggest()
        self.assertEqual(self.now(), ["gate demo slice"])

    def test_a_look_of_which_no_point_holds_is_written_down_too(self):
        """Else the list would name it again and again, and each time an agent would look for minutes."""
        self.built()
        self.assertIn("When it has none, or you see none of them in its pictures: python tools/studio_events.py emit --type note", self.one("look")["how"])

    def test_a_card_that_waits_already_keeps_waiting_and_the_look_goes_on_beside_it(self):
        self.built()
        self.settle("demo milestone")  # the parts of the next stage
        self.gate("slice")
        self.assertEqual(self.now(), [self.LOOK])
        self.emit("agent.started", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.assertEqual(self.now(), [], "the designer is at work on it")

    def test_the_gate_waits_until_it_is_over_and_what_the_person_is_to_play_does_not(self):
        self.built()
        self.emit("agent.started", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.assertEqual(self.now(), [], "its points are to stand on the card")
        self.ticket("T-0002", "ready", title="Playtest", kind="playtest")
        self.emit("agent.stopped", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.assertEqual(self.now()[:2], ["play demo T-0002", self.LOOK], "what is to be played is built")

    def test_after_the_last_stage_it_comes_before_the_open_question(self):
        self.built()
        for stage in map_schema.STAGES[1:]:
            self.mark(stage)
            self.gate(stage, "approve")
        self.assertEqual(self.now(), [self.LOOK])
        self.suggest()
        self.assertEqual(self.now(), ["next demo next"])

    def another(self):
        """One more piece that is no place, after the first look."""
        self.ticket("T-0009", "done", title="Splash")
        self.landed("T-0009")

    def test_at_rest_there_is_none_while_anything_is_under_way_or_waits_to_be_taken_up(self):
        self.built()
        self.suggest()
        self.another()
        for stage in ("backlog", "ready", "building", "review", "qa", "blocked"):
            self.ticket("T-0002", stage)
            self.assertNotIn(self.LOOK, self.now(), stage)
        qid = self.ask("demo T-0002")
        self.assertNotIn(self.LOOK, self.now(), "they are asked about what is in the way")
        self.answer(qid)
        self.assertNotIn(self.LOOK, self.now(), "their answer may mean work")
        question.close(qid, "not now")
        self.assertIn(self.LOOK, self.now(), "it was put off")
        self.ticket("T-0002", "done")
        made = wish.make("demo", "a red ball")
        self.assertNotIn(self.LOOK, self.now())
        wish.take(made, "you get a request")
        self.assertIn(self.LOOK, self.now())
        rid = self.new()
        self.assertNotIn(self.LOOK, self.now())
        self.fill(rid)
        self.assertNotIn(self.LOOK, self.now(), "its card waits for their yes")

    def test_at_rest_there_is_none_while_the_stage_has_parts_that_nobody_has_begun_or_decided_about(self):
        self.built()
        self.suggest()
        self.another()
        self.mark("slice", done=False, only=["controls"])
        self.assertIn("start demo controls", self.now())
        self.assertNotIn(self.LOOK, self.now())
        self.mark("slice", needed="later", only=["controls"])
        self.assertEqual(self.now(), ["parts demo slice"])

    def test_there_is_none_of_a_sketch_or_of_a_game_without_a_picture(self):
        self.built()
        (self.game / ".studio" / "look.png").unlink()
        self.assertEqual(self.now(), ["gate demo slice"])
        self.picture()
        self.ticket("T-0001", "done", kind="sketch")
        self.assertNotIn(self.LOOK, self.now())

    def test_a_yes_to_a_suggestion_is_no_yes_to_a_request(self):
        self.built()
        self.suggest()
        rid = self.new()
        self.fill(rid)
        with a_run():
            self.assertNotEqual(self.cli("approve", "--project-dir", str(self.game), rid)[0], 0)
        self.assertEqual([r["status"] for r in self.view()["game"]["demo"]["requests"]["list"]], ["draft"])


class RunBase(NextBase):
    def setUp(self):
        super().setUp()
        os.environ["CLAUDE_CODE_SESSION_ID"] = ME
        self.mark("concept")
        self.gate("concept")  # nothing can go on
        self.clock, self.at = 0.0, {}
        self.run_is(state="resting")
        git = mock.patch.object(studio_view, "_committed", side_effect=lambda log: studio_view._decisions(studio_events.read_log(log, tool_calls=False)[0]))
        git.start()
        self.addCleanup(git.stop)
        real = studio_view.build

        def build():  # with what tools/studio_view.py may not give yet
            view, events = real(), studio_view.sound_events()
            return dict({"run": running.status(), "questions": list(question.read(events).values()), "wishes": list(wish.read(events).values())}, **view)
        views = mock.patch.object(studio_view, "build", side_effect=build)
        self.built = views.start()
        self.addCleanup(views.stop)

    def run_is(self, **said):
        running.note(**dict({"session": ME, "since": ago(hours=1), "at": ago(), "here": False}, **said))

    def sleep(self, seconds):
        self.clock += seconds
        for when in [w for w in self.at if w <= self.clock]:
            self.at.pop(when)()

    def bell(self, minutes=10):
        """What the bell says, and after how many seconds of its own clock."""
        self.clock = 0.0
        return whats_next.bell(minutes, sleep=self.sleep, clock=lambda: self.clock), self.clock

    def a_wish(self):
        os.environ.pop("CLAUDE_CODE_SESSION_ID")  # the click comes from the dashboard
        try:
            return wish.make("demo", "a red ball")
        finally:
            os.environ["CLAUDE_CODE_SESSION_ID"] = ME


class IdeaTests(RunBase, PagesBase):
    """Somebody types an idea and goes away. The first form stands open, and pictures and sketch are made from the idea alone."""

    def setUp(self):
        super().setUp()
        self.write("concept.md", "Hook", "")
        self.real_age = running.age
        ages = mock.patch.object(running, "age", lambda ts: self.real_age(ts) + self.clock)  # the clock goes on with that of the bell
        ages.start()
        self.addCleanup(ages.stop)
        self.qid = question.ask("demo", {"title": "What kind of game is it?", "about": ["demo concept"], "then": "write it down", "fields": [
            {"id": h, "label": h, "into": "docs/concept.md#" + {"hook": "Hook", "loop": "Core loop"}[h], "suggest": "x", "words": "may",
             "choices": [{"id": "x", "label": "A frog hops"}, {"id": "y", "label": "A bear sleeps"}]} for h in ("hook", "loop")]}, self.game)

    def bell(self, minutes=10):
        """Its signs go on with its clock as well, or the studio would look as if nothing were heard of it any more."""
        with mock.patch.object(fc, "_now", lambda: (datetime.now(timezone.utc) + timedelta(seconds=self.clock)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return super().bell(minutes)

    def answered(self):
        on_the_page(lambda: question.answer(self.qid, {"hook": {"choice": "x"}, "loop": {"words": "It swims."}}))

    BOTH = ["drafts demo look", "sketch demo sketch"]

    def test_with_nobody_there_the_bell_rings_after_five_minutes_for_the_pictures_and_the_sketch(self):
        pages = {p: p.read_bytes() for p in (self.game / "docs").rglob("*") if p.is_file()}
        said, after = self.bell(minutes=30)
        self.assertEqual(said.splitlines()[0], "There is something to go on with.")
        self.assertTrue(sketch.WAITED <= after <= sketch.WAITED + whats_next.AGAIN + whats_next.LOOK, after)
        self.assertEqual(self.now(), self.BOTH)
        for kind in ("drafts", "sketch"):
            item = self.one(kind)
            self.assertIn("from your idea alone", item["text"])
            for piece in ("the person's exact words", "python tools/sketch.py idea --project-dir", "the form stays open"):
                self.assertIn(piece, item["how"])
        self.assertEqual((pages, question.OPEN), ({p: p.read_bytes() for p in pages}, question.everything()[self.qid]["state"]))

    def test_the_bell_rings_for_them_also_while_another_agent_is_at_work(self):
        self.run_is(state="resting", helpers=1, left=[])
        self.assertLess(self.bell(minutes=30)[1], 400)

    def test_who_answers_within_five_minutes_sees_what_they_have_always_seen(self):
        self.clock = sketch.WAITED - 5
        self.assertEqual(self.now(), [])
        self.answered()
        self.clock = sketch.WAITED + 5
        self.assertEqual(self.now(), ["answered " + "demo " + self.qid], "an answer that is not written down yet goes first")
        question.write(self.qid)
        question.close(self.qid, "done")
        self.assertEqual(self.now(), self.BOTH)
        for kind in ("drafts", "sketch"):
            self.assertNotIn("alone", self.one(kind)["text"] + self.one(kind)["how"])
        self.draw("a", "b", "c")
        self.emit("ticket.created", ticket="T-0001")
        self.sketch("building")
        self.assertNotIn("alone", self.one("drafts")["how"] + self.one("sketch")["how"])

    def test_beside_the_pictures_it_is_said_that_the_answers_are_not_in_them_also_when_these_came_meanwhile(self):
        self.clock = sketch.WAITED
        self.draw("a", "b", "c")
        self.assertIn(sketch.ALONE, self.one("drafts")["how"])
        self.answered()
        question.write(self.qid)
        question.close(self.qid, "done")
        self.assertIn(sketch.ALONE, self.one("drafts")["how"])
        self.show("a", "b", "c")
        self.assertEqual(self.now(), self.BOTH[1:])

    def test_an_answer_that_comes_while_the_designer_draws_is_in_none_of_the_pictures(self):
        self.clock = sketch.WAITED
        self.emit("agent.started", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.answered()
        question.write(self.qid)
        question.close(self.qid, "done")
        self.draw("a", "b", "c")
        self.emit("agent.stopped", actor="designer", data={"agent_id": "a1", "session_id": "s"})
        self.assertIn(sketch.ALONE, self.one("drafts")["how"])

    def loop(self):
        return question.ask("demo", {"title": "One thing more", "about": ["demo core-loop"], "then": "write it down", "fields": [
            {"id": "loop", "label": "loop", "into": "docs/concept.md#Core loop", "suggest": "x", "words": "may",
             "choices": [{"id": "x", "label": "It hops"}, {"id": "y", "label": "It sleeps"}]}]}, self.game)

    def test_who_has_answered_a_part_of_it_is_not_told_that_nobody_has(self):
        on_the_page(lambda: question.answer(self.qid, {"hook": {"choice": "y"}, "loop": {"words": "I don't know"}}))
        question.write(self.qid, ["loop"])
        question.close(self.qid, "done")
        self.loop()
        self.assertEqual(self.now(), [])
        self.clock = sketch.WAITED
        self.assertEqual(self.now(), self.BOTH)
        for kind in ("drafts", "sketch"):
            item = self.one(kind)
            self.assertIn("from the answers that are there", item["how"])
            self.assertIn("python tools/sketch.py idea --project-dir", item["how"])
            for wrong in ("idea alone", "Nobody has answered"):
                self.assertNotIn(wrong, item["text"] + item["how"])

    def test_a_later_question_about_a_page_that_says_what_the_game_is_makes_nothing_of_the_idea_alone(self):
        question.close(self.qid, "they have written it themselves", take_back=True)
        self.write("concept.md", "Hook", "A frog on a road.")
        self.told()
        self.loop()
        self.draw("a", "b", "c")
        self.assertNotIn("alone", self.one("drafts")["how"])

    def test_where_the_answers_say_something_else_than_the_sketch_the_plan_goes_by_them_and_no_second_one_is_made(self):
        self.clock = sketch.WAITED
        self.emit("ticket.created", ticket="T-0001")
        self.sketch("building")
        self.assertIn("python tools/sketch.py idea", self.one("sketch")["how"])
        self.answered()
        question.write(self.qid)
        question.close(self.qid, "done")
        self.gate("concept", "approve")
        self.emit("ticket.tried", ticket="T-0001", actor="builder")
        early = self.one("plan")["how"]
        inside = SketchTests.copied(self)
        self.sketch("done")
        for how in (early, self.one("plan")["how"]):
            self.assertIn("the pages hold", how)
            self.assertIn("no second sketch", how)
        self.assertNotIn("sketch", [i["kind"] for i in self.items()["now"]])
        self.assertTrue(inside.is_dir())
        self.assertIs(studio_view.build()["games"][0]["sketch"]["alone"], True)


class BellTests(RunBase):
    def test_a_click_wakes_the_studio_at_the_next_look(self):
        self.at[31] = self.a_wish
        said, after = self.bell()
        self.assertLessEqual(after, 31 + 2 * whats_next.LOOK)
        lines = said.splitlines()
        self.assertEqual(lines[0], "There is something to go on with.")
        self.assertIn("python tools/whats_next.py --bell", lines[1])
        self.assertIn("a red ball", said)

    def test_a_ticket_rings_when_the_one_that_it_was_begun_on_is_handed_over_and_not_before(self):
        on_the_page(self.slice)
        for tid, more in (("T-0001", {}), ("T-0002", {"after": "T-0001"})):
            self.ticket(tid, "building")
            self.emit("ticket.copied", ticket=tid, data={"goes_on": False, **more})
        self.emit("ticket.saved", ticket="T-0002", actor="qa")
        self.run_is(helpers=1, left=[i["key"] for i in self.items()["now"]])  # the builder of T-0001
        self.at[61] = lambda: self.ticket("T-0001", "review")
        said, after = self.bell()
        self.assertTrue(61 <= after <= 61 + 2 * whats_next.LOOK, said)
        self.assertIn("first `worktree.py update`, then its builder", said)

    def test_the_list_is_worked_out_only_when_something_has_changed_or_a_minute_is_over(self):
        self.bell(minutes=5)
        self.assertLessEqual(self.built.call_count, 5 + 2)

    def test_while_the_conversation_is_at_work_or_asks_nothing_rings(self):
        self.a_wish()
        for state in ("working", "asking"):
            self.run_is(state=state)
            said, after = self.bell()
            self.assertEqual((said.splitlines()[0], after), ("The bell has waited as long as it may.", 600))
            self.assertEqual(self.built.call_count, 1)  # for the list at the end
            self.built.reset_mock()

    def test_a_turn_that_was_cut_off_is_woken_after_half_an_hour(self):
        """Esc, or a disk that was full when a hook wanted to note the end of the turn: it counted as at work for ever."""
        self.run_is(state="working", at=ago(minutes=29))
        self.assertEqual(self.bell(minutes=0.5)[1], 30)
        self.run_is(at=ago(minutes=31))
        said, after = self.bell()
        self.assertEqual((said.splitlines()[0], after), ("Your last turn was cut off. Go on where you were.", 0))
        self.assertIsNone(on_the_page(running.pause))
        self.assertEqual(self.bell(minutes=1)[1], 60)

    def test_a_question_in_the_window_that_was_put_away_does_not_hold_it_for_ever(self):
        """With Esc: no hook hears of that, and the turn is over."""
        self.run_is(state="asking", asked=[{"agent": ""}], was="working", at=ago(minutes=31))
        self.assertEqual(self.bell()[0].splitlines()[0], "Your last turn was cut off. Go on where you were.")
        self.run_is(state="asking", asked=[{"agent": "a1"}], was="working", at=ago(minutes=31))  # Esc at an agent's, and the conversation's turn went with it
        self.assertEqual(self.bell()[0].splitlines()[0], "Your last turn was cut off. Go on where you were.")
        self.run_is(state="asking", asked=[{"agent": "a1"}], was="resting", at=ago(minutes=31))
        self.assertEqual(self.bell(minutes=1)[1], 60)
        self.a_wish()  # only that agent stands still, and not what the person clicks
        self.assertEqual(self.bell()[0].splitlines()[0], "There is something to go on with.")

    def test_after_a_question_in_the_window_it_goes_on_as_before(self):
        """Once it was answered the note of it stayed: a click woke nobody, and nor did half an hour without a sign."""
        for was, seconds, first in (("resting", 5, "There is something to go on with."), ("working", 1860, "Your last turn was cut off. Go on where you were.")):
            with self.subTest(was):
                self.run_is(state=was, helpers=1, left=[], rung={})
                self.a_wish()
                self.hook("keep_going.py", {"hook_event_name": "Notification", "notification_type": "permission_prompt", "session_id": ME})
                self.assertEqual(running.read()["state"], "asking")
                self.assertEqual(self.bell(minutes=1)[1], 60)
                self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "session_id": ME, "tool_name": "Bash", "tool_input": {}})  # answered
                running.note(at=ago(seconds=seconds))
                said, after = self.bell()
                self.assertEqual((said.splitlines()[0], after), (first, 0))

    def test_an_agent_that_never_ends_holds_nothing_back_after_an_hour(self):
        self.a_wish()
        keys = [i["key"] for i in whats_next.items(studio_view.build())["now"]]
        self.run_is(helpers=1, left=keys, at=ago(minutes=50))
        self.assertEqual(self.bell(minutes=1)[1], 60)
        self.run_is(at=ago(minutes=61))
        self.assertEqual(self.bell()[1], 0)

    def test_it_gives_a_sign_every_ten_seconds(self):
        signs = []
        for at in range(5, 60, 10):
            self.at[at] = lambda: signs.append(running.read()["bell"])
        self.bell(minutes=1)
        self.assertEqual({s["pid"] for s in signs}, {os.getpid()})
        self.assertEqual(len({s["at"] for s in signs}), len(signs))

    def test_for_the_same_things_it_rings_later_each_time_and_then_not_again(self):
        self.a_wish()
        waited = []
        for _ in range(running.MOST_RINGS):
            rung = running.read().get("rung") or {}
            for minutes in (0, 1, 5, 30):
                if rung:
                    running.note(rung=dict(rung, at=ago(minutes=minutes, seconds=2)))
                if self.bell(minutes=1)[1] < 60:
                    waited.append(minutes)
                    break
        self.assertEqual(waited, [0, 1, 5, 30])
        running.note(rung=dict(running.read()["rung"], at=ago(hours=9)))
        self.assertTrue(running.status()["stuck"])
        self.assertEqual(self.bell(minutes=1)[1], 60)
        self.a_wish()
        self.assertEqual(self.bell()[1], 0)
        self.assertFalse(running.status()["stuck"])

    def test_when_the_list_has_become_empty_nothing_is_stuck_any_more(self):
        running.note(rung={"what": "x", "times": running.MOST_RINGS, "at": ago()})
        self.bell(minutes=1)
        self.assertFalse(running.status()["stuck"])

    def test_each_decision_is_something_new_to_save(self):
        """The item is always called the same. If it counted as the same, the fifth click of an evening would wake nobody."""
        with mock.patch.object(studio_view, "_committed", return_value=set()):
            for n in range(running.MOST_RINGS + 2):
                self.gate("concept", "reject", note=str(n))
                self.assertEqual(self.bell()[1], 0)
            self.assertEqual(self.bell(minutes=1)[1], 60 - 60 % whats_next.LOOK)

    def test_with_helpers_at_work_it_rings_only_for_what_it_did_not_leave_behind(self):
        self.gate("concept", "approve")
        self.settle_plan()
        for n in (1, 2):
            self.ticket("T-%04d" % n, "ready")
        self.mark("slice", needed="no")
        self.run_is(helpers=1, left=["build demo T-0001 T-0002"])
        self.assertEqual(self.bell(minutes=1)[1], 60)
        (self.game / "tickets" / "T-0002.md").unlink()  # fewer of the same are nothing new
        self.assertEqual(self.bell(minutes=1)[1], 60)
        self.a_wish()
        self.assertEqual(self.bell()[1], 0)
        self.run_is(helpers=0, rung={})
        self.assertEqual(self.bell()[1], 0)

    def test_what_was_left_lying_while_an_agent_is_at_work_is_marked_as_later(self):
        """The page said for an hour that six tickets were about to be built, while each of them waited for the one before it."""
        self.gate("concept", "approve")
        self.settle_plan()
        self.mark("slice", needed="no")
        self.ticket("T-0001", "building")
        for n in (2, 3):
            self.ticket("T-%04d" % n, "ready")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.emit("agent.started", actor="builder", ticket="T-0001", data={"agent_id": "a1", "session_id": ME})
        os.environ["CLAUDE_CODE_SESSION_ID"] = ME

        def later():
            return {i["key"]: i.get("later", False) for i in self.items()["now"] if i["kind"] != "save"}
        self.run_is(helpers=1, left=[])
        self.assertEqual(later(), {"build demo T-0002 T-0003": False}, "it was not named to the conversation yet, so the bell rings")
        self.run_is(helpers=1, left=["build demo T-0002 T-0003"])
        self.a_wish()
        self.assertEqual(sorted(later().values()), [False, True])
        self.assertTrue(later()["build demo T-0002 T-0003"])
        self.run_is(helpers=1, left=["build demo T-0002 T-0003"], state="asking", asked=[{"agent": "a1", "until": "2099-01-01T00:00:00.000000Z"}], was="resting")
        self.assertTrue(later()["build demo T-0002 T-0003"], "a question that gets its no by itself does not make them begin now")
        self.run_is(helpers=1, left=["build demo T-0002 T-0003"], state="ended")
        self.assertNotIn(True, later().values())
        self.run_is(helpers=1, left=["build demo T-0002 T-0003"])
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.emit("agent.stopped", actor="builder", ticket="T-0001", data={"agent_id": "a1", "session_id": ME})
        os.environ["CLAUDE_CODE_SESSION_ID"] = ME
        self.assertNotIn(True, later().values(), "nobody is at work, so all of it can begin")

    def test_what_the_bell_rings_for_is_not_marked_as_later(self):
        """An agent of another conversation holds nothing back here, nor does one of its own that may never end."""
        self.gate("concept", "approve")
        self.settle_plan()
        self.mark("slice", needed="no")
        self.ticket("T-0001", "ready")
        self.ticket("T-0002", "building")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.emit("agent.started", actor="builder", ticket="T-0002", data={"agent_id": "a1", "session_id": "another"})
        os.environ["CLAUDE_CODE_SESSION_ID"] = ME
        for helpers, at in ((0, ago()), (1, ago(hours=2))):
            self.run_is(helpers=helpers, left=["build demo T-0001"], at=at, rung={}, bell={"at": ago(), "pid": os.getpid()})
            self.assertEqual([i.get("later", False) for i in self.items()["now"] if i["kind"] == "build"], [False], helpers)
            self.assertEqual(self.bell()[1], 0)

    def test_a_ticket_that_is_ready_rings_when_the_studio_goes_on_though_an_agent_is_at_work(self):
        self.gate("concept", "approve")
        self.settle_plan()
        self.mark("slice", needed="no")
        self.ticket("T-0001", "ready")
        self.assertIsNone(on_the_page(running.pause))
        self.run_is(helpers=1, left=[])  # what hooks/keep_going.py notes at the end of a turn while the studio is held
        self.at[20] = lambda: on_the_page(running.go_on)
        said, after = self.bell()
        self.assertTrue(20 <= after <= 24 and "build (demo)" in said, (after, said))

    def test_a_ticket_that_the_tech_lead_is_making_ready_does_not_ring(self):
        """One conversation was woken five times in 34 seconds, for tickets that its own agent was going through. But one that lies ready when
        that agent is gone must not be forgotten."""
        self.gate("concept", "approve")
        self.settle_plan()
        self.mark("slice", needed="no")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.emit("agent.started", actor="tech-lead", data={"agent_id": "a1", "session_id": ME})
        self.ticket("T-0001", "ready")
        self.emit("ticket.moved", ticket="T-0001", data={"from": "backlog", "to": "ready"})
        os.environ["CLAUDE_CODE_SESSION_ID"] = ME
        self.run_is(helpers=1, left=[])
        self.assertEqual(self.bell(minutes=1)[1], 60)
        self.assertFalse(running.read().get("rung"), "it would ring later then")
        self.emit("agent.stopped", actor="tech-lead", data={"agent_id": "a1", "session_id": ME})
        self.run_is(helpers=0)
        said, after = self.bell()
        self.assertEqual((after, "build (demo)" in said), (0, True))

    def settle_plan(self):
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.settle("demo plan")
        os.environ["CLAUDE_CODE_SESSION_ID"] = ME

    def test_after_an_error_it_stays_silent(self):
        """hooks/keep_going.py wakes the conversation then. The bell rings once, and it would be gone when the next turn fails too."""
        self.a_wish()
        self.run_is(state="failed", at=ago(hours=9))
        said, after = self.bell(minutes=30)
        self.assertEqual((said.splitlines()[0], after), ("The bell has waited as long as it may.", 1800))

    def test_it_ends_when_claude_code_was_killed(self):
        """Else it would say for ever that the studio rests, and no other conversation could begin."""
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude, \
                mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
            def kill():
                claude.kill()
                claude.wait()
            self.at[20] = kill
            said, after = self.bell()
            self.assertTrue(20 <= after <= 24 and "is gone" in said, (after, said))
            signs = running.read()["bell"]
            self.bell()
            self.assertEqual(running.read()["bell"], signs)

    def test_a_clock_that_was_set_back_does_not_silence_it(self):
        self.a_wish()
        self.bell()
        running.note(rung=dict(running.read()["rung"], at=ago(days=-30)))
        self.assertEqual(self.bell()[1], 0)

    def test_a_held_studio_rings_only_for_what_is_to_be_saved(self):
        self.a_wish()
        self.assertIsNone(on_the_page(running.pause))
        self.assertEqual(self.bell(minutes=1)[1], 60)
        with mock.patch.object(studio_view, "_committed", return_value=set()):
            self.gate("concept", "approve")
            self.assertEqual(self.bell()[1], 0)
        self.at[20] = lambda: on_the_page(running.go_on)
        running.note(rung={})
        said, after = self.bell()
        self.assertTrue(20 <= after <= 24 and "a red ball" in said, (after, said))

    def test_it_ends_by_itself_when_the_run_ended_or_is_anothers(self):
        self.at[10] = lambda: running.note(state="ended")
        said, after = self.bell()
        self.assertTrue(after < 15 and "Set no new bell" in said)
        self.run_is(state="resting")
        self.at[10] = lambda: running.note(session="other")
        self.assertLess(self.bell()[1], 15)
        self.assertIn("needs no bell", self.bell()[0])

    def test_the_older_of_two_bells_ends(self):
        self.at[15] = lambda: running.note(bell={"at": ago(), "pid": os.getpid() + 1})
        said, after = self.bell()
        self.assertTrue(after < 20 and "Another bell waits already" in said)
        self.assertEqual(running.read()["bell"]["pid"], os.getpid() + 1)

    def test_a_file_that_is_half_written_does_not_end_it(self):
        whole, studio = running.run_file().read_bytes(), (self.root / "studio.json").read_text(encoding="utf-8")
        self.at[10] = lambda: running.run_file().write_bytes(whole[:30])
        self.at[14] = lambda: running.run_file().write_bytes(whole)
        self.at[20] = lambda: (self.root / "studio.json").write_text('{"projects": [', encoding="utf-8")
        self.at[40] = lambda: (self.root / "studio.json").write_text(studio, encoding="utf-8")
        self.at[42] = self.a_wish
        said, after = self.bell()
        self.assertTrue(42 <= after <= 46 and "a red ball" in said, (after, said))

    def test_a_studio_that_cannot_be_read_for_a_moment_does_not_end_it(self):
        self.a_wish()
        self.built.side_effect = [OSError("held by another program"), *[self.built.side_effect() for _ in range(2)]]
        said, after = self.bell()
        self.assertEqual((said.splitlines()[0], after), ("There is something to go on with.", whats_next.AGAIN))

    def test_when_its_ring_cannot_be_written_down_it_does_not_ring(self):
        """Else it would ring for the same thing for ever, and each time costs."""
        self.a_wish()
        real = running.note

        def note(only=None, **changes):
            if "rung" in changes:
                raise OSError("the disk is full")
            return real(only, **changes)
        with mock.patch.object(running, "note", side_effect=note):
            self.assertEqual(self.bell(minutes=1)[1], 60)


class OutputTests(RunBase):
    def main(self, *argv):
        code, out, err = self.call(whats_next.main, list(argv))
        self.assertEqual((code, err), (0, ""))
        return out

    def test_with_nothing_to_do_it_names_what_waits_and_the_bell(self):
        out = self.main()
        self.assertIn("Nothing can go on without the person.", out)
        self.assertIn("- gate (demo) concept: concept please", out)
        self.assertIn("python tools/whats_next.py --bell", out)

    def test_it_names_what_to_do_and_how(self):
        wid = self.a_wish()
        self.assertTrue(self.main().startswith('1. wish (demo): Take up what you said: "a red ball"\n   python tools/wish.py show %s\n   The rest: run-studio, wish\n' % wid))
        self.assertEqual([i["key"] for i in json.loads(self.main("--json"))["now"]], ["wish demo " + wid])

    def test_a_damaged_file_that_holds_a_game_back_is_told(self):
        (self.game / "requests" / "R-0001.json").write_text("{", encoding="utf-8")
        self.assertRegex(self.main(), r"mend it first \(demo\): R-0001")

    def test_a_game_whose_folder_is_gone_and_a_broken_studio_json_are_told(self):
        """Neither is on the list, and without a word the studio would rest for good."""
        shutil.rmtree(self.game)
        self.assertIn("mend it first: demo: ", self.main())
        (fc.studio_root() / "studio.json").write_text("{ half", encoding="utf-8")
        self.assertIn("mend it first: studio.json is missing or cannot be read", self.main())

    def test_a_question_about_no_game_waits_too(self):
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.ask(project="studio")
        view = self.view()
        view["waiting"] = [{"kind": "question", "game": "studio", "title": "The studio", "id": "Q-1a2b3c", "text": "Shall it be so?", "ts": "", "seen": ""}]
        self.assertIn("- question (studio) Q-1a2b3c: Shall it be so?", whats_next.tell(whats_next.items(view), view))

    def test_a_conversation_that_does_not_run_the_studio_sets_no_bell_and_asks_the_person_itself(self):
        """The person sits there and asks what comes next. No bell would wake it, and nobody looks at the page."""
        for run, says in ({}, "sets no bell"), ({"state": "ended"}, "sets no bell"), ({"session": "other", "state": "working"}, "Another one runs the studio by itself"):
            with self.subTest(run=run):
                self.run_is(**run) if run else running.run_file().unlink(missing_ok=True)
                out = self.main()
                self.assertIn("ask the person here", out)
                self.assertIn(says, out)
                self.assertNotIn("The bell wakes you", out)
        self.run_is(state="working")
        self.assertNotIn("ask the person here", self.main())

    def test_the_conversation_of_the_run_works_by_itself_again_once_it_has_looked(self):
        self.run_is(here=True)
        self.main()
        self.assertFalse(running.read()["here"])

    def test_what_the_conversation_was_shown_is_noted(self):
        self.a_wish()
        self.main()
        keys = [i["key"] for i in whats_next.items(studio_view.build())["now"]]
        self.assertEqual((running.read().get("seen"), any(k.startswith("wish demo") for k in keys)), (keys, True))
        running.note(seen=[])
        self.bell()
        self.assertEqual(running.read()["seen"], keys)

    def test_nobody_else_changes_the_run_by_looking(self):
        self.run_is(here=True)
        before = running.run_file().read_bytes()
        for changed in ({"CLAUDE_CODE_SESSION_ID": "other"}, {"STUDIO_ROLE": "qa"}):
            with mock.patch.dict(os.environ, changed):
                self.main()
        self.assertEqual(running.run_file().read_bytes(), before)
        self.run_is(state="ended", here=True)
        self.main()
        self.assertTrue(running.read()["here"])


if __name__ == "__main__":
    unittest.main()
