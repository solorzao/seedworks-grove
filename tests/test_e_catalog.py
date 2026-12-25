"""Tests for the catalog topics that the studio ships: catalog/<engine>/<topic>.json.

Controls: C25 (a request may only choose a technique that the catalog lists and that fits the project).
The rules for any topic file are tested in tests/test_e_requests.py, with topics made up for it. Here
the real files are read. Needs no dotnet and starts no Godot. The names of the engine are looked up in
a file that lies beside Godot; that test is skipped when GODOT_BIN is not set.
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"
sys.path.insert(0, str(ROOT / "tools"))
import catalog_schema  # noqa: E402
import project_facts  # noqa: E402

FACTS = {"engine": "godot", "editor_version": "4.8.0", "renderer": "forward_plus", "has_scene_objects": False}
# Every fact that project_facts.gather() gives, and what it can say.
POSSIBLE = {"engine": "godot", "editor_version": r"\d+\.\d+\.\d+", "renderer": "|".join(project_facts.RENDERERS),
            "has_scene_objects": "True|False"}


def topics():
    """[(file name, topic)] of the real catalog for Godot."""
    return [(path.name, json.loads(path.read_text(encoding="utf-8")))
            for path in sorted((catalog_schema.CATALOG_ROOT / "godot").glob("*.json"))]


def technique(topic, wanted):
    return next(t for t in catalog_schema.load_topic("godot", topic)["techniques"] if t["id"] == wanted)


def texts(value):
    """Every text in a topic, however deep."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for part in value.values() if isinstance(value, dict) else value:
            yield from texts(part)


class CatalogContentTests(unittest.TestCase):
    def test_every_catalog_file_is_valid(self):
        count, problems = catalog_schema.validate_all()
        self.assertEqual(problems, [])
        self.assertGreaterEqual(count, 3)

    def test_starter_topics_exist(self):
        for topic in ("lighting", "camera", "game-feel"):
            self.assertIsNotNone(catalog_schema.load_topic("godot", topic), topic)

    def test_baked_lighting_needs_objects_in_the_scene(self):
        for wanted in ("baked-gi", "light-probes"):
            baked = technique("lighting", wanted)
            self.assertTrue(catalog_schema.misfits(baked, FACTS), wanted)
            self.assertEqual(catalog_schema.misfits(baked, dict(FACTS, has_scene_objects=True)), [], wanted)

    def test_what_a_renderer_cannot_draw_does_not_fit(self):
        for wanted, renderers in (("realtime-gi", ["forward_plus"]), ("ambient-occlusion", ["forward_plus", "gl_compatibility"]),
                                  ("realtime-lights", ["forward_plus", "mobile", "gl_compatibility"])):
            fits = [r for r in project_facts.RENDERERS if not catalog_schema.misfits(technique("lighting", wanted), dict(FACTS, renderer=r))]
            self.assertEqual(sorted(fits), sorted(renderers), wanted)

    def test_every_topic_offers_the_template_a_choice(self):
        for name, topic in topics():
            fits = [t["id"] for t in topic["techniques"] if not catalog_schema.misfits(t, FACTS)]
            self.assertGreaterEqual(len(fits), 2, name)

    def test_a_technique_requires_only_what_the_project_can_answer(self):
        facts, problems = project_facts.gather(TEMPLATE)
        self.assertEqual(problems, [])
        self.assertEqual(set(facts), set(POSSIBLE))
        for name, topic in topics():
            for t in topic["techniques"]:
                for fact, allowed in t["requires"].items():
                    with self.subTest(file=name, technique=t["id"], fact=fact):
                        self.assertIn(fact, facts)
                        for value in allowed:
                            self.assertIs(type(value), type(facts[fact]))
                            self.assertRegex(str(value), "^(?:%s)$" % POSSIBLE[fact])


@unittest.skipUnless(os.environ.get("GODOT_BIN"), "GODOT_BIN is not set")
class EngineNameTests(unittest.TestCase):
    def test_every_name_exists(self):
        """A name that Godot does not have sends a builder looking for nothing. Godot brings a list of all it has for C#."""
        api = Path(os.environ["GODOT_BIN"]).resolve().parent / "GodotSharp" / "Api" / "Debug" / "GodotSharp.xml"
        members = set(re.findall(r'<member name="[TPMEF]:Godot\.([\w.]+)', api.read_text(encoding="utf-8")))
        names = {part for member in members for part in member.split(".")}
        scripts = {path.stem for path in (TEMPLATE / "Assets").rglob("*.cs")}
        unknown = []
        for name, topic in topics():
            for text in texts(topic):
                for word in re.findall(r"\b[A-Z]\w+(?:\.[A-Z]\w+)*", text):
                    if "." in word:  # Camera2D.Offset
                        known = word in members or word.split(".")[0] in scripts
                    else:  # CanvasModulate and Vector2, but not Godot or SSAO
                        known = word in names | scripts or not re.search("[a-z]", word) or not re.search("[A-Z0-9]", word[1:])
                    if not known:
                        unknown.append("%s: %s" % (name, word))
        self.assertEqual(unknown, [])


if __name__ == "__main__":
    unittest.main()
