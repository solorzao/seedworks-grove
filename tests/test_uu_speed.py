"""How quickly each look runs on this computer: tools/speed.py, what tools/styles.py asks Godot for, and who is told (P5, P6).
What starts Godot stands in a class of its own. Where no graphics card draws, those tests pretend one (STUDIO_CARD)."""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio_case import GODOT  # noqa: E402
from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
from test_p_questions import TalkBase  # noqa: E402
from test_p_whats_next import PagesBase  # noqa: E402
from test_ss_choose import knows_styles, lay  # noqa: E402
from test_ss_show import LAMPS, SCENE, WORDS, GameCase, here  # noqa: E402
from test_t_drafts import svg  # noqa: E402
import test_uu_sooner  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402
import pulse  # noqa: E402
import question  # noqa: E402
import sketch  # noqa: E402
import speed  # noqa: E402
import styles  # noqa: E402
import weight  # noqa: E402
import wish  # noqa: E402

MAY, GAME = (weight.limits()["looks"][of] for of in ("scene", "game"))


def measured(fps, **more):
    return dict({"fps": fps, "settled": 3.1, "window": [1920, 1080], "card": "A card", "real_card": True, "computer": "A computer", "others": 3, "at": "2027-01-01T18:00:00.000000Z"}, **more)


def timed(to, fps, **more):
    """What Godot says around the second in which it times a look."""
    return ["@ begins 4711", "@ timed " + json.dumps({"to": str(to), "fps": fps, "settled": 3.1, "window": [1920, 1080], "card": "A card", "computer": "A computer", **more})]


class Pretended:
    """A Godot that draws whatever it is asked for, and times a look at so many pictures a second where a card draws. starts: what it was asked for, each time.
    more: what it says of each time besides."""
    def __init__(self, fps=None, ends=0, **more):
        self.fps, self.ends, self.more, self.starts, self.answers = fps, ends, more, [], []

    def run(self, cmd, cwd, timeout, watch, quiet, also):
        jobs = json.loads(Path(str(cmd[-1]).partition("--jobs=")[2]).read_text(encoding="utf-8"))
        self.starts.append([Path(one["to"]).name + (" timed" if one.get("timed") else "") for one in jobs])
        self.jobs = jobs
        said = ["@ times %d" % sum("timed" in one for one in jobs)] if self.fps else []
        for one in jobs:
            if not one.get("timed"):
                Path(one["to"]).write_bytes(b"webp")
                said.append("@ made " + one["to"])
            elif self.fps:
                said += timed(one["to"], self.fps[speed.of(one["to"])[1]] if isinstance(self.fps, dict) else self.fps, **self.more)
        self.answers += [watch(line) for line in said]
        return godot_run.Ran(self.ends, "Godot Engine v4.8.stable.mono.official - https://godotengine.org\n" + "\n".join(said), "", 540)

    @contextlib.contextmanager
    def draws(self, *others):
        """In here it is the one of this computer, where others take so many percent of the processor. What the studio starts to go on behind, goes on here."""
        with tempfile.TemporaryDirectory() as place, mock.patch.object(godot_run, "binary", return_value="godot"), mock.patch.object(godot_run, "run", self.run), \
                mock.patch.object(styles, "_project", lambda *_: contextlib.nullcontext(Path(place))), mock.patch.object(factory_common, "on_its_own", here), clocks(*others or (3,)):
            yield self


def said(*words):
    """(the exit code, what is said, what is wrong) of tools/styles.py."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = styles.main([str(word) for word in words])
    return code, out.getvalue(), err.getvalue()


def clocks(*others, own=10.0):
    """The clock of a computer that has worked so many percent for others, and so many for Godot, between two looks at it. others: for one look after the other,
    and the last of them for all that come then."""
    return mock.patch.object(pulse, "_clock", side_effect=[at for some in others + others[-1:] * 50 for at in ((0.0, 0.0, 0.0), (some + own, 100.0, own))])


class WordsTests(unittest.TestCase):
    def test_what_is_called_smooth_leaves_room_for_a_whole_game(self):
        """A scene is less than a game: sixty of it would not be sixty of the game."""
        for name, fps in (("smooth", 60), ("stutters", 30)):
            self.assertAlmostEqual(1.5, MAY[name] / fps, 1)  # two thirds of a frame, as a picture has on the graphics card
            self.assertLessEqual(GAME[name], fps)
        for tone, fps in (("good", GAME["smooth"]), ("fair", GAME["smooth"] - 1), ("fair", GAME["stutters"]), ("poor", GAME["stutters"] - 1)):
            self.assertEqual(tone, speed.said(measured(fps), "now")["tone"])
            self.assertEqual(tone, pulse._said("fps", fps)["tone"], "a whole game is judged by the same words wherever one looks")
        self.assertIn("looks", weight.limits()["why"], "who changes it later has to find why it is that one")

    def test_the_person_reads_one_of_three_plain_sentences(self):
        for fps, tone, says in ((MAY["smooth"], "good", "Runs smoothly on this computer"), (MAY["smooth"] - 0.1, "fair", "May stutter on this computer"),
                                (MAY["stutters"], "fair", "May stutter on this computer"), (14.2, "poor", "Too much for this computer: about 14 pictures a second"),
                                (1.2, "poor", "Too much for this computer: about 1 picture a second"), (0.2, "poor", "Too much for this computer: about 1 picture a second")):
            self.assertEqual({"fps": fps, "tone": tone, "says": says}, speed.said(measured(fps)), fps)

    def test_nothing_is_said_when_nothing_was_measured_or_it_does_not_count(self):
        for one in (None, {}, measured(200, real_card=False), measured(200, busy=True), measured(0.5, settled=None), measured(None), measured("200"), measured(float("nan"))):
            self.assertIsNone(speed.said(one), one)


class EarTests(unittest.TestCase):
    def hears(self, lines, others=3):
        found = []
        ear = speed.Ear(found)
        with clocks(others):
            for line in lines:
                ear.hear(line)
        return found

    def test_a_time_counts_by_the_rule_of_a_games_own_measurings(self):
        for others, counts in ((3, True), (pulse.BUSY - 1, True), (pulse.BUSY, False), (80, False)):
            (file, one), = self.hears(timed("b-water-whole.webp", 120.0), others)
            self.assertEqual(("b-water-whole.webp", 120.0, others, counts), (file.name, one["fps"], one["others"], not one.get("busy")))
            self.assertEqual(counts, speed.said(one) is not None)

    def test_one_from_before_a_look_had_to_settle_counts_for_nothing(self):
        """GitHub's Mac called the toy world 79.5 pictures a second in the first ones that it drew, and 221 in truth. A game can have such a number in its file."""
        line = timed("b-water-whole.webp", 79.5)[1].replace('"settled": 3.1', '"after": 0.4')
        (_, one), = self.hears(["@ begins 4711", line])
        self.assertIsNone(speed.said(one))
        self.assertIn("It does not count: it was timed too early", speed.table([("toy", one, "scene")])[1])

    def test_what_godot_itself_worked_is_not_the_work_of_others(self):
        found = []
        ear = speed.Ear(found)
        with mock.patch.object(pulse, "_clock", side_effect=[(95.0, 100.0, 5.0), (108.0, 200.0, 15.0)]) as looks:
            for line in timed("b-water-whole.webp", 120.0):
                ear.hear(line)
        self.assertEqual((3, [mock.call(4711)] * 2), (found[0][1]["others"], looks.mock_calls))

    def test_there_is_time_for_each_look_that_godot_will_time(self):
        ear = speed.Ear()
        self.assertEqual(0, ear.lasts)
        ear.hear("@ times 3")
        self.assertEqual(3 * speed.MOST, ear.lasts)
        rule = (Path(speed.__file__).parent / "godot_settled.gd").read_text(encoding="utf-8")
        its = {name: float(number) for name, number in re.findall(r"(?m)^const (\w+) := ([\d.]+)", rule)}
        self.assertGreater(speed.MOST, 2 * its["MOST"], "the wait, the second itself, and slow pictures around them")
        self.assertEqual(MAY["stutters"], its["QUICK"], "what would be called too much is watched to the end before anybody says it")

    def test_whatever_times_something_in_a_program_of_its_own_waits_by_the_same_rule(self):
        for name in ("godot_styles.cs", "godot_picture.gd", "godot_pulse.gd"):
            self.assertRegex((Path(speed.__file__).parent / name).read_text(encoding="utf-8"), r"(godot_settled\.gd|StudioSettled\.gd)\"", name)

    def test_it_says_which_card_drew_in_which_window_and_when(self):
        (_, one), = self.hears(timed("b-water-whole.webp", 120.0))
        self.assertEqual(("A card", True, [1920, 1080], "A computer"), tuple(one[key] for key in ("card", "real_card", "window", "computer")))
        self.assertRegex(one["at"], r"\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
        self.assertNotIn("to", one)

    def test_what_is_no_measuring_is_no_trouble(self):
        self.assertEqual([], self.hears(["@ made x.webp", "@ begins 4711", "@ timed {", "@ timed []", "@ timed {}", "Godot Engine v4.8"]))

    def test_a_time_that_cannot_be_kept_keeps_no_picture_from_being_drawn(self):
        with tempfile.TemporaryDirectory() as folder, clocks(3):
            for line in timed(Path(folder) / "is not there" / "b-water-whole.webp", 120.0):
                speed.Ear().hear(line)


class KeptTests(GameCase):
    def keep(self, *some, **more):
        (self.game / styles.MADE).mkdir(parents=True, exist_ok=True)
        for look, fps in some:
            speed.keep(self.game / styles.MADE / (look + "-whole.webp"), measured(fps, **more))

    def test_it_lies_beside_the_pictures_by_picture_and_style(self):
        self.keep(("scene-real", 14.2), ("scene-toy", 140), ("scene-toy", 150), ("a-water", 400))
        said = json.loads((self.game / ".studio/styles/speed.json").read_text(encoding="utf-8"))
        self.assertEqual({"scene": {"real": 14.2, "toy": 150}, "a": {"water": 400}}, {picture: {style: one["fps"] for style, one in some.items()} for picture, some in said.items()})
        self.assertEqual(said, speed.read(self.game))

    def test_what_one_drawing_costs_in_a_style_holds_for_the_others_and_never_for_a_scene(self):
        self.keep(("a-water", 400), ("scene-pixel", 50))
        pairs = [("a", "water"), ("b", "water"), ("scene", "water"), ("b", "pixel"), ("scene", "pixel")]
        self.assertEqual([400, 400, None, None, 50], [(speed.known(speed.read(self.game), *pair) or {}).get("fps") for pair in pairs])
        self.assertEqual({("a", "water"): "good", ("b", "water"): "good", ("scene", "pixel"): "fair"}, {pair: one["tone"] for pair, one in speed.looks(self.game, pairs).items()})

    def test_a_time_that_does_not_count_is_kept_and_not_told(self):
        self.keep(("a-water", 20), busy=True, others=60)
        self.keep(("b-water", 400))
        its = speed.read(self.game)
        self.assertEqual((20, 400), (its["a"]["water"]["fps"], speed.known(its, "a", "water")["fps"]))
        self.assertIsNone(speed.known(its, "scene", "water"))

    def test_a_file_that_cannot_be_read_knows_nothing(self):
        file = self.game / speed.FILE
        file.parent.mkdir(parents=True, exist_ok=True)
        for text in ("", "[]", '{"a": 3}', '{"a": {"water": 5}}', "{", "\x00"):
            file.write_text(text, encoding="utf-8")
            self.assertEqual({}, speed.looks(self.game, [("a", "water")]), text)
        self.keep(("a-water", 400))
        self.assertEqual(400, speed.looks(self.game, [("a", "water")])[("a", "water")]["fps"])


class ShowTests(GameCase):
    """What Godot is asked for, and who is told what it says."""
    def show(self, *words, fps=None, others=(3,), **more):
        with Pretended(fps, **more).draws(*others) as self.godot:
            code, out, err = said("show", self.game, *words)
        self.assertEqual((0, ""), (code, err))
        return out

    def scene(self):
        self.draw("a")
        (self.game / styles.SCENE_FILE).write_bytes(b"class Scene")

    def timed(self):
        """Which looks were timed in which start of Godot, and whether they came behind its pictures."""
        for start in self.godot.starts:
            self.assertEqual(start, sorted(start, key=lambda name: name.endswith("timed")))
        return [(n, name[:-len("-whole.webp timed")]) for n, start in enumerate(self.godot.starts) for name in start if name.endswith("timed")]

    def test_each_style_is_timed_once_when_the_pictures_are_there_that_somebody_waits_for(self):
        for name in "ab":
            self.draw(name, svg(WORDS, LAMPS))
        self.show("a", "b", "--in", "pixel,water", fps=400.0)
        self.assertEqual((2, [(0, "a-pixel"), (0, "a-water")]), (len(self.godot.starts), self.timed()))

    def test_it_is_the_same_view_in_a_usual_window(self):
        self.draw("a", svg(WORDS, LAMPS))
        self.show("a", "--in", "pixel", "--views", "whole", fps=400.0)
        whole, _, again = self.godot.jobs
        self.assertEqual(dict(whole, timed=True, wide=speed.WINDOW), again)

    def test_an_early_look_at_one_side_of_it_is_not_timed(self):
        self.draw("a", svg(WORDS, LAMPS))
        self.show("a", "--in", "pixel", "--views", "near", fps=400.0)
        self.assertEqual([["a-pixel-near.webp", "styles.png"]], self.godot.starts)

    def test_a_scene_is_timed_in_the_start_of_each_style_and_the_agent_reads_it(self):
        self.scene()
        out = self.show("scene", "--in", "toy,pixel", fps={"toy": 143.2, "pixel": 62.0, "real": 14.2})
        self.assertEqual([(0, "scene-toy"), (1, "scene-pixel"), (2, "scene-real")], self.timed())
        self.assertEqual({"toy": 143.2, "pixel": 62.0, "real": 14.2}, {style: one["fps"] for style, one in speed.read(self.game)["scene"].items()})
        self.assertIn(styles.ASK, out)
        for line in (r"in a window of 1920 x 1080\. It is drawn by A card:", r"  toy +143\.2 pictures a second  Runs smoothly on this computer",
                     r"  pixel +62\.0 pictures a second  May stutter on this computer", r"  real +14\.2 pictures a second  Too much for this computer\n"):
            self.assertRegex(out, line)

    def test_an_early_look_says_it_too(self):
        self.scene()
        self.assertRegex(self.show("scene", "--in", "toy", "--views", "whole", fps=143.2), r"  toy +143\.2 pictures a second  Runs smoothly on this computer")

    def test_on_a_busy_computer_the_agent_reads_why_it_does_not_count(self):
        self.draw("a", svg(WORDS, LAMPS))
        out = self.show("a", "--in", "pixel", fps=33.0, others=(40,))
        self.assertRegex(out, r"  pixel +33\.0 pictures a second  It does not count: other programs took 40 % of the processor meanwhile")
        self.assertEqual({}, speed.looks(self.game, [("a", "pixel")]))

    def test_one_that_took_long_until_it_ran_so_quickly_says_it(self):
        self.draw("a", svg(WORDS, LAMPS))
        self.assertRegex(self.show("a", "--in", "pixel", fps=300.0, settled=14.9),
                         r"  pixel +300\.0 pictures a second  Runs smoothly on this computer \(so quickly only after 14\.9 seconds\)\n")

    def test_what_was_timed_on_a_busy_computer_is_timed_once_more_behind_the_rest_of_its_pictures(self):
        self.scene()
        self.show("scene", "--in", "toy,real", fps=50.0, others=(3, 70, 3))  # the realistic look is the second one here
        timed = self.timed()
        self.assertEqual(["scene-toy", "scene-real", "scene-real"], [name for _, name in timed])
        self.assertIn("scene-real-evening.webp", self.godot.starts[timed[-1][0]])
        self.assertEqual({"toy", "real"}, {style for _, style in speed.looks(self.game, [("scene", "toy"), ("scene", "real")])})

    def test_where_the_processor_draws_nothing_is_claimed(self):
        self.draw("a", svg(WORDS, LAMPS))
        out = self.show("a", "--in", "pixel", "--views", "whole")
        self.assertNotIn("this computer", out)
        self.assertFalse((self.game / speed.FILE).exists())


class AgainTests(GameCase):
    """The moments of the game itself in other styles."""
    def test_the_game_itself_is_timed_in_each_style_and_judged_as_a_game(self):
        kit, tape = self.game / "Assets/Game/Kit", self.game / "tape.json"
        kit.mkdir(parents=True, exist_ok=True)
        (kit / "Style.cs").write_text("", encoding="utf-8")
        tape.write_text('{"ticks": 1000}', encoding="utf-8")

        def stills(game, wanted, also, wide, most, hears):
            files = wanted[0][1]
            for file in files.values():
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"webp")
            for line in ["@ times 1", *timed(files[300], {"pixel": 60.0, "water": 25.0}[also["STUDIO_STYLE"]])]:
                hears(line)
            return []
        with mock.patch.object(godot_run, "stills", stills), mock.patch("models._recording", return_value=tape), clocks(3):
            code, out, err = said("again", self.game, "--in", "pixel,water")
        self.assertEqual((0, ""), (code, err))
        self.assertEqual({"now": {"pixel": 60.0, "water": 25.0}}, {picture: {style: one["fps"] for style, one in some.items()} for picture, some in speed.read(self.game).items()})
        self.assertRegex(out, r"  pixel, the game itself +60\.0 pictures a second  Runs smoothly on this computer")  # of a scene it would say that it may stutter
        self.assertRegex(out, r"  water, the game itself +25\.0 pictures a second  Too much for this computer")


def a_scene(game, **fps):
    """A scene that is drawn in toy, in wood and as real as it gets, and that ran so quickly here."""
    (game / "docs/drafts").mkdir(parents=True, exist_ok=True)
    (game / styles.SCENE_FILE).write_text("// a scene", encoding="utf-8")
    knows_styles(game)
    lay(game, "scene-toy", "scene-wood", "scene-real")
    for style, many in fps.items():
        speed.keep(game / styles.MADE / ("scene-%s-whole.webp" % style), measured(many))


def which(*names):
    """The field that asks for the look of that scene."""
    return {"id": "look", "label": "Which one?", "words": "may", "into": "docs/direction.md#Look", "suggest": "scene", "choices": [
        {"id": "scene", "label": "The lake", "picture": styles.SCENE_FILE, "styles": list(names)}, {"id": "none", "label": "None of these"}]}


class AskedTests(TalkBase):
    """Whoever asks how the game is to look lets one stand first that runs here."""
    def asked(self, *names):
        return self.ask(which(*names), title="How shall it look?", about=["demo look"])

    def test_one_that_is_too_much_for_this_computer_does_not_stand_first_while_another_runs(self):
        a_scene(self.game, toy=60, wood=20, real=14.2)
        why = self.refused(self.asked, "wood", "toy", "real")
        self.assertIn("docs/drafts/scene.cs would stand first in wood, and that is too much for this computer: about 20 pictures a second", why)
        self.assertIn("one stand first that runs here: toy.", why)
        speed.keep(self.game / styles.MADE / "scene-real-whole.webp", measured(140))
        self.assertIn("one stand first that runs here: real, toy.", self.refused(self.asked, "wood", "toy", "real"), "the one that runs smoothly is named first")
        self.assertTrue(question.is_question_id(self.asked("toy", "wood", "real")))

    def test_where_nothing_was_measured_or_nothing_runs_any_may_stand_first(self):
        for fps in ({}, {"wood": 20}, {"toy": 20, "wood": 20, "real": 2}):
            a_scene(self.game, **fps)
            qid = self.asked("wood", "toy", "real")
            question.close(qid, "Asked once more.", take_back=True)

    def test_what_they_have_asked_for_themselves_stands_first_all_the_same(self):
        a_scene(self.game, toy=143, wood=143, real=14.2)
        self.assertIn("too much for this computer", self.refused(self.asked, "real", "toy", "wood"))
        for what in (mock.patch.object(sketch, "liked", return_value="real"), mock.patch.object(question, "wants_real", return_value=True),
                     mock.patch.object(wish, "for_real", autospec=True, return_value={"id": "W-1"}), mock.patch.object(weight, "kind_of", return_value="gaming")):
            with what:
                question.close(self.asked("real", "toy", "wood"), "Asked once more.", take_back=True)


class NextTests(PagesBase):
    def how(self):
        return self.one("drafts")["how"]

    def test_who_is_about_to_ask_reads_how_each_look_runs_here(self):
        self.told()
        a_scene(self.game)
        self.assertNotIn("On this computer", self.how())
        a_scene(self.game, toy=143, wood=62, real=14.2)
        self.assertRegex(self.how(), r"On this computer (?=.*toy runs smoothly)(?=.*wood may stutter)(?=.*real is too much \(about 14 pictures a second\)).*\. One that runs smoothly comes first")


class PageHearsTests(RouteBase):
    """What GET /api/studio says."""
    def page(self):
        return json.loads(self.ask("GET", "/api/studio")[2])

    def test_how_a_look_runs_stands_beside_the_questions_so_an_open_card_stays_the_one_that_it_is(self):
        (self.game / "docs/direction.md").write_bytes((Path(__file__).resolve().parent.parent / "templates/docs/direction.md").read_bytes())
        a_scene(self.game)
        qid = question.ask("demo", {"title": "How shall it look?", "about": ["demo look"], "then": "write it down", "fields": [which("toy", "wood", "real")]}, self.game)
        before = self.page()
        a_scene(self.game, toy=143.2, real=14.2)
        after = self.page()
        self.assertEqual(({}, {qid: {"scene-toy": {"fps": 143.2, "tone": "good", "says": "Runs smoothly on this computer"},
                                     "scene-real": {"fps": 14.2, "tone": "poor", "says": "Too much for this computer: about 14 pictures a second"}}}), (before["speeds"], after["speeds"]))
        self.assertEqual((before["questions"], before["waiting"]), (after["questions"], after["waiting"]))
        question.close(qid, "Taken back.", take_back=True)
        self.assertEqual({}, self.page()["speeds"], "it is for the cards that are open")

    def test_the_moments_of_the_game_itself_say_it_too(self):
        knows_styles(self.game)
        lay(self.game, "now-pixel", "now-water", views="123")
        speed.keep(self.game / styles.MADE / "now-pixel-1.webp", measured(60))
        its = self.page()["games"][0]["styles"]["shown"]
        self.assertEqual({"pixel": {"fps": 60, "tone": "good", "says": "Runs smoothly on this computer"}, "water": None}, {one["id"]: one["speed"] for one in its})


class CardTests(PageCase):
    """The one line under the name of the look that is large."""
    SAYS = {tone: speed.said(measured(fps)) for tone, fps in (("good", 143.2), ("fair", 62), ("poor", 14.2))}
    SMOOTH, MAY, TOO_MUCH = ([["runs-here " + tone, its["says"]] for tone, its in SAYS.items()])
    LINES = """const runs = (of = node) => { const seen = []; (function go(one) { if (/^runs-here/.test(one.cls || "") && !one.hidden) seen.push([one.className || one.cls, one.textContent]); [one.kids || []].flat(9).forEach(go); })(of); return seen; };
        const knows = (now) => { studio.speeds = { "Q-1": now }; node.comes(); }; """

    def studio(self):
        return dict(super().studio(), speeds={"Q-1": self.speeds})

    def card(self, code, **tones):
        """What the code gives back. runs(): the lines that one sees, (how it is drawn, what it says); knows(): what the studio says from then on."""
        self.speeds = {"scene-" + style: self.SAYS[tone] for style, tone in tones.items()}
        return test_uu_sooner.TheCard.card(self, self.LINES + code, {})

    def test_it_is_the_line_of_the_look_that_is_large(self):
        seen = self.card("""const seen = [runs()]; for (const one of ["wood", "comic", "toy"]) { await press(easel("style-" + one)); seen.push(runs()); } return seen;""", toy="good", wood="fair", comic="poor")
        self.assertEqual([[self.SMOOTH], [self.MAY], [self.TOO_MUCH], [self.SMOOTH]], seen)

    def test_two_beside_each_other_have_one_each(self):
        seen = self.card("""await press(easel("two")); return runs();""", toy="good", wood="fair", comic="poor")
        self.assertEqual([self.SMOOTH, self.MAY], seen)

    def test_nothing_stands_there_when_nothing_was_measured(self):
        self.assertEqual([], self.card("return runs();"))

    def test_one_that_was_not_measured_keeps_the_room_of_it_and_says_nothing(self):
        self.assertEqual([["runs-here", "\u00a0"]], self.card("return runs();", wood="fair"), "else all below it would move from one look to the next")

    def test_it_comes_by_itself_while_the_card_is_open(self):
        seen = self.card("const before = runs(); knows({ 'scene-toy': %s }); return [before, runs()];" % json.dumps(self.SAYS["poor"]))
        self.assertEqual([[], [self.TOO_MUCH]], seen)

    def test_the_game_itself_in_other_styles_has_it_too(self):
        self.speeds = {}
        view = self.studio()
        view["games"][0]["styles"] = {"shown": [{"id": name, "views": {"1": "x"}, "speed": its} for name, its in (("toy", self.SAYS["good"]), ("wood", None))], "flat": False}
        code = "const node = otherStyles(studio.games[0]); " + self.LINES + "const seen = [runs()]; find([node], 'now/style-wood').on.click({}); return [...seen, runs()];"
        self.assertEqual([[self.SMOOTH], [["runs-here", "\u00a0"]]], self.ask([view], code)[0])


class ListTests(GameCase):
    def test_the_list_says_how_the_looks_of_a_game_run_here(self):
        everything = said("list")[1]
        a_scene(self.game)
        self.assertEqual((0, everything + speed.NOT_YET + "\n", ""), said("list", self.game))
        a_scene(self.game, toy=143, real=14.2)
        code, out, wrong = said("list", self.game, "--deep")
        self.assertEqual((0, ""), (code, wrong))
        self.assertTrue(out.startswith(said("list", "--deep")[1]))
        self.assertRegex(out, r"(?s)It is drawn by A card:\n.*  toy +143\.0 pictures a second  Runs smoothly.*  real +14\.2 pictures a second  Too much")

    def test_a_folder_that_is_no_game_is_said_to_be_none(self):
        code, _, wrong = said("list", self.game / "docs")
        self.assertEqual(1, code)
        self.assertIn("is not a game of this studio", wrong)


class DrawTests(unittest.TestCase):
    """styles.draw: a look that is timed is no picture that somebody waits for."""
    def draw(self, **how):
        with tempfile.TemporaryDirectory() as folder, Pretended(**how).draws() as self.godot:
            runs, whole = [], {"to": str(Path(folder) / "a-book-whole.webp"), "style": "book", "wide": 1280}
            return styles.draw([whole], runs=runs), [(file.name, one["fps"]) for file, one in runs]

    def test_it_is_heard_and_never_missed(self):
        self.assertEqual(([], [("a-book-whole.webp", 61.0)]), self.draw(fps=61.0))
        self.assertEqual(([], []), self.draw(), "the processor draws, so it was passed over")

    def test_it_gets_its_time_when_all_pictures_are_there_and_no_more_than_that(self):
        self.assertEqual(([], [("a-book-whole.webp", 61.0)]), self.draw(fps=61.0, ends=None))
        self.assertEqual([None] + 3 * [styles.CLOSES + speed.MOST], self.godot.answers)
        self.draw()
        self.assertEqual([styles.CLOSES], self.godot.answers)

    def test_a_start_that_only_times_is_not_closed_before_it_has(self):
        with tempfile.TemporaryDirectory() as folder, Pretended(61.0).draws() as godot:
            runs = []
            self.assertEqual([], styles.draw([speed.job({"to": str(Path(folder) / "pixel-whole.webp"), "style": "pixel", "view": "whole"})], b"class Scene", runs=runs))
        self.assertEqual(([61.0], [None, None, None]), ([one["fps"] for _, one in runs], godot.answers))


class SampleTests(unittest.TestCase):
    def samples(self, *words, fps=100.0):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(styles, "SAMPLES", Path(folder)), Pretended(fps).draws() as self.godot:
            code, out, err = said("samples", *words)
            self.left = sorted(path.name for path in Path(folder).iterdir())
        self.assertEqual((0, ""), (code, err))
        return out

    def test_every_look_is_timed_in_each_kind_of_game_that_it_is_for_and_stands_in_one_table(self):
        lines = self.samples().strip().splitlines()
        flat, *deep = self.godot.starts
        self.assertEqual(["%s-whole.webp timed" % name for name in styles.fits(False)], [name for name in flat if name.endswith("timed")])
        self.assertEqual(["%s-whole.webp timed" % name for name in styles.fits(True)], [name for start in deep for name in start if name.endswith("timed")])
        self.assertEqual(1 + len(styles.fits(False)) + len(styles.fits(True)), len(lines))
        self.assertIn("It is drawn by A card", lines[0])
        for one in ("Pixel art, two dimensions", "Pixel art, three dimensions", "As real as it gets, three dimensions"):
            self.assertEqual(1, sum(one in line for line in lines), one)

    def test_each_picture_is_made_once_and_nothing_else_lies_beside_them(self):
        self.samples()
        pictures = [name for start in self.godot.starts for name in start if not name.endswith("timed")]
        self.assertEqual(self.left, sorted(pictures))
        self.assertEqual(len(styles.VIEWS) * len(set(styles.fits(False) + styles.fits(True))), len(pictures))

    def test_the_table_says_who_worked_meanwhile_where_the_computer_names_its_programs(self):
        """A Mac does. With that one sees whether a time that does not count was spoiled by others, or by what the look itself needed."""
        with mock.patch.object(pulse, "busiest", return_value="mds_stores 41 %, Godot 20 %"):
            self.assertRegex(self.samples("--in", "pixel"), r"Runs smoothly on this computer \(who worked meanwhile: mds_stores 41 %, Godot 20 %\)")
        self.assertNotIn("who worked", self.samples("--in", "pixel"))

    def test_without_a_graphics_card_it_says_so(self):
        self.assertEqual(speed.NO_CARD, self.samples("--in", "pixel", fps=None).strip())
        self.assertEqual(1, len(self.godot.starts), "no scene is built only to find that out once more")


@unittest.skipUnless(GODOT, "no Godot here")
class GodotTests(GameCase):
    """Where the processor draws, a card is pretended, and then the numbers mean nothing. That there is one is seen, when it is taken, and that the pictures stay
    as they are. GitHub's Mac has a card of its own, and what Windows calls one there is a program."""
    SLOW = SCENE.replace("AddChild(_space);", """AddChild(_space);
            SubViewport view = (SubViewport)GetViewport();
            int slow = 2; // the first two pictures of each view, as with a card that has to make ready what it draws with
            RenderingServer.FramePreDraw += () =>
            {
                if (!IsInstanceValid(view)) return;
                if (view.RenderTargetUpdateMode == SubViewport.UpdateMode.Disabled) slow = 2;
                else if (slow-- > 0) OS.DelayMsec(3000);
            };
           """)

    def test_godot_times_a_drawing_and_a_scene_where_a_card_draws_and_else_it_does_not(self):
        self.draw("a", svg(WORDS, LAMPS))
        (self.game / styles.SCENE_FILE).write_text(self.SLOW, encoding="utf-8")
        plain, wrong = styles.show(self.game, ["a"], ["pixel"])
        self.assertEqual(([], 3), (wrong, len(plain)))
        here = speed.read(self.game)  # a card that draws has timed it by now
        self.assertIn(here and {picture: set(its) for picture, its in here.items()}, ({}, {"a": {"pixel"}}))
        before = [path.read_bytes() for path in plain]
        for path in plain:
            path.unlink()  # what is there is not drawn again
        with mock.patch.dict(os.environ, STUDIO_CARD="A pretended card"), mock.patch.object(speed, "MOST", 600):
            made, wrong = styles.show(self.game, ["a"], ["pixel"])
            self.assertEqual(([], 3), (wrong, len(made)))
            if not here:
                self.assertEqual(before, [path.read_bytes() for path in made])  # that it was timed changes no picture
            self.assertEqual([], styles.show(self.game, ["scene"], ["toy"], styles.VIEWS[:1])[1])
        its, built = speed.read(self.game), [1920, 1080] if here else [960, 540]  # the processor takes too long for a larger scene
        for one, window in ((its["a"]["pixel"], [1920, 1080]), (its["scene"]["toy"], built)):
            self.assertEqual(("A pretended card", window), (one["card"], one["window"]))
            self.assertGreater(one["fps"], 0)
            self.assertGreaterEqual(one["settled"], 3)
            self.assertIn(one["others"], range(101), "both clocks have seen what Godot worked")
        self.assertGreaterEqual(its["scene"]["toy"]["settled"], 6, "the first pictures took three seconds each, and they are none of the second that counts")

    def test_it_waits_until_the_pictures_come_as_quickly_as_they_will(self):
        """What is timed then is how quickly it runs for good. A wrong "Too much for this computer" is the worst that the studio could say of a look."""
        slow = {"the Mac with little to do": [0.9, 0.6, 0.6], "the Mac with more": [0.9, 0.9, 1.9], "the same four times": [1.25] * 4, "nothing for ten seconds": [9.8], "nothing for longer than it waits": [14.0]}
        ends = {"the Mac with little to do": (4, 5), "the Mac with more": (5, 7), "the same four times": (6, 8), "nothing for ten seconds": (11, 12), "nothing for longer than it waits": (15, 15.1)}
        courses = [(name, first + [1 / 80] * 2000, *ends[name]) for name, first in slow.items()] + [
            ("quick from the beginning", [1 / 200] * 4000, 3, 3.1), ("slow for good", [1 / 20] * 400, 12, 12.1), ("very slow for good", [0.8] * 50, 12, 13), ("and slower still", [2.0] * 50, 20, 20.1),
            ("never even", [one for _ in range(20) for one in [1 / 30] * 30 + [1 / 60] * 60], 12, 13.1)]
        (self.tmp / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        (self.tmp / "courses.json").write_text(json.dumps([took for _, took, _, _ in courses]), encoding="utf-8")
        (self.tmp / "asks.gd").write_text("""extends SceneTree
func _initialize() -> void:
	for course: Array in JSON.parse_string(FileAccess.get_file_as_string("res://courses.json")):
		var settled: RefCounted = (load(OS.get_cmdline_user_args()[0]) as Script).new()
		var clock := 0.0
		var since := 0.0
		var many := 0
		settled.drawn(5000000)
		for took: float in course:
			clock += took
			if since > 0.0:
				many += 1
				if clock >= since + 1.0:
					print("settled ", since, " and then ", many / (clock - since))
					break
			elif settled.drawn(5000000 + int(clock * 1e6)):
				since = clock
	quit()
""", encoding="utf-8", newline="\n")
        ran = godot_run.run([GODOT, "--headless", "--path", self.tmp, "--script", "res://asks.gd", "--", Path(speed.__file__).with_name("godot_settled.gd")], self.tmp, 300)
        found = [(float(line.split()[1]), float(line.split()[-1])) for line in ran.out.splitlines() if line.startswith("settled ")]
        self.assertEqual(len(courses), len(found), ran.out + ran.err)
        for (name, took, least, most), (after, fps) in zip(courses, found):
            self.assertTrue(least - 0.01 <= after <= most, "%s: %s is not between %s and %s" % (name, after, least, most))
            if name != "never even":
                self.assertAlmostEqual(1, fps * took[-1], 1, "%s: %s pictures a second" % (name, fps))


if __name__ == "__main__":
    unittest.main()
