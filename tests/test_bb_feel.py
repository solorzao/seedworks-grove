"""The numbers that the person finds with the sliders in the game's window: what the window wrote, what the page asks, and what their click does (C27, C19)."""
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "hooks"))
sys.path.insert(0, str(REPO / "dashboard"))

import test_k_experiment_tool as tool  # noqa: E402
import test_p_page_run as page  # noqa: E402
from studio_case import a_run  # noqa: E402
import experiment  # noqa: E402
import experiment_schema  # noqa: E402
import older  # noqa: E402
import server  # noqa: E402
import shell_guard  # noqa: E402
import studio_view  # noqa: E402

FOUND = {"utc": "2027-01-01T08:00:00Z", "numbers": [{"name": "paddle_speed", "words": "How fast the paddles move", "was": 1200, "now": 1500},
                                                     {"name": "ball_speed_per_hit", "words": "How much faster each hit makes it", "was": 60, "now": 30}]}


def write(folder, said=FOUND):
    path = Path(folder) / experiment.TRIED
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(said if isinstance(said, str) else json.dumps(said), encoding="utf-8")
    return path


class TestTheClick(tool.ToolBase):
    def records(self):
        return experiment_schema.load_all(self.game)

    def test_a_yes_goes_the_whole_way_to_the_pick_and_its_ticket_and_the_checks_hold_it_sound(self):
        path = write(self.game)
        seen = experiment.numbers_found(self.game)["seen"]
        self.assertEqual(0, experiment.main(["tried", "--project-dir", str(self.game), "yes", "--expect", seen]))
        (eid, exp), = self.records().items()
        self.assertEqual(("decided", {"paddle_speed": 1500, "ball_speed_per_hit": 30}, "a"), (exp["status"], exp["variants"][0]["values"], exp["decision"]["choice"]))
        self.assertEqual([], experiment_schema.contract_problems(self.game)[0])
        self.assertIn("kind: tuning", (self.game / "tickets" / (exp["ticket"] + ".md")).read_text(encoding="utf-8"))
        self.assertFalse(path.exists(), "the page would ask again")
        self.assertEqual(1, sum(1 for call in self.fake.calls if "--no-build" not in call), "the game is built once for all of it")

    def test_a_no_leaves_the_game_as_it_is_and_is_asked_once(self):
        path = write(self.game)
        self.assertEqual(0, experiment.main(["tried", "--project-dir", str(self.game), "no"]))
        self.assertEqual(({}, False, []), (self.records(), path.exists(), self.fake.calls))

    def test_what_the_game_refuses_or_has_changed_meanwhile_does_not_get_in(self):
        for numbers, fail in ((dict(FOUND["numbers"][0], was=900), None), (FOUND["numbers"][0], lambda args: tool.done("", "ERROR: ArgumentException: tuning: no\n", 1) if "--measure" in args else None)):
            path, self.fake.fail = write(self.game, {"numbers": [numbers]}), fail
            self.assertEqual(1, experiment.main(["tried", "--project-dir", str(self.game), "yes"]))
            self.assertEqual({"abandoned"}, {exp["status"] for exp in self.records().values()})
            self.assertEqual([], list((self.game / "tickets").glob("T-*.md")))
            self.assertTrue(path.exists())
            self.assertEqual([], experiment._shared)

    def test_what_they_find_while_the_studio_still_works_on_the_last_ones_is_asked_too(self):
        newer = {"utc": "2027-01-01T08:05:00Z", "numbers": [dict(FOUND["numbers"][1], now=20)]}
        path, self.fake.fail = write(self.game), lambda args: write(self.game, newer) and None
        self.assertEqual(0, experiment.main(["tried", "--project-dir", str(self.game), "yes"]))
        self.assertEqual(["decided"], [exp["status"] for exp in self.records().values()])
        self.assertTrue(path.exists(), "what they kept last is gone, and nobody has asked them")
        self.assertEqual(20, experiment.numbers_found(self.game)["numbers"][0]["now"])

    def test_only_the_person_decides_and_only_about_what_they_have_read(self):
        path = write(self.game)
        for role in ("qa", "builder", "designer"):
            with mock.patch.dict("os.environ", STUDIO_ROLE=role):
                self.assertEqual(1, experiment.main(["tried", "--project-dir", str(self.game), "yes"]))
        with a_run():
            self.assertEqual(1, experiment.main(["tried", "--project-dir", str(self.game), "yes"]))
        self.assertEqual(1, experiment.main(["tried", "--project-dir", str(self.game), "yes", "--expect", "0" * 64]))
        self.assertEqual(({}, True), (self.records(), path.exists()))
        self.assertIn("tried", shell_guard.PERSONS["experiment"][0])

    def test_a_file_that_is_no_such_thing_says_nothing(self):
        row = FOUND["numbers"][0]
        for said in ("", "[]", "{", '{"numbers": 3}', {"numbers": []}, {"numbers": [dict(row, name="../x")]}, {"numbers": [dict(row, now="fast")]}, {"numbers": [dict(row, now=1200)]},
                     {"numbers": [dict(row, now=2 ** 40)]}, {"numbers": [row, row]}, {"numbers": [dict(row, words=None)]}):
            with self.subTest(said=said):
                write(self.game, said)
                self.assertIsNone(experiment.numbers_found(self.game))
        write(self.game)
        (self.game / "Assets/tuning.json").write_text('{"paddle_speed": 900}', encoding="utf-8")
        self.assertIsNone(experiment.numbers_found(self.game), "an experiment has changed this number since")

    def test_the_server_gives_their_click_to_the_tool(self):
        write(self.game)
        seen, asked = experiment.numbers_found(self.game)["seen"], []
        handler = server.Handler.__new__(server.Handler)
        with mock.patch.object(server, "_decide", side_effect=lambda *a: asked.append(a) or (200, {"ok": True})), mock.patch.object(studio_view, "game_dir", return_value=self.game):
            self.assertEqual(200, handler._experiment({"project": "demo", "decision": "keep", "seen": seen})[0])
            self.assertEqual(200, handler._experiment({"project": "demo", "decision": "leave", "seen": seen})[0])
            self.assertEqual(400, handler._experiment({"project": "demo", "decision": "keep"})[0])
        self.assertEqual([("experiment.py", "tried", "--project-dir", str(self.game), word, "--expect", seen) for word in ("yes", "no")], asked)


class TestThePage(page.PageCase):
    def test_it_asks_about_the_numbers_and_sends_the_click(self):
        tried = {"numbers": [{k: n[k] for k in ("name", "words", "was", "now")} for n in FOUND["numbers"]], "at": FOUND["utc"], "seen": "f" * 64}
        code = """const g = studio.games[0], before = drawn("tried"); g.tried = %s; const all = drawn("tried");
          find(all, "tried/keep").on.click({ detail: 0 }); find(drawn("tried"), "tried/leave").on.click({ detail: 0 });
          studio.playing = { project: "demo", variant: "", sketch: false, state: "open", since: "a", until: "", said: [], bundles: 0 };
          return [before, said(all), sent, drawn("tried")];""" % json.dumps(tried)
        before, words, sent, while_open = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIsNone(before)
        self.assertIn("How fast the paddles move: 1500, it was 1200", words)
        self.assertEqual([["/api/experiment", {"project": "demo", "decision": word, "seen": "f" * 64}] for word in ("keep", "leave")], sent)
        self.assertIsNone(while_open, "they are still trying")

    def test_it_does_not_say_that_nothing_waits_while_it_asks(self):
        tried = {"numbers": [{k: n[k] for k in ("name", "words", "was", "now")} for n in FOUND["numbers"]], "at": FOUND["utc"], "seen": "f" * 64}
        code = """const g = studio.games[0]; past.push({ head: "You said yes", ts: "", about: "", game: "demo" }); const before = ending([]); g.tried = %s; return [before, ending([]), ending([{}])];""" % json.dumps(tried)
        before, while_asked, beside_others = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("Nothing else waits for your yes or no.", before)
        self.assertEqual([None, None], [while_asked, beside_others])

    def test_in_a_sketch_it_says_them_and_asks_nothing(self):
        numbers = [{k: n[k] for k in ("name", "words", "was", "now")} for n in FOUND["numbers"]]
        code = page.TestPlaying.SKETCH + "g.sketch = { ...there, numbers: %s }; return [said(drawn(\"games\")), drawn(\"tried\")];" % json.dumps(numbers)
        words, asks = self.ask([self.studio(dict(state="working"))], code)[0]
        self.assertIn("You have found other numbers in your sketch. The real game begins with them:How fast the paddles move: 1500, it was 1200", words)
        self.assertIsNone(asks)

    def test_what_they_find_in_the_sketch_while_the_game_is_being_built_is_not_promised_to_it(self):
        numbers = [{k: n[k] for k in ("name", "words", "was", "now")} for n in FOUND["numbers"]]
        code = page.TestPlaying.SKETCH + """g.sketch = { ...there, numbers: %s, late: ["ball_speed_per_hit"] }; g.built = false; const early = said(el("div", "", foundInSketch(g))); g.built = true;
          return [early, said(el("div", "", foundInSketch(g)))];""" % json.dumps(numbers)
        early, built = self.ask([self.studio(dict(state="working"))], code)[0]
        first, _, second = early.partition("The real game is being built already, without these")
        self.assertEqual((True, False, True), ("fast the paddles" in first, "each hit" in first, "How much faster each hit makes it: 30, it was 60" in second))
        self.assertIn("you are asked here", second)
        self.assertNotIn("each hit", built, "now it is asked")


class TestTheWords(unittest.TestCase):
    """What the window and the tools have to say alike."""
    def test_the_game_is_told_where_to_write_and_writes_what_the_tool_reads(self):
        window = (REPO / "templates/godot-game/Assets/Game/Trying.cs").read_text(encoding="utf-8")
        given = re.search(r'f"(--\w+=)\{game / \'([^\']+)\'\}"', (REPO / "tools/godot_run.py").read_text(encoding="utf-8"))
        self.assertEqual(experiment.TRIED, given[2])
        self.assertIn('TriedArg = "%s"' % given[1], window)
        for name in ("utc", "numbers", "name", "words", "was", "now"):
            self.assertIn('\\"%s\\": ' % name, window)

    def test_an_older_game_is_offered_the_sliders(self):
        self.assertIn("Assets/Game/Trying.cs", [one[0] for one in older.OFFERS])


if __name__ == "__main__":
    unittest.main()
