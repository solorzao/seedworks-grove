"""Tests for the studio's game map (C28): catalog/game-map.json and tools/map_schema.py."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import catalog_schema  # noqa: E402
import map_schema as ms  # noqa: E402
import studio_events  # noqa: E402

STAGE_LIST = "concept, slice, milestone, release"


def part(part_id, stage, **more):
    return dict({
        "id": part_id, "stage": stage, "title": "Title of %s" % part_id,
        "what": "What it is.", "why": "Why it matters.", "enough": "What is enough for now.",
        "starter_questions": ["First question?", "Second question?", "Third question?"],
        "guides": [], "often_not_needed_when": "Almost every game needs this.",
    }, **more)


def good_map():
    return {
        "version": 1,
        "words": {"core loop": "What the player does over and over."},
        "stages": [{"id": s, "title": "Stage %s" % s, "leaves_out": "Everything later waits."}
                   for s in ms.STAGES],
        "parts": [
            part("idea", "concept", answered_in="docs/concept.md, under Hook"),
            part("core-loop", "concept"),
            part("controls", "slice"),
            part("real-look", "milestone", guides=["lighting"]),
            part("known-problems", "release"),
        ],
    }


def problems_of(mutate):
    game_map = good_map()
    mutate(game_map)
    return ms.validate_map(game_map)


class MapRuleTests(unittest.TestCase):
    """One focused case per rule, each pinned to the message that rule emits."""

    def assertProblem(self, mutate, message):
        self.assertIn(message, problems_of(mutate))

    def test_good_map_is_valid(self):
        self.assertEqual(ms.validate_map(good_map()), [])

    def test_stages_are_the_gate_names(self):
        self.assertEqual(ms.STAGES, tuple(studio_events.GATES))

    def test_the_map_must_be_an_object(self):
        for bad in ([], "map", 5, None, True):
            self.assertEqual(ms.validate_map(bad), ["game map must be a JSON object"])

    def test_unknown_keys_are_refused_at_every_level(self):
        self.assertProblem(lambda m: m.update(giude="lighting"), "unknown key 'giude'")
        self.assertProblem(lambda m: m["stages"][1].update(note="x"), "stage 'slice': unknown key 'note'")
        self.assertProblem(lambda m: m["parts"][0].update(giudes=[]), "part 'idea': unknown key 'giudes'")

    def test_version_is_a_whole_number_from_one(self):
        for bad in (0, -1, 1.0, "1", True, None):
            self.assertProblem(lambda m: m.update(version=bad), "'version' must be a whole number, 1 or more")
        self.assertEqual(problems_of(lambda m: m.update(version=7)), [])

    def test_words_are_term_to_one_plain_line(self):
        for bad in (["core loop"], None, {"core loop": ""}, {"core loop": 5}, {" ": "Nothing."},
                    {"core loop": "Line one.\nLine two."}):
            self.assertProblem(lambda m: m.update(words=bad), "'words' must be an object of term -> one plain line")
        self.assertEqual(problems_of(lambda m: m.update(words={})), [])

    def test_stages_are_exactly_the_four_gates_in_order(self):
        wrong = "'stages' must list exactly these ids, in this order: %s" % STAGE_LIST
        self.assertProblem(lambda m: m["stages"].reverse(), wrong)
        self.assertProblem(lambda m: m["stages"].pop(), wrong)
        self.assertProblem(lambda m: m["stages"].append(dict(m["stages"][0])), wrong)
        self.assertProblem(lambda m: m["stages"][1].update(id="vertical-slice"), wrong)
        self.assertProblem(lambda m: m.update(stages={}), "'stages' must be a list of {id, title, leaves_out}")
        self.assertProblem(lambda m: m["stages"].__setitem__(2, "milestone"), "stages[2] must be an object")

    def test_a_stage_needs_a_title_and_what_it_leaves_out(self):
        self.assertProblem(lambda m: m["stages"][0].update(title=" "), "stage 'concept': 'title' must be one plain line")
        self.assertProblem(lambda m: m["stages"][3].pop("leaves_out"),
                           "stage 'release': 'leaves_out' must be one plain line")
        self.assertProblem(lambda m: m["stages"][0].update(leaves_out="One.\nTwo."),
                           "stage 'concept': 'leaves_out' must be one plain line")

    def test_parts_is_a_non_empty_list(self):
        for bad in ([], {}, None, "parts"):
            self.assertProblem(lambda m: m.update(parts=bad), "'parts' must be a non-empty list")
        self.assertProblem(lambda m: m["parts"].__setitem__(1, "core-loop"), "parts[1] must be an object")

    def test_a_part_id_is_a_slug(self):
        for bad in ("Core-Loop", "core_loop", "core-", "", 5, None, ["idea"]):
            self.assertProblem(lambda m: m["parts"][1].update(id=bad),
                               "parts[1]: 'id' must be lowercase letters, digits and dashes")

    def test_part_ids_are_unique_across_the_whole_map(self):
        self.assertProblem(lambda m: m["parts"][2].update(id="core-loop"), "parts: duplicate id 'core-loop'")

    def test_a_part_names_a_known_stage(self):
        for bad in ("vertical-slice", "Concept", "", None, 2, ["slice"]):
            self.assertProblem(lambda m: m["parts"][2].update(stage=bad),
                               "part 'controls': 'stage' must be one of: %s" % STAGE_LIST)

    def test_parts_are_listed_in_stage_order(self):
        def late_concept(m):
            m["parts"].insert(3, part("kill-criteria", "concept"))
        self.assertEqual(problems_of(late_concept),
                         ["part 'kill-criteria': stage 'concept' comes after a part of stage 'slice'; "
                          "list the parts in stage order"])

    def test_a_stage_with_no_parts_is_allowed(self):
        self.assertEqual(problems_of(lambda m: m["parts"].pop(2)), [])

    def test_each_text_field_of_a_part_is_required(self):
        for field in ("what", "why", "enough", "often_not_needed_when"):
            for bad in ("", "  ", 5, None, ["text"]):
                self.assertProblem(lambda m: m["parts"][0].update({field: bad}),
                                   "part 'idea': '%s' must be a non-empty string" % field)
            self.assertProblem(lambda m: m["parts"][0].pop(field),
                               "part 'idea': '%s' must be a non-empty string" % field)
        for bad in ("Two\nlines", "Menus\n", "Menus\r\n", "Menus\u2028", "\nMenus"):
            self.assertProblem(lambda m: m["parts"][0].update(title=bad),
                               "part 'idea': 'title' must be one plain line")
        self.assertProblem(lambda m: m["parts"][0].pop("title"), "part 'idea': 'title' must be one plain line")

    def test_a_part_has_three_to_five_starter_questions(self):
        message = "part 'idea': 'starter_questions' must list 3 to 5 questions, each a non-empty string"
        for bad in ([], ["One?", "Two?"], ["1?", "2?", "3?", "4?", "5?", "6?"], ["One?", "Two?", " "],
                    ["One?", "Two?", 3], "One? Two? Three?", None):
            self.assertProblem(lambda m: m["parts"][0].update(starter_questions=bad), message)
        self.assertEqual(problems_of(lambda m: m["parts"][0].update(starter_questions=["1?", "2?", "3?", "4?", "5?"])),
                         [])

    def test_guides_are_topic_names_and_may_be_empty(self):
        message = ("part 'idea': 'guides' must be a list of catalog topic names "
                   "(lowercase letters, digits and dashes); it may be empty")
        for bad in ("lighting", None, ["godot/lighting"], ["Lighting"], [5], ["lighting.json"], ["../x"]):
            self.assertProblem(lambda m: m["parts"][0].update(guides=bad), message)
        self.assertProblem(lambda m: m["parts"][0].pop("guides"), message)
        self.assertEqual(problems_of(lambda m: m["parts"][0].update(guides=["game-feel", "camera"])), [])

    def test_answered_in_is_optional_text(self):
        self.assertEqual(problems_of(lambda m: m["parts"][0].pop("answered_in")), [])
        for bad in ("", " ", 5, None, ["docs/concept.md"]):
            self.assertProblem(lambda m: m["parts"][0].update(answered_in=bad),
                               "part 'idea': 'answered_in' must be a non-empty string when it is given")

    def test_what_every_new_game_has_of_a_part_is_proved_by_a_file_and_asks_no_more_than_before(self):
        def brings(**its):
            return problems_of(lambda m: m["parts"][0].update(brought=dict({"proof": ["Assets/Game/Frame.cs"], "has": "Escape pauses."}, **its)))
        self.assertEqual([brings(), brings(ask=[]), brings(ask=["Only this?"], whole=True)], [[], [], []])
        for its, field in (({"proof": "Frame.cs"}, "'proof'"), ({"proof": []}, "'proof'"), ({"unless": "Frame.M"}, "'unless'"), ({"has": "two\nlines"}, "'has'"), ({"whole": "yes"}, "'whole'"), ({"more": 1}, "'more'"),
                           ({"ask": "Only this?"}, "'ask'"), ({"ask": ["1?", "2?", "3?", "4?"]}, "'ask'")):
            with self.subTest(**its):
                found = brings(**its)
                self.assertEqual(len(found), 1, found)
                self.assertIn(field, found[0])
        self.assertEqual(problems_of(lambda m: m["parts"][0].update(brought="all")), ["part 'idea': 'brought' must be an object {proof, has, unless, ask, whole}"])

    def test_no_fixed_number_of_parts(self):
        self.assertEqual(problems_of(lambda m: m.update(parts=m["parts"][:1])), [])
        self.assertEqual(problems_of(lambda m: m["parts"].extend(part("extra-%d" % i, "release") for i in range(40))),
                         [])


class MapMalformedInputTests(unittest.TestCase):
    """The map file is written by hand, so nothing here may raise on a wrong shape."""

    def test_validate_survives_wrong_shapes_everywhere(self):
        for mutate in (
            lambda m: m.update(stages=[5, None, "concept", {"id": ["concept"]}]),
            lambda m: m.update(parts=[5, None, {"id": {"a": 1}, "stage": ["concept"]}]),
            lambda m: m["parts"][0].update(id=["x"], stage={"a": 1}, guides=[["lighting"]], starter_questions=5),
            lambda m: m["parts"][0].update(guides=[{"a": 1}], answered_in={"a": 1}, title=["t"]),
            lambda m: m.update(words={"a": ["b"]}, version=[1]),
            lambda m: m.update(parts=[dict(part("idea", "concept"), id=1), dict(part("idea", "concept"), id=1)]),
        ):
            self.assertTrue(problems_of(mutate))

    def test_helpers_read_a_valid_map(self):
        self.assertEqual(ms.part_ids(good_map()), ["idea", "core-loop", "controls", "real-look", "known-problems"])
        self.assertEqual(ms.part_by_id(good_map(), "controls")["stage"], "slice")
        self.assertIsNone(ms.part_by_id(good_map(), "no-such-part"))
        self.assertIsNone(ms.part_by_id(good_map(), ["controls"]))


class MapFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "catalog"
        (self.root / "godot").mkdir(parents=True)
        self.write("godot/lighting.json", '{"topic": "lighting"}')

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def test_read_map_gives_a_valid_map(self):
        self.write("game-map.json", json.dumps(good_map()))
        self.assertEqual(ms.read_map(self.root), (good_map(), []))
        self.assertEqual(ms.load_map(self.root), good_map())
        self.assertEqual(ms.map_path(self.root), self.root / "game-map.json")

    def test_a_byte_order_mark_is_allowed(self):
        (self.root / "game-map.json").write_bytes(b"\xef\xbb\xbf" + json.dumps(good_map()).encode("utf-8"))
        self.assertEqual(ms.load_map(self.root), good_map())

    def test_a_missing_file_is_a_problem(self):
        self.assertEqual(ms.read_map(self.root), (None, ["catalog/game-map.json is missing"]))
        self.assertEqual(ms.read_map(self.tmp / "no-such-folder"), (None, ["catalog/game-map.json is missing"]))
        self.assertIsNone(ms.load_map(self.root))

    def test_a_file_that_cannot_be_read_is_a_problem(self):
        (self.root / "game-map.json").mkdir()  # reading a folder raises OSError
        value, problems = ms.read_map(self.root)
        self.assertIsNone(value)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("catalog/game-map.json: cannot read: "), problems)

    def test_a_file_that_is_not_json_is_a_problem(self):
        for text in ("{not json", "[" * 200000):
            self.write("game-map.json", text)
            value, problems = ms.read_map(self.root)
            self.assertIsNone(value)
            self.assertEqual(len(problems), 1)
            self.assertTrue(problems[0].startswith("catalog/game-map.json: not valid JSON: "), problems[0][:80])

    def test_an_invalid_map_is_not_loaded_and_each_problem_names_the_file(self):
        bad = good_map()
        bad["version"] = 0
        bad["parts"][0]["why"] = ""
        self.write("game-map.json", json.dumps(bad))
        self.assertEqual(ms.read_map(self.root),
                         (None, ["catalog/game-map.json: 'version' must be a whole number, 1 or more",
                                 "catalog/game-map.json: part 'idea': 'why' must be a non-empty string"]))
        self.assertIsNone(ms.load_map(self.root))
        self.write("game-map.json", "[1]")
        self.assertEqual(ms.read_map(self.root), (None, ["catalog/game-map.json: game map must be a JSON object"]))

    def test_the_default_place_follows_the_catalog_root(self):
        self.write("game-map.json", json.dumps(good_map()))
        with mock.patch.object(catalog_schema, "CATALOG_ROOT", self.root):
            self.assertEqual(ms.map_path(), self.root / "game-map.json")
            self.assertEqual(ms.load_map(), good_map())

    def test_the_map_file_is_not_a_catalog_topic(self):
        self.write("game-map.json", json.dumps(good_map()))
        self.assertEqual(catalog_schema.validate_all(self.root)[0], 1)
        self.assertIsNone(catalog_schema.load_topic("godot", "game-map", self.root))
        self.assertIsNone(catalog_schema.load_topic(".", "game-map", self.root))

    def test_a_guide_needs_a_topic_file_for_the_engine(self):
        self.assertEqual(ms.guide_problems(good_map(), "godot", self.root), [])
        game_map = good_map()
        game_map["parts"][3]["guides"] = ["lighting", "sound"]
        game_map["parts"][4]["guides"] = ["camera"]
        self.assertEqual(ms.guide_problems(game_map, "godot", self.root),
                         ["catalog/game-map.json: part 'real-look': guide 'sound' has no topic file "
                          "catalog/godot/sound.json",
                          "catalog/game-map.json: part 'known-problems': guide 'camera' has no topic file "
                          "catalog/godot/camera.json"])
        self.assertEqual(ms.guide_problems(good_map(), "unity", self.root),
                         ["catalog/game-map.json: part 'real-look': guide 'lighting' has no topic file "
                          "catalog/unity/lighting.json"])

    def test_a_guide_whose_file_is_not_a_json_object_is_missing(self):
        self.write("godot/lighting.json", "{not json")
        self.assertEqual(len(ms.guide_problems(good_map(), "godot", self.root)), 1)

    def test_an_engine_that_is_not_a_name_judges_no_guides(self):
        for engine in (None, "", "Godot", "../godot", 5, ["godot"]):
            self.assertEqual(ms.guide_problems(good_map(), engine, self.root), [], engine)


class MapContentTests(unittest.TestCase):
    """The real catalog/game-map.json. Ids and stages are pinned; the wording is not."""

    IDS = {
        "concept": ["idea", "core-loop", "win-lose-score", "size-and-platform", "kill-criteria"],
        "slice": ["controls", "core-loop-playable", "one-round", "on-screen-info", "placeholder-look-and-sound"],
        "milestone": ["more-to-play", "first-minute", "difficulty", "menus", "action-feedback", "real-look",
                      "music-and-sound", "saved-progress"],
        "release": ["fresh-player-check", "performance", "accessibility-basics", "installable-build",
                    "known-problems"],
    }

    def test_the_real_map_is_valid(self):
        self.assertEqual(ms.read_map()[1], [])

    def test_the_real_map_has_these_parts_in_this_order(self):
        game_map = ms.load_map()
        self.assertEqual({stage: [p["id"] for p in game_map["parts"] if p["stage"] == stage] for stage in ms.STAGES},
                         self.IDS)
        self.assertEqual(len(game_map["parts"]), 23)

    def test_a_new_game_has_what_the_map_says_of_it_and_is_asked_less(self):
        template = Path(__file__).resolve().parent.parent / "templates" / "godot-game"
        some = [p for p in ms.load_map()["parts"] if "brought" in p]
        self.assertTrue({"menus", "music-and-sound", "saved-progress"} <= {p["id"] for p in some})
        for part in some:
            with self.subTest(part=part["id"]):
                self.assertIsNotNone(ms.brought(part, template), "the template has not all of %s" % part["brought"]["proof"])
                self.assertLessEqual(len("".join(ms.questions(part, template))), len("".join(part["starter_questions"])))
        menus = ms.part_by_id(ms.load_map(), "menus")
        self.assertFalse([q for q in ms.questions(menus, template) if "pause" in q or "loud" in q])
        frame = (template / "Assets" / "Game" / "Frame.cs").read_text(encoding="utf-8")
        for key in ("Escape", "M", "F11"):
            self.assertIn('("%s", ' % key, frame)
            self.assertIn(key, menus["brought"]["has"])

    def test_a_game_without_the_pause_or_with_its_key_switched_off_is_never_told_of_it(self):
        template = Path(__file__).resolve().parent.parent / "templates" / "godot-game"
        parts = ms.load_map()["parts"]
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "game"
            shutil.copytree(template / "Assets", game / "Assets")
            frame, view = game / "Assets" / "Game" / "Frame.cs", game / "Assets" / "Game" / "PongView.cs"
            whole = {p["id"] for p in parts if ms.has_already(p, game)}

            def told(line):
                view.write_text("class V { void Begin() { %s\n } }\n" % line, encoding="utf-8")
                return {p["id"]: ms.has_already(p, game) for p in parts if ms.has_already(p, game)}
            for line in ("// Frame.Escape = false;", "Frame.Escape = true;", "if (Frame.Escape == false) return;"):
                self.assertEqual(set(told(line)), whole, line)
            left = told("Frame.Escape=false;")
            self.assertNotRegex(" ".join(left.values()), "Escape|[Pp]ause")
            self.assertEqual(set(left), {"controls", "placeholder-look-and-sound", "known-problems"})
            self.assertNotRegex(" ".join(told("Frame.M = false;").values()), r"\bM\b")
            told("")
            frame.unlink()
            self.assertEqual({p["id"] for p in parts if ms.has_already(p, game)}, {"known-problems"})
            self.assertEqual(ms.questions(ms.part_by_id(ms.load_map(), "menus"), game), ms.part_by_id(ms.load_map(), "menus")["starter_questions"])

    def test_every_guide_of_the_real_map_is_a_real_topic(self):
        self.assertEqual(ms.guide_problems(ms.load_map(), "godot"), [])

    def test_the_real_map_is_written_in_the_house_style(self):
        text = ms.map_path().read_text(encoding="utf-8")
        self.assertNotIn("\u2014", text)  # no em dashes
        self.assertNotIn("\u2013", text)  # no en dashes


if __name__ == "__main__":
    unittest.main()
