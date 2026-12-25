"""Tests for request refinement: catalog, request records, project facts, request tool (C25)."""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"
sys.path.insert(0, str(ROOT / "tools"))
import catalog_schema  # noqa: E402
import request_schema  # noqa: E402


def good_topic():
    return {
        "topic": "lighting",
        "engine": "godot",
        "summary": "How bright, readable and moody the game looks.",
        "plain_names": ["lighting", "too dark"],
        "glossary": {"baked": "Worked out once in the editor and saved, so it costs almost nothing while playing."},
        "questions": [{
            "id": "lights-change",
            "ask": "During play, do any lights move or switch on and off?",
            "why": "Lights that change cannot be baked.",
            "terms": ["baked"],
            "choices": [{"label": "Yes", "means": "Lighting has to be worked out while playing."},
                        {"label": "No", "means": "Lighting can be worked out once in the editor."}],
        }],
        "techniques": [
            {"id": "baked-gi", "name": "Baked lighting", "engine_name": "LightmapGI",
             "where": "A LightmapGI node, then Bake Lightmaps in the editor", "cost": {"level": "medium", "note": "Bake time and memory."},
             "fits": ["Nothing that casts light moves."], "avoid_when": ["The level is built by code at runtime."],
             "requires": {"has_scene_objects": [True]}, "terms": ["baked"],
             "default_checks": [{"outcome": "No realtime lights remain.", "check": "godot-test",
                                 "evidence": "A boot test that counts realtime lights."}]},
            {"id": "ambient", "name": "Ambient light", "engine_name": "Ambient light of an Environment",
             "where": "WorldEnvironment > Environment > Ambient Light", "cost": {"level": "none", "note": "Free."},
             "fits": ["Everything is too dark."], "avoid_when": ["You need shadows."],
             "requires": {}, "terms": [],
             "default_checks": [{"outcome": "The scene is readable.", "check": "human",
                                 "evidence": "Playtest note."},
                                {"outcome": "The ambient light is on.", "check": "godot-test",
                                 "evidence": "A boot test that reads the Environment."}]},
        ],
    }


class CatalogSchemaTests(unittest.TestCase):
    def test_good_topic_is_valid(self):
        self.assertEqual(catalog_schema.validate(good_topic(), "lighting", "godot"), [])

    def test_name_must_match_file_and_folder(self):
        self.assertTrue(catalog_schema.validate(good_topic(), "camera", "godot"))
        self.assertTrue(catalog_schema.validate(good_topic(), "lighting", "unity"))

    def test_each_top_level_part_is_required(self):
        for part in ("summary", "plain_names", "glossary", "questions", "techniques"):
            topic = good_topic()
            del topic[part]
            problems = catalog_schema.validate(topic, "lighting", "godot")
            self.assertTrue(any(p.startswith("'%s' must" % part) for p in problems), part)

    def test_terms_must_be_in_glossary(self):
        topic = good_topic()
        topic["questions"][0]["terms"] = ["lightmap"]
        self.assertTrue(any("lightmap" in p for p in catalog_schema.validate(topic, "lighting", "godot")))
        topic = good_topic()
        topic["techniques"][0]["terms"] = ["probe"]
        self.assertTrue(any("probe" in p for p in catalog_schema.validate(topic, "lighting", "godot")))

    def test_every_technique_needs_a_test(self):
        for i, name in enumerate(("baked-gi", "ambient")):  # the second costs nothing
            topic = good_topic()
            topic["techniques"][i]["default_checks"][-1]["check"] = "human"
            self.assertTrue(any(name in p for p in catalog_schema.validate(topic, "lighting", "godot")), name)

    def test_topic_must_be_an_object(self):
        for bad in ([], [good_topic()], "lighting", 5, None):
            self.assertEqual(catalog_schema.validate(bad, "lighting", "godot"), ["topic file must be a JSON object"])

    def test_file_and_folder_names_must_be_slugs(self):
        message = "file and folder names must be lowercase letters, digits and dashes"
        for stem, engine in (("light_ing", "godot"), ("My_Topic", "godot"), ("lighting-", "godot"),
                             ("-lighting", "godot"), ("light--ing", "godot"), ("lighting.v2", "godot"),
                             ("lighting", "../x"), ("lighting", "Godot"), ("lighting", "godot_4"), ("lighting", "")):
            topic = dict(good_topic(), topic=stem, engine=engine)
            problems = catalog_schema.validate(topic, stem, engine)
            self.assertEqual([p for p in problems if message in p],
                             ["%s, not '%s/%s.json'" % (message, engine, stem)], (stem, engine))
        for stem, engine in (("game-feel", "godot"), ("lighting2", "godot-4"), ("2d", "unity")):
            self.assertEqual(catalog_schema.validate(dict(good_topic(), topic=stem, engine=engine), stem, engine), [])

    def test_misfits(self):
        tech = good_topic()["techniques"][0]
        self.assertEqual(catalog_schema.misfits(tech, {"has_scene_objects": True}), [])
        self.assertTrue(catalog_schema.misfits(tech, {"has_scene_objects": False}))
        self.assertTrue(catalog_schema.misfits(tech, {}))


def problems_of(mutate):
    topic = good_topic()
    mutate(topic)
    return catalog_schema.validate(topic, "lighting", "godot")


class CatalogRuleTests(unittest.TestCase):
    """One focused case per rule, each pinned to the message that rule emits."""

    def assertProblem(self, mutate, *parts):
        problems = problems_of(mutate)
        self.assertTrue(any(all(part in p for part in parts) for p in problems), (parts, problems))

    def test_glossary_must_be_a_non_empty_object(self):
        self.assertProblem(lambda t: t.update(glossary=["baked"]), "'glossary' must")
        self.assertProblem(lambda t: t.update(glossary={}), "'glossary' must")

    def test_glossary_keys_must_be_text(self):
        self.assertProblem(lambda t: t.update(glossary={"baked": "Saved ahead of time.", " ": "Nothing."}),
                           "'glossary' must")

    def test_summary_must_be_text(self):
        for bad in ("", "  ", 5, ["How it looks."], None):
            self.assertProblem(lambda t: t.update(summary=bad), "'summary' must be a non-empty string")

    def test_questions_must_not_be_empty(self):
        self.assertProblem(lambda t: t.update(questions=[]), "'questions' must be a non-empty list")

    def test_at_least_two_techniques(self):
        self.assertProblem(lambda t: t["techniques"].pop(), "'techniques' must list at least two")

    def test_at_least_two_choices(self):
        self.assertProblem(lambda t: t["questions"][0]["choices"].pop(),
                           "questions[0]", "'choices' must list at least two")

    def test_cost_level_must_be_known(self):
        for bad in ("huge", "", None, 2):
            self.assertProblem(lambda t: t["techniques"][0]["cost"].update(level=bad), "baked-gi", "'cost' must")
        self.assertProblem(lambda t: t["techniques"][0].pop("cost"), "baked-gi", "'cost' must")

    def test_default_checks_must_not_be_empty(self):
        self.assertProblem(lambda t: t["techniques"][0].update(default_checks=[]),
                           "baked-gi", "default_checks must be a non-empty list")
        self.assertProblem(lambda t: t["techniques"][0].pop("default_checks"),
                           "baked-gi", "default_checks must be a non-empty list")

    def test_a_technique_needs_a_test_whatever_it_costs(self):
        def only(check, level):
            def mutate(topic):
                topic["techniques"][0]["cost"]["level"] = level
                topic["techniques"][0]["default_checks"][0]["check"] = check
            return mutate
        for level in catalog_schema.COST_LEVELS:
            for check in ("human", "measure"):
                self.assertEqual(problems_of(only(check, level)), [
                    "technique 'baked-gi': 'default_checks' needs at least one outcome that a test can see "
                    "(sim-test or godot-test): only these become work for a builder"], (check, level))
            for check in ("sim-test", "godot-test"):
                self.assertEqual(problems_of(only(check, level)), [], (check, level))

    def test_requires_is_required(self):
        self.assertProblem(lambda t: t["techniques"][0].pop("requires"), "baked-gi", "'requires' must")

    def test_glossary_values_must_be_text(self):
        self.assertProblem(lambda t: t.update(glossary={"baked": ""}), "'glossary' must")
        self.assertProblem(lambda t: t.update(glossary={"baked": 5}), "'glossary' must")

    def test_plain_names_entries_must_be_text(self):
        self.assertProblem(lambda t: t.update(plain_names=["lighting", " "]), "'plain_names' must")
        self.assertProblem(lambda t: t.update(plain_names=["lighting", 3]), "'plain_names' must")
        self.assertProblem(lambda t: t.update(plain_names=[]), "'plain_names' must")

    def test_cost_note_is_required(self):
        self.assertProblem(lambda t: t["techniques"][0]["cost"].pop("note"), "baked-gi", "'cost' must")
        self.assertProblem(lambda t: t["techniques"][0]["cost"].update(note=" "), "baked-gi", "'cost' must")

    def test_fits_and_avoid_when_must_be_non_empty(self):
        for field in ("fits", "avoid_when"):
            self.assertProblem(lambda t: t["techniques"][0].update({field: []}), "baked-gi", "'%s' must" % field)
            self.assertProblem(lambda t: t["techniques"][0].update({field: [""]}), "baked-gi", "'%s' must" % field)
            self.assertProblem(lambda t: t["techniques"][0].pop(field), "baked-gi", "'%s' must" % field)

    def test_technique_text_fields_are_required(self):
        for field in ("id", "name", "engine_name", "where"):
            self.assertProblem(lambda t: t["techniques"][0].pop(field), "technique", "'%s' must be a non-empty string" % field)
            self.assertProblem(lambda t: t["techniques"][0].update({field: " "}),
                               "technique", "'%s' must be a non-empty string" % field)

    def test_question_text_fields_are_required(self):
        for field in ("id", "ask", "why"):
            self.assertProblem(lambda t: t["questions"][0].pop(field),
                               "questions[0]", "'%s' must be a non-empty string" % field)

    def test_check_outcome_and_evidence_are_required(self):
        for field in ("outcome", "evidence"):
            self.assertProblem(lambda t: t["techniques"][0]["default_checks"][0].pop(field),
                               "baked-gi", "default_checks[0]", "'%s' must be a non-empty string" % field)

    def test_check_kind_must_be_known(self):
        for bad in ("vibes", None, ["human"]):
            self.assertProblem(lambda t: t["techniques"][1]["default_checks"][0].update(check=bad),
                               "ambient", "default_checks[0]", "'check' must be one of")

    def test_choice_label_and_means_are_required(self):
        for field in ("label", "means"):
            self.assertProblem(lambda t: t["questions"][0]["choices"][0].pop(field), "questions[0]", "'choices' must")

    def test_duplicate_question_ids(self):
        self.assertProblem(lambda t: t["questions"].append(copy.deepcopy(t["questions"][0])),
                           "questions: duplicate id 'lights-change'")

    def test_duplicate_technique_ids(self):
        self.assertProblem(lambda t: t["techniques"][1].update(id="baked-gi"), "techniques: duplicate id 'baked-gi'")

    def test_requires_allowed_list_must_not_be_empty(self):
        self.assertProblem(lambda t: t["techniques"][0].update(requires={"renderer": []}),
                           "baked-gi", "'requires' must")

    def test_requires_keys_and_values(self):
        for requires in ({"": ["mobile"]}, {" ": ["mobile"]}, {"renderer": [["mobile"]]},
                         {"renderer": [{"name": "mobile"}]}, {"renderer": [None]}, ["mobile"],
                         {"renderer": "mobile"}, {"renderer": [""]}, {"renderer": ["mobile", " "]}):
            self.assertProblem(lambda t: t["techniques"][0].update(requires=requires), "baked-gi", "'requires' must")
        self.assertEqual(problems_of(lambda t: t["techniques"][0].update(
            requires={"renderer": ["mobile", "forward_plus"], "has_scene_objects": [True], "min_lights": [1, 2.5]})), [])

    def test_terms_must_be_a_list(self):
        self.assertProblem(lambda t: t["questions"][0].update(terms="baked"), "questions[0]", "'terms' must be a list")


class CatalogMalformedInputTests(unittest.TestCase):
    """Catalog files are hand-written, so nothing here may raise on a wrong shape."""

    def test_non_string_terms_are_reported_not_raised(self):
        for bad in (["baked"], {"baked": 1}, 5, None):
            problems = problems_of(lambda t: t["questions"][0].update(terms=[bad]))
            self.assertTrue(any("questions[0]" in p and "terms must be strings" in p for p in problems), problems)
            self.assertFalse(any("is not in the glossary" in p for p in problems), problems)
            problems = problems_of(lambda t: t["techniques"][0].update(terms=[bad]))
            self.assertTrue(any("baked-gi" in p and "terms must be strings" in p for p in problems), problems)

    def test_non_string_ids_do_not_break_the_duplicate_check(self):
        def mutate(topic):
            first, second = topic["techniques"]
            topic["techniques"] = [dict(first, id=["x"]), dict(first, id=["x"]), dict(first, id=1), dict(first, id=1),
                                   dict(second, id="ambient"), dict(second, id="ambient")]
        problems = problems_of(mutate)
        self.assertIn("techniques: duplicate id 'ambient'", problems)
        self.assertEqual(len([p for p in problems if "duplicate id" in p]), 1, problems)
        self.assertTrue(any("'id' must be a non-empty string" in p for p in problems), problems)

    def test_validate_survives_wrong_shapes_everywhere(self):
        for mutate in (
            lambda t: t.update(questions=[5, None, "q"]),
            lambda t: t.update(techniques=[5, None]),
            lambda t: t.update(techniques={"a": 1}),
            lambda t: t["techniques"][0].update(id={"a": 1}),
            lambda t: t["techniques"][0].update(cost={"level": ["medium"], "note": "x"}),
            lambda t: t["techniques"][0].update(default_checks=[{"outcome": "o", "evidence": "e", "check": ["human"]}]),
            lambda t: t["techniques"][0].update(default_checks="godot-test"),
            lambda t: t.update(glossary={"baked": ["x"]}),
            lambda t: t.update(topic=["lighting"], engine={"a": 1}),
        ):
            self.assertTrue(problems_of(mutate))

    def test_misfits_never_raises_and_never_fits_by_accident(self):
        tech = good_topic()["techniques"][0]
        self.assertTrue(catalog_schema.misfits(tech, None))
        self.assertTrue(catalog_schema.misfits(tech, ["has_scene_objects"]))
        self.assertTrue(catalog_schema.misfits({"requires": "mobile"}, {"renderer": "mobile"}))
        self.assertTrue(catalog_schema.misfits({"requires": ["mobile"]}, {"renderer": "mobile"}))
        self.assertTrue(catalog_schema.misfits(None, {"renderer": "mobile"}))
        self.assertTrue(catalog_schema.misfits({"requires": {"renderer": None}}, {}))
        self.assertTrue(catalog_schema.misfits({"requires": {"renderer": 5}}, {"renderer": 5}))
        # a technique with no requirements fits anything, including unknown facts
        self.assertEqual(catalog_schema.misfits({"requires": {}}, {}), [])
        self.assertEqual(catalog_schema.misfits({}, {}), [])
        self.assertEqual(catalog_schema.misfits({"requires": {}}, None), [])

    def test_misfits_does_not_substring_match_a_string(self):
        tech = {"requires": {"p": "gl_compatibility"}}
        for value in ("g", "_", "comp", "gl_compatibility"):  # one character, a substring, the whole string
            self.assertEqual(catalog_schema.misfits(tech, {"p": value}),
                             ["the allowed values for p are not a list, so they cannot be checked"], value)

    def test_misfits_with_a_falsy_requires_that_is_not_an_object(self):
        for requires in ([], "", 0, False):
            self.assertEqual(catalog_schema.misfits({"requires": requires}, {"p": "mobile"}),
                             ["the technique's 'requires' is not an object, so its needs cannot be read"], requires)
        for facts in ({}, {"p": "mobile"}, None, [], "facts"):
            self.assertEqual(catalog_schema.misfits({"requires": {}}, facts), [])

    def test_misfits_says_what_is_needed(self):
        tech = {"requires": {"renderer": ["mobile", "forward_plus"], "has_scene_objects": [True]}}
        self.assertEqual(catalog_schema.misfits(tech, {"renderer": "gl_compatibility"}),
                         ['needs has_scene_objects to be one of [true], but it is null',
                          'needs renderer to be one of ["mobile", "forward_plus"], but it is "gl_compatibility"'])

    def test_misfits_compares_by_type(self):
        self.assertTrue(catalog_schema.misfits({"requires": {"has_scene_objects": [True]}}, {"has_scene_objects": 1}))
        self.assertTrue(catalog_schema.misfits({"requires": {"has_scene_objects": [False]}}, {"has_scene_objects": 0}))
        self.assertTrue(catalog_schema.misfits({"requires": {"count": [1]}}, {"count": True}))
        self.assertTrue(catalog_schema.misfits({"requires": {"count": [0]}}, {"count": False}))
        self.assertEqual(catalog_schema.misfits({"requires": {"count": [0, 1]}}, {"count": 1}), [])
        self.assertEqual(catalog_schema.misfits({"requires": {"renderer": ["mobile", "forward_plus"]}},
                                                {"renderer": "forward_plus"}), [])
        self.assertEqual(catalog_schema.misfits({"requires": {"has_scene_objects": [False]}},
                                                {"has_scene_objects": False}), [])

    def test_has_test_is_false_for_a_non_list(self):
        for bad in (5, True, None, "sim-test", {"check": "sim-test"}):
            self.assertFalse(catalog_schema.has_test(bad), bad)
        self.assertTrue(catalog_schema.has_test([{"check": "human"}, {"check": "sim-test"}]))
        self.assertTrue(catalog_schema.has_test([{"check": "godot-test"}]))
        self.assertFalse(catalog_schema.has_test([{"check": "human"}, "sim-test", {"check": ["godot-test"]}]))
        self.assertFalse(catalog_schema.has_test([{"check": "vibes"}, {"check": "measure"}]))
        self.assertFalse(catalog_schema.has_test([]))


class CatalogFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "catalog"
        (self.root / "godot").mkdir(parents=True)
        (self.root / "godot" / "lighting.json").write_text(json.dumps(good_topic()), encoding="utf-8", newline="\n")

    def test_load_topic_reads_a_topic(self):
        self.assertEqual(catalog_schema.load_topic("godot", "lighting", self.root), good_topic())
        self.assertIsNone(catalog_schema.load_topic("godot", "camera", self.root))

    def test_load_topic_refuses_names_that_are_not_slugs(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "secret.json").write_text('{"secret": true}', encoding="utf-8")
        (self.root / "secret.json").write_text('{"secret": true}', encoding="utf-8")
        for engine, topic in (("../outside", "secret"), ("..", "outside/secret"), ("godot", "../../outside/secret"),
                              ("godot", "../secret"), (".", "secret"), ("godot/..", "secret"),
                              (str(outside), "secret"), ("godot", str(outside / "secret")),
                              ("Godot", "lighting"), ("godot", "Lighting"), ("godot", "lighting.json"),
                              ("godot", ""), ("", "lighting"), (None, "lighting"), ("godot", None), ("godot", 5),
                              ("godot", ["lighting"])):
            self.assertIsNone(catalog_schema.load_topic(engine, topic, self.root), (engine, topic))

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def test_load_topic_slug_characters(self):
        for stem in ("game-feel", "game_feel", "game-", "2d"):
            self.write("godot/%s.json" % stem, json.dumps(dict(good_topic(), topic=stem)))
        self.assertEqual(catalog_schema.load_topic("godot", "game-feel", self.root)["topic"], "game-feel")
        self.assertEqual(catalog_schema.load_topic("godot", "2d", self.root)["topic"], "2d")
        self.assertIsNone(catalog_schema.load_topic("godot", "game_feel", self.root))
        self.assertIsNone(catalog_schema.load_topic("godot", "game-", self.root))
        self.write("godot_4/lighting.json", json.dumps(dict(good_topic(), engine="godot_4")))
        self.assertIsNone(catalog_schema.load_topic("godot_4", "lighting", self.root))

    def test_load_topic_returns_none_for_a_file_that_is_not_a_json_object(self):
        self.write("godot/broken.json", "{not json")
        self.assertIsNone(catalog_schema.load_topic("godot", "broken", self.root))
        for text in ("[1]", '"lighting"', "5", "null"):
            self.write("godot/other.json", text)
            self.assertIsNone(catalog_schema.load_topic("godot", "other", self.root), text)

    def test_deeply_nested_file_is_reported_not_raised(self):
        self.write("godot/deep.json", "[" * 200000)
        self.assertIsNone(catalog_schema.load_topic("godot", "deep", self.root))
        count, problems = catalog_schema.validate_all(self.root)
        self.assertEqual(count, 2)
        self.assertTrue(any(p.startswith("godot/deep.json: not valid JSON") for p in problems), problems)

    def test_validate_all_checks_content_against_file_and_folder(self):
        self.write("godot/camera.json", json.dumps(good_topic()))
        self.write("unity/lighting.json", json.dumps(good_topic()))
        self.assertEqual(catalog_schema.validate_all(self.root),
                         (3, ["godot/camera.json: 'topic' must equal the file name 'camera'",
                              "unity/lighting.json: 'engine' must equal the folder name 'unity'"]))

    def test_validate_all_reports_a_file_name_that_is_not_a_slug(self):
        self.write("godot/My_Topic.json", json.dumps(dict(good_topic(), topic="My_Topic")))
        count, problems = catalog_schema.validate_all(self.root)
        self.assertEqual(count, 2)
        self.assertEqual(problems, ["godot/My_Topic.json: file and folder names must be lowercase letters, "
                                    "digits and dashes, not 'godot/My_Topic.json'"])

    def test_validate_all_counts_and_validates(self):
        self.assertEqual(catalog_schema.validate_all(self.root), (1, []))
        (self.root / "godot" / "camera.json").write_text("{not json", encoding="utf-8")
        count, problems = catalog_schema.validate_all(self.root)
        self.assertEqual(count, 2)
        self.assertTrue(any(p.startswith("godot/camera.json: not valid JSON") for p in problems), problems)

    def test_validate_all_reports_a_file_it_cannot_read(self):
        (self.root / "godot" / "broken.json").mkdir()  # reading a folder raises OSError
        count, problems = catalog_schema.validate_all(self.root)
        self.assertEqual(count, 2)
        self.assertTrue(any(p.startswith("godot/broken.json: cannot read") for p in problems), problems)


FACTS = {"engine": "godot", "editor_version": "4.8.0", "renderer": "forward_plus", "has_scene_objects": False}
DRAFT = {"id": "R-0002", "status": "draft", "ask": "nicer camera"}


def good_request(**over):
    req = {
        "id": "R-0001", "status": "approved", "ask": "better lighting",
        "goal": "The play area is easy to read and has some depth.",
        "topic": "lighting",
        "engine": {"name": "godot", "editor_version": "4.8.0"},
        "facts": dict(FACTS),
        "answers": [{"question": "During play, do any lights move?", "answer": "No"}],
        "choice": {"technique": "realtime-lights", "engine_name": "OmniLight3D with ShadowEnabled",
                   "reason": "The level is created by code, so there is nothing to bake.", "cost": "medium"},
        "ruled_out": [{"technique": "baked-gi", "reason": "Nothing is in the scene file to bake."}],
        "done_when": [
            {"outcome": "The play area has visible depth.", "check": "human", "evidence": "Playtest note with screenshots."},
            {"outcome": "At most two realtime lights exist.", "check": "godot-test", "evidence": "LightBudgetTests.AtMostTwoRealtimeLights"},
        ],
        "tickets": [],
    }
    req.update(over)
    return req


def with_yes(req):
    """The record as `request.py approve` leaves it: an approved one also says what the person said yes to."""
    if req.get("status") != "approved" or "approved_content" in req:
        return req
    return dict(req, approved_content=request_schema.content_digest(req))


def deeply_nested(depth=100000):
    value = []
    for _ in range(depth):
        value = [value]
    return value


class RequestSchemaTests(unittest.TestCase):
    def test_good_request_is_valid(self):
        self.assertEqual(request_schema.validate(good_request()), [])

    def test_draft_needs_only_identity(self):
        draft = {"id": "R-0002", "status": "draft", "ask": "nicer camera"}
        self.assertEqual(request_schema.validate(draft), [])
        self.assertTrue(request_schema.validate(dict(draft, ask=" ")))
        self.assertTrue(request_schema.validate(dict(draft, id="R-2")))
        self.assertTrue(request_schema.validate(dict(draft, status="done")))

    def test_approved_needs_every_part(self):
        for field in ("goal", "topic", "engine", "facts", "answers", "choice", "ruled_out", "done_when", "tickets"):
            req = good_request()
            del req[field]
            self.assertTrue(any(field in p for p in request_schema.validate(req)), field)

    def test_a_yes_needs_an_outcome_that_a_test_can_see(self):
        req = good_request()
        self.assertEqual(request_schema.validate(req, approving=True), [])
        req["done_when"] = [req["done_when"][0]]
        self.assertTrue(any(p.startswith("'done_when'") for p in request_schema.validate(req, approving=True)))
        self.assertEqual(request_schema.validate(req), [])  # this one has its yes already

    def test_bad_values(self):
        for over in ({"choice": {"technique": "x"}}, {"done_when": []}, {"answers": [{"question": "q"}]},
                     {"tickets": ["T-1"]}, {"supersedes": "R-0001"}, {"supersedes": "nope"},
                     {"engine": {"name": "godot"}}, {"ruled_out": [{"technique": "x"}]}):
            self.assertTrue(request_schema.validate(good_request(**over)), over)
        self.assertTrue(request_schema.validate([]))

    def test_catalog_problems(self):
        self.assertEqual(request_schema.catalog_problems(good_request()), [])
        self.assertEqual(request_schema.catalog_problems(good_request(topic="uncatalogued")), [])
        self.assertTrue(request_schema.catalog_problems(good_request(topic="weather")))
        wrong = good_request()
        wrong["choice"]["technique"] = "raytracing"
        self.assertTrue(request_schema.catalog_problems(wrong))
        misfit = good_request()
        misfit["choice"]["technique"] = "baked-gi"
        self.assertTrue(any("has_scene_objects" in p for p in request_schema.catalog_problems(misfit)))


class RequestRuleTests(unittest.TestCase):
    """One focused case per request rule, each pinned to the message that rule emits."""

    def assertProblem(self, req, *parts):
        problems = request_schema.validate(req)
        self.assertTrue(any(all(part in p for part in parts) for p in problems), (parts, problems))

    def assertNoProblem(self, req, part):
        problems = request_schema.validate(req, approving=True)
        self.assertFalse(any(part in p for p in problems), (part, problems))

    def test_request_must_be_an_object(self):
        for bad in ([], [good_request()], "R-0001", 5, None, True):
            self.assertEqual(request_schema.validate(bad), ["request must be a JSON object"])

    def test_id_must_look_like_r_0001(self):
        for bad in ("R-2", "R-00001", "r-0001", "R-0001\n", " R-0001", "R-0001.json", "../R-0001", "T-0001",
                    "R-000\u0661", "", 1, None, True, ["R-0001"], {"a": 1}):
            self.assertEqual(request_schema.validate(dict(DRAFT, id=bad)), ["'id' must look like R-0001"], bad)
        self.assertEqual(request_schema.validate({"status": "draft", "ask": "nicer camera"}),
                         ["'id' must look like R-0001"])

    def test_status_must_be_known(self):
        message = "'status' must be one of: draft, approved, rejected, superseded"
        for bad in ("done", "Approved", "", None, 1, ["approved"], {"a": 1}):
            self.assertEqual(request_schema.validate(dict(DRAFT, status=bad)), [message], bad)
        self.assertEqual(request_schema.validate({"id": "R-0002", "ask": "nicer camera"}), [message])
        for status in ("draft", "rejected", "superseded"):
            self.assertEqual(request_schema.validate(dict(DRAFT, status=status)), [])

    def test_ask_must_hold_words(self):
        for bad in ("", " ", "\n", 5, None, ["better lighting"], {"a": 1}):
            self.assertEqual(request_schema.validate(dict(DRAFT, ask=bad)),
                             ["'ask' must hold the person's original words"], bad)
        self.assertEqual(request_schema.validate({"id": "R-0002", "status": "draft"}),
                         ["'ask' must hold the person's original words"])

    def test_supersedes_must_be_another_request_id(self):
        message = "'supersedes' must be the id of a different request"
        for bad in ("nope", "R-0002", "R-1", "R-0001\n", "../R-0001", "", 5, True, ["R-0001"], {"a": 1}):
            self.assertEqual(request_schema.validate(dict(DRAFT, supersedes=bad)), [message], bad)
        self.assertProblem(good_request(supersedes="R-0001"), message)
        self.assertEqual(request_schema.validate(dict(DRAFT, supersedes="R-0001")), [])
        self.assertEqual(request_schema.validate(dict(DRAFT, supersedes=None)), [])
        self.assertEqual(request_schema.validate(good_request(supersedes="R-0007")), [])

    def test_tickets_are_checked_whenever_present(self):
        message = "'tickets' must be a list of ticket ids like T-0001"
        for bad in (5, None, "T-0001", {"T-0001": 1}, ["T-1"], ["T-00001"], ["t-0001"], ["T-0001\n"], ["../T-0001"],
                    ["R-0001"], [5], [None], [["T-0001"]], ["T-0001", {"a": 1}]):
            self.assertEqual(request_schema.validate(dict(DRAFT, tickets=bad)), [message], bad)
            self.assertProblem(good_request(tickets=bad), message)
            self.assertProblem(good_request(status="superseded", tickets=bad), message)
        self.assertEqual(request_schema.validate(dict(DRAFT, tickets=["T-0001", "T-0002"])), [])
        self.assertEqual(request_schema.validate(dict(DRAFT, tickets=[])), [])
        missing = good_request()
        del missing["tickets"]
        self.assertEqual(request_schema.validate(missing), [message])

    def test_only_an_approved_request_must_be_complete(self):
        for status in ("draft", "rejected", "superseded"):
            junk = good_request(status=status, goal=5, topic=[], engine="godot", facts=[], answers=5, choice=[],
                                ruled_out="x", done_when="x")
            self.assertEqual(request_schema.validate(junk), [], status)
            self.assertEqual(request_schema.validate(dict(DRAFT, status=status)), [], status)
        self.assertEqual(len(request_schema.validate(dict(DRAFT, status="approved"))), 9)

    def test_goal_and_topic_must_be_text(self):
        for field in ("goal", "topic"):
            for bad in ("", " ", 5, None, ["lighting"], {"a": 1}):
                self.assertEqual(request_schema.validate(good_request(**{field: bad})),
                                 ["'%s' must be a non-empty string" % field], (field, bad))

    def test_engine_needs_a_name_and_an_editor_version(self):
        for bad in ({"name": "godot"}, {"editor_version": "4.8.0"}, {}, "godot", ["godot", "4.8.0"], None, 5,
                    {"name": 5, "editor_version": "4.8.0"}, {"name": "godot", "editor_version": " "},
                    {"name": " ", "editor_version": "4.8.0"}, {"name": ["godot"], "editor_version": {"a": 1}}):
            self.assertEqual(request_schema.validate(good_request(engine=bad)),
                             ["'engine' must be {name, editor_version}"], bad)

    def test_facts_must_be_a_non_empty_object(self):
        for bad in ({}, [], ["renderer"], "gl_compatibility", 5, None, True):
            self.assertEqual(request_schema.validate(good_request(facts=bad)),
                             ["'facts' must hold the project facts the choice depended on"], bad)

    def test_answers_must_list_questions_with_answers(self):
        for bad in ([], [{"question": "q"}], [{"answer": "a"}], [{"question": " ", "answer": "a"}],
                    [{"question": "q", "answer": ""}], [{"question": ["q"], "answer": "a"}],
                    [{"question": "q", "answer": 5}], ["q"], [None], [["q", "a"]], "q", 5, None,
                    {"question": "q", "answer": "a"},
                    [{"question": "q", "answer": "a"}, {"question": "q"}]):
            self.assertEqual(request_schema.validate(good_request(answers=bad)),
                             ["'answers' must list at least one {question, answer}"], bad)

    def test_choice_needs_every_part(self):
        message = "'choice' must be {technique, engine_name, reason, cost: none|low|medium|high}"
        good = good_request()["choice"]
        for field in ("technique", "engine_name", "reason"):
            for bad in ("", " ", 5, None, ["x"], {"a": 1}):
                self.assertEqual(request_schema.validate(good_request(choice=dict(good, **{field: bad}))),
                                 [message], (field, bad))
            without = dict(good)
            del without[field]
            self.assertEqual(request_schema.validate(good_request(choice=without)), [message], field)
        for bad in ("huge", "", "Medium", None, 2, True, ["medium"], {"level": "medium"}):
            self.assertEqual(request_schema.validate(good_request(choice=dict(good, cost=bad))), [message], bad)
        for bad in ([], [good], "realtime-lights", 5, None, {}):
            self.assertEqual(request_schema.validate(good_request(choice=bad)), [message], bad)
        for cost in ("low", "medium", "high"):
            self.assertEqual(request_schema.validate(good_request(choice=dict(good, cost=cost))), [])

    def test_a_bad_choice_is_reported_once_and_a_missing_test_beside_it(self):
        req = good_request()
        for cost in ("huge", ["medium"], 2):
            req["choice"]["cost"] = cost
            self.assertEqual(len(request_schema.validate(req, approving=True)), 1, cost)
            self.assertProblem(req, "'choice' must be")
            human_only = dict(req, done_when=req["done_when"][:1])
            self.assertEqual([p.split()[0] for p in request_schema.validate(human_only, approving=True)], ["'choice'", "'done_when'"], cost)

    def test_ruled_out_entries_need_a_technique_and_a_reason(self):
        for bad in ([{"technique": "x"}], [{"reason": "r"}], [{"technique": " ", "reason": "r"}],
                    [{"technique": "x", "reason": 5}], [{"technique": ["x"], "reason": "r"}], ["baked-gi"], [None],
                    "baked-gi", {"technique": "x", "reason": "r"}, 5, None):
            self.assertEqual(request_schema.validate(good_request(ruled_out=bad)),
                             ["'ruled_out' must be a list of {technique, reason}"], bad)
        self.assertEqual(request_schema.validate(good_request(ruled_out=[])), [])

    def test_done_when_must_be_a_non_empty_list(self):
        for bad in ([], "human", 5, None, {"outcome": "o", "check": "human", "evidence": "e"}):
            self.assertEqual(request_schema.validate(good_request(done_when=bad)),
                             ["'done_when' must be a non-empty list"], bad)

    def test_done_when_entries_follow_the_shared_check_rules(self):
        good = good_request()["done_when"]
        for bad in (5, None, "human", ["o", "human", "e"]):
            self.assertEqual(request_schema.validate(good_request(done_when=[good[1], bad])),
                             ["done_when[1] must be an object"], bad)
        for field in ("outcome", "evidence"):
            for bad in ("", " ", 5, None, ["x"]):
                self.assertEqual(request_schema.validate(good_request(done_when=[dict(good[1], **{field: bad})])),
                                 ["done_when[0]: '%s' must be a non-empty string" % field], (field, bad))
        for bad in ("vibes", "", None, 5, ["human"], {"a": 1}):
            self.assertEqual(request_schema.validate(good_request(done_when=[good[1], dict(good[0], check=bad)])),
                             ["done_when[1]: 'check' must be one of: sim-test, godot-test, measure, human"], bad)
        for check in ("sim-test", "godot-test", "measure"):
            self.assertEqual(request_schema.validate(good_request(done_when=[dict(good[0], check=check)])), [])

    def test_a_yes_needs_a_test_whatever_the_choice_costs(self):
        message = ("'done_when' needs at least one outcome that a test can see (sim-test or godot-test): "
                   "only these become work for a builder")
        human = good_request()["done_when"][0]
        measured = dict(human, outcome="It stays fast.", check="measure")
        for cost in catalog_schema.COST_LEVELS:
            choice = dict(good_request()["choice"], cost=cost)
            for done in ([human], [measured], [human, measured], [human, dict(human, outcome="It reads well.")]):
                req = good_request(choice=choice, done_when=done)
                self.assertEqual(request_schema.validate(req, approving=True), [message], (cost, done))
                self.assertEqual(request_schema.validate(req), [], "what was approved before this was asked keeps its yes")
            for check in ("sim-test", "godot-test"):
                req = good_request(choice=choice, done_when=[human, measured, dict(human, outcome="It is there.", check=check)])
                self.assertEqual(request_schema.validate(req, approving=True), [], (cost, check))

    def test_a_broken_done_when_is_not_also_reported_as_a_missing_test(self):
        human = good_request()["done_when"][0]
        for bad in ([], "human", [human, 5], [dict(human, evidence="")], [dict(human, check="vibes")]):
            self.assertNoProblem(good_request(done_when=bad), "needs at least one outcome")
            self.assertTrue(request_schema.validate(good_request(done_when=bad), approving=True), bad)

    def test_an_outcome_or_evidence_may_not_hold_comment_syntax(self):
        good = good_request()["done_when"]
        for field in ("outcome", "evidence"):
            for bad in ("fps <!-- above 60", "no tearing --> ever", "<!-- hidden -->", "a <!-- b --> c", "<!---->"):
                self.assertEqual(
                    request_schema.validate(good_request(done_when=[good[0], dict(good[1], **{field: bad})])),
                    ["done_when[1]: '%s' must not contain '<!--' or '-->'; say it without those characters" % field],
                    (field, bad))
        for fine in ("a < b", "a -> b", "x -- y", "!-- not a comment", "a <! b"):
            self.assertEqual(request_schema.validate(good_request(done_when=[good[0], dict(good[1], outcome=fine)])),
                             [], fine)

    def test_an_outcome_must_be_a_single_line(self):
        good = good_request()["done_when"]
        for bad in ("two\nlines", "two\r\nlines", "two\rlines", "two\u2028lines", "two\x0blines", "a\n\nb"):
            self.assertEqual(request_schema.validate(good_request(done_when=[dict(good[1], outcome=bad), good[0]])),
                             ["done_when[0]: 'outcome' must be a single line"], repr(bad))
        for fine in ("  spaces round it  ", "a\ttab", "ends with a break\n"):
            self.assertEqual(request_schema.validate(good_request(done_when=[dict(good[1], outcome=fine)])), [],
                             repr(fine))
        # evidence is written as one line whatever it holds, so it is not held to this rule
        self.assertEqual(request_schema.validate(good_request(done_when=[dict(good[1], evidence="a\nb")])), [])

    def test_what_goes_into_a_ticket_holds_no_character_that_nobody_can_see(self):
        good, said = good_request()["done_when"], "must be plain text: it holds a character that cannot be shown"
        for mark in ("\0", "\x1b[31m", "\x07", "\x7f", "\x9b"):
            bad = "The ball%s casts a shadow." % mark
            for field in ("outcome", "evidence"):
                for done in ([dict(good[0], **{field: bad}), good[1]], [dict(good[0], **{field: bad}), dict(good[1], outcome=bad)]):
                    self.assertIn("done_when[0]: '%s' %s" % (field, said), request_schema.validate(good_request(done_when=done)))
            self.assertEqual(request_schema.validate(good_request(ask=bad)), ["'ask' " + said])
            for pair in ({"technique": bad, "reason": "r"}, {"technique": "baked-gi", "reason": bad}):
                self.assertEqual(request_schema.validate(good_request(ruled_out=[pair])), ["'ruled_out' " + said])
        for fine in ("m\u00f6re l\u00efght", "\u5149 \U0001f4a1", "a\ttab", "\U0001f469\u200d\U0001f680"):
            self.assertEqual(request_schema.validate(good_request(ask=fine, done_when=[dict(good[1], outcome=fine)])), [], fine)
        self.assertEqual(request_schema.validate(dict(DRAFT, ask="a\0b")), [])  # a draft may still hold anything

    def test_two_outcomes_that_read_the_same_are_refused(self):
        good = good_request()["done_when"]
        message = "done_when[%d]: 'outcome' cannot be told apart from done_when[%d]'s in a ticket; word one of " \
                  "them differently"
        same = dict(good[0], check="sim-test", evidence="Other.")
        self.assertEqual(request_schema.validate(good_request(done_when=[good[0], good[1], same])), [message % (2, 0)])
        spaced = dict(good[1], outcome="  At most  two realtime\tlights exist. ")
        self.assertEqual(request_schema.validate(good_request(done_when=[good[1], spaced])), [message % (1, 0)])
        # a line the tool writes for one outcome must not be a line that carries another
        short = {"outcome": "It works", "check": "human", "evidence": "e"}
        for other, clash in (("It works (human: on my machine)", True), ("It works (human: ", True),
                             ("It works (measure: 3 ms)", False), ("It works well", False), ("It work", False)):
            long = {"outcome": other, "check": "sim-test", "evidence": "e"}
            for order, at in (([short, long], (1, 0)), ([long, short], (1, 0))):
                self.assertEqual(request_schema.validate(good_request(done_when=order)),
                                 [message % at] if clash else [], (other, order))
        three = [good[1], dict(good[1]), dict(good[1])]
        self.assertEqual(request_schema.validate(good_request(done_when=three)), [message % (1, 0), message % (2, 0)])

    def test_outcome_rules_wait_until_the_entries_have_the_right_shape(self):
        good = good_request()["done_when"]
        self.assertEqual(request_schema.validate(good_request(done_when=[good[1], dict(good[1], check="nope")])),
                         ["done_when[1]: 'check' must be one of: sim-test, godot-test, measure, human"])
        # and a draft may still hold anything
        self.assertEqual(request_schema.validate(dict(DRAFT, done_when=[{"outcome": "<!-- x -->"}] * 2)), [])

    def test_extra_fields_are_allowed(self):
        self.assertEqual(request_schema.validate(good_request(notes="Asked on a call.", plan={"steps": []})), [])

    def test_validate_survives_wrong_shapes_everywhere(self):
        deep = deeply_nested()
        for bad in (deep, None, 5, "x", [], {}, [[]], [{}], {"a": []}, True, 1.5, [None], {"id": {"id": []}}):
            for field in ("id", "status", "ask", "supersedes", "goal", "topic", "engine", "facts", "answers", "choice",
                          "ruled_out", "done_when", "tickets"):
                self.assertProblemList(request_schema.validate(good_request(**{field: bad})))
            for outer, inner in (("engine", "name"), ("engine", "editor_version"), ("choice", "technique"),
                                 ("choice", "cost"), ("choice", "reason")):
                req = good_request()
                req[outer][inner] = bad
                self.assertProblemList(request_schema.validate(req))
            for field, inner in (("answers", "question"), ("ruled_out", "technique"), ("done_when", "check"),
                                 ("done_when", "outcome")):
                req = good_request()
                req[field][0][inner] = bad
                self.assertProblemList(request_schema.validate(req))
            self.assertTrue(request_schema.validate(good_request(tickets=[bad])))

    def assertProblemList(self, problems):
        self.assertIsInstance(problems, list)
        self.assertTrue(all(isinstance(p, str) for p in problems))


class RequestCatalogTests(unittest.TestCase):
    """A request against the catalog, using a small catalog made for the test."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "catalog"
        self.put_topic(good_topic())

    def put_topic(self, topic, rel="godot/lighting.json"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(topic if isinstance(topic, str) else json.dumps(topic), encoding="utf-8", newline="\n")

    def request(self, technique="ambient", cost="none", **over):
        req = good_request(**over)
        req["choice"] = dict(req["choice"], technique=technique, cost=cost)
        if "ruled_out" not in over:  # the chosen technique is never also ruled out
            req["ruled_out"] = [r for r in req["ruled_out"] if r["technique"] != technique]
        return req

    def problems(self, req):
        return request_schema.catalog_problems(req, self.root)

    def test_ruled_out_names_catalog_techniques_and_never_the_chosen_one(self):
        self.assertEqual(self.problems(self.request(ruled_out=[{"technique": "baked-gi", "reason": "r"}])), [])
        self.assertEqual(self.problems(self.request(ruled_out=[])), [])
        self.assertEqual(self.problems(self.request(ruled_out=[{"technique": "ambient", "reason": "r"}])),
                         ["'ruled_out' names 'ambient', which is the chosen technique"])
        self.assertEqual(self.problems(self.request(ruled_out=[{"technique": "no-such-thing", "reason": "r"},
                                                               {"technique": "Baked-GI", "reason": "r"}])),
                         ["'ruled_out' names 'no-such-thing', which is not in catalog topic 'lighting'",
                          "'ruled_out' names 'Baked-GI', which is not in catalog topic 'lighting'"])
        free = self.request(ruled_out=[{"technique": "anything", "reason": "r"}], topic="uncatalogued")
        self.assertEqual(self.problems(free), [])

    def test_a_listed_technique_that_fits_has_no_problems(self):
        self.assertEqual(self.problems(self.request()), [])
        self.assertEqual(self.problems(self.request("baked-gi", "medium", facts={"has_scene_objects": True})), [])

    def test_the_catalog_root_is_the_one_given(self):
        # realtime-lights is in the real catalog, not in the test catalog
        self.assertEqual(request_schema.catalog_problems(good_request()), [])
        self.assertEqual(self.problems(good_request()),
                         ["technique 'realtime-lights' is not in catalog topic 'lighting'"])

    def test_request_must_be_an_object(self):
        for bad in ([], [good_request()], "R-0001", 5, None):
            self.assertEqual(self.problems(bad), ["request must be a JSON object"])

    def test_uncatalogued_topic_is_not_checked(self):
        self.assertEqual(self.problems(self.request("something-new", "high", topic="uncatalogued")), [])

    def test_topic_and_engine_name_must_be_text(self):
        message = "'topic' and 'engine.name' must be text before the catalog can be checked"
        for bad in (5, None, True, ["lighting"], {"a": 1}, deeply_nested()):
            self.assertEqual(self.problems(self.request(topic=bad)), [message])
            self.assertEqual(self.problems(self.request(engine={"name": bad, "editor_version": "4.8.0"})),
                             [message])
        for bad in ("godot", ["godot"], None, 5, {}):
            self.assertEqual(self.problems(self.request(engine=bad)), [message], bad)
        missing = self.request()
        del missing["topic"]
        self.assertEqual(self.problems(missing), [message])

    def test_topic_must_be_in_the_catalog(self):
        self.assertEqual(self.problems(self.request(topic="weather")),
                         ["topic 'weather' is not in the godot catalog (use 'uncatalogued' when that is intended)"])
        self.assertEqual(self.problems(self.request(engine={"name": "unity", "editor_version": "6000.3"})),
                         ["topic 'lighting' is not in the unity catalog (use 'uncatalogued' when that is intended)"])
        for topic in ("", " ", "Lighting", "lighting.json", "Uncatalogued"):
            self.assertTrue(any("is not in the godot catalog" in p for p in self.problems(self.request(topic=topic))),
                            topic)

    def test_a_topic_file_that_cannot_be_used_is_not_called_missing(self):
        for text in ("{not json", "[1]", "5", "null", "[" * 200000):
            self.put_topic(text)
            self.assertEqual(self.problems(self.request()),
                             ["catalog/godot/lighting.json cannot be read, and has to be mended before anything can be "
                              "chosen from it"])

    def test_names_cannot_point_outside_the_catalog(self):
        self.put_topic(good_topic(), "../outside/lighting.json")
        self.put_topic(good_topic(), "lighting.json")
        outside = str(self.tmp / "outside")
        for engine, topic in (("../outside", "lighting"), ("godot", "../../outside/lighting"), ("godot", "../lighting"),
                              (".", "lighting"), ("godot/..", "lighting"), (outside, "lighting"),
                              ("godot", str(self.tmp / "outside" / "lighting"))):
            problems = self.problems(self.request(topic=topic, engine={"name": engine, "editor_version": "4.8.0"}))
            self.assertEqual(len(problems), 1, (engine, topic))
            self.assertIn("is not in the", problems[0])

    def test_choice_technique_must_be_text(self):
        message = "'choice.technique' must be text before the catalog can be checked"
        for bad in (5, None, True, ["ambient"], {"a": 1}, deeply_nested()):
            self.assertEqual(self.problems(self.request(technique=bad)), [message])
        for bad in ([], "ambient", None, 5):
            self.assertEqual(self.problems(dict(self.request(), choice=bad)), [message], bad)

    def test_technique_must_be_in_the_topic(self):
        self.assertEqual(self.problems(self.request("raytracing")),
                         ["technique 'raytracing' is not in catalog topic 'lighting'"])
        self.assertEqual(self.problems(self.request("")), ["technique '' is not in catalog topic 'lighting'"])

    def test_a_catalog_topic_with_a_wrong_shape_is_reported_not_raised(self):
        for techniques in (5, None, "ambient", {"ambient": {}}, [5, None, "ambient", ["ambient"]], [{"id": ["ambient"]}]):
            self.put_topic(dict(good_topic(), techniques=techniques))
            self.assertEqual(self.problems(self.request()), ["technique 'ambient' is not in catalog topic 'lighting'"])
        topic = good_topic()
        del topic["techniques"]
        self.put_topic(topic)
        self.assertEqual(self.problems(self.request()), ["technique 'ambient' is not in catalog topic 'lighting'"])

    def test_cost_must_be_the_cost_the_catalog_gives(self):
        self.assertEqual(self.problems(self.request("baked-gi", "none", facts={"has_scene_objects": True})),
                         ["'choice.cost' must be 'medium', the cost the catalog gives technique 'baked-gi'"])
        self.assertEqual(self.problems(self.request("ambient", "low")),
                         ["'choice.cost' must be 'none', the cost the catalog gives technique 'ambient'"])
        for bad in (None, 5, ["none"], {"level": "none"}, True):
            self.assertEqual(self.problems(self.request("ambient", bad)),
                             ["'choice.cost' must be 'none', the cost the catalog gives technique 'ambient'"], bad)

    def test_a_catalog_technique_without_a_readable_cost_is_reported(self):
        for cost in (None, "none", 5, [], {}, {"level": "huge"}, {"level": ["none"]}, {"level": None}):
            topic = good_topic()
            topic["techniques"][1]["cost"] = cost
            self.put_topic(topic)
            self.assertEqual(self.problems(self.request()),
                             ["catalog technique 'ambient' has no readable cost level"], cost)
        topic = good_topic()
        del topic["techniques"][1]["cost"]
        self.put_topic(topic)
        self.assertEqual(self.problems(self.request()), ["catalog technique 'ambient' has no readable cost level"])

    def test_technique_must_fit_the_project_facts(self):
        self.assertEqual(self.problems(self.request("baked-gi", "medium")),
                         ["technique 'baked-gi' does not fit this project: "
                          "needs has_scene_objects to be one of [true], but it is false"])
        self.assertEqual(self.problems(self.request("baked-gi", "medium", facts={"has_scene_objects": 1})),
                         ["technique 'baked-gi' does not fit this project: "
                          "needs has_scene_objects to be one of [true], but it is 1"])
        both = self.request("baked-gi", "low")
        self.assertEqual(len(self.problems(both)), 2)

    def test_facts_that_are_not_an_object_never_fit_by_accident(self):
        for bad in (None, [], ["has_scene_objects"], "has_scene_objects", 5, True):
            self.assertEqual(self.problems(self.request("baked-gi", "medium", facts=bad)),
                             ["technique 'baked-gi' does not fit this project: the project facts are missing, "
                              "so the technique's needs cannot be checked"], bad)
        missing = self.request("baked-gi", "medium")
        del missing["facts"]
        self.assertTrue(any("does not fit this project" in p for p in self.problems(missing)))

    def test_facts_that_are_not_plain_json_are_reported_not_raised(self):
        circular = []
        circular.append(circular)
        for bad in ({"has_scene_objects": {1, 2}}, {"has_scene_objects": circular},
                    {"has_scene_objects": deeply_nested()}, {("a", "b"): True}, {"has_scene_objects": object()},
                    deeply_nested()):
            for technique, cost in (("baked-gi", "medium"), ("ambient", "none")):
                self.assertEqual(self.problems(self.request(technique, cost, facts=bad)),
                                 ["'facts' must hold plain JSON values, so the technique's needs cannot be checked"])
        self.assertEqual(self.problems(self.request("ambient", "low", facts={"has_scene_objects": {1, 2}})),
                         ["'choice.cost' must be 'none', the cost the catalog gives technique 'ambient'",
                          "'facts' must hold plain JSON values, so the technique's needs cannot be checked"])

    def test_catalog_problems_survives_wrong_shapes_everywhere(self):
        for bad in (deeply_nested(), None, 5, "x", [], {}, [[]], [{}], {"a": []}, True):
            for field in ("id", "status", "topic", "engine", "facts", "choice", "done_when", "tickets"):
                for req in (self.request(), self.request("baked-gi", "medium")):
                    req[field] = bad
                    problems = self.problems(req)
                    self.assertIsInstance(problems, list)
                    self.assertTrue(all(isinstance(p, str) for p in problems), field)
            for outer, inner in (("engine", "name"), ("choice", "technique"), ("choice", "cost")):
                req = self.request()
                req[outer][inner] = bad
                self.assertTrue(self.problems(req), (outer, inner))


class RequestFileTests(unittest.TestCase):
    """Reading request records from <game>/requests/."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        (self.game / "requests").mkdir(parents=True)

    def write(self, name, text):
        (self.game / "requests" / name).write_text(text, encoding="utf-8", newline="\n")

    def put(self, req, name=None):
        self.write(name or (req["id"] + ".json"), json.dumps(req))

    def test_path_for_a_request_id(self):
        self.assertEqual(request_schema.path_for(self.game, "R-0001"), self.game / "requests" / "R-0001.json")
        self.assertEqual(request_schema.path_for(str(self.game), "R-9999"), self.game / "requests" / "R-9999.json")

    def test_path_for_refuses_names_that_are_not_request_ids(self):
        for bad in ("../secret", "R-0001/../../secret", "..", ".", "", "R-1", "R-00001", "r-0001", "R-0001.json",
                    "R-0001\n", "R-0001/", "R-0001\\", "/R-0001", "requests/R-0001", str(self.game / "secret"),
                    str(self.game / "requests" / "R-0001"), "C:R-0001", "T-0001", None, 5, True, ["R-0001"],
                    {"id": "R-0001"}, Path("R-0001")):
            self.assertIsNone(request_schema.path_for(self.game, bad), bad)

    def test_load_all_reads_every_record(self):
        self.put(good_request())
        self.put(dict(DRAFT))
        self.write("R-0003.json", "\ufeff" + json.dumps(dict(DRAFT, id="R-0003")))
        self.write("README.md", "notes")
        self.assertEqual(request_schema.load_all(self.game),
                         ({"R-0001": good_request(), "R-0002": DRAFT, "R-0003": dict(DRAFT, id="R-0003")}, []))
        self.assertEqual(request_schema.load_all(str(self.game))[1], [])

    def test_load_all_without_a_requests_folder(self):
        shutil.rmtree(self.game / "requests")
        self.assertEqual(request_schema.load_all(self.game), ({}, []))
        (self.game / "requests").write_text("not a folder", encoding="utf-8")
        self.assertEqual(request_schema.load_all(self.game), ({}, []))
        self.assertEqual(request_schema.load_all(self.tmp / "no-such-game"), ({}, []))

    def test_load_all_reports_each_record_problem_under_its_file_name(self):
        self.put(dict(DRAFT, ask=" "))
        self.put(good_request(goal=""))
        self.assertEqual(request_schema.load_all(self.game)[1],
                         ["R-0001.json: 'goal' must be a non-empty string",
                          "R-0002.json: 'ask' must hold the person's original words"])

    def test_load_all_reports_a_file_name_that_is_not_a_request_id(self):
        for name in ("R-1.json", "R-00001.json", "notes.json", "R-0001 copy.json", "0001.json", "R-0001.bak.json",
                     "T-0001.json"):
            self.put(good_request(), name)
        self.put(dict(DRAFT))
        requests, problems = request_schema.load_all(self.game)
        self.assertEqual(requests, {"R-0002": DRAFT})
        self.assertEqual(problems, ["%s: file name must look like R-0001.json" % name for name in sorted(
            ("R-1.json", "R-00001.json", "notes.json", "R-0001 copy.json", "0001.json", "R-0001.bak.json",
             "T-0001.json"))])

    def test_load_all_reports_an_id_that_disagrees_with_the_file_name(self):
        self.put(good_request(), "R-0009.json")
        self.put(dict(DRAFT, id=["R-0003"]), "R-0003.json")
        requests, problems = request_schema.load_all(self.game)
        self.assertEqual(problems, ["R-0003.json: 'id' must look like R-0001",
                                    "R-0003.json: 'id' must match the file name",
                                    "R-0009.json: 'id' must match the file name"])
        self.assertEqual(sorted(requests), ["R-0003", "R-0009"])
        self.assertEqual(requests["R-0009"]["id"], "R-0001")

    def test_load_all_reports_files_that_are_not_json_objects(self):
        self.write("R-0001.json", "{nope")
        self.write("R-0002.json", "[" * 200000)
        (self.game / "requests" / "R-0003.json").write_bytes(b'{"id": "R-0003", "ask": "\xff\xfe"}')
        self.write("R-0004.json", "")
        for i, text in enumerate(("[]", '"R-0005"', "5", "null", "[%s]" % json.dumps(good_request()))):
            self.write("R-001%d.json" % i, text)
        self.put(dict(DRAFT, id="R-0020"))
        requests, problems = request_schema.load_all(self.game)
        self.assertEqual(requests, {"R-0020": dict(DRAFT, id="R-0020")})
        self.assertEqual(len(problems), 9, problems)
        for n in (1, 2, 3, 4):
            self.assertTrue(problems[n - 1].startswith("R-000%d.json: not valid JSON: " % n), problems[n - 1])
        self.assertEqual(problems[4:], ["R-001%d.json: request must be a JSON object" % i for i in range(5)])

    def test_load_all_reports_a_file_it_cannot_read(self):
        (self.game / "requests" / "R-0001.json").mkdir()  # reading a folder raises OSError
        self.put(dict(DRAFT))
        requests, problems = request_schema.load_all(self.game)
        self.assertEqual(requests, {"R-0002": DRAFT})
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("R-0001.json: cannot read: "), problems)


class RequestGameTests(unittest.TestCase):
    """Cross-file rules for one game directory."""

    def setUp(self):
        self.game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.game, True)
        (self.game / "requests").mkdir()
        (self.game / "tickets").mkdir()

    def put(self, req):
        (self.game / "requests" / (req["id"] + ".json")).write_text(json.dumps(with_yes(req)), encoding="utf-8")

    def ticket(self, tid, request_ref="", stage="backlog"):
        """A ticket that carries every outcome of good_request(), as an approved request needs."""
        (self.game / "tickets" / (tid + ".md")).write_text(
            "---\nid: %s\ntitle: t\nstage: %s\nspec_ref: \nrequest_ref: %s\n---\n\n## Acceptance criteria\n%s"
            % (tid, stage, request_ref, "".join("- [ ] %s\n" % o["outcome"] for o in good_request()["done_when"])),
            encoding="utf-8")

    def approved(self, **over):
        """Put an approved request with one ticket of its own, so that only the rule under
        test can be broken: an approved request must list a ticket that carries its outcomes."""
        req = good_request(**over)
        tid = "T-9" + req["id"][-3:]
        req["tickets"] = [tid]
        self.put(req)
        self.ticket(tid, req["id"])
        return req

    @staticmethod
    def gone(tid):
        return "R-0001: ticket %s does not exist; run `request.py tickets R-0001` to put its list right" % tid

    def test_empty_game_is_valid(self):
        self.assertEqual(request_schema.validate_game(self.game), [])
        shutil.rmtree(self.game / "requests")
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_valid_request_with_ticket(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001")
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_id_must_match_file_name(self):
        self.put(good_request())
        os.rename(self.game / "requests" / "R-0001.json", self.game / "requests" / "R-0009.json")
        self.assertTrue(any("file name" in p for p in request_schema.validate_game(self.game)))

    def test_dangling_references(self):
        self.put(good_request(tickets=["T-0007"]))
        self.assertTrue(any("T-0007" in p for p in request_schema.validate_game(self.game)))
        self.put(good_request())
        self.ticket("T-0001", "R-0005")
        self.assertTrue(any("R-0005" in p for p in request_schema.validate_game(self.game)))

    def test_supersedes_rules(self):
        self.approved()
        self.approved(id="R-0002", supersedes="R-0001")
        self.assertTrue(any("superseded" in p for p in request_schema.validate_game(self.game)))
        self.put(good_request(status="superseded"))
        self.ticket("T-9001", "R-0001", stage="blocked")
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.approved(id="R-0002", supersedes="R-0008")
        self.assertTrue(any("R-0008" in p for p in request_schema.validate_game(self.game)))

    def test_corrupt_file_and_bad_catalog_choice(self):
        (self.game / "requests" / "R-0003.json").write_text("{nope", encoding="utf-8")
        self.assertTrue(any("not valid JSON" in p for p in request_schema.validate_game(self.game)))
        os.remove(self.game / "requests" / "R-0003.json")
        bad = good_request()
        bad["choice"]["technique"] = "baked-gi"
        self.put(bad)
        self.assertTrue(any("does not fit" in p for p in request_schema.validate_game(self.game)))

    def test_accepts_the_game_folder_as_text(self):
        self.put(good_request(tickets=["T-0007"]))
        self.assertEqual(request_schema.validate_game(str(self.game)), [self.gone("T-0007")])

    def test_record_problems_are_included(self):
        self.approved(goal=" ")
        (self.game / "requests" / "notes.json").write_text("{}", encoding="utf-8")
        self.assertEqual(request_schema.validate_game(self.game),
                         ["R-0001.json: 'goal' must be a non-empty string",
                          "notes.json: file name must look like R-0001.json"])

    def test_every_listed_ticket_must_exist(self):
        self.put(good_request(tickets=["T-0001", "T-0007", "T-0008"]))
        self.put(dict(DRAFT, tickets=["T-0009"]))
        self.put(good_request(id="R-0003", status="superseded", tickets=["T-0002", "T-0010"]))
        self.ticket("T-0001", "R-0001")
        self.ticket("T-0002", "R-0003", stage="done")
        # Since finding A only the approved request is held to its list: the draft's T-0009 and
        # the superseded request's T-0010 are history, not faults.
        self.assertEqual(request_schema.validate_game(self.game), [self.gone("T-0007"), self.gone("T-0008")])

    def test_tickets_of_a_wrong_shape_are_reported_not_raised(self):
        for bad in (5, "T-0001", {"T-0001": 1}, [["T-0001"]], [{"a": 1}], [None, 5]):
            self.put(dict(DRAFT, tickets=bad))
            self.assertEqual(request_schema.validate_game(self.game),
                             ["R-0002.json: 'tickets' must be a list of ticket ids like T-0001"], bad)

    def test_superseded_request_must_exist(self):
        self.put(dict(DRAFT, supersedes="R-0008"))
        self.assertEqual(request_schema.validate_game(self.game), ["R-0002: supersedes R-0008, which does not exist"])

    def test_approval_needs_the_old_request_marked_superseded(self):
        self.approved(id="R-0002", supersedes="R-0001")
        self.ticket("T-9001", "R-0001")
        for status in ("approved", "draft", "rejected"):
            self.put(good_request(status=status, tickets=["T-9001"]))
            self.assertEqual(request_schema.validate_game(self.game),
                             ["R-0002: supersedes R-0001, so R-0001 must have status 'superseded'; run "
                              "`request.py tickets R-0002` to finish that"], status)
        self.put(good_request(status="superseded"))
        self.ticket("T-9001", "R-0001", stage="blocked")
        self.assertEqual(request_schema.validate_game(self.game), [])

    def test_a_request_that_is_not_approved_does_not_supersede_yet(self):
        self.approved()
        for status in ("draft", "rejected", "superseded"):
            self.put(good_request(id="R-0002", status=status, supersedes="R-0001"))
            self.assertEqual(request_schema.validate_game(self.game), [], status)

    def test_a_malformed_supersedes_is_reported_once(self):
        for bad in ("../R-0001", "nope", ["R-0001"], {"a": 1}, 5):
            self.put(dict(DRAFT, supersedes=bad))
            self.assertEqual(request_schema.validate_game(self.game),
                             ["R-0002.json: 'supersedes' must be the id of a different request"], bad)
        (self.game / "requests" / "R-0002.json").unlink()
        self.approved(supersedes="R-0001")  # itself: `tickets` would refuse it, so that is no way out
        self.assertEqual(request_schema.validate_game(self.game),
                         ["R-0001.json: 'supersedes' must be the id of a different request"])

    def test_ticket_request_ref_must_name_a_request_that_exists(self):
        self.put(good_request(tickets=["T-0001"]))
        self.ticket("T-0001", "R-0001")
        self.ticket("T-0002", "R-0005")
        self.ticket("T-0003")
        self.assertEqual(request_schema.validate_game(self.game), 
                         ["T-0002: request_ref R-0005 does not exist; correct the request_ref line in "
                          "tickets/T-0002.md or delete that file"])

    def test_ticket_request_ref_must_look_like_a_request_id(self):
        self.approved()
        for bad in ("R-1", "R-00001", "r-0001", "../R-0001", "R-0001.json", "R-0001 R-0002", "none"):
            self.ticket("T-0001", bad)
            self.assertEqual(request_schema.validate_game(self.game),
                             ["T-0001: request_ref '%s' must look like R-0001" % bad])

    def test_ticket_request_ref_is_read_from_the_front_matter_only(self):
        self.put(good_request(tickets=["T-0001", "T-9001"]))
        self.ticket("T-9001", "R-0001")  # carries the outcomes, so only the refs are under test
        tickets = self.game / "tickets"
        (tickets / "T-0001.md").write_text(
            "---\nid: T-0001\nrequest_ref:   R-0001  \n---\n\n# T-0001\nrequest_ref: R-0005\n", encoding="utf-8")
        (tickets / "T-0002.md").write_text("# no front matter\nrequest_ref: R-0005\n", encoding="utf-8")
        (tickets / "T-0003.md").write_text("---\nid: T-0003\nspec_ref: request_ref: R-0005\n---\n", encoding="utf-8")
        (tickets / "T-0004.md").write_text("", encoding="utf-8")
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.put(good_request(tickets=["T-0001", "T-0005", "T-0009", "T-9001"]))
        (tickets / "T-0005.md").write_bytes(b"---\r\nid: T-0005\r\nrequest_ref: R-0001\r\n---\r\n")
        (tickets / "T-0006.md").write_bytes(b"\xef\xbb\xbf---\r\nrequest_ref: R-0006\r\nid: T-0006\r\n---\r\n")
        (tickets / "T-0007.md").write_bytes(b"---\nrequest_ref: R-0007\n---")
        (tickets / "T-0008.md").write_bytes(b"---\nid: \xff\xfe\nrequest_ref: R-0008\n---\n")
        (tickets / "T-0009.md").write_text("---\nrequest_ref: R-0001\nrequest_ref: R-0009\n---\n", encoding="utf-8")
        self.assertEqual(request_schema.validate_game(self.game),
                         ["T-000%d: request_ref R-000%d does not exist; correct the request_ref line in "
                          "tickets/T-000%d.md or delete that file" % (n, n, n) for n in (6, 7, 8, 9)])
        # only a line that is exactly --- closes the front matter
        (tickets / "T-0009.md").write_text("---\ntitle: t\n---- dashes\nrequest_ref: R-0010\n---\n", encoding="utf-8")
        self.assertEqual(request_schema.validate_game(self.game)[3:], 
                         ["T-0009: request_ref R-0010 does not exist; correct the request_ref line in "
                          "tickets/T-0009.md or delete that file"])

    def test_a_ticket_that_cannot_be_read_is_reported(self):
        self.put(good_request(tickets=["T-0001"]))
        (self.game / "tickets" / "T-0001.md").mkdir()  # reading a folder raises OSError
        problems = request_schema.validate_game(self.game)
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith("T-0001: cannot read: "), problems)

    def test_no_tickets_folder(self):
        shutil.rmtree(self.game / "tickets")
        self.put(dict(DRAFT))
        self.put(good_request(status="superseded", tickets=["T-0001"]))
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.put(good_request(tickets=["T-0001"]))
        self.assertEqual(request_schema.validate_game(self.game), [self.gone("T-0001")])

    def test_an_approved_request_is_checked_against_the_catalog(self):
        bad = self.approved()
        bad["choice"]["technique"] = "baked-gi"
        bad["ruled_out"] = []
        self.put(bad)
        self.assertEqual(request_schema.validate_game(self.game),
                         ["R-0001: technique 'baked-gi' does not fit this project: "
                          "needs has_scene_objects to be one of [true], but it is false"])

    def test_a_request_that_was_approved_without_a_test_stays_as_it_is(self):
        """Nobody asked for one then. A check that turned red over it would ask the person for a second yes to the same."""
        human, test = good_request()["done_when"]
        for technique, cost in (("ambient-and-skybox", "none"), ("post-processing", "low"), ("realtime-lights", "medium")):
            self.approved(choice=dict(good_request()["choice"], technique=technique, cost=cost), done_when=[human, dict(test, check="measure")])
            self.assertEqual(request_schema.validate_game(self.game), [], technique)

    def test_only_an_approved_request_is_checked_against_the_catalog(self):
        for status in ("draft", "rejected", "superseded"):
            bad = good_request(status=status, topic="weather")
            bad["choice"]["technique"] = "raytracing"
            self.put(bad)
            self.assertEqual(request_schema.validate_game(self.game), [], status)

    def test_the_catalog_root_is_passed_on(self):
        root = self.game / "catalog"
        (root / "godot").mkdir(parents=True)
        (root / "godot" / "lighting.json").write_text(json.dumps(good_topic()), encoding="utf-8")
        self.approved()
        self.assertEqual(request_schema.validate_game(self.game), [])
        self.assertEqual(request_schema.validate_game(self.game, root),
                         ["R-0001: technique 'realtime-lights' is not in catalog topic 'lighting'"])
        self.assertEqual(request_schema.validate_game(self.game, catalog_root=self.game / "empty"),
                         ["R-0001: topic 'lighting' is not in the godot catalog "
                          "(use 'uncatalogued' when that is intended)"])

    def test_a_record_with_shape_problems_is_not_also_checked_against_the_catalog(self):
        self.approved(topic=["weather"])
        self.assertEqual(request_schema.validate_game(self.game), ["R-0001.json: 'topic' must be a non-empty string"])
        bad = self.approved(goal="")
        bad["choice"]["technique"] = "raytracing"
        self.put(bad)
        self.assertEqual(request_schema.validate_game(self.game), ["R-0001.json: 'goal' must be a non-empty string"])

    def test_validate_game_survives_wrong_shapes_everywhere(self):
        records = [5, None, "x", [], [1], {}, True, {"id": ["R-0001"]}, {"id": "R-0001", "status": {"a": 1}},
                   good_request(tickets=5), good_request(status="draft", tickets={"T-0001": 1}),
                   good_request(supersedes=["R-0001"]), good_request(status="draft", supersedes={"a": 1}),
                   good_request(topic=["lighting"]), good_request(topic={"a": 1}), good_request(engine=[]),
                   good_request(engine={"name": ["godot"], "editor_version": "4"}), good_request(choice=[]),
                   good_request(choice={"technique": ["x"], "engine_name": "e", "reason": "r", "cost": "none"}),
                   good_request(choice={"technique": "ambient-and-skybox", "engine_name": "e", "reason": "r",
                                        "cost": ["none"]}),
                   good_request(facts=[1]), good_request(facts=None), good_request(done_when=[5, None, []]),
                   good_request(answers={"a": 1}), good_request(ruled_out=5), good_request(status=["approved"]),
                   good_request(id={"a": 1}), good_request(ask=[]), good_request(tickets=[["T-0001"], {"a": 1}, None])]
        for i, record in enumerate(records):
            name = "R-%04d.json" % (i + 1)
            if isinstance(record, dict) and record.get("id") == "R-0001":
                record["id"] = name[:-5]
            (self.game / "requests" / name).write_text(json.dumps(record), encoding="utf-8")
        (self.game / "requests" / "R-0900.json").write_text("[" * 200000, encoding="utf-8")
        (self.game / "requests" / "R-0901.json").write_text("{" + '"a":{' * 400 + "}" * 401, encoding="utf-8")
        problems = request_schema.validate_game(self.game)
        self.assertTrue(all(isinstance(p, str) for p in problems))
        for i in list(range(len(records))) + [899, 900]:
            name = "R-%04d.json" % (i + 1)
            self.assertTrue(any(p.startswith(name + ": ") for p in problems), (name, problems))


if __name__ == "__main__":
    unittest.main()
