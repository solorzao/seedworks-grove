"""The page shows how a game runs, and how its numbers move while somebody plays (C19 for the switch, docs/plans/2027-01-01-how-a-game-runs.md).
No Godot and no browser: a few lines stand for the window, and the page's own script runs in node.
"""
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio_case import Base, a_run  # noqa: E402
from test_b_server import TellBase, server  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import pulse  # noqa: E402
import running  # noqa: E402
import weight  # noqa: E402

RAN = {"pulse": 1, "computer": "A computer", "cores": 8, "card": "A card", "real_card": True, "window": [1920, 1080], "screen": 60, "sync": True,
       "opened": 3.2}


def second(at, **more):
    return {"at": at, "tick": at * 60, "fps": 59.9, "slow": 20, "cpu_ms": 3, "gpu_ms": 5, "rules_ms": .4, "cpu": 11, "gpu": 30, "memory": 300,
            "graphics": 120, "draws": 200, "triangles": 5000, "nodes": 20, "garbage": 4, **more}


def written(file, *lines, half=""):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(json.dumps(line) + "\n" for line in lines) + half, encoding="utf-8")
    return file


class WhatThePersonPlaysTests(Base):
    """tools/godot_run.py play: the program that opens the window outlives the page, so it is the one that keeps the numbers."""

    def setUp(self):
        super().setUp()
        self.game = self.root / "games" / "demo"
        (self.game / "tickets").mkdir(parents=True)
        (self.game / "game.json").write_text('{"slug": "demo", "title": "Demo"}', encoding="utf-8")
        self.folder = self.game / godot_run.PULSE

    def play(self, *lines, half="", **how):
        def window(cmd, cwd, timeout, listen=None, also=None, **_):
            self.given = also
            if lines:
                file = written(Path(also["STUDIO_PULSE"]), *lines, half=half)
                if how.get("tape"):
                    written(file.with_suffix(".tape.json"), {})
            return godot_run.Ran(how.get("code", 0), "", "", 60)
        with mock.patch.multiple(godot_run, _game=lambda _: self.game, _godot=lambda: "godot", prepare=lambda *_: None, _commit=lambda _: "x",
                                 run=window):
            godot_run.play(self.game, variant=how.get("variant"), report=lambda _: None)
        return pulse.all_of(self.game)

    def test_what_was_measured_while_somebody_played_goes_into_the_record_when_the_window_closes(self):
        kept = self.play(RAN, *(second(n) for n in range(1, 20)))
        self.assertEqual([(one["by"], one["real_card"], round(one["fps"])) for one in kept], [("play", True, 60)])
        self.assertEqual(list(self.folder.glob("play-*")), [])

    def test_a_game_that_was_ended_from_outside_loses_at_most_its_last_second(self):
        kept = self.play(RAN, *(second(n) for n in range(1, 20)), half='{"at": 20, "fp', code=-9)
        self.assertEqual(kept[0]["seconds"], 18)

    def test_the_recording_of_the_slowest_round_is_kept_and_belongs_to_the_last_play(self):
        tape = self.game / godot_run.PLAYED
        with mock.patch.object(pulse, "keep", side_effect=lambda *_: self.assertEqual(tape.exists(), self.taped)):
            for self.taped in (True, False):
                self.play(RAN, *(second(n) for n in range(1, 20)), tape=self.taped)
                self.assertEqual(([path.name for path in self.folder.iterdir()]), ["play.json"] * self.taped)

    def test_an_hour_of_sleep_counts_for_nothing(self):
        kept = self.play(RAN, *(second(n) for n in range(1, 12)), *(second(3600 + n) for n in range(1, 11)))
        self.assertEqual(kept[0]["seconds"], 20)

    def test_a_window_that_was_gone_at_once_and_a_game_that_measures_nothing_leave_no_line(self):
        self.assertEqual(self.play(RAN, second(1), second(2)), [])
        self.assertEqual(self.play(), [])
        self.assertEqual(self.play({**RAN}, *({"at": n, "tick": n, "idle": True} for n in range(30))), [])

    def test_with_other_numbers_than_its_own_the_game_is_watched_and_not_recorded(self):
        with mock.patch.object(godot_run, "_Values") as values:
            values.return_value.given, values.return_value.since = [], None
            values.return_value.verdict.return_value = None
            self.assertEqual(self.play(RAN, *(second(n) for n in range(1, 20)), variant="E-0001/a"), [])
        self.assertIn("STUDIO_PULSE", self.given)

    def test_what_a_computer_left_behind_that_went_off_is_cleared_away_and_a_second_window_keeps_its_own(self):
        old, other = (written(self.folder / name, RAN) for name in ("play-20260101T000000Z.jsonl", "play-20260101T000001Z.jsonl"))
        os.utime(old, (1, 1))
        self.play(RAN)
        self.assertEqual(list(self.folder.glob("play-*")), [other])


class ServerTests(TellBase):
    def setUp(self):
        super().setUp()
        self.folder = self.game / godot_run.PULSE

    def pulse(self, more=""):
        status, _, raw = self.ask("GET", "/api/pulse?project=demo" + more)
        return status, json.loads(raw)

    def test_only_the_person_says_whether_the_numbers_are_shown_and_it_holds_for_every_game(self):
        self.assertIs(self.studio()["numbers"], False)
        for headers in ({"Origin": None}, {"Origin": "http://evil.example"}):
            self.assertEqual((self.tell("run", {"do": "numbers-on"}, **headers)[0], running.numbers()), (403, False))
        with a_run():
            self.assertTrue(running.set_numbers(True))
        fc.emit("numbers.set", "x", actor="qa", data={"on": True})
        self.assertIs(running.numbers(), False)
        for how, on in (("on", True), ("off", False)):
            self.assertEqual((self.tell("run", {"do": "numbers-" + how}), self.studio()["numbers"]), ((200, {"ok": True}), on))

    def test_the_game_opens_with_its_numbers_only_when_they_are_wanted(self):
        self.tools(godot_run="import os; (here / 'board').write_text(os.environ.get('STUDIO_BOARD', 'none'))\n"
                             "print('Opening the window. Close it', flush=True)")
        for patched in (mock.patch.object(server, "_window", None), mock.patch.object(server, "screen", return_value=True)):
            patched.start()
            self.addCleanup(patched.stop)
        for numbers, board in (({}, "none"), ({"numbers": True}, "1"), ({"numbers": False}, "none")):
            self.assertEqual(self.tell("play", {"project": "demo", "variant": "", **numbers}), (200, {"ok": True}))
            self.until(lambda: self.studio()["playing"]["until"], "it is closed")
            self.assertEqual((self.tmp / "tools" / "board").read_text(), board)
        self.assertEqual(self.tell("play", {"project": "demo", "variant": "", "numbers": "yes"})[0], 400)

    def test_while_somebody_plays_the_last_two_minutes_are_there_and_a_half_line_breaks_nothing(self):
        self.assertIsNone(self.pulse()[1]["live"])
        file = written(self.folder / "play-20270101T140000Z.jsonl", RAN, *(second(n) for n in range(1, 400)), {"at": 400, "tick": 3, "idle": True},
                       half='{"at": 401, "f')
        status, got = self.pulse("&live=1")
        self.assertEqual((status, set(got), got["live"]["ran"]["card"]), (200, {"live"}, "A card"))
        self.assertEqual([one["at"] for one in got["live"]["seconds"]], list(range(281, 401)))
        os.utime(file, (time.time() - 3600,) * 2)
        self.assertIsNone(self.pulse()[1]["live"], "its computer went off, and nobody plays it")

    def test_a_damaged_file_and_a_file_of_the_studios_own_are_nobody_who_plays(self):
        for name, text in (("play-1.jsonl", ""), ("play-2.jsonl", "nonsense\n"), ("play-3.jsonl", "[1]\n\x00"), ("take-9.jsonl", json.dumps(RAN))):
            written(self.folder / name, half=text)
            self.assertEqual((name, self.pulse()[1]["live"]), (name, None))

    def test_without_a_graphics_card_the_moving_numbers_claim_nothing(self):
        written(self.folder / "play-1.jsonl", dict(RAN, real_card=False), second(1, fps=6, gpu=None))
        now = self.pulse()[1]["live"]["now"]
        self.assertEqual([now[name]["value"] for name in ("fps", "cpu", "gpu", "memory")], [None, None, None, 300])

    def test_the_page_hears_of_a_new_measuring_and_gets_what_the_game_may_take(self):
        with mock.patch.object(server.studio_view, "game_dir", return_value=self.game):
            games = [{"slug": "demo", "built": True}]
            server._with_pulse(games)
            before = games[0]["pulse"]
            pulse.keep(self.game, pulse.read(written(self.tmp / "a.jsonl", RAN, *(second(n) for n in range(9)))), "play")
            server._with_pulse(games)
        self.assertNotEqual(games[0]["pulse"]["sign"], before["sign"])
        got = self.pulse()[1]
        self.assertEqual((got["card"]["from"], got["may"], [one["id"] for one in got["kinds"]]),
                         ("play", weight.limits()["for"]["computer"]["takes"], ["laptop", "computer", "gaming"]))

    def test_the_slowest_moment_is_drawn_once_from_the_recording_and_only_where_there_is_one(self):
        ask = lambda: self.ask("GET", "/api/picture?project=demo&slow=1")  # noqa: E731
        self.tools(godot_run="(here / 'times').open('a').write('|'.join(sys.argv[1:2] + sys.argv[4:]) + '\\n')\n"
                             "pathlib.Path(sys.argv[3]).write_bytes(b'\\x89PNG\\r\\n\\x1a\\n')")
        its = pulse.read(written(self.tmp / "a.jsonl", RAN, *(second(n, fps=20 if n == 7 else 60) for n in range(9))))
        pulse.keep(self.game, its, "play", "T-0001")
        self.assertEqual((ask()[0], self.pulse()[1]["slow"]), (404, False))
        written(self.game / pulse.TAPE, {})
        self.assertIs(self.pulse()[1]["slow"], False, "that is another round")
        tape = written(self.game / godot_run.PLAYED, {})
        self.assertIs(self.pulse()[1]["slow"], True)
        self.assertEqual(ask()[0], 202)
        self.until(lambda: ask()[0] == 200, "the picture")
        ask()
        self.assertEqual((self.tmp / "tools" / "times").read_text(), "picture|--tape|%s|--ticks|420\n" % tape)


def card(**more):
    line = {"at": "2026-12-31T09:00:00.000000Z", "by": "play", "piece": "T-0001", "computer": "A computer", "card": "A card", "real_card": True,
            "seconds": 361, "fps": 59.3, "low": 50, "cpu_ms": 3, "gpu_ms": 5, "rules_ms": .4, "draws": 200, "triangles": 5000, "graphics": 120,
            "opened": 3.2, "worst": {"tick": 9, "fps": 41, "where": "The harbour"}}
    good = {"word": "little", "tone": "good"}
    return {"sentence": "Runs smoothly on this computer.", "tone": "good", "from": "play", "play": line,
            "studio": dict(line, by="studio", at="2026-12-31T08:00:00.000000Z"),
            "numbers": {"fps": {"value": 59.3, **good}, "cpu": {"value": 11, **good}, "gpu": {"value": 30, **good},
                        "memory": {"value": 1340, **good}, "disk": {"value": 182, **good}},
            "piece": {"id": "T-0001", "name": "The harbour"},
            "trend": {n: [{"piece": "T-0000", "name": "A sketch", "at": "", "value": 20},
                          {"piece": "T-0001", "name": "The harbour", "at": "", "value": 30}] for n in ("fps", "cpu", "gpu", "memory", "disk")},
            "heavier": [], "beyond": [], "for": "computer", "worst": line["worst"], "disk": {"game": 15, "program": 182, "work": 360},
            "computer": {"name": "A computer", "card": "A card", "real_card": True},
            "may": weight.limits()["for"]["computer"]["takes"],
            "kinds": [{"id": k, "name": v["name"], "means": v["means"]} for k, v in weight.limits()["for"].items()], "slow": False, **more}


class PageTests(PageCase):
    def view(self, live=False, **more):
        view = self.studio({}, numbers=False, **more)
        view["games"][0].update(built=True, pulse={"sign": "1", "live": live})
        return view

    def shown(self, its, code="return said(drawn('pulse'));", **more):
        set_it = "const slug = studio.games[0].slug; runsOf[slug] = { sign: '1', card: %s }; const withWidths = el; "\
                 "el = (...a) => Object.assign(withWidths(...a), { style: {} }); try { %s } finally { el = withWidths; }"
        return self.ask([self.view(**more)], set_it % (json.dumps(its), code))[0]

    def test_it_says_what_it_comes_to_who_found_out_and_all_five_numbers(self):
        said = self.shown(card())
        for words in ("Runs smoothly on this computer.", "You played for six minutes", "59 pictures a second, at the harbour 41.",
                      "A computer, A card", "59", "11%", "30%", "182MB"):
            self.assertIn(words, said)
        self.assertRegex(said, "1[.,]3GB")

    def test_what_was_not_measured_says_why_and_is_no_zero(self):
        none = {"value": None, "word": "not measured here", "tone": ""}
        its = card(**{"from": ""}, play=None, tone="", worst=None, computer={"name": "A computer", "card": "llvmpipe", "real_card": False})
        its["numbers"].update(fps=none, cpu=none, gpu=none)
        its["studio"].update(real_card=False, fps=6)
        said, more = self.shown(its), self.shown(its, "runsOpen = { slug, id: 'fps' }; return said(drawn('pulse'));")
        self.assertEqual(said.count("not measured here"), 3)
        self.assertIn("What it draws is little: 200 things in one picture", said)
        self.assertNotIn("llvmpipe", said)
        self.assertNotIn("6 pictures", said)
        self.assertIn("This computer has no graphics card.", more)

    def test_a_tap_on_a_number_tells_how_it_went_with_each_piece_the_newest_first(self):
        more = self.shown(card(), "find(drawn('pulse'), 'pulse/gpu').on.click({ detail: 1 }); return said(drawn('pulse'));")
        self.assertRegex(more, r"For one picture5[.,]0 ms.*The harbour30.%A sketch20.%")
        self.assertNotIn("For one picture", self.shown(
            card(), "for (let i = 0; i < 2; i++) find(drawn('pulse'), 'pulse/gpu').on.click({ detail: 1 }); return said(drawn('pulse'));"))

    def test_a_game_that_nobody_has_measured_shows_no_empty_numbers(self):
        said = self.shown(card(sentence="Nobody has measured this game yet.", tone="", computer=None, play=None, studio=None, worst=None,
                               disk=None, **{"from": ""}))
        self.assertIn("Nobody has measured this game yet.", said)
        self.assertNotIn("Processor", said)

    def test_the_slowest_moment_is_named_when_there_was_one(self):
        self.assertNotIn("The slowest moment", self.shown(card()))
        self.assertIn("The harbour: 41 pictures a second.", self.shown(card(tone="fair")))
        self.assertNotIn("Show me this moment", self.shown(card(tone="fair")))
        self.assertIn("Show me this moment", self.shown(card(tone="fair", slow=True)))
        seen = self.shown(card(tone="fair", slow=True), "const pick = () => JSON.stringify(sections.find((s) => s.id === 'pulse').pick()); "
                          "drawn('pulse'); const was = pick(); slowShot.state = 'there'; return pick() !== was;")
        self.assertTrue(seen, "else the page never draws the picture when it has come")

    def test_what_became_much_heavier_is_said_with_its_piece(self):
        grown = {"number": "draws", "was": 200, "now": 1200, "piece": "T-0001", "name": "The harbour", "at": ""}
        self.assertIn("It became much heavier with \u201cThe harbour\u201d: it draws six times as many things as before.",
                      self.shown(card(heavier=[grown])))
        self.assertNotIn("heavier", self.shown(card(heavier=[dict(grown, piece="T-0000")])), "that was long ago")

    def test_from_the_card_one_finds_the_place_where_one_says_how_it_was(self):
        for state, says in (("starting", "The game opens."), ("closed", "Say how it was"), ("failed", "could not be played. See why")):
            playing = {"project": "demo", "variant": "", "sketch": False, "state": state,
                       "since": "2026-12-31T09:00:00.000000Z", "until": "", "said": [], "bundles": 0}
            self.assertIn(says, self.shown(card(), playing=playing))
            self.assertNotIn(says, self.shown(card(), playing=dict(playing, project="other")))

    def test_the_card_is_of_the_game_that_is_played_also_when_the_page_is_open_at_another(self):
        code = "studio.games.push({ ...studio.games[0], slug: 'other', title: 'Other', pulse: { sign: '2', live: %s } }); "\
               "studio.playing = %s; %s return pulseGame().slug;"
        playing = {"project": "other", "variant": "", "sketch": False, "state": "closed",
                   "since": "2026-12-31T09:00:00.000000Z", "until": "", "said": [], "bundles": 0}
        said_it = "drafts[PLAYED] = studio.playing.since;"
        for live, state, after, which in (("false", None, "", "demo"), ("true", None, "", "other"), ("false", playing, "", "other"),
                                          ("false", playing, said_it, "demo"), ("false", dict(playing, state="open"), "", "other"),
                                          ("false", dict(playing, sketch=True), "", "demo")):
            with self.subTest(live=live, state=state, after=after):
                self.assertEqual(self.shown(card(), code % (live, json.dumps(state), after)), which)
        self.assertEqual(self.shown(card(), code % ("false", json.dumps(playing), ""), live=True), "demo",
                         "what somebody plays now goes before what they have closed")

    def test_with_less_movement_the_curves_are_there_from_the_first_second_and_then_stand_for_ten(self):
        self.script = self.script.replace("svg.append(...paths);", "")
        code = """globalThis.matchMedia = () => ({ matches: true });
          const drawnAt = [], tile = () => ({ big: { replaceChildren() {} }, word: { replaceChildren() {} },
            where: {}, top: { style: {} },
            curve: { setAttribute() {} }, paths: [{ setAttribute() {} }, { setAttribute() {} }, { setAttribute: (_, d) => drawnAt.push(d) }] });
          const box = { air: { classList: { toggle() {} }, replaceChildren() {} }, says: {}, tiles: { fps: tile() } };
          Object.assign(onAir, { box, slug, seconds: [], ran: {}, now: {}, n: 0 });
          showLive(); onAir.seconds = [{ at: 1, fps: 60 }, { at: 2, fps: 60 }]; for (let i = 0; i < 11; i++) showLive();
          return drawnAt.map((d) => d.length > 0);"""
        self.assertEqual(self.shown(card(), code), [False, True, True])

    def test_the_switch_is_sent_for_the_whole_studio_and_goes_with_the_next_game(self):
        code = "drawn('pulse'); numbersSwitch('x').on.click({ detail: 0 }); const now = toPlayIt(slug, ''); "\
               "studio.numbers = true; numbersSwitch('x').on.click({ detail: 0 }); " \
               "return [sent.map(([route, body]) => [route, body.do]), now, toPlayIt(slug, ''), toPlayIt(slug, 'sketch')];"
        sent, off, on, sketch = self.shown(card(), code)
        self.assertEqual(sent, [["/api/run", "numbers-on"], ["/api/run", "numbers-off"]])
        self.assertEqual((off.get("numbers"), on["numbers"], sketch.get("numbers")), (None, True, None))

    def test_what_it_shall_run_on_is_one_click_and_the_same_again_sends_nothing(self):
        sent = self.shown(card(), "const d = drawn('pulse'); for (const k of ['laptop', 'computer']) "
                          "find(d, 'pulse/for/' + k).on.click({ detail: 0 }); return sent;")
        self.assertEqual([body["for"] for _, body in sent], ["laptop"])

    def test_it_asks_for_the_moving_numbers_only_while_somebody_plays_and_the_card_is_seen(self):
        self.script = self.script.replace("&& !drawer.open ", "")  # the stand-in for the browser says yes to everything
        code = """const asked = [];
          fetch = async (a) => { asked.push(a); return { json: async () => ({ live: { ran: {}, now: {}, seconds: [] } }) }; };
          document = { visibilityState: "%s", getElementById: () => ({ getBoundingClientRect: () => ({ top: %d, bottom: %d, height: 300 }) }) };
          globalThis.innerHeight = 800;
          await watchLive(); clearTimeout(onAir.timer); return asked;"""
        once = ["/api/pulse?project=demo&live=1"]
        for live, seen, top, asks in ((True, "visible", 10, once), (True, "hidden", 10, []), (True, "visible", 900, []), (False, "visible", 10, [])):
            with self.subTest(live=live, seen=seen, top=top):
                self.assertEqual(self.shown(card(), code % (seen, top, top + 300), live=live), asks)


if __name__ == "__main__":
    unittest.main()
