"""The person chooses how their game looks as soon as two styles of it can be seen, and not when the last evening is drawn (C19, P6): the order in which
tools/styles.py draws, what the question allows that is still being drawn, the click meanwhile, and the style that never comes. No Godot: the pictures are
pretended ones.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
from test_p_questions import TalkBase  # noqa: E402
from test_p_whats_next import PagesBase  # noqa: E402
from test_ss_choose import knows_styles, pretended  # noqa: E402
from test_ss_show import GameCase, LAMPS, WORDS, here  # noqa: E402
from test_t_drafts import svg  # noqa: E402
import factory_common  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import server  # noqa: E402
import star  # noqa: E402
import styles  # noqa: E402

WHOLE, EVENING, NEAR = styles.VIEWS
SCENE = "docs/drafts/scene.cs"


@contextlib.contextmanager
def drawing(game, *asked, never=()):
    """As if a program were drawing these for a game just now."""
    with styles._changing(Path(game)) as its:
        its.update(asked=list(asked), never={name: styles.CANNOT for name in never})
    with records.locked(Path(game) / styles.AT_WORK):
        yield


class TheOrder(GameCase):
    """`show` for the person. `drawn`: the pictures of each start of Godot, without the sheets. `fails`: what does not come."""
    def setUp(self):
        super().setUp()
        self.drawn, self.fails, self.between = [], set(), lambda names: None
        (self.game / "docs/drafts").mkdir(parents=True, exist_ok=True)
        (self.game / SCENE).write_text("class Scene", encoding="utf-8")

    def draw(self, wanted, scene=None, tell=None):
        some = [Path(one["to"]) for one in wanted if "sheet" not in one]
        self.drawn += [[file.stem.partition("-")[2] if scene else file.stem for file in some]]
        self.between(self.drawn[-1])
        for file in [Path(one["to"]) for one in wanted]:
            if file.stem not in self.fails:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(pretended(file.stem))
                tell(file)
        return ["%s: Godot cannot draw it" % file.name for file in some if file.stem in self.fails]

    def show(self, *said, program=here):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(styles, "draw", self.draw), mock.patch.object(factory_common, "on_its_own", program), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = styles.main(["show", str(self.game), *said])
        return code, out.getvalue(), err.getvalue()

    def file(self, name):
        return self.game / styles.MADE / (name + ".webp")

    def test_every_style_is_seen_whole_before_the_first_evening_and_the_realistic_one_is_the_third(self):
        self.show("scene", "--in", "toy,wood,comic")
        self.assertEqual(self.drawn, [["toy-whole"], ["wood-whole"], ["real-whole"], ["comic-whole"],
                                      ["toy-evening", "toy-near"], ["wood-evening", "wood-near"], ["real-evening", "real-near"], ["comic-evening", "comic-near"]])

    def test_where_it_is_suggested_it_is_the_first(self):
        self.show("scene", "--in", "real,wood,toy")
        self.assertEqual(self.drawn[:3], [["real-whole"], ["wood-whole"], ["toy-whole"]])

    def test_drawings_are_seen_whole_in_one_go_and_the_rest_is_the_second(self):
        for name in "ab":
            super().draw(name, svg(WORDS, LAMPS))
        self.show("a", "b", "--in", "pixel,water")
        self.assertEqual([["a-pixel-whole", "b-pixel-whole", "a-water-whole", "b-water-whole"],
                          ["a-pixel-evening", "a-pixel-near", "b-pixel-evening", "b-pixel-near", "a-water-evening", "a-water-near", "b-water-evening", "b-water-near"]], self.drawn)

    def test_each_picture_is_said_as_soon_as_it_is_there(self):
        said = []
        self.between = lambda names: said.append((self.game / styles.SAID).read_text(encoding="utf-8").count("Made: "))
        self.show("scene", "--in", "toy,wood")
        self.assertEqual(said, [0, 1, 2, 3, 5, 7])

    def test_whoever_asked_for_them_goes_on_when_the_person_can_be_asked(self):
        """The rest is drawn by a program of its own, which goes on behind them."""
        goes, threads, seen = threading.Event(), [], []

        def program(words, said, waited_for):
            out = open(said, "w", encoding="utf-8")
            self.addCleanup(out.close)

            threads.append(threading.Thread(target=styles.go_on, args=(words[2], lambda line: (out.write(line + "\n"), out.flush())), daemon=True))
            threads[0].start()
        self.between = lambda names: names == ["comic-whole"] and goes.wait(30)
        code, said, wrong = self.show("scene", "--in", "toy,wood,comic", program=program)
        seen += [self.file("scene-comic-whole").is_file(), styles.at_work(self.game)]
        with mock.patch.object(styles, "draw", self.draw):
            goes.set()
            threads[0].join(30)
        self.assertEqual((code, wrong, seen), (0, "", [False, True]))
        self.assertIn(styles.ASK, said)
        self.assertEqual(said.count("Made: "), 3)
        self.assertEqual(len(list((self.game / styles.MADE).glob("scene-*.webp"))), 12)
        self.assertFalse(styles.at_work(self.game))

    def test_what_is_there_stays_as_it_is_and_the_rest_is_added(self):
        self.show("scene", "--in", "toy,wood")
        kept = {file: file.stat().st_mtime_ns for file in (self.game / styles.MADE).glob("scene-*.webp") if file.stem not in ("scene-wood-near", "scene-real-evening")}
        for name in ("scene-wood-near", "scene-real-evening"):
            self.file(name).unlink()
        self.drawn.clear()
        code, said, _ = self.show("scene", "--in", "toy,wood,comic")
        self.assertEqual(self.drawn, [["comic-whole"], ["wood-near"], ["real-evening"], ["comic-evening", "comic-near"]])
        self.assertEqual(kept, {file: file.stat().st_mtime_ns for file in kept})
        self.drawn.clear()
        code, said, _ = self.show("scene", "--in", "toy,wood,comic")
        self.assertEqual((code, self.drawn), (0, []))
        self.assertIn(styles.ASK, said)

    def test_another_scene_is_drawn_anew_and_one_that_was_mended_while_it_was_drawn_too(self):
        self.show("scene", "--in", "toy,wood")
        later = time.time() + 60
        os.utime(self.game / SCENE, (later, later))
        self.drawn.clear()
        with mock.patch.object(styles.time, "time", lambda: later + 1):
            self.show("scene", "--in", "toy,wood")
        self.assertEqual(len(self.drawn), 6)
        self.assertLess(self.file("scene-toy-whole").stat().st_mtime, later + 2, "a picture is as old as the drawing that was read for it")

    def test_a_style_that_does_not_come_is_left_behind_and_nobody_waits_for_it(self):
        self.fails = {"scene-wood-whole", "scene-toy-near"}
        code, said, wrong = self.show("scene", "--in", "toy,wood,comic")
        self.assertEqual(self.drawn, [["toy-whole"], ["wood-whole"], ["real-whole"], ["comic-whole"], ["toy-evening", "toy-near"], ["real-evening", "real-near"], ["comic-evening", "comic-near"]])
        self.assertEqual(styles.waits_for(self.game, ["scene-wood-whole.webp", "scene-toy-near.webp", "scene-toy-whole.webp"]), {"scene-wood-whole.webp": styles.CANNOT, "scene-toy-near.webp": styles.CANNOT})
        self.assertIn("scene-wood-whole.webp", wrong)
        self.assertIn(styles.ASK, said)
        self.assertEqual(code, 1, "whoever asked for it hears that something did not come")

    def test_a_drawing_that_was_spoiled_since_is_named_and_the_others_are_drawn(self):
        for name in "ab":
            super().draw(name, svg(WORDS, LAMPS))

        def between(names):
            if names[0].endswith("-whole"):
                (self.game / "docs/drafts/a.svg").write_text("a frog", encoding="utf-8")
                later = time.time() + 1
                os.utime(self.game / "docs/drafts/a.svg", (later, later))
        self.between = between
        self.show("a", "b", "--in", "pixel,water")
        self.assertIn("a.svg: it cannot be read as XML", (self.game / styles.SAID).read_text(encoding="utf-8"))
        self.assertEqual({file.stem for file in (self.game / styles.MADE).glob("b-*.webp")}, {"b-%s-%s" % (style, view) for style in ("pixel", "water") for view in styles.VIEWS})

    def test_those_that_stood_behind_it_in_the_same_start_are_tried_again(self):
        for name in "ab":
            super().draw(name, svg(WORDS, LAMPS))
        its = self.draw

        def draw(wanted, scene=None, tell=None):  # it hangs at the second one: nothing behind that comes
            names = [Path(one["to"]).stem for one in wanted]
            return its(wanted[:names.index("b-pixel-whole")] if "b-pixel-whole" in names else wanted, scene, tell)
        self.draw = draw
        self.show("a", "b", "--in", "pixel,water", "--views", "whole,evening,near")
        self.assertEqual({file.stem for file in (self.game / styles.MADE).glob("*-whole.webp")}, {"a-pixel-whole", "a-water-whole", "b-water-whole"})
        self.assertFalse(self.file("b-pixel-near").is_file())

    def test_three_drawings_that_are_asked_for_one_after_the_other_are_all_drawn_whole_first(self):
        for name in "abc":
            super().draw(name, svg(WORDS, LAMPS))
        calls = [("b", "--in", "pixel,water"), ("c", "--in", "book,water")]

        def between(names):  # the next one is asked for while the first is still at it
            if calls and names[0].endswith("-whole"):
                name, _, its = calls.pop(0)
                styles.begin(self.game, [(name, style) for style in its.split(",")])
        self.between = between
        self.show("a", "--in", "water,paper")
        self.assertEqual([{name.rpartition("-")[2] == WHOLE for name in some} for some in self.drawn], [{True}, {True}, {True}, {False}])
        self.assertEqual(len(list((self.game / styles.MADE).glob("*.webp"))), 18)
        self.drawn.clear()
        self.show("a", "--in", "water,paper")
        self.assertEqual(self.drawn, [])

    def test_a_mended_drawing_is_not_drawn_in_a_style_that_is_not_asked_for_any_more(self):
        self.show("scene", "--in", "toy,wood")
        later = time.time() + 60
        os.utime(self.game / SCENE, (later, later))
        self.drawn.clear()
        with mock.patch.object(styles.time, "time", lambda: later + 1):
            self.show("scene", "--in", "toy,comic")
        self.assertEqual({name.partition("-")[0] for some in self.drawn for name in some}, {"toy", "comic", "real"})

    def test_when_the_person_takes_one_only_the_rest_of_that_one_is_still_drawn(self):
        def between(names):
            if names == ["comic-whole"]:
                styles.begin(self.game, [("scene", "wood")], only=True)
        self.between = between
        self.show("scene", "--in", "toy,wood,comic")
        self.assertEqual(self.drawn, [["toy-whole"], ["wood-whole"], ["real-whole"], ["comic-whole"], ["wood-evening", "wood-near"]])

    def test_an_early_look_is_one_quick_picture_and_no_program_goes_on_behind_it(self):
        def none(*_):
            raise AssertionError("a program was started")
        code, said, _ = self.show("scene", "--in", "toy", "--views", "whole", program=none)
        self.assertEqual((code, self.drawn), (0, [["toy-whole"]]))
        self.assertIn("Made: ", said)
        self.assertNotIn(styles.ASK, said)

    def test_a_list_that_cannot_be_read_is_none(self):
        (self.game / styles.MADE).mkdir(parents=True, exist_ok=True)
        for text in ("", "[]", '{"asked": 7, "never": []}', '{"asked": [["a"], 3, ["a", 4]]}'):
            (self.game / styles.ROUND).write_text(text, encoding="utf-8")
            self.assertEqual(styles._round(self.game), {"asked": [], "never": {}}, text)


class AskedWhileTheyAreDrawn(TalkBase):
    def setUp(self):
        super().setUp()
        (self.game / "docs/drafts").mkdir(parents=True, exist_ok=True)
        (self.game / SCENE).write_text("// a scene", encoding="utf-8")
        knows_styles(self.game)
        self.all = [("scene", style) for style in ("toy", "wood", "real", "comic")]
        self.started = []
        p = mock.patch.object(factory_common, "on_its_own", lambda words, said, waited_for: self.started.append([str(one) for one in words[1:]]))
        p.start()
        self.addCleanup(p.stop)

    def lay(self, *names):
        for name in names:
            file = self.game / styles.MADE / ("scene-%s.webp" % name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(pretended(name))

    def asked(self, *names):
        return self.ask({"id": "look", "label": "Which one?", "words": "may", "into": "docs/direction.md#Look", "suggest": "scene", "choices": [
            {"id": "scene", "label": "The lake", "picture": SCENE, "styles": list(names or ("toy", "wood", "real", "comic"))}, {"id": "none", "label": "None of these"}]},
            title="How shall it look?", about=["demo look"])

    def take(self, qid, style):
        return question.answer(qid, {"look": {"choice": "scene", "style": style}})

    def faults(self):
        return [one for one in star.faults(self.game) if "star" in one]

    def test_two_styles_and_the_realistic_one_are_enough(self):
        with drawing(self.game, *self.all):
            for names, why in (((), "not enough"), (("toy-whole",), "one alone"), (("toy-whole", "wood-whole"), "without the realistic one"), (("wood-whole", "real-whole", "comic-whole"), "without the first")):
                for file in (self.game / styles.MADE).glob("scene-*.webp"):
                    file.unlink()
                self.lay(*names)
                with self.subTest(why):
                    self.assertIn("too little of %s is drawn yet" % SCENE, self.refused(self.asked))
            self.lay("toy-whole")
            self.assertTrue(question.is_question_id(self.asked()))

    def test_a_studio_that_is_started_again_has_the_rest_drawn_on(self):
        """The computer was switched off while the person looked at the card."""
        with drawing(self.game, *self.all):
            self.lay("toy-whole", "wood-whole", "real-whole")
            self.asked()
            server._take_up()
        self.assertEqual(self.started, [], "somebody is at it")
        server._take_up()
        self.assertEqual(self.started, [["go-on", str(self.game.resolve())]])
        self.started.clear()
        self.lay(*("%s-%s" % (style, view) for _, style in self.all for view in styles.VIEWS))
        server._take_up()
        self.assertEqual(self.started, [], "nothing is missing")

    def test_what_nobody_is_drawing_cannot_be_asked_about(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        self.assertIn("python tools/styles.py show <game> scene --in toy,wood,real,comic", self.refused(self.asked))
        with drawing(self.game, *self.all[:3]):
            self.assertIn("is not drawn in: comic. First", self.refused(self.asked))

    def test_a_picture_that_comes_while_the_card_is_open_makes_no_other_question_of_it(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            qid = self.asked()
            seen = question.everything()[qid]["seen"]
            self.lay("comic-whole", "toy-evening")
            its = question.everything()[qid]
            self.assertEqual((question.changed(its), its["seen"]), ([], seen))
            self.lay("toy-whole")  # the same bytes
            (self.game / styles.MADE / "scene-wood-whole.webp").write_bytes(pretended("another"))
            self.assertEqual(question.changed(its), [styles.MADE + "/scene-wood-whole.webp"])

    def test_what_is_not_there_yet_cannot_be_taken_and_the_question_stays_open(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            qid = self.asked()
            self.assertIn("not there yet", self.refused(self.take, qid, "comic"))
            self.assertEqual((question.everything()[qid]["state"], styles.chosen(self.game)), (question.OPEN, ""))
            self.lay("comic-whole")
            self.take(qid, "comic")
        self.assertEqual(styles.chosen(self.game), "comic")

    def test_the_star_has_what_is_there_and_the_rest_is_laid_beside_it(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            qid = self.asked()
            self.lay("wood-evening")
            self.take(qid, "wood")
            self.assertEqual([file.stem for file in styles.star(self.game)], [WHOLE, EVENING])
            self.assertEqual(question._not_yet(question.everything()[qid]), [])
            self.assertEqual(self.faults(), [], "it is as they have taken it")
            self.assertEqual(styles._round(self.game)["asked"], [("scene", "wood")], "the others are not drawn any more")
            self.assertEqual(self.started, [], "the one that is at work does it")
        self.assertEqual(star.complete(self.game), [])
        self.lay("wood-near", "toy-near")
        self.assertEqual(star.complete(self.game), [NEAR])
        self.assertEqual([file.read_bytes() for file in styles.star(self.game)], [pretended("wood-" + view) for view in styles.VIEWS])
        self.assertEqual((self.faults(), star.complete(self.game)), ([], []))
        (self.game / styles.STAR / "near.webp").write_bytes(pretended("toy-near"))
        self.assertIn("not as the person has taken them", self.faults()[0])
        (self.game / styles.STAR / "near.webp").unlink()
        self.assertIn("lacks a picture of the star", self.faults()[0])

    def test_nobody_else_lays_a_picture_beside_it(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            self.take(self.asked(), "wood")
        (self.game / styles.STAR / "evening.webp").write_bytes(pretended("mine"))
        self.assertTrue(self.faults())
        self.lay("wood-evening")
        self.assertEqual(star.complete(self.game), [], "the star is not as they took it any more")

    def test_when_nobody_draws_any_more_the_click_has_the_rest_drawn(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            qid = self.asked()
        self.take(qid, "wood")
        self.assertEqual(self.started, [["go-on", str(self.game.resolve())]])

    def test_who_takes_none_of_them_waits_for_none(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            question.answer(self.asked(), {"look": {"choice": "none", "words": "I want mountains."}})
            self.assertEqual(styles._round(self.game)["asked"], [])

    def test_a_picture_that_came_late_is_held_as_they_saw_it(self):
        """Else another one could be laid in its place between their click and the star."""
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            qid = self.asked()
            self.lay("comic-whole", "comic-evening")
            with mock.patch.object(styles, "take", side_effect=ValueError("not now")):
                self.take(qid, "comic")
            (self.game / styles.MADE / "scene-comic-evening.webp").write_bytes(pretended("another"))
            with self.assertRaisesRegex(star.Refused, "not the pictures any more"):
                styles.take(self.game, "comic", "scene", qid)
            self.lay("comic-evening")
            styles.take(self.game, "comic", "scene", qid)
        self.assertEqual(styles.chosen(self.game), "comic")

    def test_one_that_cannot_be_drawn_does_not_stand_in_the_way_unless_it_is_the_first(self):
        self.lay("toy-whole", "wood-whole")
        with drawing(self.game, *self.all, never=["scene-real-whole.webp", "scene-wood-near.webp"]):
            qid = self.asked()
            self.assertIn("not there yet", self.refused(self.take, qid, "real"))
            self.assertIn("stands first", self.refused(self.asked, "real", "toy", "wood"))
            self.lay("toy-evening", "toy-near", "wood-evening")
            question.close(qid, "Asked anew.", take_back=True)
        self.assertIn("is not drawn in: comic. First", self.refused(self.asked), "what nobody draws and nobody has tried")
        self.assertTrue(question.is_question_id(self.asked("toy", "wood", "real")), "also when the program that tried it has ended")

    def test_the_log_keeps_the_question_as_it_was(self):
        self.lay("toy-whole", "wood-whole", "real-whole")
        with drawing(self.game, *self.all):
            qid = self.asked()
        texts = question.everything()[qid]["texts"]
        self.assertEqual({Path(name).stem for name, was in texts.items() if was == "" and name.startswith(styles.MADE)}, {
            "scene-%s-%s" % (style, view) for _, style in self.all for view in styles.VIEWS if (style, view) not in [("toy", WHOLE), ("wood", WHOLE), ("real", WHOLE)]})
        self.assertTrue(json.dumps(texts))


@unittest.skipUnless(hasattr(os, "PRIO_PROCESS"), "only Linux and Mac can say it of a program that runs")
class WhoGoesFirst(unittest.TestCase):
    def test_what_somebody_waits_for_does_not_step_back_behind_the_studios_other_work(self):
        with tempfile.TemporaryDirectory() as folder:
            tells, here = Path(folder) / "tells.py", os.getpriority(os.PRIO_PROCESS, 0)
            tells.write_text("import os, time\ntime.sleep(0.5)\nprint(os.getpriority(os.PRIO_PROCESS, 0), flush=True)\n", encoding="utf-8")
            for waited_for, goes in ((True, here), (False, max(here, 10))):
                said = Path(folder) / ("said-%s.txt" % waited_for)
                factory_common.on_its_own([tells], said, waited_for=waited_for)
                until = time.monotonic() + 60
                while not said.read_text(encoding="utf-8").endswith("\n") and time.monotonic() < until:
                    time.sleep(0.05)
                self.assertEqual(str(goes), said.read_text(encoding="utf-8").strip())


class WhatThePageHears(RouteBase):
    def setUp(self):
        super().setUp()
        (self.game / "docs/direction.md").write_bytes((REPO / "templates/docs/direction.md").read_bytes())
        (self.game / "docs/drafts").mkdir(parents=True, exist_ok=True)
        (self.game / SCENE).write_text("// a scene", encoding="utf-8")
        knows_styles(self.game)
        self.lay("toy-whole", "wood-whole", "real-whole")
        self.all = [("scene", style) for style in ("toy", "wood", "real", "comic")]

    def lay(self, *names):
        for name in names:
            file = self.game / styles.MADE / ("scene-%s.webp" % name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(pretended(name))

    def asked(self):
        return question.ask("demo", {"title": "How shall it look?", "about": ["demo look"], "then": "write it down", "fields": [
            {"id": "look", "label": "Which one?", "words": "may", "into": "docs/direction.md#Look", "suggest": "scene", "choices": [
                {"id": "scene", "label": "The lake", "picture": SCENE, "styles": ["toy", "wood", "real", "comic"]}, {"id": "none", "label": "None of these"}]}]}, self.game)

    def page(self):
        return json.loads(self.ask("GET", "/api/studio")[2])

    def test_a_picture_that_comes_is_told_beside_the_questions_so_the_card_stays_the_one_that_it_is(self):
        with drawing(self.game, *self.all, never=["scene-wood-near.webp"]):
            qid = self.asked()
            before = self.page()
            self.lay("comic-whole", "toy-evening")
            after = self.page()
        self.assertEqual({name: why for name, why in before["coming"][qid].items() if name in ("scene-comic-whole", "scene-toy-evening", "scene-wood-near", "scene-toy-whole")},
                         {"scene-comic-whole": "", "scene-toy-evening": "", "scene-wood-near": styles.CANNOT})
        self.assertEqual(set(before["coming"][qid]) - set(after["coming"][qid]), {"scene-comic-whole", "scene-toy-evening"})
        self.assertEqual((before["questions"], before["waiting"]), (after["questions"], after["waiting"]))
        self.assertEqual(self.page()["coming"][qid]["scene-toy-near"], styles.NOBODY, "the program that drew them has ended")

    def test_who_waits_for_one_gets_it_next_and_nothing_is_decided(self):
        with drawing(self.game, *self.all, ("scene", "glass")):
            qid = self.asked()
            self.assertEqual(self.ask("POST", "/api/wait", {"question": qid, "look": "scene-comic"})[0], 200)
            self.assertEqual(styles._round(self.game)["asked"][0], ("scene", "comic"))
            self.assertEqual(styles._starts(self.game)[0], [("scene", "comic", WHOLE)])
            for body in ({"question": qid, "look": "scene-glass"}, {"question": qid}, {"question": "Q-000000", "look": "scene-comic"}, {}):
                self.assertEqual(self.ask("POST", "/api/wait", body)[0], 400, body)
            self.assertEqual(self.ask("POST", "/api/wait", {"question": qid, "look": "scene-wood"}, {"Origin": None})[0], 403)
        self.assertEqual((question.everything()[qid]["state"], styles.chosen(self.game)), (question.OPEN, ""))

    def test_the_star_has_an_empty_place_for_what_is_still_being_drawn(self):
        with drawing(self.game, *self.all):
            question.answer(self.asked(), {"look": {"choice": "scene", "style": "wood"}})
            self.assertEqual([bool(one) for one in self.page()["games"][0]["star"]["views"]], [True, False, False])
            self.lay("wood-evening", "wood-near")
            star.complete(self.game)
        self.assertEqual([bool(one) for one in self.page()["games"][0]["star"]["views"]], [True, True, True])


class WhatTheListSays(PagesBase):
    def setUp(self):
        super().setUp()
        self.told()
        (self.game / "docs/drafts").mkdir(parents=True, exist_ok=True)
        (self.game / SCENE).write_text("// a scene", encoding="utf-8")
        self.all = [("scene", style) for style in ("toy", "wood", "real", "comic")]

    def lay(self, *names):
        for name in names:
            file = self.game / styles.MADE / ("scene-%s.webp" % name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(pretended(name))

    def how(self):
        return self.one("drafts")["how"]

    def test_it_says_ask_as_soon_as_two_and_the_realistic_one_are_there_and_names_what_comes(self):
        with drawing(self.game, *self.all):
            self.lay("toy-whole", "wood-whole")
            self.lay("real-whole")
            how = self.how()
        self.assertNotIn("First python tools/styles.py show", how)
        self.assertIn("scene is drawn in wood, toy, real, and right now in comic", how.replace("toy, wood", "wood, toy"))

    def test_before_that_it_says_what_draws_them(self):
        with drawing(self.game, *self.all):
            self.lay("toy-whole")
            self.assertRegex(self.how(), r"First python tools/styles.py show \S+ scene --in toy,(\w+,){2}\w+\.")
        self.lay("wood-whole", "real-whole")
        self.assertIn("First python tools/styles.py show", self.how(), "nobody draws the rest any more")

    def test_a_computer_that_cannot_draw_the_realistic_one_asks_all_the_same(self):
        with drawing(self.game, *self.all[:3], never=["scene-real-whole.webp", "scene-real-evening.webp", "scene-real-near.webp"]):
            self.lay("toy-whole", "wood-whole")
            self.assertNotIn("First python tools/styles.py show", self.how())


class TheCard(PageCase):
    """What stands on it while its pictures come. `coming`: what is not there yet, `waits`: what the page has sent."""
    def card(self, code, coming, names=("toy", "wood", "comic")):
        view = dict(self.studio(), coming={"Q-1": coming})
        view["styles"].update({name: {"name": name.capitalize() + " world", "says": "One sees " + name} for name in names})
        fields = [{"id": "look", "label": "Which one?", "help": "", "must": True, "words": "may", "now": "", "suggest": "scene", "choices": [
            {"id": "scene", "label": "The lake", "means": "A lake", "picture": SCENE, "styles": list(names)}, {"id": "none", "label": "None of them", "means": "Say what you miss", "styles": []}]}]
        return self.ask([view], """let at = 1000; Date.now = () => at; const waits = []; post = async (route, body) => { waits.push([route, body]); return { good: true, status: 200, answer: { ok: true } }; };
            const f = form('wait/question/demo/Q-1', %s, () => true, 'demo', null), all = [f.node, f.foot(() => { sent.push(JSON.parse(JSON.stringify(f.said))); })], wait = () => new Promise((done) => setTimeout(done, 5));
            const easel = (key) => find(all, "easel/look/" + key), take = () => find(all, "take/look"), words = () => said([take()]), shows = (key) => decodeURIComponent(easel(key).img.shows), press = async (b) => { b.on.click({}); await wait(); };
            const node = [all].flat(9).map(function go(one) { return one && one.kids ? /easel( |$)/.test(one.cls) ? one : one.kids.flat(9).map(go) : null; }).flat(9).filter(Boolean)[0];
            const comes = (now) => { studio.coming = now ? { "Q-1": now } : {}; node.comes(); }; %s""" % (json.dumps(fields), code))[0]

    def test_a_style_is_there_with_its_name_before_its_picture_and_can_be_waited_for(self):
        names, tile, before, pressed, after, waits, sent = self.card("""const names = said(all), tile = shows("style-comic"), before = words(); await press(easel("style-comic")); const pressed = words(); await press(take());
            return [names, tile, before, pressed, words(), waits, sent];""", {"scene-comic-whole": "", "scene-comic-evening": "", "scene-comic-near": ""})
        for one in ("Toy world", "Wood world", "Comic world"):
            self.assertIn(one, names)
        self.assertIn("is being", tile)
        self.assertEqual([one.strip() for one in (before, pressed, after)], ["Make it look like this", "I wait for it", "You wait for it"])
        self.assertEqual((waits, sent), ([["/api/wait", {"question": "Q-1", "look": "scene-comic"}]], []))

    def test_a_picture_takes_its_place_and_a_press_in_that_moment_takes_nothing(self):
        tile, words, early, late = self.card("""await press(easel("style-comic")); const b = easel("style-comic"); comes({ "scene-comic-near": "" });
            const tile = [shows("style-comic"), b === easel("style-comic")], now = words(); await press(take()); const early = sent.length; at += 1500; await press(take()); return [tile, now, early, sent];""",
                                             {"scene-comic-whole": "", "scene-comic-near": ""})
        self.assertIn("style=scene-comic-whole", tile[0])
        self.assertTrue(tile[1], "the button that the hand is on stays the one that it is")
        self.assertEqual((words.strip(), early), ("Make it look like this", 0))
        self.assertEqual([{k: v for k, v in one["look"].items() if v} for one in late], [{"choice": "scene", "style": "comic"}])

    def test_what_is_there_can_be_taken_while_its_evening_is_being_drawn(self):
        evening, tiles, words, sent = self.card("""const evening = shows("view-evening"); await press(easel("view-evening")); const tiles = ["toy", "wood"].map((one) => shows("style-" + one)), now = words(); await press(take());
            return [evening, tiles, now, sent];""", {"scene-toy-evening": "", "scene-toy-near": ""})
        self.assertIn("is being", evening)
        self.assertEqual([one.partition("style=")[2].partition("&")[0] for one in tiles], ["scene-toy-whole", "scene-wood-evening"], "each style is known by what is there of it")
        self.assertEqual((words.strip(), sent[0]["look"]["style"]), ("Make it look like this", "toy"))

    def test_one_that_does_not_come_is_not_among_them_and_the_card_says_so(self):
        words, tile = self.card("""return [said(all), easel("style-wood")];""", {"scene-wood-whole": "Godot could not", "scene-wood-evening": "x", "scene-wood-near": "x"})
        self.assertIn("Wood world could not be drawn on this computer, so you do not find it here.", " ".join(words.split()))
        self.assertIsNone(tile)

    def test_one_that_turns_out_not_to_come_keeps_its_place_and_cannot_be_chosen(self):
        """Else the others would move under the hand."""
        tile, still, sent = self.card("""comes({ "scene-wood-whole": "no" }); const tile = shows("style-wood"); await press(easel("style-wood")); const still = words(); await press(take()); return [tile, still, sent];""",
                                      {"scene-wood-whole": ""})
        self.assertIn("could not", tile)
        self.assertEqual((still.strip(), sent[0]["look"]["style"]), ("Make it look like this", "toy"))

    def test_who_waits_for_one_that_does_not_come_is_told_and_takes_nothing(self):
        words, sent = self.card("""await press(easel("style-wood")); comes({ "scene-wood-whole": "no" }); const now = words(); await press(take()); return [now, sent];""", {"scene-wood-whole": ""})
        self.assertEqual((words.strip(), sent), ("It does not come", []))

    def test_beside_each_other_stand_two_that_are_there(self):
        shown = self.card("""await press(easel("two")); const seen = []; const go = (n) => [n].flat(9).forEach((one) => { if (one && one.tag === "img") seen.push(decodeURIComponent(one.shows || "")); if (one && one.kids) go(one.kids); });
            go(node.kids.find((one) => /easel-big/.test(one.cls))); return seen;""", {"scene-wood-whole": ""})
        self.assertEqual([one.partition("style=")[2].partition("&")[0] for one in shown], ["scene-toy-whole", "scene-comic-whole"])

    def test_what_stands_in_for_a_picture_is_as_large_as_the_picture(self):
        self.assertEqual(self.card("""return [...SOON, ...NEVER].map((one) => /viewBox="0 0 160 90"/.test(decodeURIComponent(one)));""", {}), [True] * 4)


if __name__ == "__main__":
    unittest.main()
