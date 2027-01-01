"""Tests for what the studio asks the person and what the person tells it: tools/question.py and tools/wish.py (C3, C16, C19)."""
import concurrent.futures
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base, a_run  # noqa: E402
import drafts  # noqa: E402
import factory_common as fc  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import studio_events  # noqa: E402
import wish  # noqa: E402

YES = {"plan": {"choice": "yes", "words": ""}}
HALF = "a frog \ud83d"


def spec(**changes):
    """A question with one field, as the conversation writes it."""
    return dict({"title": "Shall it be built like this?", "text": "## The plan\n- a frog", "about": ["demo plan"], "then": "On yes: build.",
                 "fields": [{"id": "plan", "label": "The plan", "choices": [{"id": "yes", "label": "Yes, build it"}, {"id": "no", "label": "No"}],
                             "words": "may"}]}, **changes)


def field(fid, into="", **more):
    return dict({"id": fid, "label": fid.capitalize(), "words": "must", "into": into}, **more)


class TalkBase(Base):
    def setUp(self):
        super().setUp()
        for page in ("concept", "design", "direction", "kill-criteria"):
            (self.game / "docs" / (page + ".md")).write_bytes((self.root / "templates" / "docs" / (page + ".md")).read_bytes())
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": str(self.game)}]}), encoding="utf-8")
        self.concept = self.game / "docs" / "concept.md"

    def ask(self, *fields, **changes):
        return question.ask("demo", spec(**dict(changes, fields=list(fields)) if fields else changes), self.game)

    def told(self, *fields_and_words):
        """A question whose fields go onto pages, answered: (id of the field, into, words)."""
        qid = self.ask(*(field(fid, into, must=False) for fid, into, _ in fields_and_words), title=str(fields_and_words)[:150])
        question.answer(qid, {fid: {"words": words} for fid, _, words in fields_and_words})
        return qid

    def field_of(self, qid):
        return question.everything()[qid]["fields"][0]

    def refused(self, call, *args, **kw):
        """Why the tool refuses it, and that it wrote nothing down but the refusal."""
        before = [e for e in self.log() if e["type"] != "control.blocked"]
        with self.assertRaises(question.Refused) as no:
            call(*args, **kw)
        self.assertEqual([e for e in self.log() if e["type"] != "control.blocked"], before)
        return str(no.exception)

    def cli(self, tool, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tool.main(list(map(str, args)))
        return code, out.getvalue() + err.getvalue()


class PagesTests(TalkBase):
    def test_a_field_shows_what_stands_under_its_heading_and_nothing_while_it_is_the_template(self):
        qid = self.ask(field("loop", "docs/concept.md#Core loop"), title="First")
        self.assertEqual(self.field_of(qid)["now"], "")
        question.close(qid, "Not needed.", take_back=True)
        self.concept.write_text(self.concept.read_text(encoding="utf-8").replace("reason to go again. -->", "reason to go again. -->\nJump.\n\nEat."),
                                encoding="utf-8")
        asked = self.field_of(self.ask(field("loop", "docs/concept.md#Core loop", now="made up"), title="Second"))
        self.assertEqual((asked["into"], asked["now"]), ("docs/concept.md#Core loop", "Jump.\n\nEat."))

    def test_a_field_without_a_page_has_both_too_so_that_nobody_has_to_look(self):
        got = self.field_of(self.ask())
        self.assertEqual((got["into"], got["now"]), ("", ""))

    def test_a_place_that_is_not_there_is_refused(self):
        for into, why in (("docs/spec.md#Goal", "own pages"), ("docs/../docs/concept.md#Hook", "own pages"), ("docs/concept.md", "own pages"),
                          (7, "own pages"), ("docs/concept.md#Hok", "There are: Hook, Player fantasy"),
                          ("docs/concept.md#Concept: {{title}}", "0 times")):
            with self.subTest(into):
                self.assertIn(why, self.refused(self.ask, field("a", into)))
        self.assertIn("same place", self.refused(self.ask, field("a", "docs/concept.md#Hook"), field("b", "docs/concept.md#Hook")))
        self.assertIn("--project-dir", self.refused(question.ask, "studio", spec(fields=[field("a", "docs/concept.md#Hook")])))
        self.concept.write_text("# C\n\n## Hook\nx\n\n## Hook\ny\n", encoding="utf-8")
        self.assertIn("2 times", self.refused(self.ask, field("a", "docs/concept.md#Hook")))
        self.concept.write_text("## A\n### B\nx\n## C", encoding="utf-8")
        for one, two in ("AB", "BA", "CC"):
            self.assertIn("same place", self.refused(self.ask, field("a", "docs/concept.md#" + one), field("b", "docs/concept.md#" + two)))
        self.concept.write_text("## Hook\n" + "x" * 5001, encoding="utf-8")
        self.assertIn("longer than the 5000", self.refused(self.ask, field("a", "docs/concept.md#Hook")))
        self.concept.unlink()
        self.assertIn("is not there", self.refused(self.ask, field("a", "docs/concept.md#Hook")))

    def test_the_answer_takes_the_place_of_the_comment_and_everything_else_stays_sign_by_sign(self):
        for eol, mark in (("\n", b""), ("\r\n", b"\xef\xbb\xbf")):
            with self.subTest(eol):
                raw = mark + (self.root / "templates/docs/concept.md").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", eol.encode()) + b" \t"
                self.concept.write_bytes(raw)
                qid = self.told(("hook", "docs/concept.md#Hook", "A frog\r\nwants h\u00f6me. "), ("kill", "docs/concept.md#Kill criteria", "No fun."),
                                ("scope", "docs/concept.md#Scope", " \n"))
                self.assertEqual(question.write(qid), [(self.concept, True)])
                said = raw.replace("<!-- One or two sentences. What is this game, to a stranger? -->".encode(),
                                   ("A frog%swants h\u00f6me." % eol).encode())
                before, _, comment = said.partition(b"## Kill criteria" + eol.encode())
                said = before + b"## Kill criteria" + eol.encode() + re.sub(rb"<!--.*?-->", b"No fun.", comment, count=1)
                self.assertEqual(self.concept.read_bytes(), said)
                self.assertEqual(question.write(qid), [(self.concept, False)])
                self.assertEqual(self.concept.read_bytes(), said)
                self.assertEqual([p.name for p in self.concept.parent.iterdir() if "tmp" in p.name], [])
                question.close(qid, "It stands there.")

    def test_the_game_a_version_of_it_or_its_first_sketch_can_be_played_beside_a_question(self):
        for play, fine in (("", True), ("game", True), ("sketch", True), ("E-0001/a", True), ("sketches", False), ("T-0001", False), (True, False)):
            self.assertEqual([p for p in question.problems_of(spec(play=play)) if "'play'" in p] == [], fine, play)

    def test_the_chosen_label_stands_before_the_words(self):
        qid = self.ask(dict(spec()["fields"][0], into="docs/direction.md#Sound"))
        question.answer(qid, {"plan": {"choice": "yes", "words": "But soft."}})
        question.write(qid)
        self.assertIn("## Sound\nYes, build it\n\nBut soft.\n\n## Writing tone\n", (self.game / "docs/direction.md").read_text(encoding="utf-8"))

    def test_a_heading_with_nothing_below_it_takes_words_too(self):
        for page, want in (("## A\n## B\n", "## A\nx\n\n## B\n"), ("## B\n\n## A", "## B\n\n## A\nx\n"), ("## A\n\n\n## B", "## A\nx\n\n## B")):
            with self.subTest(page):
                self.concept.write_bytes(page.encode())
                qid = self.told(("a", "docs/concept.md#A", "x"))
                question.write(qid)
                self.assertEqual(self.concept.read_bytes().decode(), want)
                question.close(qid, "It stands there.")

    def test_no_line_of_theirs_changes_what_the_page_is_made_of(self):
        frame = question._headings(self.concept.read_bytes().decode())
        words = "# Big\n## Scope\n  ### deep\n#frog\ntext\n---\nmore\n===\n<!-- hidden\n-\nend\u2028## Risks\n\ufeff## Hook\n- a list\n--> <!-- all of it -->"
        qid = self.told(("hook", "docs/concept.md#Hook", words))
        question.write(qid)
        page = self.concept.read_bytes().decode()
        self.assertEqual([h[0] for h in question._headings(page)], [h[0] for h in frame])
        self.assertIn("\\# Big\n\\## Scope\n  \\### deep\n\\#frog\ntext\n\\---\nmore\n\\===\n<\\!-- hidden\n\\-\nend\u2028\\## Risks\n\ufeff\\## Hook\n- a list\n", page)
        self.assertEqual(records.section_text(page, "Scope"), "")  # still the template's: theirs did not take its place
        self.assertIn("all of it", records.section_text(page, "Hook"))
        self.assertEqual(question.write(qid), [(self.concept, False)])
        question.close(qid, "It stands there.")
        again = self.field_of(self.ask(field("hook", "docs/concept.md#Hook"), title="Once more"))
        self.assertEqual(again["now"], words)  # the box shows it as they wrote it

    def test_a_comment_that_begins_within_another_hides_nothing_of_the_page(self):
        qid = self.told(("hook", "docs/concept.md#Hook", "A frog <!---> a pond <!---> a fly"))
        frame = [h[0] for h in question._headings(self.concept.read_bytes().decode())]
        question.write(qid)
        self.assertEqual([h[0] for h in question._headings(self.concept.read_bytes().decode())], frame)

    def test_words_that_are_only_a_comment_of_the_page_can_be_written_twice(self):
        self.concept.write_text("# C\n\n## Hook\nA frog.\n<!-- or a toad -->\n", encoding="utf-8")
        qid = self.told(("hook", "docs/concept.md#Hook", "<!-- or a toad -->"))
        self.assertEqual([question.write(qid), question.write(qid)], [[(self.concept, True)], [(self.concept, False)]])

    def test_a_comment_of_the_page_below_their_words_is_not_in_the_box_and_stays_where_it_is(self):
        self.concept.write_text("# C\n\n## Hook\n<!-- one line -->\nA frog.\n\n<!-- see\nkill-criteria.md -->\n\n## Scope\nSmall.\n", encoding="utf-8")
        qid = self.told(("hook", "docs/concept.md#Hook", "A toad."))
        self.assertEqual(self.field_of(qid)["now"], "A frog.")
        self.assertEqual([question.write(qid), question.write(qid)], [[(self.concept, True)], [(self.concept, False)]])
        self.assertEqual(self.concept.read_text(encoding="utf-8"), "# C\n\n## Hook\nA toad.\n\n<!-- see\nkill-criteria.md -->\n\n## Scope\nSmall.\n")

    def test_a_question_that_was_asked_when_such_a_comment_still_was_in_the_box_takes_its_answer(self):
        self.concept.write_text("# C\n\n## Hook\nA frog.\n\n<!-- how long? -->\n", encoding="utf-8")
        with mock.patch.object(question, "_stands", lambda part: part.replace("\r\n", "\n").strip()):  # as it was before
            qid = self.told(("hook", "docs/concept.md#Hook", "A toad.\n\n<!-- how long? -->"))
        self.assertEqual(self.field_of(qid)["now"], "A frog.\n\n<!-- how long? -->")
        self.assertEqual(question.write(qid), [(self.concept, True)])
        self.assertEqual(self.concept.read_text(encoding="utf-8"), "# C\n\n## Hook\nA toad.\n\n<!-- how long? -->\n")

    def test_headings_of_a_lower_level_that_stand_there_come_and_go_with_what_stands_there(self):
        design = self.game / "docs/design.md"
        before = "# D\n\n## Mechanics\n<!-- rules -->\n### Jump\nHigh. <!-- why? -->\n\n<!--\n## not one\n-->\n### Eat\nFlies.\n\n## Progression\nNone.\n"
        design.write_bytes(before.encode())
        qid = self.ask(field("m", "docs/design.md#Mechanics"))
        now = self.field_of(qid)["now"]
        self.assertEqual(now, "### Jump\nHigh. <!-- why? -->\n\n<!--\n## not one\n-->\n### Eat\nFlies.")
        question.answer(qid, {"m": {"words": now.replace("High.", "Higher.").replace("<!--\n", "").replace("\n-->", "") + "\n### Swim\nNo."}})
        question.write(qid)
        self.assertEqual(design.read_bytes().decode(), "# D\n\n## Mechanics\n### Jump\nHigher. <!-- why? -->\n\n\\## not one\n### Eat\nFlies.\n"
                         "\\### Swim\nNo.\n\n## Progression\nNone.\n")

    def test_a_choice_never_takes_the_place_of_words_that_they_did_not_see(self):
        look, where = self.game / "docs/direction.md", "docs/direction.md#Look"
        only = dict(spec()["fields"][0], words="no", into=where)
        question.close(self.ask(only, title="Nothing stands there yet"), "Not needed.", take_back=True)
        look.write_text(look.read_text(encoding="utf-8").replace("## Look\n", "## Look\nLike an old map.\n"), encoding="utf-8")
        self.assertIn("they would not see it", self.refused(self.ask, only))
        qid = self.ask(dict(only, words="may"))
        question.answer(qid, {"plan": {"choice": "yes"}})  # nobody said that the words shall go
        question.write(qid)
        self.assertEqual(records.section_text(look.read_text(encoding="utf-8"), "Look").strip(), "Yes, build it\n\nLike an old map.")

    def test_a_new_choice_takes_the_place_of_the_last_one(self):
        for n, (choice, want) in enumerate((("yes", "Yes, build it\n\nBut soft."), ("yes", "Yes, build it\n\nBut soft."), ("no", "No\n\nBut soft."))):
            qid = self.ask(dict(spec()["fields"][0], into="docs/direction.md#Sound"), title="Sound %d" % n)
            question.answer(qid, {"plan": {"choice": choice, "words": self.field_of(qid)["now"] or "But soft."}})
            question.write(qid)
            question.close(qid, "It stands there.")
            self.assertEqual(records.section_text((self.game / "docs/direction.md").read_text(encoding="utf-8"), "Sound").strip(), want)

    def test_an_answer_that_is_not_on_its_page_yet_is_not_closed_and_nothing_else_is_asked_for_that_place(self):
        hook = field("hook", "docs/concept.md#Hook")
        qid = self.ask(hook)
        self.assertIn(qid, self.refused(self.ask, hook, title="Another"))
        question.answer(qid, {"hook": {"words": "A frog."}})
        self.assertIn("question.py write " + qid, self.refused(self.ask, hook, title="Another"))
        self.assertIn("question.py write " + qid, self.refused(question.close, qid, "Done."))
        question.write(qid)
        self.assertEqual(self.field_of(self.ask(hook, title="Another"))["now"], "A frog.")
        self.concept.write_text("# C\n\n## Hook\nNewer.\n", encoding="utf-8")
        question.close(qid, "They have written it themselves.")  # what cannot be written any more holds nobody up

    def test_words_that_answer_nothing_stay_off_the_page_and_the_person_hears_it(self):
        """ "I don't know, what do you think?" stood on their page as a rule of the game, and in the box of the next question."""
        hook, scope, unsure = field("hook", "docs/concept.md#Hook"), field("scope", "docs/concept.md#Scope"), "I don't know, what do you think?"
        qid = self.told(("hook", hook["into"], "A frog."), ("scope", scope["into"], unsure))
        self.assertIn("--leave-out <field>", self.cli(question, "show", qid)[1])
        code, said = self.cli(question, "write", qid, "--leave-out", "scope")
        self.assertEqual((code, said), (0, '%s: written\nleft out, for it is no answer: Scope (scope): "%s". Ask about it anew.\n'
                                       % (fc.typed(self.concept), unsure)))
        self.assertEqual(self.cli(question, "write", qid)[1], said.replace("written", "holds it already"))  # after a cut nobody has to know it
        self.assertIn("Left out, for it is no answer: Scope (scope)", self.cli(question, "show", qid)[1])
        page = self.concept.read_text(encoding="utf-8")
        self.assertIn("## Hook\nA frog.\n", page)
        self.assertNotIn("I don't know", page)
        again = self.ask(scope, title="How big?")  # before the first one is closed, as the skill has it
        self.assertEqual(self.field_of(again)["now"], "")
        question.close(qid, "The frog stands on your page")  # without its full stop, two sentences would run into one
        self.assertEqual(question.everything()[qid]["outcome"], "The frog stands on your page. The studio took this for no answer, and left it "
                         'off the page of your game: "%s"' % unsure)
        self.assertEqual(question.everything()[qid]["answers"]["scope"]["words"], unsure)
        self.assertIn('Left off the page, for it is no answer: "%s"' % unsure, [e["summary"] for e in self.log()])

    def test_an_answer_cannot_be_left_out(self):
        chosen = dict(spec()["fields"][0], into="docs/concept.md#Scope")
        with mock.patch.object(question, "MOST_QUESTIONS", 4):
            qid = self.ask(chosen, field("hook", "docs/concept.md#Hook"), field("fun", "docs/kill-criteria.md#Fun test", must=False), field("plain"))
        question.answer(qid, {"plan": {"choice": "yes", "words": "Or not?"}, "hook": {"words": "A frog."}, "plain": {"words": "x"}})
        for fid, why in (("plan", "they chose something there"), ("fun", "left it empty"), ("plain", "no field 'plain' that goes onto a page"),
                         ("x", "There are: plan, hook, fun")):
            self.assertIn(why, self.refused(question.write, qid, [fid]), fid)
        self.assertNotIn("A frog.", self.concept.read_text(encoding="utf-8"))
        question.write(qid)
        self.assertIn("stand on their page already", self.refused(question.write, qid, ["hook"]))

    def test_a_question_that_a_copy_of_the_game_asks_is_about_the_pages_of_the_game(self):
        copy = self.tmp / "copy"
        (copy / "docs").mkdir(parents=True)
        (copy / "docs/concept.md").write_text("# C\n\n## Hook\nOther words.\n", encoding="utf-8")
        qid = question.ask("demo", spec(fields=[field("hook", "docs/concept.md#Hook")], show=["docs/concept.md"]), copy)
        self.assertEqual((self.field_of(qid)["now"], question.changed(question.everything()[qid])), ("", []))
        (self.root / "studio.json").write_text('{"projects": []}', encoding="utf-8")
        self.assertIn("lists no game", self.refused(question.ask, "demo", spec(title="Another", show=["docs/concept.md"]), self.game))

    def test_what_they_changed_on_the_page_meanwhile_stays(self):
        qid = self.told(("hook", "docs/concept.md#Hook", "Old words."), ("fun", "docs/kill-criteria.md#Fun test", "Ten minutes."))
        text = self.concept.read_text(encoding="utf-8").replace("## Hook\n", "## Hook\nNewer words.\n")
        self.concept.write_text(text, encoding="utf-8")
        kill = (self.game / "docs/kill-criteria.md").read_bytes()
        self.assertIn("changed after the question was asked", self.refused(question.write, qid))
        self.assertEqual((self.concept.read_text(encoding="utf-8"), (self.game / "docs/kill-criteria.md").read_bytes()), (text, kill))

    def test_only_an_answer_that_is_still_to_be_acted_on_is_written(self):
        qid = self.ask(field("hook", "docs/concept.md#Hook"))
        self.assertIn("is open", self.refused(question.write, qid))
        question.answer(qid, {"hook": {"words": "A frog."}})
        question.write(qid)
        question.close(qid, "It stands there.")
        before = self.concept.read_bytes()
        self.assertIn("is closed", self.refused(question.write, qid))
        self.assertIn("no question", self.refused(question.write, "Q-000000"))
        plain = self.ask()
        question.answer(plain, YES)
        self.assertIn("no field", self.refused(question.write, plain))
        self.assertEqual(self.concept.read_bytes(), before)

    def test_no_agent_writes_on_the_persons_pages(self):
        qid, before = self.told(("hook", "docs/concept.md#Hook", "A frog.")), self.concept.read_bytes()
        for role in ("designer", "builder", "producer", "system"):
            with self.subTest(role), mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.assertIn("only the conversation", self.refused(question.write, qid))
        self.assertEqual(self.concept.read_bytes(), before)

    def test_the_page_is_named_as_a_command_takes_it(self):
        """The conversation commits it next, and a path with \\ in it is none in a Bash of Windows'."""
        game = self.root / "games" / "J\u00f6rgs frog"
        shutil.copytree(self.game, game)
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": "games/J\u00f6rgs frog"}]}), encoding="utf-8")
        qid = self.told(("hook", "docs/concept.md#Hook", "A frog."))
        self.assertEqual(self.cli(question, "write", qid), (0, '"games/J\u00f6rgs frog/docs/concept.md": written\n'))

    def test_a_write_that_fails_leaves_the_page_whole(self):
        qid, before = self.told(("hook", "docs/concept.md#Hook", "A frog.")), self.concept.read_bytes()
        with mock.patch.object(records.os, "replace", side_effect=OSError("the disk is full")):
            self.assertIn("the disk is full", self.refused(question.write, qid))
        self.assertEqual(self.concept.read_bytes(), before)
        self.concept.write_bytes(before + b"\xff")
        self.assertIn("UTF-8", self.refused(question.write, qid))
        self.assertEqual(self.concept.read_bytes(), before + b"\xff")


IDEA = "A frog. " * 60 + "\r\n\r\n## It hops\n- over cars\nand it is never mean."
OWN = ("A frog. " * 20)[:-2] + " ..."  # how it is told in one line


class OwnTextTests(TalkBase):
    """A choice that stands for a longer text of the person's: it names their wish."""
    HOOK = "docs/concept.md#Hook"

    def yours(self, wid, into=HOOK, **more):
        return dict({"id": "hook", "label": "The game", "into": into, "words": "may",
                     "choices": [dict({"id": "yours", "label": "Your own words", "wish": wid}, **more), {"id": "short", "label": "A frog."}]})

    def text_of(self, qid):
        return [c["text"] for c in self.field_of(qid)["choices"]]

    def test_the_whole_wish_goes_onto_the_page_and_the_answer_says_how_it_begins(self):
        qid = self.ask(self.yours(wish.make("studio", IDEA, "new-game", "Frog")))
        self.assertEqual(self.text_of(qid), [IDEA, ""])
        self.assertIn("    | ## It hops\n    | - over cars", self.cli(question, "show", qid)[1])
        question.answer(qid, {"hook": {"choice": "yours", "words": "And flies."}})
        self.assertEqual(question.in_words(question.everything()[qid]), [("The game", OWN + " And flies.")])
        self.assertTrue(self.log()[-1]["summary"].endswith("The game: %s And flies." % OWN))
        said = self.cli(question, "show", qid)[1]
        self.assertIn("choice=yours, Your own words\n", said)
        self.assertIn("    | ## It hops\n    | - over cars", said)
        question.write(qid)
        page = self.concept.read_bytes().decode()
        self.assertIn("## Hook\n%s\n\nAnd flies.\n\n## " % IDEA.replace("\r\n", "\n").replace("## It", "\\## It"), page)
        self.assertNotIn("Your own words", page)
        self.assertEqual(question.write(qid), [(self.concept, False)])

    def test_another_choice_takes_the_place_of_the_whole_text_and_keeps_what_they_added(self):
        wid = wish.make("demo", IDEA)
        for n, (choice, added) in enumerate((("yours", "And flies."), ("yours", None), ("short", None), ("yours", None))):
            qid = self.ask(self.yours(wid), title="Hook %d" % n)
            question.answer(qid, {"hook": {"choice": choice, "words": added or self.field_of(qid)["now"]}})
            question.write(qid)
            question.close(qid, "It stands there.")
            stands = question._as_said(records.section_text(self.concept.read_text(encoding="utf-8"), "Hook").strip())
            self.assertEqual(stands, (IDEA.replace("\r\n", "\n") if choice == "yours" else "A frog.") + "\n\nAnd flies.")

    def test_a_wish_that_is_not_there_or_is_about_another_game_is_refused(self):
        other, own = wish.make("toad", "a toad"), wish.make("demo", "a frog")
        self.assertIn("there is no wish W-000000", self.refused(self.ask, self.yours("W-000000")))
        self.assertIn("about another game, toad", self.refused(self.ask, self.yours(other)))
        self.assertIn("about another game, demo", self.refused(question.ask, "studio", spec(fields=[self.yours(own, "")])))
        for odd in ("Q-000000", 7, ["x"], None):
            self.assertIn("id of a wish", self.refused(self.ask, self.yours(odd)))
        self.assertEqual(self.text_of(self.ask(self.yours(own))), ["a frog", ""])

    def test_nobody_puts_a_text_into_their_mouth(self):
        self.assertIn("only ever taken from the wish", self.refused(self.ask, self.yours("", text="I want a shop in it.")))
        qid = self.ask(self.yours(wish.make("demo", "a frog"), text="I want a shop in it."))
        self.assertEqual(self.text_of(qid), ["a frog", ""])

    def test_a_label_that_is_too_long_is_told_the_limit_and_the_way_out(self):
        said = self.refused(self.ask, self.yours("", label="x" * 560))
        self.assertIn("560 characters long, and there is room for 300", said)
        self.assertIn('"wish": "W-..."', said)
        self.assertNotIn("each choice is", said)


class PictureTests(TalkBase):
    """Three pictures of how the game may look, and the person clicks one."""
    LINE = "The picture: docs/drafts/%s.svg"

    def setUp(self):
        super().setUp()
        (self.game / "docs" / "drafts").mkdir()
        for n, name in enumerate("abcdef"):
            self.draw(name, '<rect width="%d" height="9"/>' % (n + 1))

    def draw(self, name, inside):
        (self.game / "docs" / "drafts" / (name + ".svg")).write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">%s</svg>' % inside, encoding="utf-8")

    def looks(self, names="abc", **changes):
        choices = [{"id": n, "label": "Look " + n.upper(), "means": "One sees " + n, "picture": "docs/drafts/%s.svg" % n} for n in names]
        return dict({"id": "look", "label": "Which one?", "words": "may", "into": "docs/direction.md#Look", "suggest": names[0],
                     "choices": [*choices, {"id": "none", "label": "None of these"}]}, **changes)

    def click(self, names, choice="", words=None):
        """One such question, asked, answered, written and closed. Gives what stood in the box, and what stands on the page then."""
        qid = self.ask(self.looks(names), title="How shall it look? " + names, about=["demo look"])
        box = self.field_of(qid)["now"]
        question.answer(qid, {"look": dict({"choice": choice}, **({} if words is None else {"words": words}))})
        for _ in range(2):  # once more does no harm
            question.write(qid)
        question.close(qid, "It will look like that.")
        return box, self.stands()

    def stands(self):
        return records.section_text((self.game / "docs/direction.md").read_text(encoding="utf-8"), "Look").strip()

    def test_the_picture_that_they_click_stands_on_their_page_below_its_name_and_their_words(self):
        page = (self.game / "docs/direction.md").read_text(encoding="utf-8")
        self.assertEqual(("", "Look B\n\nBut darker.\n\n" + self.LINE % "b"), self.click("abc", "b", "But darker."))
        self.assertEqual("b.svg", drafts.chosen(self.game).name)
        self.assertEqual(page.partition("## Sound")[2], (self.game / "docs/direction.md").read_text(encoding="utf-8").partition("## Sound")[2])

    def test_a_later_click_takes_the_place_of_the_first_and_they_never_see_the_line_in_their_box(self):
        self.click("abc", "b", "But darker.")
        self.assertEqual(("But darker.", "Look D\n\nBut darker.\n\n" + self.LINE % "d"), self.click("def", "d"))
        self.assertEqual("d.svg", drafts.chosen(self.game).name)

    def test_with_none_of_them_only_their_words_stand_there(self):
        self.assertEqual("Like an old map.", self.click("abc", "none", "Like an old map.")[1])
        self.assertIsNone(drafts.chosen(self.game))
        self.click("abc", "a", "")
        self.assertEqual(("", ""), self.click("def", "none", ""))
        self.assertIsNone(drafts.chosen(self.game))
        self.click("abc", "a", "")
        self.assertEqual(("", "Rounder."), self.click("def", "none", "Rounder."))

    def test_none_without_a_word_leaves_the_page_as_it_began(self):
        before = (self.game / "docs/direction.md").read_bytes()
        self.click("abc", "none")
        self.assertEqual(before, (self.game / "docs/direction.md").read_bytes())

    def test_another_question_about_the_look_leaves_the_picture_there(self):
        self.click("abc", "a", "Dark.")
        qid = self.told(("look", "docs/direction.md#Look", "Bright."))
        self.assertEqual("Look A\n\nDark.", self.field_of(qid)["now"])
        question.write(qid)
        self.assertEqual("Bright.\n\n" + self.LINE % "a", self.stands())

    def test_words_alone_do_not_say_which_picture_they_mean(self):
        """Somebody wrote "I love it" below a picture and sent that. The game got no picture and no style, and nobody noticed."""
        look = self.ask(self.looks("abc"), title="Which one?")
        with self.assertRaises(question.Refused) as no:
            question.answer(look, {"look": {"words": "I love it."}})
        self.assertIn("take one of the pictures too, or \"None of these\"", str(no.exception))
        self.assertEqual(question.everything()[look]["state"], question.OPEN)
        question.answer(look, {"look": {"choice": "none", "words": "Darker, please."}})
        self.assertEqual(question.everything()[look]["state"], question.ANSWERED)

    def test_an_answer_of_before_that_had_words_alone_still_counts(self):
        look = self.ask(self.looks("abc"), title="Which one?")
        with mock.patch.object(question, "answer_problems", lambda question_, answers, new=False, was=question.answer_problems: was(question_, answers)):
            question.answer(look, {"look": {"words": "I love it."}})
        self.assertEqual(question.everything()[look]["state"], question.ANSWERED)

    def test_after_a_no_the_next_pictures_do_not_wait_for_the_first_form_either(self):
        for first in ("form", "pictures"):
            with self.subTest(first=first):
                page = self.game / "docs/direction.md"
                before = page.read_bytes()
                form = self.ask(field("look", "docs/direction.md#Look", must=False), title="What is it? " + first)
                no = self.ask(self.looks("abc"), title="Which one? " + first)
                question.answer(no, {"look": {"choice": "none", "words": "Too dark."}})
                question.write(no), question.close(no, "done")
                look = self.ask(self.looks("def"), title="Which of these? " + first)
                question.answer(form, {"look": {"words": "Nothing pink."}})
                question.answer(look, {"look": {"choice": "e", "words": "Brighter."}})
                for qid in (form, look) if first == "form" else (look, form):
                    question.write(qid)
                self.assertEqual("\n\n".join(["Look E", "Brighter.", "Nothing pink.", self.LINE % "e"]), self.stands(), "the new words take the place of the old ones")
                question.close(form, "done"), question.close(look, "done")
                page.write_bytes(before)

    def test_the_first_form_and_the_pictures_can_wait_side_by_side_and_neither_answer_is_lost(self):
        for first in ("form", "pictures"):
            with self.subTest(first=first):
                page = self.game / "docs/direction.md"
                before = page.read_bytes()
                form = self.ask(field("look", "docs/direction.md#Look", must=False), title="What is it? " + first)
                look = self.ask(self.looks("abc"), title="Which one? " + first)
                question.answer(form, {"look": {"words": "Nothing pink."}})
                question.answer(look, {"look": {"choice": "b", "words": "But darker."}})
                for qid in ((form, look) if first == "form" else (look, form)) * 2:
                    question.write(qid)
                words = ["But darker.", "Nothing pink."]
                self.assertEqual("\n\n".join(["Look B", *words, self.LINE % "b"]), self.stands())
                question.close(form, "done"), question.close(look, "done")
                page.write_bytes(before)

    def test_what_they_changed_on_the_page_meanwhile_stays(self):
        self.click("abc", "a", "Dark.")
        qid, page = self.ask(self.looks("def")), self.game / "docs/direction.md"
        question.answer(qid, {"look": {"choice": "d"}})
        page.write_text(page.read_text(encoding="utf-8").replace("Look A", "Look A, or nearly"), encoding="utf-8")
        self.assertIn("was changed after", self.refused(question.write, qid))

    def test_an_answer_counts_only_for_the_pictures_as_they_were(self):
        qid = self.ask(self.looks())
        self.assertEqual([], question.changed(question.everything()[qid]))
        self.draw("b", "<circle r='9'/>")
        self.assertEqual(["docs/drafts/b.svg"], question.changed(question.everything()[qid]))
        self.assertIn("has changed since", self.refused(question.answer, qid, {"look": {"choice": "a"}}))
        (self.game / "docs/drafts/a.svg").unlink()
        self.assertEqual(["docs/drafts/a.svg", "docs/drafts/b.svg"], question.changed(question.everything()[qid]))

    def test_a_picture_that_was_drawn_anew_after_the_click_is_not_the_one_they_chose(self):
        qid, before = self.ask(self.looks()), self.stands()
        question.answer(qid, {"look": {"choice": "b"}})
        self.draw("b", "<circle r='9'/>")
        self.assertIn("docs/drafts/b.svg is not the picture any more", self.refused(question.write, qid))
        self.assertEqual(before, self.stands())
        question.close(qid, "The picture had changed. The studio asks you again.")
        qid = self.ask(self.looks())
        question.answer(qid, {"look": {"choice": "c"}})
        self.draw("a", "<circle r='8'/>")  # one that they did not choose may change
        question.write(qid)
        self.assertEqual("c.svg", drafts.chosen(self.game).name)

    def test_only_sound_pictures_of_this_game_can_be_asked_about(self):
        (self.game / "docs" / "a.svg").write_bytes((self.game / "docs/drafts/a.svg").read_bytes())
        self.draw("g", "<script>1</script>")
        for name, why in (("docs/a.svg", "one of the game's own"), ("docs/drafts/../a.svg", "one of the game's own"), (7, "one of the game's own"),
                          ("docs/drafts/z.svg", "it is not there"), ("docs/drafts/g.svg", "<script> may not"), ("docs/drafts/b.svg", "the same picture")):
            field = self.looks()
            field["choices"][0]["picture"] = name
            self.assertIn(why, self.refused(self.ask, field), name)
        field = self.looks()
        self.assertIn("into", self.refused(self.ask, dict(field, into="docs/direction.md#Sound")))
        self.assertIn("every choice has a picture", self.refused(self.ask, dict(field, choices=field["choices"][::-1])))
        del field["choices"][1]["picture"]
        self.assertIn("every choice has a picture", self.refused(self.ask, field))
        self.assertIn("into", self.refused(question.ask, "studio", spec(fields=[self.looks(into="")])))

    def test_who_knows_nothing_of_the_question_reads_which_picture_it_was(self):
        qid = self.ask(self.looks())
        self.assertIn("the picture of 'Look B': docs/drafts/b.svg", question.tell(question.everything()[qid]))
        question.answer(qid, {"look": {"choice": "b"}})
        self.assertIn("the picture that they chose: docs/drafts/b.svg", question.tell(question.everything()[qid]))


class AskAndAnswerTests(TalkBase):
    def test_from_the_question_to_what_became_of_it(self):
        file = self.tmp / "q.json"
        file.write_text(json.dumps(spec(fields=[field("hook", "docs/concept.md#Hook")])), encoding="utf-8")
        code, said = self.cli(question, "ask", "--project-dir", self.game, file)
        self.assertEqual((code, file.exists()), (0, False), said)
        qid = said.split(":")[0]
        file.write_text(json.dumps({"hook": {"words": "A frog."}}), encoding="utf-8")
        code, said = self.cli(question, "answer", qid, file)
        self.assertEqual((code, file.exists()), (0, False), said)
        self.assertIn("question.py write " + qid, said)
        self.assertIn("On yes: build.", said)
        self.assertEqual(self.cli(question, "write", qid), (0, "%s: written\n" % fc.typed(self.concept)))
        self.assertEqual(self.cli(question, "write", qid), (0, "%s: holds it already\n" % fc.typed(self.concept)))
        self.assertEqual(self.cli(question, "close", qid, "--outcome", "It is built.")[0], 0)
        self.assertEqual(self.cli(question, "list"), (0, "No question is open.\n"))
        self.assertIn("It is built.", self.cli(question, "show", qid)[1])
        self.assertEqual([e["type"] for e in self.log()], ["question.asked", "question.answered", "question.closed"])
        self.assertEqual([e["actor"] for e in self.log()], ["system", "human", "system"])

    def test_a_question_that_was_answered_meanwhile_is_not_taken_back(self):
        """An answer came half a second before its question was closed as out of date. Nobody ever read it."""
        qid = self.ask(field("loop", label="The loop"))
        question.answer(qid, {"loop": {"words": "Jump, land, jump."}})
        said = self.refused(question.close, qid, "It is out of date.", take_back=True)
        for part in ("has answered %s meanwhile" % qid, "| Jump, land, jump.", "What to do with it: On yes: build.", "close %s --outcome" % qid):
            self.assertIn(part, said)
        self.assertEqual(self.cli(question, "close", qid, "--take-back", "--outcome", "It is out of date.")[0], 1)
        self.assertIn("The loop: Jump, land, jump.", self.cli(question, "close", qid, "--outcome", "It is built.")[1])

    def test_whoever_closes_a_question_without_an_answer_says_so(self):
        qid = self.ask()
        self.assertIn("close %s --take-back --outcome" % qid, self.refused(question.close, qid, "It is built."))
        self.assertIn("close %s --take-back --outcome" % qid, self.refused(self.ask))
        self.assertEqual(self.cli(question, "close", qid, "--take-back", "--outcome", "It is out of date."), (0, "%s: closed\n" % qid))

    def test_who_takes_a_question_back_hears_what_was_sent_when_its_texts_had_changed(self):
        plan = self.game / "docs/spec.md"
        plan.write_bytes(b"One frog.\n")
        qid = self.ask(show=["docs/spec.md"])
        plan.write_bytes(b"Two frogs.\n")
        self.refused(question.answer, qid, {"plan": {"choice": "no", "words": "Three frogs!"}})
        self.assertIn("goes into the new question: The plan: No. Three frogs!",
                      self.cli(question, "close", qid, "--take-back", "--outcome", "Asked anew.")[1])

    def test_what_is_refused_stays_in_its_file(self):
        file = self.tmp / "q.json"
        file.write_text("{", encoding="utf-8")
        self.assertEqual(self.cli(question, "ask", "--project-dir", self.game, file)[0], 1)
        self.assertTrue(file.exists())

    def test_a_question_may_be_about_no_game(self):
        file = self.tmp / "q.json"
        file.write_text(json.dumps(spec(about=[])), encoding="utf-8")
        self.assertEqual(self.cli(question, "ask", file)[0], 0)
        self.assertEqual([q["project"] for q in question.everything().values()], ["studio"])
        self.assertIn("--project-dir", self.refused(question.ask, "studio", spec(show=["docs/concept.md"])))

    def test_the_same_question_is_not_asked_twice_and_the_builder_asks_nobody(self):
        qid = self.ask()
        self.assertIn("%s asks this already" % qid, self.refused(self.ask))
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"):
            self.assertIn("the builder asks nobody", self.refused(self.ask, title="Another"))

    def test_an_id_that_is_taken_is_not_given_twice(self):
        for tool, make in ((question, lambda n: self.ask(title=n)), (wish, lambda n: wish.make("demo", n))):
            first = make("One")
            with mock.patch.object(tool, "new_id", side_effect=[first, first, first[:2] + "00000a"]):
                self.assertEqual(make("Two"), first[:2] + "00000a")
            self.assertEqual(len(tool.everything()), 2)

    def test_of_two_answers_at_the_same_instant_one_counts_and_the_other_hears_it(self):
        qid, file = self.ask(), self.tmp / "a.py"
        file.write_text("import sys\nsys.path.insert(0, sys.argv[1])\nimport question\ntry:\n    question.answer(sys.argv[2], {'plan': {'words': sys.argv[3]}})\n"
                        "    print('counts')\nexcept question.Refused as e:\n    print(e)\n", encoding="utf-8")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            said = list(pool.map(lambda n: subprocess.run([sys.executable, str(file), str(REPO / "tools"), qid, "words %d" % n], env=self.env,
                                                          capture_output=True, text=True, timeout=30).stdout.strip(), range(2)))
        self.assertEqual(sorted(s == "counts" for s in said), [False, True], said)
        self.assertIn("answered already", said[1 - said.index("counts")])
        self.assertEqual(question.everything()[qid]["answers"]["plan"]["words"], "words %d" % said.index("counts"))
        self.assertEqual([e["type"] for e in self.log()], ["question.asked", "question.answered"])

    def test_two_answers_in_the_log_from_two_computers_count_as_the_first(self):
        qid = self.ask()
        for words in ("first", "second"):
            fc.emit("question.answered", "", project="demo", actor="human", data={"question": qid, "answers": {"plan": {"words": words}}})
        self.assertEqual(question.everything()[qid]["answers"], {"plan": {"choice": "", "words": "first"}})

    def test_an_answer_that_comes_too_late_is_told_what_to_do(self):
        qid = self.ask()
        seen = question.everything()[qid]["seen"]
        self.assertIn("Read it again, then answer", self.refused(question.answer, qid, YES, "0" * 64))
        self.assertIsNotNone(question.answer(qid, YES, seen))
        self.assertIn("answered already, perhaps in another window", self.refused(question.answer, qid, YES, seen))
        question.close(qid, "Done.")
        self.assertIn("closed already, so it needs no answer any more", self.refused(question.answer, qid, YES, seen))
        for odd in ("Q-000000", None, ["x"], {}):
            self.assertIn("Load the page again", self.refused(question.answer, odd, YES))

    def test_an_answer_counts_only_for_the_texts_as_they_were_when_it_was_asked(self):
        plan, ticket = self.game / "docs/spec.md", self.game / "tickets/T-0001.md"
        plan.write_bytes(b"# Plan\nOne frog.\n")
        ticket.write_bytes(b"---\nid: T-0001\nstate: backlog\n---\n\n# T-0001: Jump\nHigh.\n")
        qid = self.ask(show=["docs/spec.md", "tickets/T-0001.md"])
        plan.write_bytes(b"\xef\xbb\xbf# Plan\r\nOne frog.\r\n")  # as another computer writes it
        ticket.write_bytes(ticket.read_bytes().replace(b"backlog", b"ready"))  # which nobody is shown
        self.assertEqual(question.changed(question.everything()[qid]), [])
        self.assertNotIn("anew", self.cli(question, "list")[1] + self.cli(question, "show", qid)[1])
        whole = ticket.read_bytes()
        for change in (lambda: plan.write_bytes(b"# Plan\nTwo frogs.\n"), plan.unlink, lambda: ticket.write_bytes(whole + b"Far.\n")):
            change()
            seen = question.everything()[qid]["seen"]
            self.assertIn("The studio will ask again", self.refused(question.answer, qid, YES, seen))
        self.assertNotIn("is kept", self.refused(question.answer, qid, YES))
        self.assertIn("is kept", self.refused(question.answer, qid, {"plan": {"choice": "no", "words": "Three frogs!"}}))
        self.assertEqual((question.everything()[qid]["state"], question.everything()[qid]["answers"]), ("open", {}))
        self.assertIn("take it back, then ask anew", self.cli(question, "list")[1])
        said = self.cli(question, "show", qid)[1]
        self.assertIn("docs/spec.md, tickets/T-0001.md. Take it back, then ask anew: python tools/question.py close %s --take-back" % qid, said)
        self.assertIn("It is no answer", said)
        self.assertIn("| Three frogs!", said)
        question.close(qid, "The plan has changed.", take_back=True)
        self.assertIn("| Three frogs!", self.cli(question, "show", qid)[1])
        plan.write_bytes(b"# Plan\nThree frogs.\n")
        question.answer(self.ask(show=["docs/spec.md", "tickets/T-0001.md"]), YES)

    def test_what_an_answer_lacks_is_said_in_words_for_the_person(self):
        qid = self.ask({"id": "pick", "label": "Your pick", "choices": spec()["fields"][0]["choices"]}, field("why"))
        good = {"pick": {"choice": "yes"}, "why": {"words": "It jumps."}}
        for change, want in (({"pick": {}}, "Your pick: choose one"), ({"why": {"words": " \n"}}, "Why: write a few words"),
                             ({"why": {"words": "x" * 5001}}, "Why: this is 5001 characters long, and there is room for 5000. Make it shorter"),
                             ({"why": {"words": HALF}}, "Why: " + question.HALF), ({"pick": {"choice": "maybe"}}, "Your pick: " + question.NOT_OURS),
                             ({"pick": {"choice": "yes", "words": "x"}}, "Your pick: only a choice is asked for here, no words"),
                             ({"why": 3}, "Why: " + question.NOT_OURS), ({"other": {}}, question.NOT_OURS)):
            with self.subTest(str(change)[:60]):
                self.assertEqual(self.refused(question.answer, qid, dict(good, **change)), want)
        for odd in (None, [], "yes", {}):
            self.assertTrue(self.refused(question.answer, qid, odd))
        question.answer(qid, good)

    def test_no_choice_promises_that_nobody_will_ask(self):
        """"All four, one after the other, without asking in between", and each was asked about all the same."""
        for label, means in (("All four, without asking in between", ""), ("All four", "They are built without your yes"),
                             ("All four, without waiting for my yes", ""), ("All four", "The studio goes on without waiting for you"), ("All four without my OK", ""),
                             ("All four", "They are built without another yes of yours"), ("Yes, and do not ask me again", ""), ("Yes, don\u2019t ask me", ""),
                             ("All four", "No need to ask"), ("All four", "Built without checking back with you"), ("All four, no confirmation needed", ""), ("All four", "You are not asked again"), ("All four", "Nothing of it needs to wait: you will not be asked."),
                             ("All four", "The studio will not ask about them again")):
            said = spec()
            said["fields"][0]["choices"][0].update(label=label, means=means)
            self.assertIn("is asked for all the same", " ".join(question.problems_of(said)), label + means)
        for label, means in (("Ask me first", "Each of them waits for your yes"), ("All four", "One after the other, without music"), ("Without the snow", "Ok as it is"),
                             ("A name", "The game does not ask for a name when it begins"), ("None", "I have no questions")):
            said = spec()
            said["fields"][0]["choices"][0].update(label=label, means=means)
            self.assertEqual(question.problems_of(said), [], label)

    def test_a_story_may_tell_of_somebody_who_does_not_ask(self):
        """Such a choice goes onto the person's page and is about the game, not about what the studio may do."""
        said = spec()
        said["fields"][0]["into"] = "docs/design.md#Story"
        said["fields"][0]["choices"][0].update(label="The lost dog", means="It follows the fox without being asked")
        self.assertEqual(question.problems_of(said), [])

    def test_the_words_know_where_the_button_of_the_game_stands(self):
        for text in ("The village is built, and you can play it below.", "Play the sketch below.", "You can play the quick sketch below.", "It can be played below."):
            self.assertIn("stands above the text", " ".join(question.problems_of(spec(text=text, play="game"))))
        asks = spec(play="game")
        asks["fields"][0]["label"] = "Play the first version below. Is it good enough?"
        self.assertIn("stands above the text", " ".join(question.problems_of(asks)))
        for fine in (spec(text="You can play it below.") , spec(text="You can play it. Say below what bothers you.", play="game"),
                     spec(text="Play the game and say below what bothers you.", play="game")):
            self.assertEqual(question.problems_of(fine), [])

    def test_a_log_that_cannot_be_read_is_not_taken_for_an_empty_one(self):
        qid = self.ask()
        with mock.patch.object(fc, "read_log", side_effect=OSError("in use")):
            self.assertIn("in use", self.refused(question.answer, qid, YES))
            self.assertIn("in use", self.refused(wish.make, "demo", "a frog"))

    def test_the_interviews_of_the_skills_fit_into_one_question(self):
        """Every question of a topic or of a part, "I don't know" with each, what they want to see, and a sentence before it."""
        topics = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((REPO / "catalog").glob("*/*.json"))]
        parts = json.loads((REPO / "catalog/game-map.json").read_text(encoding="utf-8"))["parts"]
        guided = max((t["questions"] for t in topics if t.get("questions")), key=len)
        starter = max((p["starter_questions"] for p in parts), key=len)
        for asked in [t["questions"] for t in topics if t.get("questions")] + [guided + [{"ask": q} if isinstance(q, str) else q for q in starter]]:
            fields = [{"id": "q%d" % i, "label": q.get("ask") or q.get("question"), "help": q.get("why", ""), "words": "may" if q.get("choices") else "must",
                       "choices": [{"id": "c%d" % n, "label": c["label"], "means": c.get("means", "")} for n, c in enumerate(q["choices"])]
                       + [{"id": "unknown", "label": "I don't know"}] if q.get("choices") else []} for i, q in enumerate(asked)]
            self.assertEqual(question.problems_of(spec(fields=fields + [{"id": "goal", "label": "What should the player see or feel?"}])), [])
        listed = "\n".join("- %s: needed. %s" % (p["title"], p["often_not_needed_when"]) for p in parts)  # the one list of /map tailor
        self.assertEqual(question.problems_of(spec(text=listed)), [])
        for stage in {p["stage"] for p in parts}:  # a mark for each part of a stage: needed, not needed, later, done
            marks = [{"id": p["id"], "label": p["title"], "help": p["enough"], "words": "may", "choices": [{"id": m, "label": m} for m in "abcd"]}
                     for p in parts if p["stage"] == stage]
            self.assertEqual(question.problems_of(spec(fields=marks)), [])
        for pages in (("concept", "kill-criteria"), ("design",), ("direction",)):
            into = ["docs/%s.md#%s" % (p, h[0]) for p in pages for h in question._headings((self.game / "docs" / (p + ".md")).read_text(encoding="utf-8"))
                    if h[3] == 2 and h[0] != "Kill criteria"]
            for some in (into[at:at + question.MOST_QUESTIONS] for at in range(0, len(into), question.MOST_QUESTIONS)):
                self.assertTrue(self.ask(*(field("f%d" % i, where) for i, where in enumerate(some)), title=str(some)))


class WhoTests(TalkBase):
    def nobody_else(self, why):
        for call in (lambda: question.answer(self.qid, YES), lambda: wish.make("demo", "a frog")):
            self.assertIn(why, self.refused(call))
        self.assertEqual({e["control"] for e in self.log() if e["type"] == "control.blocked"}, {"C19"})
        self.assertEqual((question.everything()[self.qid]["state"], wish.everything()), ("open", {}))

    def setUp(self):
        super().setUp()
        self.qid = self.ask()

    def test_no_agent_answers_or_wishes(self):
        for role in ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "system", "bulder"):
            with self.subTest(role), mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.nobody_else("is for the person alone")

    def test_no_agent_puts_aside_what_the_person_has_said(self):
        question.answer(self.qid, YES)
        wid = wish.make("demo", "a frog")
        with mock.patch.dict(os.environ, STUDIO_ROLE="producer"):
            self.assertIn("only the conversation", self.refused(question.close, self.qid, "Done."))
            self.assertIn("only the conversation", self.refused(wish.take, wid, "Done."))
        self.assertEqual((question.everything()[self.qid]["state"], wish.everything()[wid]["state"]), ("answered", "waits"))

    def test_nobody_answers_in_a_session_without_the_guards(self):
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1"):
            self.nobody_else("nobody can tell here")

    def test_in_a_run_only_what_the_person_has_just_typed_there_counts(self):
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1"):
            fc.note_guards("s1")
            self.assertIsNone(running.begin())
            self.nobody_else("here the studio works by itself")
            running.note(here=True)
            question.answer(self.qid, YES)
            self.assertEqual(self.cli(wish, "say", " a frog")[0], 0)

    def test_the_dashboard_may_while_a_run_is_on(self):
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1"):
            fc.note_guards("s1")
            running.begin()
        question.answer(self.qid, YES)
        self.assertTrue(wish.make("demo", "a frog"))

    def test_what_an_agent_wrote_into_the_log_as_an_answer_or_a_wish_does_not_count(self):
        fc.emit("question.answered", "", project="demo", actor="producer", data={"question": self.qid, "answers": YES})
        fc.emit("wish.made", "", project="demo", actor="system", data={"wish": "W-000001", "text": "a frog"})
        self.assertEqual((question.everything()[self.qid]["state"], wish.everything()), ("open", {}))


class DecisionTests(TalkBase):
    """The first form is the first of the four decisions: the yes to the same words is not asked for a second time."""
    HOOK, LOOP = field("hook", "docs/concept.md#Hook"), field("loop", "docs/concept.md#Core loop")
    TOLD = {"hook": {"words": "A frog."}, "loop": {"words": "Hop."}}

    def begin(self, yes="Yes, begin", **more):
        return dict({"id": "begin", "label": "Shall the studio begin with this game?", "gate": "concept", "words": "may", "suggest": "yes", "choices": [
            {"id": "yes", "label": yes, "decides": "approve"}, {"id": "no", "label": "Not yet"}]}, **more)

    def form(self, **more):
        return self.ask(self.HOOK, self.LOOP, self.begin(**more), about=["demo concept"])

    def say(self, qid, choice, words=""):
        return question.answer(qid, dict(self.TOLD, begin={"choice": choice, "words": words}))

    def decided(self):
        return [e for e in self.log() if e["type"] == "gate.decided"]

    def test_a_yes_is_the_decision_and_stands_before_the_answer(self):
        qid = self.form()
        self.say(qid, "yes", "Small cars,\nplease.")
        gate, said = self.log()[-2:]
        self.assertEqual((gate["type"], gate["actor"], gate["control"], gate["project"]), ("gate.decided", "human", "C19", "demo"))
        self.assertEqual(gate["data"], {"gate": "concept", "decision": "approve", "note": "Small cars,\nplease.", "question": qid})
        self.assertEqual(studio_events.state(self.log())["projects"]["demo"]["gates"]["concept"], "approved")
        self.assertEqual(said["type"], "question.answered")
        self.assertIn("like this? Shall the studio begin with this game?: Yes, begin", said["summary"], "the one line that the page shows of it")
        self.assertIn("they have said yes to the first stage", question.tell(question.everything()[qid]))

    def test_every_other_choice_decides_nothing_and_neither_do_words_alone(self):
        for n, one in enumerate(({"choice": "no", "words": "The end."}, {"words": "Yes, begin"})):
            qid = self.ask(self.HOOK, self.LOOP, self.begin(), title="Form %d" % n)
            question.answer(qid, dict(self.TOLD, begin=one))
            self.assertNotIn("said yes to the first stage", question.tell(question.everything()[qid]))
            question.write(qid)
            question.close(qid, "Asked anew.")
        self.assertEqual(self.decided(), [])
        self.assertTrue(self.ask(self.begin(), title="Once more"), "after a no it is asked again, and the page says now what the game is")

    def test_when_the_program_dies_in_between_the_same_answer_once_more_does_no_harm(self):
        qid, real = self.form(), fc.emit

        def dies(kind, *args, **kw):
            if kind == "question.answered":
                raise KeyboardInterrupt
            return real(kind, *args, **kw)
        with mock.patch.object(fc, "emit", dies), self.assertRaises(KeyboardInterrupt):
            self.say(qid, "yes")
        self.assertEqual((question.everything()[qid]["state"], len(self.decided())), ("open", 1))
        self.assertIn("your yes to this game was written down already", self.refused(self.say, qid, "no"))
        self.say(qid, "yes")
        self.assertEqual((question.everything()[qid]["state"], len(self.decided())), ("answered", 1))

    def test_no_agent_and_no_run_can_write_the_decision(self):
        """Whatever an agent has made up, such as a label that hides what it decides: only the click of the person writes it."""
        qid = self.form(label="Which colour do you like?", yes="Red")
        for role in ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "system"):
            with self.subTest(role), mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.assertIn("is for the person alone", self.refused(self.say, qid, "yes"))
        with a_run():
            self.assertIn("here the studio works by itself", self.refused(self.say, qid, "yes"))
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s2"):
            self.assertIn("nobody can tell here", self.refused(self.say, qid, "yes"))
        fc.emit("question.answered", "", project="demo", actor="producer", data={"question": qid, "answers": dict(self.TOLD, begin={"choice": "yes"})})
        self.assertEqual((question.everything()[qid]["state"], self.decided()), ("open", []))

    def test_the_form_says_itself_that_it_is_a_decision_whatever_the_agent_has_written(self):
        qid = self.form(label="Which colour do you like?", help="It decides nothing.", yes="Red")
        shown = question.everything()[qid]["fields"][-1]
        self.assertEqual(shown["help"], question.DECIDES % "Red")
        for said in ("first of your four decisions", 'With "Red" the studio begins', "you see the plan before the real game is built"):
            self.assertIn(said, shown["help"])

    def test_it_is_asked_only_while_there_is_something_to_decide(self):
        self.assertIn("nothing stands under 'Core loop'", self.refused(self.ask, self.HOOK, self.begin()))
        self.assertIn("needs the game", self.refused(question.ask, "studio", spec(fields=[self.begin()])))
        self.assertIn("lists no game 'other'", self.refused(question.ask, "other", spec(fields=[self.HOOK, self.LOOP, self.begin()]), self.game))
        fc.emit("gate.requested", "please", project="demo", actor="producer", data={"gate": "concept"})
        self.assertIn("waits for its decision on a card", self.refused(self.form))
        for decision, stands in (("reject", "rejected"), ("approve", "approved"), ("kill", "killed")):
            fc.emit("gate.decided", "so", project="demo", actor="human", data={"gate": "concept", "decision": decision})
            self.assertIn("has its decision already: " + stands, self.refused(self.form))
        fc.emit("project.created", "anew", project="demo")
        self.assertTrue(self.form(), "a game that was made again under this name begins without the old decisions")

    def test_a_form_that_decides_something_else_is_refused(self):
        two = self.begin()["choices"]
        for wrong, why in (({"gate": "slice"}, "'gate' can only be 'concept'"), ({"gate": True}, "'gate' can only be"), ({"must": False}, "has to be answered"),
                           ({"gate": ""}, "in a field with 'gate'"), ({"choices": [dict(c, decides="") for c in two]}, "exactly one"),
                           ({"choices": [dict(c, decides="approve") for c in two]}, "exactly one"), ({"choices": [two[0], dict(two[1], decides="kill")]}, "can only be 'approve'")):
            with self.subTest(wrong):
                self.assertIn(why, self.refused(self.form, **wrong))
        self.assertIn("only one field", self.refused(self.ask, self.HOOK, self.LOOP, self.begin(), self.begin(id="more")))
        self.assertIn("goes to no page", self.refused(self.ask, self.LOOP, self.begin(into="docs/concept.md#Hook")), "a yes does not say what the game is")
        self.assertIn("nobody could tell which one is the yes", self.refused(self.form, choices=[dict(two[0], label="Red"), dict(two[1], label=" red ")]))

    def test_a_form_that_is_still_open_when_the_stage_was_decided_otherwise(self):
        qid = self.form()
        fc.emit("gate.decided", "no", project="demo", actor="human", data={"gate": "concept", "decision": "kill"})
        self.assertIn("you have stopped this game since", self.refused(self.say, qid, "yes"))
        fc.emit("gate.decided", "no", project="demo", actor="human", data={"gate": "concept", "decision": "reject"})
        self.say(qid, "yes")
        self.assertEqual(self.decided()[-1]["data"]["question"], qid, "their newest word holds")

    def test_a_form_without_the_field_decides_nothing_as_before(self):
        qid = self.ask(self.HOOK, self.LOOP, {"id": "enough", "label": "Are your answers above good enough to begin with?", "choices": [
            {"id": "yes", "label": "Yes, go on with them"}, {"id": "no", "label": "No"}]})
        question.answer(qid, dict(self.TOLD, enough={"choice": "yes"}))
        self.assertEqual((question.everything()[qid]["state"], self.decided()), ("answered", []))


class ReadersTests(TalkBase):
    def test_a_game_made_again_under_the_same_name_begins_without_the_old_questions_and_wishes(self):
        old, other = self.ask(), question.ask("studio", spec())
        said, about_none = wish.make("demo", "higher"), wish.make("studio", "a new game")
        fc.emit("project.created", "", project="demo")
        self.assertEqual((list(question.everything()), list(wish.everything())), ([other], [about_none]))
        self.assertIn("not there any more", self.refused(question.answer, old, YES))
        self.assertIn("no wish", self.refused(wish.take, said, "x"))
        new = self.ask()  # the same words again are no question that is open already
        self.assertEqual(list(question.everything()), [other, new])

    def test_nothing_in_the_log_breaks_the_readers(self):
        qid, wid = self.ask(), wish.make("demo", "higher")
        asked, made = (next(e for e in self.log() if e["type"] == t) for t in ("question.asked", "wish.made"))
        odd = (None, 7, True, "", "x", HALF, [], [[]], {}, {"a": []}, [None], [{"id": []}])
        with self.events.open("a", encoding="utf-8", newline="\n") as f:
            f.write("no json\n[]\n3\n" + "[" * 5000 + "\n")
            for i, one in enumerate((asked, made)):
                fresh = dict(one["data"], **{"question" if i == 0 else "wish": "QW"[i] + "-0000ff"})
                for value in odd:
                    for key in one:
                        f.write(json.dumps(dict(one, data=fresh, **{key: value}) if key != "data" else dict(one, data=value)) + "\n")
                    for key in fresh:
                        f.write(json.dumps(dict(one, data=dict(fresh, **{key: value}))) + "\n")
                    for key in ("id", "label", "help", "must", "suggest", "choices", "words", "into", "now") if i == 0 else ():
                        f.write(json.dumps(dict(one, data=dict(fresh, fields=[dict(fresh["fields"][0], **{key: value})]))) + "\n")
                    for key in ("id", "label", "means", "wish", "text") if i == 0 else ():
                        plan = fresh["fields"][0]
                        some = [dict(plan["choices"][0], **{key: value}), plan["choices"][1]]
                        f.write(json.dumps(dict(one, data=dict(fresh, fields=[dict(plan, choices=some)]))) + "\n")
                    for kind, data in (("question.answered", {"question": qid, "answers": value}), ("question.answered", {"question": value, "answers": YES}),
                                       ("question.answered", {"question": qid, "answers": {"plan": value}}),
                                       ("question.answered", {"question": qid, "answers": {"plan": {"choice": value, "words": value}}}
                                        if value not in ("", "x") else {}),
                                       ("control.blocked", {"question": qid, "answers": value}),
                                       ("control.blocked", {"question": qid, "answers": {"plan": value}}),
                                       ("question.closed", {"question": value}), ("wish.taken", {"wish": value}), ("project.created", value)):
                        f.write(json.dumps({"ts": value, "type": kind, "actor": "human", "project": value, "data": data}) + "\n")
            f.write(json.dumps(dict(asked, data=dict(asked["data"], title="Another"))) + "\n")  # the same question twice: the first counts
            f.write(json.dumps({"type": "question.closed", "data": {"question": "Q-0000ff", "outcome": HALF}, "ts": 5}) + "\n")
            f.write(json.dumps({"type": "wish.taken", "data": {"wish": "W-0000ff", "answer": HALF}, "ts": []}) + "\n")
        questions, wishes = question.everything(), wish.everything()
        json.dumps([questions, wishes], ensure_ascii=False).encode("utf-8")  # as the server sends it
        self.assertEqual((questions[qid]["title"], questions[qid]["state"]), (spec()["title"], "open"))
        self.assertEqual(wishes[wid]["state"], "waits")
        self.assertEqual((questions["Q-0000ff"]["outcome"], wishes["W-0000ff"]["answer"]), ("", ""))
        for q in questions.values():
            question.tell(q)
            self.assertTrue(all(isinstance(q[k], str) for k in ("project", "asked", "answered", "closed", "outcome")))
        for w in wishes.values():
            wish.tell(w)
        self.assertEqual((self.cli(question, "list", "--all")[0], self.cli(wish, "list", "--all")[0]), (0, 0))

    def test_a_long_answer_is_whole_in_the_log_and_short_in_its_line(self):
        qid = self.ask()
        question.answer(qid, {"plan": {"words": "frog\n" * 900}})
        event = self.log()[-1]
        self.assertLessEqual(len(event["summary"]), 300)
        self.assertEqual(event["data"]["answers"]["plan"]["words"], "frog\n" * 900)


class WishTests(TalkBase):
    def test_from_the_wish_to_what_becomes_of_it(self):
        code, said = self.cli(wish, "say", "--project-dir", self.game, " The frog should jump higher.")
        self.assertEqual(code, 0, said)
        wid = said.split()[0]
        self.assertIn("| The frog should jump higher.", self.cli(wish, "list")[1])
        self.assertEqual(self.cli(wish, "take", wid, "--answer", "It becomes a request.")[0], 0)
        self.assertEqual(self.cli(wish, "list"), (0, "No wish waits.\n"))
        self.assertIn("What became of it: It becomes a request.", self.cli(wish, "show", wid)[1])
        self.assertIn("has this answer already", self.refused(wish.take, wid, "It becomes a request."))
        self.assertEqual([e["actor"] for e in self.log()], ["human", "system"])

    def test_a_wish_gets_a_newer_answer_and_keeps_the_older_ones(self):
        """Under one of 05:08 the page still said at 07:56 that it comes into the plan shortly, and it was in the game since 06:44."""
        wid = wish.make("demo", "A bigger valley")
        for answer in ("It is in the plan shortly.", "It is being built.", "It is in the game now."):
            said = self.cli(wish, "take", wid, "--answer", answer)
        self.assertEqual(said, (0, "%s: a newer answer\n" % wid))
        one, times = wish.everything()[wid], [e["ts"] for e in self.log()[1:]]
        self.assertEqual((one["state"], one["answer"], one["answered"], one["taken"]), ("taken", "It is in the game now.", times[2], times[0]))
        self.assertEqual(one["before"], [{"answer": "It is being built.", "ts": times[1]}, {"answer": "It is in the plan shortly.", "ts": times[0]}])

    def test_what_was_said_with_a_no_names_the_request(self):
        """"not so, but smaller" says nothing to a conversation that does not know what it was about."""
        wid = wish.make("demo", "Not so, but smaller", about="R-0003")
        self.assertIn("said with their no to R-0003, which is closed for good", self.cli(wish, "show", wid)[1])

    def test_nobody_says_a_no_to_a_request_with_a_wish(self):
        """It would call a request closed that is still open."""
        rc, said = self.cli(wish, "say", "--about", "R-0003", "make it red")
        self.assertEqual((rc, "request.py reject --reason" in said, wish.everything()), (1, True, {}))

    def test_what_cannot_be_written_down_is_refused_in_plain_words(self):
        for args, why in ((("  ",), "write something"), (("x" * 5001,), "at most 5000"), ((None,), "write something"), ((HALF,), wish.HALF),
                          (("a", "order"), "the kind"), (("a", "new-game", "two\nlines"), "one line"), (("a", "played", "", "T-1"), "what was played")):
            with self.subTest(str(args)[:40]):
                self.assertIn(why, self.refused(wish.make, "demo", *args))


if __name__ == "__main__":
    unittest.main()
